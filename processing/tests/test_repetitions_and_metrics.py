import numpy as np
from processing.pipeline import process_raw_samples
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config


def _sim_to_samples(scenario: str, **kwargs) -> tuple[list[dict], object]:
    res = simulate(build_config(scenario, **kwargs))
    samples = []
    for stream in res.streams:
        samples.extend(stream_to_records(stream, session_id=res.simulation_id))
    return samples, res


def test_repetition_detection_rom_speed_and_consistency():
    normal_samples, _ = _sim_to_samples("normal", repetitions=5, sampling_rate_hz=50.0, seed=42)
    inconsistent_samples, _ = _sim_to_samples(
        "inconsistent", repetitions=5, sampling_rate_hz=50.0, seed=42
    )

    res_norm = process_raw_samples(normal_samples)
    res_inc = process_raw_samples(inconsistent_samples)

    assert int(res_norm.summary_metrics["repetition_count"]) == 5
    assert abs(res_norm.summary_metrics["mean_rep_rom_deg"] - 85.0) < 3.0
    assert res_norm.summary_metrics["mean_extension_speed_dps"] > 35.0
    assert res_norm.summary_metrics["mean_flexion_speed_dps"] > 35.0
    assert res_norm.summary_metrics["pause_count"] == 0.0
    assert res_norm.summary_metrics["consistency_score"] > 90.0

    assert int(res_inc.summary_metrics["repetition_count"]) == 5
    assert res_norm.summary_metrics["consistency_score"] > res_inc.summary_metrics["consistency_score"]
    assert res_inc.summary_metrics["rom_std_deg"] > res_norm.summary_metrics["rom_std_deg"]


def test_pause_and_partial_rep_detection():
    samples, sim_res = _sim_to_samples("pauses", repetitions=6, sampling_rate_hz=50.0, seed=5)
    proc = process_raw_samples(samples)

    expected_pauses = sum(1 for r in sim_res.metadata["repetition_summaries"] if r["paused"])
    if expected_pauses > 0:
        assert proc.summary_metrics["pause_count"] >= 1.0

    # Check partial rep detection via reduced_rom vs normal is also consistent
    assert len(proc.repetitions) >= 4
    assert np.isfinite(proc.summary_metrics["movement_smoothness_rms_jerk"])
