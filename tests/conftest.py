"""
Pytest configuration and environment fixtures for argus-gemini-live-debate-agent.
Ensures backend modules are importable and external dependencies are mocked
gracefully if not installed in the test environment.
"""

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")

for path in (BACKEND_DIR, REPO_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)


def _install_fallback_mocks() -> None:
    """Install lightweight mocks for third-party libraries if unavailable."""
    try:
        __import__("dotenv")
    except ImportError:
        dotenv_mod = MagicMock()
        dotenv_mod.load_dotenv = MagicMock(return_value=True)
        sys.modules["dotenv"] = dotenv_mod

    try:
        __import__("google.genai")
    except ImportError:
        google_mod = sys.modules.get("google") or MagicMock()
        genai_mod = MagicMock()
        types_mod = MagicMock()
        types_mod.Modality = MagicMock()
        types_mod.Modality.AUDIO = "AUDIO"
        for type_name in (
            "Blob",
            "LiveConnectConfig",
            "Content",
            "Part",
            "SpeechConfig",
            "VoiceConfig",
            "PrebuiltVoiceConfig",
            "AudioTranscriptionConfig",
        ):
            setattr(types_mod, type_name, lambda **kwargs: SimpleNamespace(**kwargs))
        genai_mod.types = types_mod
        google_mod.genai = genai_mod
        sys.modules["google"] = google_mod
        sys.modules["google.genai"] = genai_mod
        sys.modules["google.genai.types"] = types_mod

    try:
        __import__("fastapi")
    except ImportError:
        fastapi_mod = MagicMock()
        ws_disconnect = type("WebSocketDisconnect", (Exception,), {})

        class _MockFastAPI:
            def __init__(self, *args, **kwargs):
                self.title = kwargs.get("title", "")

            def mount(self, *args, **kwargs):
                return None

            def get(self, *args, **kwargs):
                return lambda func: func

            def websocket(self, *args, **kwargs):
                return lambda func: func

        class _MockFileResponse:
            def __init__(self, path, *args, **kwargs):
                self.path = str(path)

        fastapi_mod.FastAPI = _MockFastAPI
        fastapi_mod.WebSocket = MagicMock
        fastapi_mod.WebSocketDisconnect = ws_disconnect

        responses_mod = MagicMock()
        responses_mod.FileResponse = _MockFileResponse

        staticfiles_mod = MagicMock()
        staticfiles_mod.StaticFiles = MagicMock()

        sys.modules["fastapi"] = fastapi_mod
        sys.modules["fastapi.responses"] = responses_mod
        sys.modules["fastapi.staticfiles"] = staticfiles_mod

    try:
        __import__("uvicorn")
    except ImportError:
        uvicorn_mod = MagicMock()
        sys.modules["uvicorn"] = uvicorn_mod


_install_fallback_mocks()
