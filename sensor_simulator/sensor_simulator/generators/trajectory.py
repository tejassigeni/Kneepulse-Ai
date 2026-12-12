"""Continuous knee-angle trajectory planner for seated knee flexion/extension.

Each movement between two angles uses a minimum-jerk profile

    theta(tau) = theta0 + (theta1 - theta0) * (10 tau^3 - 15 tau^4 + 6 tau^5),  tau in [0, 1]

which has zero angular velocity and zero angular acceleration at both ends, so the full
trajectory (moves + holds) is continuous in angle, velocity and acceleration (C2). Angular
velocity and acceleration are evaluated analytically (no numerical differentiation).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from sensor_simulator.config.settings import MovementConfig

ANGLE_MIN_DEG = -10.0
ANGLE_MAX_DEG = 150.0
MIN_MOVE_S = 0.2


@dataclass(frozen=True)
class TrajectorySegment:
    t0: float
    t1: float
    angle0_deg: float
    angle1_deg: float
    phase: str  # lead_in | setup | extension | pause | hold | flexion | rest | lead_out
    rep: int  # repetition index, -1 outside repetitions

    @property
    def duration(self) -> float:
        return self.t1 - self.t0


@dataclass
class RepetitionSummary:
    rep: int
    t_start_s: float
    t_end_s: float
    start_angle_deg: float
    min_angle_deg: float  # most extended angle reached
    return_angle_deg: float  # flexion angle at the end of the rep
    extension_speed_dps: float
    flexion_speed_dps: float
    paused: bool
    interrupted: bool

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TrajectoryPlan:
    segments: list[TrajectorySegment]
    repetitions: list[RepetitionSummary]
    truncated: bool = False

    @property
    def duration_s(self) -> float:
        return self.segments[-1].t1 if self.segments else 0.0


def _clip_angle(a: float) -> float:
    return float(np.clip(a, ANGLE_MIN_DEG, ANGLE_MAX_DEG))


class TrajectoryPlanner:
    """Builds a deterministic (given the RNG) list of trajectory segments."""

    def __init__(self, cfg: MovementConfig, rng: np.random.Generator) -> None:
        cfg.validate()
        self.cfg = cfg
        self.rng = rng
        self._segments: list[TrajectorySegment] = []
        self._t = 0.0
        self._angle = cfg.start_angle_deg

    # -- primitive builders -------------------------------------------------------------
    def _hold(self, duration: float, phase: str, rep: int) -> None:
        if duration <= 0:
            return
        self._segments.append(
            TrajectorySegment(self._t, self._t + duration, self._angle, self._angle, phase, rep)
        )
        self._t += duration

    def _move(self, target: float, speed_dps: float, phase: str, rep: int) -> None:
        target = _clip_angle(target)
        delta = abs(target - self._angle)
        if delta < 1e-9:
            return
        duration = max(delta / speed_dps, MIN_MOVE_S)
        self._segments.append(
            TrajectorySegment(self._t, self._t + duration, self._angle, target, phase, rep)
        )
        self._t += duration
        self._angle = target

    def _jitter(self, value: float, frac: float) -> float:
        if frac <= 0:
            return value
        return value * float(self.rng.uniform(1.0 - frac, 1.0 + frac))

    # -- plan ---------------------------------------------------------------------------
    def plan(self) -> TrajectoryPlan:
        c = self.cfg
        reps: list[RepetitionSummary] = []
        self._hold(c.lead_in_s, "lead_in", -1)
        if abs(self._angle - c.max_flexion_deg) > 1e-9:
            self._move(c.max_flexion_deg, c.flexion_speed_dps, "setup", -1)

        for rep in range(c.repetitions):
            rep_start_t, rep_start_angle = self._t, self._angle
            jit = c.rom_jitter_deg
            ext_target = c.extension_angle_deg + (float(self.rng.normal(0, jit)) if jit else 0.0)
            flex_target = c.max_flexion_deg + (float(self.rng.normal(0, jit)) if jit else 0.0)
            ext_target = _clip_angle(ext_target)
            flex_target = _clip_angle(max(flex_target, ext_target + 5.0))
            ext_speed = self._jitter(c.extension_speed_dps, c.speed_jitter_frac)
            flex_speed = self._jitter(c.flexion_speed_dps, c.speed_jitter_frac)

            interrupted = bool(c.interrupt_probability and self.rng.random() < c.interrupt_probability)
            if interrupted:  # abandon the extension part-way through
                frac = float(self.rng.uniform(0.3, 0.7))
                ext_target = self._angle - (self._angle - ext_target) * frac

            paused = bool(c.pause_probability and self.rng.random() < c.pause_probability)
            if paused:  # stop mid-extension, hold, then continue
                frac = float(self.rng.uniform(0.3, 0.7))
                mid = self._angle - (self._angle - ext_target) * frac
                self._move(mid, ext_speed, "extension", rep)
                lo, hi = c.pause_duration_s
                self._hold(float(self.rng.uniform(lo, hi)), "pause", rep)
            self._move(ext_target, ext_speed, "extension", rep)
            min_angle = self._angle

            hold = 0.2 if interrupted else self._jitter(c.hold_extension_s, c.rest_jitter_frac)
            self._hold(hold, "hold", rep)
            self._move(flex_target, flex_speed, "flexion", rep)

            rest = self._jitter(c.rest_s, c.rest_jitter_frac)
            if (c.extended_rest_every and (rep + 1) % c.extended_rest_every == 0
                    and rep < c.repetitions - 1):
                rest += c.extended_rest_s
            rep_end_t = self._t
            self._hold(rest, "rest", rep)
            reps.append(RepetitionSummary(
                rep=rep, t_start_s=rep_start_t, t_end_s=rep_end_t,
                start_angle_deg=rep_start_angle, min_angle_deg=min_angle,
                return_angle_deg=self._angle, extension_speed_dps=ext_speed,
                flexion_speed_dps=flex_speed, paused=paused, interrupted=interrupted,
            ))

        self._hold(c.lead_out_s, "lead_out", -1)
        plan = TrajectoryPlan(self._segments, reps)
        if c.session_duration_s is not None:
            plan = self._fit_duration(plan, c.session_duration_s)
        return plan

    def _fit_duration(self, plan: TrajectoryPlan, duration: float) -> TrajectoryPlan:
        segs = list(plan.segments)
        end = plan.duration_s
        if duration >= end:
            last = segs[-1]
            segs.append(TrajectorySegment(end, duration, last.angle1_deg, last.angle1_deg,
                                          "lead_out", -1))
            return TrajectoryPlan(segs, plan.repetitions, truncated=False)
        kept = [s for s in segs if s.t0 < duration]
        reps = [r for r in plan.repetitions if r.t_start_s < duration]
        return TrajectoryPlan(kept, reps, truncated=True)


def evaluate_trajectory(
    plan: TrajectoryPlan, t: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return knee angle (deg), velocity (deg/s), acceleration (deg/s^2) and segment index.

    Times beyond the final segment hold the final angle (needed when a plan was truncated).
    """
    segs = plan.segments
    starts = np.array([s.t0 for s in segs])
    idx = np.clip(np.searchsorted(starts, t, side="right") - 1, 0, len(segs) - 1)
    t0 = starts[idx]
    t1 = np.array([s.t1 for s in segs])[idx]
    a0 = np.array([s.angle0_deg for s in segs])[idx]
    a1 = np.array([s.angle1_deg for s in segs])[idx]
    dur = t1 - t0
    tau = np.clip((t - t0) / dur, 0.0, 1.0)
    delta = a1 - a0
    s = 10 * tau**3 - 15 * tau**4 + 6 * tau**5
    ds = (30 * tau**2 - 60 * tau**3 + 30 * tau**4) / dur
    dds = (60 * tau - 180 * tau**2 + 120 * tau**3) / dur**2
    beyond = t > t1  # only possible after the final (truncated) segment
    ds = np.where(beyond, 0.0, ds)
    dds = np.where(beyond, 0.0, dds)
    return a0 + delta * s, delta * ds, delta * dds, idx
