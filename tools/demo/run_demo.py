"""Reproducible end-to-end KneePulse AI product demonstration and evaluation CLI."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta

import httpx
from ml.anomaly import MovementAnomalyDetector
from ml.classification import MovementClassifier
from ml.datasets import generate_synthetic_cohort
from ml.features import SessionFeatureVector, extract_session_features
from ml.prediction import ExperimentalPerformancePredictor
from processing.benchmarks import (
    evaluate_against_ground_truth,
    generate_analytical_sinusoidal_reference,
)
from processing.pipeline import process_raw_samples
from sensor_simulator.clients import BackendClient
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import SCENARIOS, build_config


def _authenticate_client(client: httpx.Client) -> None:
    """Attach an admin Bearer token if /auth/token succeeds."""
    try:
        tok_resp = client.post("/auth/token", json={"role": "admin"})
        if tok_resp.status_code == 200:
            token = tok_resp.json()["access_token"]
            client.headers["Authorization"] = f"Bearer {token}"
    except httpx.HTTPError:
        pass


def _ensure_physiotherapist(client: httpx.Client, *, display_name: str, reference_code: str) -> dict:
    resp = client.post(
        "/physiotherapists",
        json={"display_name": display_name, "reference_code": reference_code},
    )
    if resp.status_code == 201:
        return resp.json()
    if resp.status_code == 409:
        page = client.get("/physiotherapists?limit=200").json()
        for item in page.get("items", []):
            if item.get("reference_code") == reference_code:
                return item
    resp.raise_for_status()
    return {}


def _ensure_assignment(client: httpx.Client, *, patient_id: str, physiotherapist_id: str) -> None:
    existing = client.get(f"/patients/{patient_id}/physiotherapists").json()
    if any(a.get("physiotherapist", {}).get("id") == physiotherapist_id for a in existing):
        return
    resp = client.post(
        "/assignments",
        json={"patient_id": patient_id, "physiotherapist_id": physiotherapist_id},
    )
    if resp.status_code not in (201, 409):
        resp.raise_for_status()


def _seed_patient_sessions(
    http: httpx.Client,
    sim_client: BackendClient,
    *,
    patient: dict,
    device_id: str,
    plan: list[dict],
    base_time: datetime,
    force_new: bool,
) -> list[dict]:
    existing = http.get(f"/patients/{patient['id']}/sessions?limit=50").json()
    if existing.get("total", 0) >= len(plan) and not force_new:
        print(
            f"  [skip-seed] {patient['patient_code']} already has {existing['total']} sessions "
            "(pass --force-new to add more)"
        )
        return list(reversed(existing["items"][: len(plan)]))

    offset_days = existing.get("total", 0) * 2
    created_sessions: list[dict] = []
    for idx, step in enumerate(plan):
        started_at = base_time + timedelta(days=offset_days + idx * 2)
        limbs = step.get("limbs")
        affected_limb = step.get("affected_limb", "right")
        session = sim_client.create_session(
            patient_id=patient["id"],
            device_id=device_id,
            affected_limb=affected_limb,
            started_at=started_at.isoformat(),
            notes=f"Demo scenario: {step['scenario']}",
        )
        cfg_kwargs = {
            "scenario": step["scenario"],
            "repetitions": step.get("repetitions", 4),
            "sampling_rate_hz": 25.0,
            "affected_limb": affected_limb,
            "seed": step["seed"],
            "start_time": started_at,
        }
        if limbs is not None:
            cfg_kwargs["limbs"] = limbs

        sim_result = simulate(build_config(**cfg_kwargs))
        report = sim_client.stream_simulation(
            session_id=session["id"],
            result=sim_result,
            batch_size=250,
            device_id=device_id,
            verify=True,
        )
        if report.batches_failed > 0:
            raise RuntimeError(f"Batch upload failed for session {session['id']}: {report.failures}")

        sim_client.close_session(session["id"])

        for limb in limbs or (affected_limb,):
            proc_resp = http.post(f"/sessions/{session['id']}/process", json={"limb_side": limb})
            proc_resp.raise_for_status()

        sym_resp = http.post(
            f"/sessions/{session['id']}/symptoms",
            json={
                "pain_score": step["pain"],
                "stiffness_score": step["stiffness"],
                "swelling_reported": step["swelling"],
                "notes": f"Simulated symptom log ({step['scenario']})",
            },
        )
        sym_resp.raise_for_status()

        det_resp = http.post(f"/sessions/{session['id']}/anomalies/detect")
        det_resp.raise_for_status()
        det = det_resp.json()
        print(
            f"  [session] {patient['patient_code']} | {step['scenario']:12s} | "
            f"samples={report.verified_total:4d} | anomalies={det['anomalies_detected']}"
        )
        created_sessions.append(session)

    return created_sessions


def _run_evaluation() -> None:
    print("\n=== SIGNAL PROCESSING ACCURACY BENCHMARK (Synthetic / Simulator) ===")
    rows: list[tuple[str, float, float, float, int, int]] = []

    samples, gt_t, gt_deg = generate_analytical_sinusoidal_reference(
        fs_hz=50.0, cycles=4, min_angle_deg=10.0, max_angle_deg=90.0
    )
    proc_ref = process_raw_samples(samples)
    b_ref = evaluate_against_ground_truth(
        proc_ref, gt_t, gt_deg, expected_reps=4, dataset_name="analytical_sinusoidal"
    )
    rows.append(
        (
            b_ref.dataset_name,
            b_ref.knee_angle_rmse_deg,
            b_ref.knee_angle_mae_deg,
            b_ref.rom_error_deg,
            b_ref.detected_reps,
            b_ref.expected_reps,
        )
    )

    for scenario in SCENARIOS:
        sim_res = simulate(
            build_config(scenario=scenario, repetitions=4, sampling_rate_hz=50.0, seed=77)
        )
        limb = sim_res.metadata["affected_limb"]
        raw = [
            rec
            for stream in sim_res.streams
            if stream.limb_side == limb
            for rec in stream_to_records(stream, session_id=f"eval-{scenario}")
        ]
        proc = process_raw_samples(raw, limb_side=limb)
        b = evaluate_against_ground_truth(
            proc,
            sim_res.ground_truth.time_s,
            sim_res.ground_truth.knee_flexion_deg,
            expected_reps=4,
            dataset_name=f"sim_{scenario}",
        )
        rows.append(
            (
                b.dataset_name,
                b.knee_angle_rmse_deg,
                b.knee_angle_mae_deg,
                b.rom_error_deg,
                b.detected_reps,
                b.expected_reps,
            )
        )

    print(
        f"{'Dataset':<24} | {'RMSE (deg)':>10} | {'MAE (deg)':>9} | {'ROM Err':>8} | {'Reps':>7}"
    )
    print("-" * 70)
    for name, rmse, mae, rom_err, det_r, exp_r in rows:
        print(f"{name:<24} | {rmse:10.3f} | {mae:9.3f} | {rom_err:8.3f} | {det_r:>3}/{exp_r:<3}")

    print("\n=== ML ENGINE EVALUATION (Non-Clinical / Experimental Synthetic Cohort) ===")
    t0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def _sim_vec(pid: str, sid: str, scenario: str, dt: datetime, seed: int) -> SessionFeatureVector:
        res = simulate(
            build_config(scenario=scenario, repetitions=4, sampling_rate_hz=25.0, seed=seed, start_time=dt)
        )
        limb = res.metadata["affected_limb"]
        raw = [
            rec
            for st in res.streams
            if st.limb_side == limb
            for rec in stream_to_records(st, session_id=sid)
        ]
        proc = process_raw_samples(raw, limb_side=limb)
        mrows = [
            {
                "metric_name": r.metric_name,
                "metric_value": r.metric_value,
                "measurement_window": r.measurement_window,
                "unit": r.unit,
            }
            for r in proc.metric_records
        ]
        return extract_session_features(
            session_id=sid,
            patient_id=pid,
            started_at=dt,
            metric_rows=mrows,
            label="normal" if scenario == "normal" else scenario,
        )

    # Anomaly detection evaluation
    detector = MovementAnomalyDetector()
    tp = fp = fn = tn = 0
    for p_idx in range(8):
        pid = f"eval-pat-{p_idx}"
        hist = [
            _sim_vec(pid, f"{pid}-b{s}", "normal", t0 + timedelta(days=s * 2), 1000 + p_idx * 10 + s)
            for s in range(4)
        ]
        _, norm_d = detector.detect(
            _sim_vec(pid, f"{pid}-hn", "normal", t0 + timedelta(days=8), 2000 + p_idx), hist
        )
        if norm_d:
            fp += 1
        else:
            tn += 1
        for a_idx, sc in enumerate(("reduced_rom", "pauses")):
            _, anom_d = detector.detect(
                _sim_vec(
                    pid,
                    f"{pid}-ha-{sc}",
                    sc,
                    t0 + timedelta(days=10 + a_idx * 2),
                    3000 + p_idx * 10 + a_idx,
                ),
                hist,
            )
            if anom_d:
                tp += 1
            else:
                fn += 1

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)
    print(
        f"Anomaly Detector (n=24 holdouts): TP={tp}, TN={tn}, FP={fp}, FN={fn} | "
        f"Precision={precision:.3f}, Recall={recall:.3f}, F1={f1:.3f}"
    )

    # Grouped classification evaluation
    clf_sessions: list[SessionFeatureVector] = []
    for p_idx in range(10):
        pid = f"clf-pat-{p_idx}"
        for s_idx, sc in enumerate(("normal", "reduced_rom", "inconsistent", "pauses")):
            clf_sessions.append(
                _sim_vec(
                    pid,
                    f"{pid}-{sc}",
                    sc,
                    t0 + timedelta(days=s_idx * 2),
                    4000 + p_idx * 20 + s_idx,
                )
            )
    bin_eval = MovementClassifier(task="binary", random_state=42).evaluate_grouped_cv(
        clf_sessions, n_splits=5
    )
    multi_eval = MovementClassifier(task="multiclass", random_state=42).evaluate_grouped_cv(
        clf_sessions, n_splits=5
    )
    print(
        f"Binary Classification (5-fold grouped CV): acc={bin_eval.accuracy:.3f}, "
        f"f1_macro={bin_eval.f1_macro:.3f}, roc_auc={bin_eval.roc_auc:.3f}"
    )
    print(
        f"Multiclass Classification (4 classes, 5-fold grouped CV): acc={multi_eval.accuracy:.3f}, "
        f"f1_macro={multi_eval.f1_macro:.3f}"
    )

    # Experimental temporal prediction evaluation
    cohort = generate_synthetic_cohort(n_patients=15, sessions_per_patient=10, seed=42)
    temp = ExperimentalPerformancePredictor().evaluate_temporal(
        cohort, target_metric="overall_rom_deg", train_fraction=0.7
    )
    print(
        f"Experimental Temporal Prediction (overall_rom_deg): "
        f"Ridge MAE={temp.model_mae:.3f} deg vs Persistence MAE={temp.persistence_mae:.3f} deg | "
        f"RMSE={temp.model_rmse:.3f} deg (train={temp.n_train_pairs}, test={temp.n_test_pairs})"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="KneePulse AI End-to-End Product Demo Runner")
    parser.add_argument("--backend-url", default="http://127.0.0.1:8000")
    parser.add_argument("--frontend-url", default="http://localhost:5173")
    parser.add_argument("--evaluate", action="store_true", help="Run quantitative accuracy benchmarks")
    parser.add_argument("--force-new", action="store_true", help="Always append new demo sessions")
    args = parser.parse_args()

    print("=== KNEEPULSE AI — END-TO-END DEMO CHECK ===")
    api_base = f"{args.backend_url.rstrip('/')}/api/v1"
    with httpx.Client(base_url=api_base, timeout=30.0, trust_env=False) as http:
        _authenticate_client(http)
        sim_client = BackendClient(base_url=api_base, client=http)
        # 1. Verify live services
        ready = sim_client.check_readiness()
        db_info = ready.get("database", {})
        if not db_info.get("ok"):
            print(f"[ERROR] Backend DB readiness failed: {ready}", file=sys.stderr)
            return 1
        print(
            f"Backend ready: status={ready.get('status')} db={db_info.get('dialect')} "
            f"({db_info.get('latency_ms')} ms)"
        )

        try:
            fe_resp = httpx.get(args.frontend_url, timeout=5.0, trust_env=False)
            print(f"Frontend reachable: {args.frontend_url} -> HTTP {fe_resp.status_code}")
        except httpx.HTTPError as exc:
            print(f"[WARN] Frontend check skipped/unreachable ({args.frontend_url}): {exc}")

        # 2. Seed physiotherapists, patients, assignments, and device
        pt1 = _ensure_physiotherapist(http, display_name="Dr. Maya Lin", reference_code="PT-DEMO-01")
        pt2 = _ensure_physiotherapist(http, display_name="Dr. Liam Patel", reference_code="PT-DEMO-02")

        pat_a = sim_client.ensure_patient(
            patient_code="PAT-DEMO-01", display_name="Alice Walker"
        )
        pat_b = sim_client.ensure_patient(
            patient_code="PAT-DEMO-02", display_name="Bob Chen"
        )
        pat_c = sim_client.ensure_patient(
            patient_code="PAT-DEMO-03", display_name="Clara Diaz"
        )

        _ensure_assignment(http, patient_id=pat_a["id"], physiotherapist_id=pt1["id"])
        _ensure_assignment(http, patient_id=pat_b["id"], physiotherapist_id=pt1["id"])
        _ensure_assignment(http, patient_id=pat_c["id"], physiotherapist_id=pt2["id"])

        dev = sim_client.ensure_device(
            device_code="SIM-DEMO-DUAL-01",
            device_type="virtual_simulator",
            firmware_version="sim-1.0.0",
        )

        # 3. Run multi-session simulation + processing + symptoms + ML
        t0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
        print("\nSeeding multi-patient rehabilitation sessions...")
        sessions_a = _seed_patient_sessions(
            http,
            sim_client,
            patient=pat_a,
            device_id=dev["id"],
            plan=[
                {"scenario": "normal", "pain": 4, "stiffness": 4, "swelling": False, "seed": 11},
                {"scenario": "normal", "pain": 3, "stiffness": 3, "swelling": False, "seed": 12},
                {"scenario": "normal", "pain": 2, "stiffness": 2, "swelling": False, "seed": 13},
                {"scenario": "reduced_rom", "pain": 6, "stiffness": 6, "swelling": True, "seed": 14},
            ],
            base_time=t0,
            force_new=args.force_new,
        )
        _seed_patient_sessions(
            http,
            sim_client,
            patient=pat_b,
            device_id=dev["id"],
            plan=[
                {"scenario": "normal", "pain": 3, "stiffness": 3, "swelling": False, "seed": 21, "limbs": ("left", "right"), "affected_limb": "left"},
                {"scenario": "normal", "pain": 2, "stiffness": 2, "swelling": False, "seed": 22},
                {"scenario": "normal", "pain": 2, "stiffness": 2, "swelling": False, "seed": 23},
            ],
            base_time=t0 + timedelta(hours=2),
            force_new=args.force_new,
        )
        _seed_patient_sessions(
            http,
            sim_client,
            patient=pat_c,
            device_id=dev["id"],
            plan=[
                {"scenario": "normal", "pain": 4, "stiffness": 4, "swelling": False, "seed": 31},
                {"scenario": "normal", "pain": 3, "stiffness": 3, "swelling": False, "seed": 32},
                {"scenario": "normal", "pain": 3, "stiffness": 2, "swelling": False, "seed": 33},
                {"scenario": "pauses", "pain": 5, "stiffness": 5, "swelling": False, "seed": 34},
            ],
            base_time=t0 + timedelta(hours=4),
            force_new=args.force_new,
        )

        # 4. Review an anomaly, compare sessions, and generate experimental forecast for PAT-DEMO-01
        anom_page = http.get(f"/patients/{pat_a['id']}/anomalies?limit=20").json()
        if anom_page.get("items"):
            first_anom = anom_page["items"][0]
            if first_anom["review_status"] == "unreviewed":
                http.patch(
                    f"/anomalies/{first_anom['id']}/review",
                    json={"review_status": "confirmed"},
                ).raise_for_status()

        if len(sessions_a) >= 2:
            cmp_res = http.get(
                f"/sessions/{sessions_a[0]['id']}/compare/{sessions_a[-1]['id']}"
            ).json()
            rom_d = next(
                (d["delta"] for d in cmp_res["deltas"] if d["metric_name"] == "overall_rom_deg"),
                0.0,
            )
            print(f"\nPAT-DEMO-01 session comparison (first vs latest ROM delta): {rom_d:+.2f} deg")

        pred_res = http.post(f"/patients/{pat_a['id']}/predictions/generate")
        if pred_res.status_code == 200:
            p0 = pred_res.json()["predictions"][0]
            print(
                f"Experimental forecast ({p0['predicted_metric']}): {p0['predicted_value']:.2f} {p0['unit']} "
                f"[status={p0['validation_status']}]"
            )

        print("\nDemo URLs:")
        print(f"  Patient Portal:         {args.frontend_url}/patient")
        print(f"  Physiotherapist Portal: {args.frontend_url}/physio")
        print(f"  Backend OpenAPI Docs:   {args.backend_url}/docs")

    if args.evaluate:
        _run_evaluation()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
