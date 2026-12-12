"""Planar rigid-body kinematics of a seated two-segment leg (thigh + shank).

Coordinate frames (all right-handed)
------------------------------------
World frame W (fixed to the chair):
    X = anterior (forward), Y = subject's left, Z = up. Gravity g_W = (0, 0, -g).

Nominal segment / sensor frame S (one per segment, before mounting rotation):
    x = along the segment long axis pointing distally (thigh: hip -> knee, shank: knee -> ankle)
    z = normal to the anterior (front) skin surface, pointing outward
    y = z cross x = subject's left (medio-lateral axis, the knee flexion axis)

Segment pitch phi = angle of the segment x-axis below the horizontal (rotation about +Y).
    x(phi) = ( cos phi, 0, -sin phi ),   z(phi) = ( sin phi, 0, cos phi )
Thigh pitch: phi_t = thigh_pitch0 + k * (theta - theta_ref)   (small optional coupling)
Shank pitch: phi_s = phi_t + theta,   theta = knee flexion angle.

Accelerometers measure specific force f = a - g (so a static sensor reads +g "up").
A point at distance r along a segment rotating with (phi, phi_dot, phi_ddot) about a fixed
origin has acceleration  a = r * ( -phi_ddot * z(phi) - phi_dot^2 * x(phi) ).
Gyroscopes measure the segment angular velocity: omega = (0, phi_dot, 0) in S.

Simplifications (documented limitations)
----------------------------------------
* Motion is purely sagittal (no ab/adduction, no axial rotation, no out-of-plane wobble).
* The hip joint is fixed in space; trunk and chair motion are ignored.
* The knee is an ideal hinge (no roll-glide / instantaneous-centre translation).
* Soft-tissue artefact and sensor-to-segment misalignment are not modelled except via the
  configurable static mounting rotation.
* Both legs in a bilateral configuration follow the same trajectory with independent noise.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from sensor_simulator.config.settings import SegmentGeometry


def x_axis(phi: np.ndarray) -> np.ndarray:
    return np.stack([np.cos(phi), np.zeros_like(phi), -np.sin(phi)], axis=-1)


def z_axis(phi: np.ndarray) -> np.ndarray:
    return np.stack([np.sin(phi), np.zeros_like(phi), np.cos(phi)], axis=-1)


@dataclass
class SegmentMotion:
    """Ideal (noise-free) motion of one segment and its sensor point."""

    pitch_rad: np.ndarray  # phi
    pitch_rate_rps: np.ndarray  # phi_dot
    pitch_acc_rps2: np.ndarray  # phi_ddot
    sensor_pos_w: np.ndarray  # (N, 3) metres, world frame
    sensor_acc_w: np.ndarray  # (N, 3) m/s^2, world frame (kinematic acceleration)
    specific_force_s: np.ndarray  # (N, 3) m/s^2 in the nominal segment frame
    angular_velocity_s: np.ndarray  # (N, 3) rad/s in the nominal segment frame


@dataclass
class LegKinematics:
    thigh: SegmentMotion
    shank: SegmentMotion
    knee_angle_rad: np.ndarray


def _point_accel(r: float, phi, dphi, ddphi) -> np.ndarray:
    return r * (-ddphi[:, None] * z_axis(phi) - (dphi**2)[:, None] * x_axis(phi))


def _to_segment_frame(vec_w: np.ndarray, phi: np.ndarray) -> np.ndarray:
    xs, zs = x_axis(phi), z_axis(phi)
    return np.stack([np.sum(vec_w * xs, axis=1), vec_w[:, 1], np.sum(vec_w * zs, axis=1)], axis=1)


def compute_leg_kinematics(
    theta_deg: np.ndarray,
    dtheta_dps: np.ndarray,
    ddtheta_dps2: np.ndarray,
    geometry: SegmentGeometry,
    theta_ref_deg: float,
    gravity: float,
) -> LegKinematics:
    """Analytic kinematics for the seated leg given the knee-angle trajectory."""
    th, dth, ddth = np.radians(theta_deg), np.radians(dtheta_dps), np.radians(ddtheta_dps2)
    k = geometry.thigh_coupling
    phi_t = np.radians(geometry.thigh_pitch_deg) + k * (th - np.radians(theta_ref_deg))
    dphi_t, ddphi_t = k * dth, k * ddth
    phi_s, dphi_s, ddphi_s = phi_t + th, dphi_t + dth, ddphi_t + ddth

    g_up = np.array([0.0, 0.0, gravity])  # -g_W
    zeros = np.zeros_like(th)

    # Thigh sensor: on the thigh at r_t from the (fixed) hip
    r_t = geometry.thigh_sensor_offset_m
    pos_t = r_t * x_axis(phi_t)
    acc_t = _point_accel(r_t, phi_t, dphi_t, ddphi_t)
    # Knee joint centre and shank sensor
    knee_pos = geometry.thigh_length_m * x_axis(phi_t)
    knee_acc = _point_accel(geometry.thigh_length_m, phi_t, dphi_t, ddphi_t)
    r_s = geometry.shank_sensor_offset_m
    pos_s = knee_pos + r_s * x_axis(phi_s)
    acc_s = knee_acc + _point_accel(r_s, phi_s, dphi_s, ddphi_s)

    thigh = SegmentMotion(
        phi_t, dphi_t, ddphi_t, pos_t, acc_t,
        _to_segment_frame(acc_t + g_up, phi_t),
        np.stack([zeros, dphi_t, zeros], axis=1),
    )
    shank = SegmentMotion(
        phi_s, dphi_s, ddphi_s, pos_s, acc_s,
        _to_segment_frame(acc_s + g_up, phi_s),
        np.stack([zeros, dphi_s, zeros], axis=1),
    )
    return LegKinematics(thigh=thigh, shank=shank, knee_angle_rad=th)
