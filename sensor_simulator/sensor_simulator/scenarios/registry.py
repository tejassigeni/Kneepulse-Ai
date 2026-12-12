"""Engineering test scenarios.

These are configurable ENGINEERING scenarios for exercising downstream processing. They are
not clinical injury labels and do not represent validated pathologies.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass

from sensor_simulator.config.settings import (
    ConfigError,
    MovementConfig,
    NoiseConfig,
    SimulationConfig,
    TransmissionConfig,
)


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    build: Callable[[], SimulationConfig]


def _normal() -> SimulationConfig:
    return SimulationConfig(scenario="normal")


def _reduced_rom() -> SimulationConfig:
    return SimulationConfig(
        scenario="reduced_rom",
        movement=MovementConfig(max_flexion_deg=60.0, extension_angle_deg=20.0,
                                start_angle_deg=60.0),
    )


def _variable_speed() -> SimulationConfig:
    return SimulationConfig(
        scenario="variable_speed",
        movement=MovementConfig(extension_speed_dps=90.0, flexion_speed_dps=45.0,
                                speed_jitter_frac=0.5, rest_jitter_frac=0.4),
    )


def _inconsistent() -> SimulationConfig:
    return SimulationConfig(
        scenario="inconsistent",
        movement=MovementConfig(rom_jitter_deg=8.0, speed_jitter_frac=0.3,
                                rest_jitter_frac=0.6),
    )


def _sensor_noise() -> SimulationConfig:
    return SimulationConfig(
        scenario="sensor_noise",
        noise=NoiseConfig(accel_noise_std=0.15, gyro_noise_std=0.03,
                          accel_bias=(0.10, -0.05, 0.08), gyro_bias=(0.010, -0.008, 0.005),
                          accel_bias_std=0.03, gyro_bias_std=0.002),
    )


def _pauses() -> SimulationConfig:
    return SimulationConfig(
        scenario="pauses",
        movement=MovementConfig(pause_probability=0.5, pause_duration_s=(1.0, 3.0),
                                interrupt_probability=0.2, extended_rest_every=3,
                                extended_rest_s=5.0),
    )


def _transmission_issues() -> SimulationConfig:
    return SimulationConfig(
        scenario="transmission_issues",
        transmission=TransmissionConfig(drop_rate=0.02, gap_count=2, gap_duration_s=0.5,
                                        timestamp_jitter_ms=3.0),
    )


SCENARIOS: dict[str, Scenario] = {
    s.name: s
    for s in (
        Scenario("normal", "Consistent, repeatable flexion/extension; low noise.", _normal),
        Scenario("reduced_rom", "Lower maximum flexion and limited extension; consistent reps.",
                 _reduced_rom),
        Scenario("variable_speed", "Different and varying flexion/extension speeds.",
                 _variable_speed),
        Scenario("inconsistent", "Varying ROM and irregular repetition timing.", _inconsistent),
        Scenario("sensor_noise", "Higher accelerometer/gyroscope noise and sensor bias.",
                 _sensor_noise),
        Scenario("pauses", "Mid-movement pauses, interrupted reps and extended rests.", _pauses),
        Scenario("transmission_issues", "Dropped samples, burst gaps and timestamp jitter.",
                 _transmission_issues),
    )
}

# Override keys -> (sub-config attribute or None for top-level, field name)
_OVERRIDE_MAP: dict[str, tuple[str | None, str]] = {
    "sampling_rate_hz": (None, "sampling_rate_hz"),
    "seed": (None, "seed"),
    "start_time": (None, "start_time"),
    "limbs": (None, "limbs"),
    "affected_limb": (None, "affected_limb"),
    "repetitions": ("movement", "repetitions"),
    "max_flexion_deg": ("movement", "max_flexion_deg"),
    "extension_angle_deg": ("movement", "extension_angle_deg"),
    "start_angle_deg": ("movement", "start_angle_deg"),
    "flexion_speed_dps": ("movement", "flexion_speed_dps"),
    "extension_speed_dps": ("movement", "extension_speed_dps"),
    "rest_s": ("movement", "rest_s"),
    "session_duration_s": ("movement", "session_duration_s"),
    "accel_noise_std": ("noise", "accel_noise_std"),
    "gyro_noise_std": ("noise", "gyro_noise_std"),
    "drop_rate": ("transmission", "drop_rate"),
    "timestamp_jitter_ms": ("transmission", "timestamp_jitter_ms"),
}


def list_scenarios() -> list[Scenario]:
    return list(SCENARIOS.values())


def build_config(scenario: str = "normal", **overrides) -> SimulationConfig:
    """Build a scenario's config and apply non-None overrides (e.g. from the CLI)."""
    if scenario not in SCENARIOS:
        raise ConfigError(f"Unknown scenario '{scenario}'. Choose from: {', '.join(SCENARIOS)}")
    cfg = SCENARIOS[scenario].build()
    for key, value in overrides.items():
        if value is None:
            continue
        if key not in _OVERRIDE_MAP:
            raise ConfigError(f"Unknown override '{key}'")
        sub, name = _OVERRIDE_MAP[key]
        if sub is None:
            setattr(cfg, name, value)
        else:
            setattr(cfg, sub, dataclasses.replace(getattr(cfg, sub), **{name: value}))
    # Keep the start angle consistent with an overridden max flexion unless set explicitly.
    if "max_flexion_deg" in overrides and overrides.get("start_angle_deg") is None \
            and overrides["max_flexion_deg"] is not None:
        cfg.movement = dataclasses.replace(cfg.movement,
                                           start_angle_deg=overrides["max_flexion_deg"])
    if overrides.get("limbs") and overrides.get("affected_limb") is None:
        cfg.affected_limb = cfg.limbs[0]
    return cfg.validate()
