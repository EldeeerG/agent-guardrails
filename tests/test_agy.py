import json
import subprocess
import sys

from guardrails import agy, hooks
from test_hooks import gate_ws


def payload(ws, tool, args, **extra):
    return {"cwd": str(ws), "workspacePaths": [str(ws)], "toolCall": {"name": tool, "args": args}, **extra}


def run(mode, data, ws):
    return agy.answer(mode, json.dumps(data).encode(), ws)


def code_file(ws, name="x.py"):
    return str(ws / "Project" / "Project" / "a" / name)


def test_gate_denies_write_and_edit_without_task(tmp_path):
    ws = gate_ws(tmp_path, "todo")
    for tool in ("write_file", "edit_file"):
        out = run("pre", payload(ws, tool, {"Path": code_file(ws)}), ws)
        assert out["decision"] == "deny" and out["reason"].startswith("gerbang-persetujuan")


def test_gate_allows_write_with_task(tmp_path):
    ws = gate_ws(tmp_path, "doing")
    assert run("pre", payload(ws, "write_file", {"Path": code_file(ws)}), ws) == {}


def test_gate_applies_to_workspace_files_from_a_session_outside(tmp_path):
    ws = gate_ws(tmp_path, "todo")
    out = run("pre", payload(tmp_path / "other", "write_file", {"Path": code_file(ws)}), ws)
    assert out["decision"] == "deny"


def test_kill_by_name_is_denied_in_a_command_and_in_task_input(tmp_path):
    ws = gate_ws(tmp_path, "doing")
    for tool, arg in (("run_command", "CommandLine"), ("manage_task", "Input")):
        out = run("pre", payload(ws, tool, {arg: "taskkill /IM node.exe"}), ws)
        assert out["decision"] == "deny" and out["reason"].startswith("perintah")


def test_delete_outside_temp_asks(tmp_path, monkeypatch):
    ws = gate_ws(tmp_path, "doing")
    monkeypatch.setattr(hooks.risk, "deleted_outside_temp", lambda command, cwd: ["C:/x"])
    out = run("pre", payload(ws, "run_command", {"CommandLine": "rm C:/x"}), ws)
    assert out == {"decision": "force_ask", "reason": "Deletes outside temp folders: C:/x"}


def test_nothing_happens_outside_the_workspace(tmp_path):
    ws, other = gate_ws(tmp_path, "todo"), tmp_path / "other"
    other.mkdir()
    bad = other / "x.md"
    bad.write_text("a " + chr(0x2014) + " b\n", encoding="utf-8")
    assert run("pre", payload(other, "run_command", {"CommandLine": "taskkill /IM node.exe"}), ws) == {}
    assert run("pre", payload(other, "write_file", {"Path": str(bad)}), ws) == {}
    assert run("post", payload(other, "write_file", {"Path": str(bad)}), ws) == {}
    assert run("stop", payload(other, "", {}), ws) == {}


def test_post_appends_findings_to_the_tool_result(tmp_path):
    ws = gate_ws(tmp_path, "doing")
    path = code_file(ws, "x.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("a " + chr(0x2014) + " b\n")
    out = run("post", payload(ws, "write_file", {"Path": path}, result="Created file.", error=""), ws)
    assert out["overwriteResult"].startswith("Created file.\n\nFix these before you continue:\n")
    assert "dash: " in out["overwriteResult"]


def test_stop_asks_for_the_result_once_per_turn(tmp_path):
    ws = gate_ws(tmp_path, "doing")
    transcript = tmp_path / "t.jsonl"
    write = {"tool_calls": [{"name": "write_file", "args": {"Path": code_file(ws)}}]}
    transcript.write_text(json.dumps({"type": "USER_INPUT"}) + "\n" + json.dumps(write) + "\n", encoding="utf-8")
    data = payload(ws, "", {}, transcriptPath=str(transcript), fullyIdle=True, continuationActive=False)
    out = run("stop", data, ws)
    assert out["decision"] == "continue" and "a T01-001" in out["reason"]
    assert run("stop", {**data, "continuationActive": True}, ws) == {}
    transcript.write_text(json.dumps(write) + "\n" + json.dumps({"type": "USER_INPUT"}) + "\n", encoding="utf-8")
    assert run("stop", data, ws) == {}  # the write belongs to an earlier turn


def test_a_broken_check_denies_the_call(tmp_path, monkeypatch):
    ws = gate_ws(tmp_path, "doing")
    monkeypatch.setattr(hooks, "pre", lambda *a: 1 / 0)
    out = run("pre", payload(ws, "write_file", {"Path": code_file(ws)}), ws)
    assert out["decision"] == "deny" and "ZeroDivisionError" in out["reason"]
    assert agy.answer("pre", b"not json", ws)["decision"] == "deny"


def test_module_exits_zero_with_json_even_on_bad_input():
    done = subprocess.run([sys.executable, "-m", "guardrails.agy", "pre"], input=b"{", capture_output=True)
    assert done.returncode == 0 and json.loads(done.stdout)["decision"] == "deny"
