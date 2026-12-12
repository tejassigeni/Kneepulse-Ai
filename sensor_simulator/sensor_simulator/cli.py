"""Command-line interface for the KneePulse AI two-IMU sensor simulator."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sensor_simulator.clients.backend_client import BackendClient, BackendClientError
from sensor_simulator.config.settings import ConfigError
from sensor_simulator.exporters.files import export_session
from sensor_simulator.exporters.plotting import plot_simulation
from sensor_simulator.generators.session import simulate
from sensor_simulator.scenarios.registry import SCENARIOS, build_config, list_scenarios


def _parse_limbs(raw: str) -> tuple[str, ...]:
    if raw == "bilateral":
        return ("left", "right")
    return (raw,)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m sensor_simulator",
        description="KneePulse AI two-IMU (thigh + shank) simulator (SIMULATED data only).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("scenarios", help="List available simulation test scenarios.")

    run_p = sub.add_parser("run", help="Generate simulated IMU data and export or stream it.")
    run_p.add_argument("--scenario", default="normal", choices=sorted(SCENARIOS))
    run_p.add_argument("--repetitions", type=int, default=None)
    run_p.add_argument("--max-flexion-deg", type=float, default=None)
    run_p.add_argument("--extension-angle-deg", type=float, default=None)
    run_p.add_argument("--sampling-rate", type=float, default=None, help="Hz (default 50)")
    run_p.add_argument("--duration", type=float, default=None, help="Optional duration in seconds")
    run_p.add_argument("--limb", default="right", choices=("left", "right", "bilateral"))
    run_p.add_argument("--seed", type=int, default=None)

    run_p.add_argument("--output", default="none", choices=("csv", "json", "both", "none"))
    run_p.add_argument("--output-dir", default="data/simulated")
    run_p.add_argument("--plot", default=None, help="Optional PNG path for inspection plot")

    run_p.add_argument("--send-to-api", action="store_true")
    run_p.add_argument("--backend-url", default="http://localhost:8000/api/v1")
    run_p.add_argument("--patient-id", default=None)
    run_p.add_argument("--patient-code", default="PAT-SIM-DEMO")
    run_p.add_argument("--session-id", default=None)
    run_p.add_argument("--batch-size", type=int, default=200)
    run_p.add_argument("--close-session", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "scenarios":
        for sc in list_scenarios():
            print(f"{sc.name:20s}  {sc.description}")
        return 0

    try:
        cfg = build_config(
            args.scenario,
            repetitions=args.repetitions,
            max_flexion_deg=args.max_flexion_deg,
            extension_angle_deg=args.extension_angle_deg,
            sampling_rate_hz=args.sampling_rate,
            session_duration_s=args.duration,
            limbs=_parse_limbs(args.limb),
            seed=args.seed,
        )
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    result = simulate(cfg)
    meta = result.metadata
    print(
        f"[SIMULATED] scenario={meta['scenario']} seed={meta['seed']} "
        f"fs={meta['sampling_rate_hz']}Hz reps={meta['repetitions_generated']} "
        f"duration={meta['duration_s']:.2f}s samples={result.total_samples}"
    )

    session_id = args.session_id or result.simulation_id

    if args.send_to_api:
        try:
            with BackendClient(args.backend_url) as client:
                device = client.ensure_device()
                if args.session_id:
                    ses = client.get_session(args.session_id)
                    session_id = ses["id"]
                    device_id = ses.get("device_id")
                else:
                    patient = client.ensure_patient(
                        patient_id=args.patient_id,
                        patient_code=args.patient_code,
                    )
                    ses = client.create_session(
                        patient_id=patient["id"],
                        device_id=device["id"],
                        affected_limb=cfg.affected_limb,
                        started_at=meta["start_time"],
                        notes=f"Simulated scenario={meta['scenario']} seed={meta['seed']}",
                    )
                    session_id = ses["id"]
                    device_id = device["id"]

                report = client.stream_simulation(
                    session_id,
                    result,
                    batch_size=args.batch_size,
                    device_id=device_id,
                    verify=True,
                )
                if args.close_session and report.batches_failed == 0:
                    client.close_session(session_id)

            print(
                f"API transmission: session={report.session_id} "
                f"batches_ok={report.batches_sent} batches_failed={report.batches_failed} "
                f"inserted={report.samples_inserted} duplicates={report.samples_duplicated} "
                f"verified_stored={report.verified_total}"
            )
            if report.failures:
                for fail in report.failures:
                    print(
                        f"  batch #{fail.batch_index} failed ({fail.status_code}): {fail.detail}",
                        file=sys.stderr,
                    )
                return 1
        except BackendClientError as exc:
            print(f"Backend integration error: {exc}", file=sys.stderr)
            return 1

    if args.output != "none":
        formats = ("csv", "json") if args.output == "both" else (args.output,)
        summary = export_session(
            result, Path(args.output_dir), formats=formats, session_id=session_id
        )
        print(f"Exported {len(summary.files)} files to {summary.session_dir}")

    if args.plot:
        plot_path = plot_simulation(result, save_path=args.plot, show=False)
        print(f"Saved inspection plot to {plot_path}")

    return 0
