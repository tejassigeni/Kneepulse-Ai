import numpy as np
from processing.calibration import calibrate_segment
from processing.filtering import align_dual_streams, filter_dual_imu
from processing.models import GRAVITY_MPS2, ProcessingConfig
from processing.orientation import estimate_knee_kinematics, estimate_segment_pitch
from processing.validation import parse_and_validate_samples


def test_static_calibration_recovers_gyro_bias_and_pitch():
    fs = 50.0
    t = np.arange(0.0, 3.0, 1.0 / fs)
    true_bias = np.array([0.015, -0.025, 0.010])
    pitch_rad = np.radians(75.0)
    # Static segment frame specific force: ax = -g sin(phi), az = g cos(phi)
    accel = np.tile([-GRAVITY_MPS2 * np.sin(pitch_rad), 0.0, GRAVITY_MPS2 * np.cos(pitch_rad)], (t.size, 1))
    gyro = np.tile(true_bias, (t.size, 1))
    # Motion burst after lead-in
    gyro[t > 1.2, 1] += 0.6

    _, gyro_cal, cal = calibrate_segment("shank", t, accel, gyro, fs_hz=fs)
    assert np.allclose(cal.gyro_bias_rps, true_bias, atol=0.002)
    assert abs(cal.static_pitch_deg - 75.0) < 0.2
    assert abs(cal.static_accel_norm_mps2 - GRAVITY_MPS2) < 0.05
    assert np.allclose(gyro_cal[t <= 1.0], 0.0, atol=0.002)


def test_complementary_filter_recovers_knee_angle_with_reference_offset():
    fs = 50.0
    t = np.arange(0.0, 4.0, 1.0 / fs)
    phi_t = np.zeros_like(t)
    # 90 deg -> 20 deg smooth cosine
    theta = np.full_like(t, 90.0)
    dtheta_dps = np.zeros_like(t)
    mask = t >= 1.0
    tm = t[mask] - 1.0
    theta[mask] = 55.0 + 35.0 * np.cos(np.pi * tm / 1.5)
    dtheta_dps[mask] = -35.0 * (np.pi / 1.5) * np.sin(np.pi * tm / 1.5)

    phi_s = np.radians(theta)
    dphi_s = np.radians(dtheta_dps)

    samples = []
    for seg, phi, dphi in (("thigh", phi_t, np.zeros_like(t)), ("shank", phi_s, dphi_s)):
        ax = -GRAVITY_MPS2 * np.sin(phi)
        az = GRAVITY_MPS2 * np.cos(phi)
        for k in range(t.size):
            samples.append(
                {
                    "sensor_segment": seg,
                    "limb_side": "right",
                    "sequence_number": k,
                    "device_timestamp_ms": round(k * 1000.0 / fs),
                    "accel_x": float(ax[k]),
                    "accel_y": 0.0,
                    "accel_z": float(az[k]),
                    "gyro_x": 0.0,
                    "gyro_y": float(dphi[k]) + 0.01,
                    "gyro_z": 0.0,
                }
            )

    cfg = ProcessingConfig(reference_knee_angle_deg=90.0)
    series_map, _ = parse_and_validate_samples(samples, config=cfg)
    aligned = align_dual_streams(series_map["thigh"], series_map["shank"], fs_hz=fs, config=cfg)
    filtered = filter_dual_imu(aligned, config=cfg)
    _, tg_cal, t_cal = calibrate_segment(
        "thigh", filtered.time_s, filtered.thigh_accel, filtered.thigh_gyro, fs_hz=fs, config=cfg
    )
    _, sg_cal, s_cal = calibrate_segment(
        "shank", filtered.time_s, filtered.shank_accel, filtered.shank_gyro, fs_hz=fs, config=cfg
    )

    pitch = estimate_segment_pitch(
        filtered.time_s, filtered.shank_accel, sg_cal, static_pitch_deg=s_cal.static_pitch_deg, config=cfg
    )
    assert abs(float(np.degrees(pitch[0])) - 90.0) < 0.5

    kin = estimate_knee_kinematics(filtered, tg_cal, sg_cal, t_cal, s_cal, config=cfg)
    rmse = float(np.sqrt(np.mean((kin.knee_flexion_deg - theta) ** 2)))
    assert rmse < 1.5
    assert abs(float(kin.knee_flexion_deg[0]) - 90.0) < 0.5
