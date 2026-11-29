"""Run the real app with the scripted stand-in model (for browser tests without an API key).
Usage: python tests/fake_llm_server.py  -> http://localhost:8502"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.chdir(ROOT)
os.environ.setdefault("GEMINI_API_KEY", "dummy-for-fake-model")

from core import copilot as cp  # noqa: E402
from test_copilot_ui import ScriptedModels  # noqa: E402

cp.make_client = lambda key: type("FakeClient", (), {"models": ScriptedModels()})()

from streamlit.web import bootstrap  # noqa: E402

bootstrap.run(str(ROOT / "app.py"), False, [], {"server.port": 8502, "server.headless": True})
