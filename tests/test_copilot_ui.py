"""Copilot UI workflow with a scripted stand-in model (no API key needed):
question -> tool calls on live data -> drafted task -> user Confirm -> task saved -> follow-up sees it."""
from google.genai import types

from core import copilot as cp, db


class ScriptedModels:
    """Turn 1: get_campaign_metrics -> propose_task -> text. Turn 2: list_tasks -> text."""

    def __init__(self):
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls += 1
        last = contents[-1].parts[0]
        fr = last.function_response
        if fr is None and "worst" in (last.text or ""):
            part = types.Part.from_function_call(name="get_campaign_metrics", args={})
        elif fr is not None and fr.name == "get_campaign_metrics":
            rows = [r for r in fr.response["result"]["campaigns"] if r["cost_per_visitor"]]
            worst = max(rows, key=lambda r: r["cost_per_visitor"])
            part = types.Part.from_function_call(name="propose_task", args={
                "title": f"Fix {worst['campaign_name']}", "rationale": f"CPV {worst['cost_per_visitor']}",
                "campaign_id": worst["campaign_id"], "priority": "high"})
        elif fr is not None and fr.name == "propose_task":
            part = types.Part.from_text(text="Drafted a task - please click Confirm.")
        elif fr is None and "tasks" in (last.text or ""):
            part = types.Part.from_function_call(name="list_tasks", args={"status": "todo"})
        elif fr is not None and fr.name == "list_tasks":
            titles = [t["title"] for t in fr.response["result"]["tasks"]]
            part = types.Part.from_text(text="Open tasks: " + "; ".join(titles))
        else:
            part = types.Part.from_text(text="ok")
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[part]))])


def test_copilot_turn_and_confirm_direct(tmp_path):
    """Exercises the same objects the UI uses: ToolBox + run_turn + execute_proposal + note_to_history."""
    path = tmp_path / "t.db"
    db.build_db(db_path=path)
    con = db.connect(path)
    tb = cp.ToolBox(con, path, "2025-04-20")
    hist = []
    client = type("C", (), {"models": ScriptedModels()})()
    ans, trace = cp.run_turn(client, "x", hist, "Which campaign is worst? Create a task.", tb)
    assert [t["tool"] for t in trace] == ["get_campaign_metrics", "propose_task"]
    assert "Confirm" in ans
    pid, prop = next(iter(tb.proposals.items()))
    assert prop.payload["campaign_id"] == "C03"  # Creator Partners has the highest cost per visitor
    before = con.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    res = tb.execute_proposal(pid, True)
    assert con.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == before + 1
    cp.note_to_history(hist, f"User CONFIRMED proposal {pid}. Result: {res}")
    ans2, _ = cp.run_turn(client, "x", hist, "What tasks are open?", tb)
    assert "Fix Creator Partners" in ans2


class RetiredModelClient:
    """Rejects gemini-2.5-flash with a 404 and lists newer models, like the real API did."""

    class _Models(ScriptedModels):
        def generate_content(self, model, contents, config):
            if model == "gemini-2.5-flash":
                raise RuntimeError("404 NOT_FOUND. models/gemini-2.5-flash is no longer available to new users")
            self.used = model
            return super().generate_content(model, contents, config)

        def list(self):
            M = type("M", (), {})
            out = []
            for name, acts in [("models/gemini-3.8-flash", ["generateContent"]), ("models/gemini-3.8-flash-lite", ["generateContent"]),
                               ("models/gemini-3.9-flash-preview", ["generateContent"]), ("models/gemini-3.8-pro", ["generateContent"]),
                               ("models/text-embedding-005", ["embedContent"])]:
                m_ = M(); m_.name, m_.supported_actions = name, acts; out.append(m_)
            return out

    def __init__(self):
        self.models = self._Models()


def test_retired_model_falls_back(tmp_path):
    path = tmp_path / "t.db"
    db.build_db(db_path=path)
    tb = cp.ToolBox(db.connect(path), path, "2025-04-20")
    client = RetiredModelClient()
    assert cp.pick_available_model(client) == "gemini-3.8-flash"   # newest stable flash, skips lite/preview/pro
    ans, trace = cp.run_turn(client, "gemini-2.5-flash", [], "Which campaign is worst? Create a task.", tb)
    assert tb.model_used == "gemini-3.8-flash" and client.models.used == "gemini-3.8-flash"
    assert [t["tool"] for t in trace] == ["get_campaign_metrics", "propose_task"]


def test_model_name_normalisation():
    assert cp.normalize_model_name("Gemini 3.5 Flash") == "gemini-3.5-flash"
    assert cp.normalize_model_name(" models/gemini-3.8-flash ") == "gemini-3.8-flash"
    assert cp.normalize_model_name('"gemini_3.5_flash"') == "gemini-3.5-flash"
    assert cp.normalize_model_name("") == cp.DEFAULT_MODEL


def test_bad_model_name_format_falls_back(tmp_path):
    """The API's 'unexpected model name format' (400) is handled like a missing model."""
    class BadFormat(RetiredModelClient):
        class _Models(RetiredModelClient._Models):
            def generate_content(self, model, contents, config):
                if model == "my-weird-model":
                    raise RuntimeError("400 INVALID_ARGUMENT. * GenerateContentRequest.model: unexpected model name format")
                return super().generate_content(model, contents, config)

        def __init__(self):
            self.models = self._Models()

    path = tmp_path / "t.db"
    db.build_db(db_path=path)
    tb = cp.ToolBox(db.connect(path), path, "2025-04-20")
    client = BadFormat()
    cp.run_turn(client, "my weird model", [], "Which campaign is worst? Create a task.", tb)
    assert tb.model_used == "gemini-3.8-flash"
    assert cp.list_generate_models(client)[0] == "gemini-3.9-flash-preview"  # newest first, all listed


def _tb(tmp_path):
    path = tmp_path / "t.db"
    db.build_db(db_path=path)
    return cp.ToolBox(db.connect(path), path, "2025-04-20")


def test_deadline_stops_and_rolls_back(tmp_path):
    tb, hist = _tb(tmp_path), []
    client = type("C", (), {"models": ScriptedModels()})()
    ans, _ = cp.run_turn(client, "gemini-3.5-flash", hist, "Which campaign is worst? Create a task.", tb, deadline_s=0)
    assert "longer than" in ans and hist == []          # stopped, and no half-finished turn left in history


def test_error_rolls_back_history(tmp_path):
    class Boom:
        class models:
            @staticmethod
            def generate_content(model, contents, config):
                raise RuntimeError("503 UNAVAILABLE")
    tb, hist = _tb(tmp_path), []
    try:
        cp.run_turn(Boom(), "gemini-3.5-flash", hist, "hi", tb)
    except RuntimeError:
        pass
    assert hist == []


def test_progress_and_low_thinking(tmp_path):
    seen, msgs = {}, []

    class Spy(ScriptedModels):
        def generate_content(self, model, contents, config):
            seen["thinking"] = config.thinking_config
            return super().generate_content(model, contents, config)
    tb = _tb(tmp_path)
    client = type("C", (), {"models": Spy()})()
    cp.run_turn(client, "gemini-3.5-flash", [], "Which campaign is worst? Create a task.", tb, on_progress=msgs.append)
    assert str(seen["thinking"].thinking_level).endswith("LOW")
    assert any("Running get_campaign_metrics" in m_ for m_ in msgs) and msgs[-1].startswith("Done in")
