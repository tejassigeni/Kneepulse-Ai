import csv
import json

import numpy as np
from sensor_simulator.exporters import export_session, plot_simulation
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config, list_scenarios


def test_seed_reproducibility():
    cfg1 = build_config("inconsistent", repetitions=3, seed=99)
    cfg2 = build_config("inconsistent", repetitions=3, seed=99)
    r1 = simulate(cfg1)
    r2 = simulate(cfg2)

    assert np.array_equal(r1.ground_truth.knee_flexion_deg, r2.ground_truth.knee_flexion_deg)
    assert np.array_equal(r1.stream("shank", "right").accel, r2.stream("shank", "right").accel)
    assert np.array_equal(r1.stream("shank", "right").gyro, r2.stream("shank", "right").gyro)


def test_all_seven_scenarios_produce_expected_characteristics():
    names = {s.name for s in list_scenarios()}
    assert names == {
        "normal",
        "reduced_rom",
        "variable_speed",
        "inconsistent",
        "sensor_noise",
        "pauses",
        "transmission_issues",
    }

    normal = simulate(build_config("normal", repetitions=4, seed=1))
    reduced = simulate(build_config("reduced_rom", repetitions=4, seed=1))
    norm_rom = float(np.ptp(normal.ground_truth.knee_flexion_deg))
    red_rom = float(np.ptp(reduced.ground_truth.knee_flexion_deg))
    assert red_rom < norm_rom - 25.0

    var_spd = simulate(build_config("variable_speed", repetitions=5, seed=2))
    ext_speeds = [r["extension_speed_dps"] for r in var_spd.metadata["repetition_summaries"]]
    assert np.std(ext_speeds) > 5.0

    inconsistent = simulate(build_config("inconsistent", repetitions=6, seed=3))
    min_angles = [r["min_angle_deg"] for r in inconsistent.metadata["repetition_summaries"]]
    assert np.std(min_angles) > 1.5

    noisy = simulate(build_config("sensor_noise", repetitions=2, seed=4))
    assert noisy.stream("thigh", "right").accel[:20].std(axis=0).mean() > (
        normal.stream("thigh", "right").accel[:20].std(axis=0).mean() * 2
    )

    pauses = simulate(build_config("pauses", repetitions=6, seed=5))
    assert "pause" in pauses.ground_truth.phase or any(
        r["interrupted"] for r in pauses.metadata["repetition_summaries"]
    )

    tx = simulate(build_config("transmission_issues", repetitions=4, seed=6))
    shank = tx.stream("shank", "right")
    assert shank.n_dropped > 0
    assert len(tx.metadata["transmission_gaps"]) == 2


def test_csv_json_export_and_plot(tmp_path):
    res = simulate(build_config("normal", repetitions=2, sampling_rate_hz=25.0, seed=10))
    summary = export_session(res, tmp_path, formats=("csv", "json"))

    assert summary.metadata_path.exists()
    meta = json.loads(summary.metadata_path.read_text(encoding="utf-8"))
    assert meta["data_kind"] == "simulated"
    assert meta["schema_version"] == "1.0"

    csv_file = summary.session_dir / "right_shank.csv"
    with csv_file.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == res.stream("shank", "right").n_delivered
    assert rows[0]["data_source"] == "simulator"

    json_file = summary.session_dir / "right_thigh.json"
    jdata = json.loads(json_file.read_text(encoding="utf-8"))
    assert jdata["accel_unit"] == "m/s2"
    assert len(jdata["samples"]) == res.stream("thigh", "right").n_delivered

    plot_path = plot_simulation(res, save_path=tmp_path / "inspect.png", show=False)
    assert plot_path is not None and plot_path.exists() and plot_path.stat().st_size > 10_000
