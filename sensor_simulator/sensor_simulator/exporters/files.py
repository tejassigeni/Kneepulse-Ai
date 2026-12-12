"""Local CSV and JSON exporters for simulated sensor sessions."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from sensor_simulator import DATA_SOURCE, SCHEMA_VERSION
from sensor_simulator.models.samples import SensorStream, SimulationResult, us_to_datetime

CSV_COLUMNS = [
    "session_id",
    "sensor_id",
    "sensor_segment",
    "limb_side",
    "sequence_number",
    "captured_at",
    "device_timestamp_ms",
    "accel_x",
    "accel_y",
    "accel_z",
    "gyro_x",
    "gyro_y",
    "gyro_z",
    "data_source",
    "schema_version",
]


@dataclass
class ExportSummary:
    session_dir: Path
    metadata_path: Path
    files: list[Path]


def stream_to_records(
    stream: SensorStream,
    *,
    session_id: str,
    device_id: str | None = None,
) -> list[dict]:
    """Convert a SensorStream into contract-v1.0 sample dicts."""
    records: list[dict] = []
    for idx in range(stream.n_delivered):
        rec: dict = {
            "session_id": session_id,
            "sensor_id": stream.sensor_id,
            "sensor_segment": stream.segment,
            "limb_side": stream.limb_side,
            "sequence_number": int(stream.sequence_number[idx]),
            "captured_at": us_to_datetime(int(stream.captured_at_us[idx])).isoformat(),
            "device_timestamp_ms": int(stream.device_timestamp_ms[idx]),
            "accel_x": float(stream.accel[idx, 0]),
            "accel_y": float(stream.accel[idx, 1]),
            "accel_z": float(stream.accel[idx, 2]),
            "gyro_x": float(stream.gyro[idx, 0]),
            "gyro_y": float(stream.gyro[idx, 1]),
            "gyro_z": float(stream.gyro[idx, 2]),
            "data_source": DATA_SOURCE,
            "schema_version": SCHEMA_VERSION,
        }
        if device_id is not None:
            rec["device_id"] = device_id
        records.append(rec)
    return records


def export_session(
    result: SimulationResult,
    output_dir: str | Path,
    *,
    formats: tuple[str, ...] = ("csv",),
    session_id: str | None = None,
    include_ground_truth: bool = True,
) -> ExportSummary:
    """Save simulated streams and metadata into ``<output_dir>/<session_id>/``."""
    sid = session_id or result.simulation_id
    session_dir = Path(output_dir) / sid
    session_dir.mkdir(parents=True, exist_ok=True)

    meta_payload = {
        **result.metadata,
        "session_id": sid,
        "units": {"accel": "m/s2", "gyro": "rad/s"},
    }
    metadata_path = session_dir / "metadata.json"
    metadata_path.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")

    written: list[Path] = [metadata_path]
    for stream in result.streams:
        records = stream_to_records(stream, session_id=sid)
        stem = f"{stream.limb_side}_{stream.segment}"
        if "csv" in formats:
            csv_path = session_dir / f"{stem}.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
                writer.writeheader()
                writer.writerows(records)
            written.append(csv_path)
        if "json" in formats:
            json_path = session_dir / f"{stem}.json"
            payload = {
                "session_id": sid,
                "simulation_id": result.simulation_id,
                "data_kind": "simulated",
                "data_source": DATA_SOURCE,
                "schema_version": SCHEMA_VERSION,
                "accel_unit": "m/s2",
                "gyro_unit": "rad/s",
                "sensor": stream.sensor_info,
                "samples": records,
            }
            json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            written.append(json_path)

    if include_ground_truth:
        gt = result.ground_truth
        gt_path = session_dir / "ground_truth.csv"
        with gt_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "time_s",
                    "device_timestamp_ms",
                    "knee_flexion_deg",
                    "knee_velocity_dps",
                    "thigh_pitch_deg",
                    "shank_pitch_deg",
                    "phase",
                    "rep",
                ]
            )
            for i in range(gt.time_s.size):
                writer.writerow(
                    [
                        f"{gt.time_s[i]:.6f}",
                        int(gt.device_timestamp_ms[i]),
                        f"{gt.knee_flexion_deg[i]:.4f}",
                        f"{gt.knee_velocity_dps[i]:.4f}",
                        f"{gt.thigh_pitch_deg[i]:.4f}",
                        f"{gt.shank_pitch_deg[i]:.4f}",
                        gt.phase[i],
                        int(gt.rep[i]),
                    ]
                )
        written.append(gt_path)

    return ExportSummary(session_dir=session_dir, metadata_path=metadata_path, files=written)
