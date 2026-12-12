"""Reusable three-axis accelerometer + gyroscope sensor model."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from sensor_simulator.config.settings import MountingConfig, NoiseConfig


def rotation_zyx(roll_deg: float, pitch_deg: float, yaw_deg: float) -> np.ndarray:
    """Rotation matrix R = Rz(yaw) @ Ry(pitch) @ Rx(roll).

    R maps vectors expressed in the sensor *board* frame into the nominal segment frame,
    so readings are transformed with R.T (segment -> board).
    """
    r, p, y = np.radians([roll_deg, pitch_deg, yaw_deg])
    rx = np.array([[1, 0, 0], [0, np.cos(r), -np.sin(r)], [0, np.sin(r), np.cos(r)]])
    ry = np.array([[np.cos(p), 0, np.sin(p)], [0, 1, 0], [-np.sin(p), 0, np.cos(p)]])
    rz = np.array([[np.cos(y), -np.sin(y), 0], [np.sin(y), np.cos(y), 0], [0, 0, 1]])
    return rz @ ry @ rx


@dataclass
class IMUSensorModel:
    """A single IMU (3-axis accelerometer in m/s^2, 3-axis gyroscope in rad/s).

    Measurement model, per sample k (board frame):
        accel_k = clip( R_m^T f_k + b_a + n_a,  +/- accel_range )
        gyro_k  = clip( R_m^T w_k + b_g + n_g,  +/- gyro_range )
    with constant biases b and white Gaussian noise n ~ N(0, sigma^2).
    """

    sensor_id: str
    segment: str  # "thigh" | "shank"
    limb_side: str  # "left" | "right"
    sampling_rate_hz: float
    noise: NoiseConfig
    mounting: MountingConfig = field(default_factory=MountingConfig)
    accel_bias: np.ndarray = field(default_factory=lambda: np.zeros(3))
    gyro_bias: np.ndarray = field(default_factory=lambda: np.zeros(3))

    @classmethod
    def create(
        cls,
        segment: str,
        limb_side: str,
        sampling_rate_hz: float,
        noise: NoiseConfig,
        mounting: MountingConfig,
        rng: np.random.Generator,
    ) -> IMUSensorModel:
        """Create a sensor, drawing its random per-sensor bias component from ``rng``."""
        accel_bias = np.asarray(noise.accel_bias, dtype=float) + rng.normal(
            0.0, noise.accel_bias_std, 3) * (noise.accel_bias_std > 0)
        gyro_bias = np.asarray(noise.gyro_bias, dtype=float) + rng.normal(
            0.0, noise.gyro_bias_std, 3) * (noise.gyro_bias_std > 0)
        return cls(
            sensor_id=f"{limb_side}-{segment}",
            segment=segment,
            limb_side=limb_side,
            sampling_rate_hz=sampling_rate_hz,
            noise=noise,
            mounting=mounting,
            accel_bias=accel_bias,
            gyro_bias=gyro_bias,
        )

    @property
    def mounting_matrix(self) -> np.ndarray:
        m = self.mounting
        return rotation_zyx(m.roll_deg, m.pitch_deg, m.yaw_deg)

    def measure(
        self, specific_force_s: np.ndarray, angular_velocity_s: np.ndarray, rng: np.random.Generator
    ) -> tuple[np.ndarray, np.ndarray]:
        """Convert ideal segment-frame signals into noisy board-frame IMU readings."""
        rt = self.mounting_matrix.T
        n = specific_force_s.shape[0]
        accel = specific_force_s @ rt.T + self.accel_bias
        gyro = angular_velocity_s @ rt.T + self.gyro_bias
        if self.noise.accel_noise_std > 0:
            accel = accel + rng.normal(0.0, self.noise.accel_noise_std, (n, 3))
        if self.noise.gyro_noise_std > 0:
            gyro = gyro + rng.normal(0.0, self.noise.gyro_noise_std, (n, 3))
        accel = np.clip(accel, -self.noise.accel_range_mps2, self.noise.accel_range_mps2)
        gyro = np.clip(gyro, -self.noise.gyro_range_rps, self.noise.gyro_range_rps)
        return accel, gyro

    def describe(self) -> dict:
        return {
            "sensor_id": self.sensor_id,
            "segment": self.segment,
            "limb_side": self.limb_side,
            "sampling_rate_hz": self.sampling_rate_hz,
            "accel_unit": "m/s2",
            "gyro_unit": "rad/s",
            "mounting_deg": {"roll": self.mounting.roll_deg, "pitch": self.mounting.pitch_deg,
                             "yaw": self.mounting.yaw_deg},
            "accel_bias_mps2": [float(v) for v in self.accel_bias],
            "gyro_bias_rps": [float(v) for v in self.gyro_bias],
            "accel_noise_std_mps2": self.noise.accel_noise_std,
            "gyro_noise_std_rps": self.noise.gyro_noise_std,
        }
