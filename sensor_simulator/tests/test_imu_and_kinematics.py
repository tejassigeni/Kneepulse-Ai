import numpy as np
from sensor_simulator.config import MovementConfig, NoiseConfig, SimulationConfig
from sensor_simulator.generators import simulate


def test_two_imu_streams_channels_units_and_sync():
    cfg = SimulationConfig(
        sampling_rate_hz=50.0,
        seed=7,
        movement=MovementConfig(repetitions=2, lead_in_s=0.5, lead_out_s=0.5),
    )
    res = simulate(cfg)

    assert len(res.streams) == 2
    thigh = res.stream("thigh", "right")
    shank = res.stream("shank", "right")

    # Synchronised timestamps and sequence numbers
    assert thigh.n_delivered == shank.n_delivered
    assert np.array_equal(thigh.sequence_number, np.arange(thigh.n_delivered))
    assert np.array_equal(thigh.sequence_number, shank.sequence_number)
    assert np.array_equal(thigh.device_timestamp_ms, shank.device_timestamp_ms)
    assert np.array_equal(thigh.captured_at_us, shank.captured_at_us)

    # 50 Hz -> 20 ms step
    diffs_ms = np.diff(thigh.device_timestamp_ms)
    assert np.all(diffs_ms == 20)

    # All 6 channels present, finite, and within physical SI bounds
    for stream in (thigh, shank):
        assert stream.accel.shape == (stream.n_delivered, 3)
        assert stream.gyro.shape == (stream.n_delivered, 3)
        assert np.all(np.isfinite(stream.accel))
        assert np.all(np.isfinite(stream.gyro))
        assert stream.sensor_info["accel_unit"] == "m/s2"
        assert stream.sensor_info["gyro_unit"] == "rad/s"

    # Static lead-in: accelerometer magnitude ~ g (9.81 m/s^2)
    lead_n = 20
    thigh_norm = np.linalg.norm(thigh.accel[:lead_n], axis=1)
    shank_norm = np.linalg.norm(shank.accel[:lead_n], axis=1)
    assert np.allclose(thigh_norm, 9.80665, atol=0.15)
    assert np.allclose(shank_norm, 9.80665, atol=0.15)


def test_trajectory_continuity_and_bilateral_support():
    cfg = SimulationConfig(
        sampling_rate_hz=100.0,
        seed=11,
        limbs=("left", "right"),
        noise=NoiseConfig(accel_noise_std=0.0, gyro_noise_std=0.0),
        movement=MovementConfig(repetitions=2),
    )
    res = simulate(cfg)
    assert len(res.streams) == 4

    theta = res.ground_truth.knee_flexion_deg
    # Continuous step-to-step angle change (no sudden jumps)
    max_step = float(np.max(np.abs(np.diff(theta))))
    assert max_step < 2.0  # at 100 Hz and 60 deg/s, step <= ~1.2 deg
    assert float(np.min(theta)) >= 4.9
    assert float(np.max(theta)) <= 90.1
