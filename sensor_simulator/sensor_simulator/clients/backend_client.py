"""HTTP client for streaming simulated IMU sessions to the KneePulse AI FastAPI backend."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Self

import httpx

from sensor_simulator import DATA_SOURCE, SCHEMA_VERSION
from sensor_simulator.models.samples import SimulationResult, us_to_datetime


class BackendClientError(RuntimeError):
    """Raised on network or API errors from the KneePulse backend."""

    def __init__(self, message: str, *, status_code: int | None = None, body: object = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass
class BatchFailure:
    batch_index: int
    sample_count: int
    status_code: int | None
    detail: str


@dataclass
class TransmissionReport:
    session_id: str
    batches_sent: int = 0
    batches_failed: int = 0
    samples_sent: int = 0
    samples_inserted: int = 0
    samples_duplicated: int = 0
    failures: list[BatchFailure] = field(default_factory=list)
    verified_total: int | None = None


def build_contract_samples(result: SimulationResult, *, device_id: str | None = None) -> list[dict]:
    """Convert all streams in a SimulationResult into time-ordered contract-v1.0 dicts."""
    rows: list[tuple[int, str, str, dict]] = []
    for stream in result.streams:
        for idx in range(stream.n_delivered):
            seq = int(stream.sequence_number[idx])
            ts_ms = int(stream.device_timestamp_ms[idx])
            sample: dict = {
                "sensor_segment": stream.segment,
                "limb_side": stream.limb_side,
                "sequence_number": seq,
                "captured_at": us_to_datetime(int(stream.captured_at_us[idx])).isoformat(),
                "device_timestamp_ms": ts_ms,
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
                sample["device_id"] = device_id
            rows.append((ts_ms, stream.limb_side, stream.segment, sample))

    rows.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in rows]


class BackendClient:
    """Thin client speaking the Phase 2 /api/v1 REST contract."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000/api/v1",
        *,
        timeout_s: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self.base_url, timeout=timeout_s, trust_env=False
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs) -> dict | list:
        url = path if self._client.base_url else f"{self.base_url}{path}"
        try:
            resp = self._client.request(method, url, **kwargs)
        except httpx.RequestError as exc:
            raise BackendClientError(f"Network error calling {method} {path}: {exc}") from exc

        try:
            body = resp.json()
        except ValueError:
            body = resp.text

        if resp.status_code >= 400:
            detail = body.get("detail") if isinstance(body, dict) else str(body)
            raise BackendClientError(
                f"{method} {path} failed ({resp.status_code}): {detail}",
                status_code=resp.status_code,
                body=body,
            )
        return body

    def check_readiness(self) -> dict:
        return self._request("GET", "/health/ready")  # type: ignore[return-value]

    def ensure_patient(
        self,
        *,
        patient_id: str | None = None,
        patient_code: str = "PAT-SIM-DEMO",
        display_name: str = "Simulated Demo Patient",
    ) -> dict:
        if patient_id is not None:
            return self._request("GET", f"/patients/{patient_id}")  # type: ignore[return-value]

        try:
            return self._request(  # type: ignore[return-value]
                "POST",
                "/patients",
                json={"patient_code": patient_code, "display_name": display_name},
            )
        except BackendClientError as exc:
            if exc.status_code != 409:
                raise
            # Look up existing patient with matching code.
            offset = 0
            while True:
                page = self._request("GET", f"/patients?limit=200&offset={offset}")
                assert isinstance(page, dict)
                for item in page.get("items", []):
                    if item.get("patient_code") == patient_code:
                        return item
                offset += len(page.get("items", []))
                if offset >= page.get("total", 0) or not page.get("items"):
                    raise

    def ensure_device(
        self,
        *,
        device_code: str = "SIM-DUAL-IMU-01",
        device_type: str = "virtual_simulator",
        firmware_version: str = "sim-0.1.0",
    ) -> dict:
        try:
            return self._request(  # type: ignore[return-value]
                "POST",
                "/devices",
                json={
                    "device_code": device_code,
                    "device_type": device_type,
                    "status": "active",
                    "firmware_version": firmware_version,
                    "configuration_metadata": {"segments": ["thigh", "shank"], "simulated": True},
                },
            )
        except BackendClientError as exc:
            if exc.status_code != 409:
                raise
            offset = 0
            while True:
                page = self._request("GET", f"/devices?limit=200&offset={offset}")
                assert isinstance(page, dict)
                for item in page.get("items", []):
                    if item.get("device_code") == device_code:
                        return item
                offset += len(page.get("items", []))
                if offset >= page.get("total", 0) or not page.get("items"):
                    raise

    def create_session(
        self,
        *,
        patient_id: str,
        affected_limb: str,
        device_id: str | None = None,
        exercise_type: str = "seated_knee_flexion_extension",
        started_at: str | None = None,
        notes: str | None = None,
    ) -> dict:
        payload: dict = {
            "patient_id": patient_id,
            "device_id": device_id,
            "exercise_type": exercise_type,
            "affected_limb": affected_limb,
            "data_source": DATA_SOURCE,
            "notes": notes,
        }
        if started_at is not None:
            payload["started_at"] = started_at
        return self._request("POST", "/sessions", json=payload)  # type: ignore[return-value]

    def get_session(self, session_id: str) -> dict:
        return self._request("GET", f"/sessions/{session_id}")  # type: ignore[return-value]

    def close_session(self, session_id: str, *, status: str = "completed") -> dict:
        return self._request("PATCH", f"/sessions/{session_id}", json={"status": status})  # type: ignore[return-value]

    def send_batch(
        self,
        session_id: str,
        samples: list[dict],
        *,
        device_id: str | None = None,
    ) -> dict:
        payload: dict = {
            "schema_version": SCHEMA_VERSION,
            "accel_unit": "m/s2",
            "gyro_unit": "rad/s",
            "samples": samples,
        }
        if device_id is not None:
            payload["device_id"] = device_id
        return self._request(  # type: ignore[return-value]
            "POST",
            f"/sessions/{session_id}/samples/batch",
            json=payload,
        )

    def fetch_samples(self, session_id: str, *, limit: int = 100, offset: int = 0) -> dict:
        return self._request(  # type: ignore[return-value]
            "GET",
            f"/sessions/{session_id}/samples?limit={limit}&offset={offset}",
        )

    def stream_simulation(
        self,
        session_id: str,
        result: SimulationResult,
        *,
        batch_size: int = 200,
        device_id: str | None = None,
        stop_on_error: bool = False,
        verify: bool = True,
    ) -> TransmissionReport:
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        samples = build_contract_samples(result, device_id=device_id)
        report = TransmissionReport(session_id=session_id)

        for idx, start in enumerate(range(0, len(samples), batch_size)):
            chunk = samples[start : start + batch_size]
            try:
                res = self.send_batch(session_id, chunk, device_id=device_id)
                report.batches_sent += 1
                report.samples_sent += int(res.get("received_count", len(chunk)))
                report.samples_inserted += int(res.get("inserted_count", 0))
                report.samples_duplicated += int(res.get("duplicate_count", 0))
            except BackendClientError as exc:
                report.batches_failed += 1
                report.failures.append(
                    BatchFailure(
                        batch_index=idx,
                        sample_count=len(chunk),
                        status_code=exc.status_code,
                        detail=str(exc),
                    )
                )
                if stop_on_error:
                    raise

        if verify:
            fetched = self.fetch_samples(session_id, limit=1, offset=0)
            report.verified_total = int(fetched["total"])

        return report


def format_report_json(report: TransmissionReport) -> str:
    return json.dumps(
        {
            "session_id": report.session_id,
            "batches_sent": report.batches_sent,
            "batches_failed": report.batches_failed,
            "samples_sent": report.samples_sent,
            "samples_inserted": report.samples_inserted,
            "samples_duplicated": report.samples_duplicated,
            "verified_total": report.verified_total,
        },
        indent=2,
    )
