"""WebSocket endpoint for real-time dual-IMU movement monitoring and session control."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import suppress

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    NotFoundError,
)
from app.core.security import assert_session_access, decode_token_for_websocket
from app.db.session import _session_factory
from app.services.live_session_service import LiveSessionCoordinator

router = APIRouter(tags=["live-streaming"])


@router.websocket("/ws/sessions/{session_id}/live")
async def stream_live_session(websocket: WebSocket, session_id: uuid.UUID) -> None:
    """Authenticate session WebSocket, ingest real simulated/recorded chunks, and stream telemetry."""
    token = websocket.query_params.get("token")
    db = _session_factory()()
    try:
        try:
            principal = decode_token_for_websocket(token, db)
            session_obj = assert_session_access(db, principal, session_id)
        except AuthenticationError as exc:
            await websocket.close(code=4401, reason=exc.message)
            return
        except AuthorizationError as exc:
            await websocket.close(code=4403, reason=exc.message)
            return
        except NotFoundError as exc:
            await websocket.close(code=4404, reason=exc.message)
            return

        if session_obj.status != "active":
            await websocket.close(code=4409, reason="Session is already closed.")
            return

        await websocket.accept()

        # Wait for the initial "start" control payload from client.
        start_msg = await websocket.receive_json()
        source = str(start_msg.get("source") or session_obj.data_source or "simulator")
        if source not in ("simulator", "recorded_dataset"):
            source = "simulator"
        scenario = str(start_msg.get("scenario") or "normal")
        sampling_rate_hz = float(start_msg.get("sampling_rate_hz") or 25.0)
        sampling_rate_hz = max(10.0, min(50.0, sampling_rate_hz))
        repetitions_raw = start_msg.get("repetitions")
        repetitions = int(repetitions_raw) if repetitions_raw is not None else None
        speed_multiplier = float(start_msg.get("speed_multiplier") or 1.0)
        speed_multiplier = max(0.5, min(200.0, speed_multiplier))

        coordinator = LiveSessionCoordinator(db, session_id)
        chunks = await coordinator.prepare_chunks(
            source=source,
            scenario=scenario,
            sampling_rate_hz=sampling_rate_hz,
            repetitions=repetitions,
        )

        # Compute realistic tick pacing (8 samples/segment = ~0.32s @ 25Hz divided by speed_multiplier).
        tick_sleep_s = (8.0 / sampling_rate_hz) / speed_multiplier

        cmd_queue: asyncio.Queue[str] = asyncio.Queue()
        paused = False
        stopped = False

        async def _reader() -> None:
            try:
                while True:
                    msg = await websocket.receive_json()
                    action = str(msg.get("action") or "").lower()
                    if action in ("pause", "resume", "stop"):
                        await cmd_queue.put(action)
                        if action == "stop":
                            return
            except WebSocketDisconnect:
                await cmd_queue.put("disconnect")
            except (RuntimeError, ValueError, KeyError):
                await cmd_queue.put("disconnect")

        reader_task = asyncio.create_task(_reader())
        try:
            idx = 0
            total_chunks = len(chunks)
            while idx < total_chunks and not stopped:
                # Drain pending pause/resume/stop commands non-blockingly.
                while not cmd_queue.empty():
                    cmd = cmd_queue.get_nowait()
                    if cmd == "pause":
                        paused = True
                        coordinator.processor.set_paused(True)
                    elif cmd == "resume":
                        paused = False
                        coordinator.processor.set_paused(False)
                    elif cmd in ("stop", "disconnect"):
                        stopped = True

                if stopped:
                    break

                if paused:
                    snap = coordinator.processor._latest_snapshot
                    await websocket.send_json(
                        {
                            "type": "status",
                            "state": "paused",
                            "progress": round(idx / max(total_chunks, 1), 3),
                            "data": snap.to_dict() if snap else None,
                        }
                    )
                    await asyncio.sleep(0.15)
                    continue

                chunk = chunks[idx]
                telemetry = coordinator.process_chunk(chunk)
                idx += 1

                await websocket.send_json(
                    {
                        "type": "telemetry",
                        "source": source,
                        "scenario": scenario,
                        "is_simulated": source == "simulator",
                        "progress": round(idx / max(total_chunks, 1), 3),
                        "data": telemetry,
                    }
                )
                if tick_sleep_s > 0.002:
                    await asyncio.sleep(tick_sleep_s)

            if not cmd_queue.empty():
                with suppress(asyncio.QueueEmpty):
                    if cmd_queue.get_nowait() == "disconnect":
                        return

            final_payload = coordinator.finalize_and_summarize(interrupted=stopped)
            await websocket.send_json(final_payload)
            await websocket.close(code=1000)
        except WebSocketDisconnect:
            pass
        finally:
            reader_task.cancel()
            with suppress(asyncio.CancelledError):
                await reader_task
    finally:
        db.close()
