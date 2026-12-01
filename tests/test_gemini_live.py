"""
Unit tests for backend/gemini_live.py.
Validates OutgoingEvent and GeminiLiveSession lifecycle, audio streaming,
server content parsing, interruption handling, and error propagation with mocked Gemini Live APIs.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import gemini_live


class _AsyncIter:
    """Async iterator yielding items from a sequence, optionally blocking afterward."""

    def __init__(self, items, hang_after=False):
        self._iter = iter(items)
        self._hang_after = hang_after

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            if self._hang_after:
                await asyncio.Future()
            raise StopAsyncIteration


def _make_mock_session(messages=None, hang_after=True):
    """Create a mocked Gemini Live async session and context manager."""
    mock_session = MagicMock()
    mock_session.send_client_content = AsyncMock()
    mock_session.send_realtime_input = AsyncMock()
    items = list(messages or [])
    mock_session.receive = MagicMock(
        side_effect=lambda: _AsyncIter(items, hang_after=hang_after)
    )

    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=None)
    return mock_session, mock_cm


def test_outgoing_event_defaults():
    """Verify OutgoingEvent initializes optional fields to None."""
    ev = gemini_live.OutgoingEvent(kind="interrupted")
    assert ev.kind == "interrupted"
    assert ev.audio is None
    assert ev.text is None


def test_session_init_creates_client_and_queue():
    """Verify GeminiLiveSession initializes genai.Client and empty state."""
    with patch.object(gemini_live.genai, "Client") as mock_client_cls:
        session = gemini_live.GeminiLiveSession()
        mock_client_cls.assert_called_once_with()
        assert session.session is None
        assert session._session_cm is None
        assert session._receive_task is None
        assert isinstance(session.out_queue, asyncio.Queue)


def test_session_start_connects_and_sends_opening_prompt():
    """Verify start() connects with voice config and kicks off the opening statement."""

    async def run():
        mock_session, mock_cm = _make_mock_session()
        mock_client = MagicMock()
        mock_client.aio.live.connect = MagicMock(return_value=mock_cm)

        with patch.object(gemini_live.genai, "Client", return_value=mock_client):
            live = gemini_live.GeminiLiveSession()
            await live.start(voice_name="Fenrir")

            mock_client.aio.live.connect.assert_called_once()
            call_kwargs = mock_client.aio.live.connect.call_args.kwargs
            assert call_kwargs["model"] == gemini_live.MODEL
            assert call_kwargs["config"] is not None

            mock_cm.__aenter__.assert_awaited_once()
            mock_session.send_client_content.assert_awaited_once()
            assert live._receive_task is not None

            await live.close()
            mock_cm.__aexit__.assert_awaited_once_with(None, None, None)

    asyncio.run(run())


def test_send_audio_chunk_noop_without_session():
    """Verify send_audio_chunk returns safely when no active session exists."""

    async def run():
        with patch.object(gemini_live.genai, "Client"):
            live = gemini_live.GeminiLiveSession()
            await live.send_audio_chunk(b"\x00\x01\x02\x03")

    asyncio.run(run())


def test_send_audio_chunk_forwards_pcm16_blob():
    """Verify send_audio_chunk sends 16kHz PCM audio to the active Gemini session."""

    async def run():
        mock_session, _ = _make_mock_session()
        with patch.object(gemini_live.genai, "Client"):
            live = gemini_live.GeminiLiveSession()
            live.session = mock_session
            pcm_bytes = b"\x10\x20\x30\x40"
            await live.send_audio_chunk(pcm_bytes)

            mock_session.send_realtime_input.assert_awaited_once()
            blob = mock_session.send_realtime_input.call_args.kwargs["audio"]
            assert blob.data == pcm_bytes
            assert blob.mime_type == "audio/pcm;rate=16000"

    asyncio.run(run())


def test_receive_loop_emits_events_for_server_content():
    """Verify _receive_loop translates audio, transcription, interruption, and turn_complete."""

    async def run():
        messages = [
            SimpleNamespace(server_content=None),
            SimpleNamespace(
                server_content=SimpleNamespace(
                    interrupted=True,
                    model_turn=SimpleNamespace(
                        parts=[
                            SimpleNamespace(inline_data=None),
                            SimpleNamespace(
                                inline_data=SimpleNamespace(data=b"pcm-audio-1")
                            ),
                        ]
                    ),
                    output_transcription=SimpleNamespace(text="AI will prevail."),
                    turn_complete=True,
                )
            ),
        ]
        mock_session, _ = _make_mock_session(messages=messages, hang_after=True)

        with patch.object(gemini_live.genai, "Client"):
            live = gemini_live.GeminiLiveSession()
            live.session = mock_session
            task = asyncio.create_task(live._receive_loop())

            events = [await asyncio.wait_for(live.out_queue.get(), timeout=1.0) for _ in range(4)]
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        assert [e.kind for e in events] == [
            "interrupted",
            "audio",
            "text",
            "turn_complete",
        ]
        assert events[1].audio == b"pcm-audio-1"
        assert events[2].text == "AI will prevail."

    asyncio.run(run())


def test_receive_loop_emits_error_event_on_exception():
    """Verify _receive_loop catches exceptions and queues an error OutgoingEvent."""

    async def run():
        mock_session = MagicMock()
        mock_session.receive = MagicMock(side_effect=RuntimeError("live stream dropped"))

        with patch.object(gemini_live.genai, "Client"):
            live = gemini_live.GeminiLiveSession()
            live.session = mock_session
            await live._receive_loop()

            event = await asyncio.wait_for(live.out_queue.get(), timeout=1.0)
            assert event.kind == "error"
            assert "live stream dropped" in event.text

    asyncio.run(run())


def test_close_handles_empty_session():
    """Verify close() is safe when start() has never been called."""

    async def run():
        with patch.object(gemini_live.genai, "Client"):
            live = gemini_live.GeminiLiveSession()
            await live.close()

    asyncio.run(run())
