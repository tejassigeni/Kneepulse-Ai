"""Exercise repetition detection, ROM calculation, and movement speed/consistency metrics."""

from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks

from processing.filtering import lowpass_filter
from processing.models import (
    OrientationSeries,
    ProcessingConfig,
    RepetitionMetrics,
    ValidationReport,
)


def _has_midstroke_pause(
    angles: np.ndarray,
    velocities: np.ndarray,
    idx_a: int,
    idx_b: int,
    *,
    fs_hz: float,
    speed_thresh_dps: float,
    min_pause_s: float,
) -> bool:
    if idx_b <= idx_a + 4:
        return False
    seg_a = angles[idx_a : idx_b + 1]
    seg_v = np.abs(velocities[idx_a : idx_b + 1])
    lo = float(np.min(seg_a))
    hi = float(np.max(seg_a))
    amp = hi - lo
    if amp < 5.0:
        return False

    # Exclude top/bottom 15% amplitude to avoid flagging normal turnaround holds as pauses.
    mid_mask = (seg_a >= lo + 0.15 * amp) & (seg_a <= hi - 0.15 * amp)
    slow_mid = mid_mask & (seg_v < speed_thresh_dps)
    min_run = max(2, round(min_pause_s * fs_hz))

    run = 0
    for flag in slow_mid:
        run = run + 1 if flag else 0
        if run >= min_run:
            return True
    return False


def _active_bounds(
    velocities: np.ndarray,
    idx_a: int,
    idx_b: int,
    speed_thresh_dps: float,
) -> tuple[int, int]:
    if idx_b <= idx_a:
        return idx_a, idx_b
    sub = np.abs(velocities[idx_a : idx_b + 1])
    active = np.flatnonzero(sub >= speed_thresh_dps)
    if active.size == 0:
        return idx_a, idx_b
    start = max(idx_a, idx_a + int(active[0]) - 1)
    end = min(idx_b, idx_a + int(active[-1]) + 1)
    if end <= start:
        return idx_a, idx_b
    return start, end


