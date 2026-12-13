import csv

import pytest
from processing.benchmarks import (
    evaluate_against_ground_truth,
    generate_analytical_sinusoidal_reference,
    load_reference_csv_dataset,
)
from processing.pipeline import process_raw_samples
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config


def test_analytical_sinusoidal_reference_accuracy():
    samples, gt_t, gt_deg = generate_analytical_sinusoidal_reference(
        fs_hz=50.0, cycles=4, min_angle_deg=10.0, max_angle_deg=90.0
    )
    proc = process_raw_samples(samples)
    bench = evaluate_against_ground_truth(
        proc, gt_t, gt_deg, expected_reps=4, dataset_name="analytical_sinusoid"
    )
    assert bench.knee_angle_rmse_deg < 1.5
    assert bench.rom_error_deg < 2.0
    assert bench.detected_reps == 4


def test_external_csv_reference_roundtrip(tmp_path):
    samples, gt_t, gt_deg = generate_analytical_sinusoidal_reference(fs_hz=50.0, cycles=3)
    imu_csv = tmp_path / "imu.csv"
    ref_csv = tmp_path / "ref.csv"

    with imu_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(samples[0].keys()))
        writer.writeheader()
        writer.writerows(samples)

    with ref_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["time_s", "knee_flexion_deg"])
        for t_val, deg_val in zip(gt_t, gt_deg, strict=True):
            writer.writerow([f"{t_val:.6f}", f"{deg_val:.4f}"])

    loaded_samples, ref_t, ref_deg = load_reference_csv_dataset(imu_csv, ref_csv)
    proc = process_raw_samples(loaded_samples)
    bench = evaluate_against_ground_truth(
        proc, ref_t, ref_deg, expected_reps=3, dataset_name="csv_reference"
    )
    assert bench.knee_angle_rmse_deg < 1.5
    assert bench.detected_reps == 3


@pytest.mark.parametrize(
    ("scenario", "seed", "reps", "max_rmse", "max_rom_err"),
    [
        ("normal", 42, 5, 2.0, 3.0),
        ("reduced_rom", 42, 5, 2.0, 3.0),
        ("variable_speed", 2, 5, 2.0, 3.0),
        ("inconsistent", 3, 6, 2.0, 3.0),
        ("sensor_noise", 4, 5, 3.0, 4.0),
        ("pauses", 5, 6, 2.5, 3.5),
        ("transmission_issues", 6, 5, 4.0, 5.0),
    ],
)
def test_all_simulator_scenarios_benchmarks(scenario, seed, reps, max_rmse, max_rom_err):
    sim_res = simulate(build_config(scenario, repetitions=reps, sampling_rate_hz=50.0, seed=seed))
    samples = []
    for stream in sim_res.streams:
        samples.extend(stream_to_records(stream, session_id=sim_res.simulation_id))

    proc = process_raw_samples(samples)
    gt = sim_res.ground_truth
    bench = evaluate_against_ground_truth(
        proc,
        gt.time_s,
        gt.knee_flexion_deg,
        expected_reps=reps,
        dataset_name=scenario,
    )

    assert bench.knee_angle_rmse_deg < max_rmse
    assert bench.rom_error_deg < max_rom_err
    if scenario == "transmission_issues":
        assert proc.validation.gap_count >= 2
        assert proc.validation.dropped_sample_pct > 0.0
    elif scenario == "pauses":
        assert proc.summary_metrics["pause_count"] >= 1.0
    else:
        assert bench.detected_reps == reps
