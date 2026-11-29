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