def analyze_repetitions_and_metrics(
    orientation: OrientationSeries,
    validation: ValidationReport,
    *,
    fs_hz: float,
    config: ProcessingConfig | None = None,
) -> tuple[list[RepetitionMetrics], dict[str, float]]:
    """Detect seated knee flexion/extension reps and compute movement metrics."""
    cfg = config or ProcessingConfig()
    time_s = orientation.time_s
    angle = orientation.knee_flexion_deg
    vel = orientation.knee_velocity_dps
    jerk = orientation.knee_jerk_dps3

    angle_smooth = lowpass_filter(
        angle,
        fs_hz=fs_hz,
        cutoff_hz=min(cfg.angle_smooth_cutoff_hz, 3.0),
        order=2,
    )
    min_dist = max(1, round(cfg.min_rep_duration_s * fs_hz))
    troughs, _ = find_peaks(
        -angle_smooth,
        prominence=cfg.min_rep_rom_deg,
        distance=min_dist,
    )

    reps: list[RepetitionMetrics] = []
    for i, idx_min in enumerate(troughs):
        idx_min = int(idx_min)
        left_bound = int(troughs[i - 1]) if i > 0 else 0
        right_bound = int(troughs[i + 1]) if i + 1 < len(troughs) else angle_smooth.size - 1

        idx_start_peak = left_bound + int(np.argmax(angle_smooth[left_bound : idx_min + 1]))
        idx_end_peak = idx_min + int(np.argmax(angle_smooth[idx_min : right_bound + 1]))

        ext_start, ext_end = _active_bounds(
            vel, idx_start_peak, idx_min, cfg.active_speed_threshold_dps
        )
        flex_start, flex_end = _active_bounds(
            vel, idx_min, idx_end_peak, cfg.active_speed_threshold_dps
        )

        start_flex = float(angle_smooth[idx_start_peak])
        min_ext = float(angle_smooth[idx_min])
        ret_flex = float(angle_smooth[idx_end_peak])
        peak_flex = max(start_flex, ret_flex)
        rom = peak_flex - min_ext

        if rom < cfg.min_rep_rom_deg:
            continue

        ext_dur = max(1.0 / fs_hz, float(time_s[ext_end] - time_s[ext_start]))
        flex_dur = max(1.0 / fs_hz, float(time_s[flex_end] - time_s[flex_start]))
        tot_dur = max(1.0 / fs_hz, float(time_s[flex_end] - time_s[ext_start]))

        ext_speeds = np.abs(vel[ext_start : ext_end + 1])
        flex_speeds = np.abs(vel[flex_start : flex_end + 1])
        mean_ext_spd = abs(start_flex - min_ext) / ext_dur
        mean_flex_spd = abs(ret_flex - min_ext) / flex_dur
        peak_ext_spd = float(np.max(ext_speeds)) if ext_speeds.size else mean_ext_spd
        peak_flex_spd = float(np.max(flex_speeds)) if flex_speeds.size else mean_flex_spd

        paused = _has_midstroke_pause(
            angle_smooth,
            vel,
            ext_start,
            ext_end,
            fs_hz=fs_hz,
            speed_thresh_dps=cfg.pause_speed_threshold_dps,
            min_pause_s=cfg.min_pause_duration_s,
        ) or _has_midstroke_pause(
            angle_smooth,
            vel,
            flex_start,
            flex_end,
            fs_hz=fs_hz,
            speed_thresh_dps=cfg.pause_speed_threshold_dps,
            min_pause_s=cfg.min_pause_duration_s,
        )

        reps.append(
            RepetitionMetrics(
                rep_index=len(reps),
                t_start_s=round(float(time_s[ext_start]), 3),
                t_peak_extension_s=round(float(time_s[idx_min]), 3),
                t_end_s=round(float(time_s[flex_end]), 3),
                start_flexion_deg=round(start_flex, 3),
                min_extension_deg=round(min_ext, 3),
                return_flexion_deg=round(ret_flex, 3),
                peak_flexion_deg=round(peak_flex, 3),
                rom_deg=round(rom, 3),
                extension_duration_s=round(ext_dur, 3),
                flexion_duration_s=round(flex_dur, 3),
                total_duration_s=round(tot_dur, 3),
                mean_extension_speed_dps=round(mean_ext_spd, 3),
                peak_extension_speed_dps=round(peak_ext_spd, 3),
                mean_flexion_speed_dps=round(mean_flex_spd, 3),
                peak_flexion_speed_dps=round(peak_flex_spd, 3),
                pause_detected=paused,
                is_partial_rep=False,
            )
        )

    if len(reps) >= 3:
        median_rom = float(np.median([r.rom_deg for r in reps]))
        for r in reps:
            if r.rom_deg < 0.75 * median_rom:
                r.is_partial_rep = True

    max_flex = float(np.max(angle_smooth))
    min_ext = float(np.min(angle_smooth))
    overall_rom = max_flex - min_ext
    rms_jerk = float(np.sqrt(np.mean(jerk**2)))

    if reps:
        roms = np.array([r.rom_deg for r in reps], dtype=np.float64)
        durs = np.array([r.total_duration_s for r in reps], dtype=np.float64)
        mean_rom = float(np.mean(roms))
        rom_std = float(np.std(roms))
        rom_cv = (rom_std / mean_rom * 100.0) if mean_rom > 1e-6 else 0.0
        mean_dur = float(np.mean(durs))
        dur_std = float(np.std(durs))
        dur_cv = (dur_std / mean_dur * 100.0) if mean_dur > 1e-6 else 0.0

        mean_ext_spd = float(np.mean([r.mean_extension_speed_dps for r in reps]))
        peak_ext_spd = float(np.max([r.peak_extension_speed_dps for r in reps]))
        mean_flex_spd = float(np.mean([r.mean_flexion_speed_dps for r in reps]))
        peak_flex_spd = float(np.max([r.peak_flexion_speed_dps for r in reps]))
        cadence_rpm = (len(reps) / validation.duration_s * 60.0) if validation.duration_s > 0 else 0.0
        pause_count = sum(1 for r in reps if r.pause_detected)
        partial_count = sum(1 for r in reps if r.is_partial_rep)
        consistency_score = float(
            np.clip(100.0 * np.exp(-0.5 * (rom_cv / 25.0 + dur_cv / 35.0)), 0.0, 100.0)
        )
    else:
        mean_rom = rom_std = rom_cv = 0.0
        mean_dur = dur_std = 0.0
        mean_ext_spd = peak_ext_spd = mean_flex_spd = peak_flex_spd = 0.0
        cadence_rpm = 0.0
        pause_count = partial_count = 0
        consistency_score = 0.0

    summary = {
        "repetition_count": float(len(reps)),
        "max_flexion_deg": round(max_flex, 3),
        "min_extension_deg": round(min_ext, 3),
        "overall_rom_deg": round(overall_rom, 3),
        "mean_rep_rom_deg": round(mean_rom, 3),
        "rom_std_deg": round(rom_std, 3),
        "rom_cv_pct": round(rom_cv, 3),
        "mean_extension_speed_dps": round(mean_ext_spd, 3),
        "peak_extension_speed_dps": round(peak_ext_spd, 3),
        "mean_flexion_speed_dps": round(mean_flex_spd, 3),
        "peak_flexion_speed_dps": round(peak_flex_spd, 3),
        "mean_rep_duration_s": round(mean_dur, 3),
        "rep_duration_std_s": round(dur_std, 3),
        "cadence_rpm": round(cadence_rpm, 3),
        "pause_count": float(pause_count),
        "partial_rep_count": float(partial_count),
        "movement_smoothness_rms_jerk": round(rms_jerk, 3),
        "consistency_score": round(consistency_score, 3),
        "data_quality_dropped_pct": round(validation.dropped_sample_pct, 3),
    }
    return reps, summary
