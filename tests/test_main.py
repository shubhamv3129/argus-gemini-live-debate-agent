"""
Unit tests for backend/main.py.
Validates FastAPI endpoints, WebSocket bidirectional message pumping,
disconnect handling, and server entry points with mocked dependencies.
"""

import asyncio
import base64
import json
from unittest.mock import AsyncMock, MagicMock, patch

import gemini_live
import main


def test_index_returns_frontend_html():
    """Verify GET / serves frontend/index.html."""

    async def run():
        response = await main.index()
        assert str(response.path).endswith("frontend/index.html")

    asyncio.run(run())


def test_ws_endpoint_pumps_events_and_forwards_client_audio():
    """Verify /ws forwards Gemini events to WebSocket and client PCM bytes to Gemini."""

    async def run():
        events_ready = asyncio.Event()
        sent_texts = []

        class _FakeSession:
            def __init__(self):
                self.out_queue = asyncio.Queue()
                self.started_voice = None
                self.received_audio = []
                self.closed = False

            async def start(self, voice_name="Puck"):
                self.started_voice = voice_name
                await self.out_queue.put(
                    gemini_live.OutgoingEvent(kind="audio", audio=b"\x01\x02")
                )
                await self.out_queue.put(
                    gemini_live.OutgoingEvent(kind="interrupted")
                )
                await self.out_queue.put(
                    gemini_live.OutgoingEvent(kind="text", text="Opening line.")
                )
                await self.out_queue.put(
                    gemini_live.OutgoingEvent(kind="turn_complete")
                )
                await self.out_queue.put(
                    gemini_live.OutgoingEvent(kind="error", text="minor warning")
                )

            async def send_audio_chunk(self, data: bytes):
                self.received_audio.append(data)

            async def close(self):
                self.closed = True

        fake_session = _FakeSession()

        class _FakeWebSocket:
            def __init__(self):
                self.accepted = False
                self._calls = 0

            async def accept(self):
                self.accepted = True

            async def send_text(self, payload: str):
                sent_texts.append(json.loads(payload))
                if len(sent_texts) == 5:
                    events_ready.set()

            async def receive(self):
                self._calls += 1
                if self._calls == 1:
                    return {"bytes": b"mic-pcm-chunk"}
                if self._calls == 2:
                    return {"text": json.dumps({"type": "ping"})}
                await asyncio.wait_for(events_ready.wait(), timeout=1.0)
                return {"type": "websocket.disconnect"}

        ws = _FakeWebSocket()
        with patch.object(main, "GeminiLiveSession", return_value=fake_session):
            await main.ws_endpoint(ws, voice="Charon")

        assert ws.accepted is True
        assert fake_session.started_voice == "Charon"
        assert fake_session.received_audio == [b"mic-pcm-chunk"]
        assert fake_session.closed is True

        assert sent_texts[0] == {
            "type": "audio",
            "data": base64.b64encode(b"\x01\x02").decode("ascii"),
        }
        assert sent_texts[1] == {"type": "interrupted"}
        assert sent_texts[2] == {"type": "text", "data": "Opening line."}
        assert sent_texts[3] == {"type": "turn_complete"}
        assert sent_texts[4] == {"type": "error", "data": "minor warning"}

    asyncio.run(run())


def test_ws_endpoint_handles_websocket_disconnect_exception():
    """Verify WebSocketDisconnect triggers clean session teardown."""

    async def run():
        fake_session = MagicMock()
        fake_session.out_queue = asyncio.Queue()
        fake_session.start = AsyncMock()
        fake_session.close = AsyncMock()

        ws = MagicMock()
        ws.accept = AsyncMock()
        ws.receive = AsyncMock(side_effect=main.WebSocketDisconnect())

        with patch.object(main, "GeminiLiveSession", return_value=fake_session):
            await main.ws_endpoint(ws)

        fake_session.close.assert_awaited_once()

    asyncio.run(run())


def test_ws_endpoint_handles_runtime_disconnect_and_reraises_other_errors():
    """Verify RuntimeError with disconnect message is swallowed, others are re-raised."""

    async def run():
        fake_session = MagicMock()
        fake_session.out_queue = asyncio.Queue()
        fake_session.start = AsyncMock()
        fake_session.close = AsyncMock()

        ws = MagicMock()
        ws.accept = AsyncMock()
        ws.receive = AsyncMock(
            side_effect=RuntimeError("Cannot call 'receive' once a disconnect message has been received.")
        )

        with patch.object(main, "GeminiLiveSession", return_value=fake_session):
            await main.ws_endpoint(ws)
        fake_session.close.assert_awaited_once()

        fake_session.close.reset_mock()
        ws.receive = AsyncMock(side_effect=RuntimeError("unexpected internal error"))
        raised = False
        try:
            with patch.object(main, "GeminiLiveSession", return_value=fake_session):
                await main.ws_endpoint(ws)
        except RuntimeError as exc:
            raised = "unexpected internal error" in str(exc)
        assert raised is True
        fake_session.close.assert_awaited_once()

    asyncio.run(run())


def test_example_run_debate_server_and_main(monkeypatch):
    """Verify example_run_debate_server reads PORT and main() delegates to it."""
    monkeypatch.setenv("PORT", "9090")
    mock_uvicorn = MagicMock()
    with patch.dict("sys.modules", {"uvicorn": mock_uvicorn}):
        main.example_run_debate_server()
        mock_uvicorn.run.assert_called_once_with(
            "main:app", host="0.0.0.0", port=9090, reload=True
        )

    with patch.object(main, "example_run_debate_server") as mock_runner:
        main.main()
        mock_runner.assert_called_once()
