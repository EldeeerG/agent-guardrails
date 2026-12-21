import json
from pathlib import Path

import pytest

from guardrails import hooks, turn

T0, T1, T2 = "2026-12-06T10:00:00.000Z", "2026-12-06T11:00:00.000Z", "2026-12-06T11:00:05.000Z"


def prompt(ts, text="go"):
    return {"type": "user", "timestamp": ts, "message": {"content": text}}


def call(ts, name, **args):
    return {"type": "assistant", "timestamp": ts,
            "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}}


def result(ts):
    return {"type": "user", "timestamp": ts, "message": {"content": [{"type": "tool_result", "content": "ok"}]}}


def test_prompt_time_skips_tool_results_meta_and_sidechain():
    entries = [prompt(T0), call(T0, "Read"), prompt(T1), result(T2),
               {**prompt(T2), "isMeta": True}, {**prompt(T2), "isSidechain": True}]
    assert turn.prompt_time(entries) == T1
    assert turn.prompt_time([result(T0)]) is None


def test_tool_uses_only_from_this_turn():
    entries = [call(T0, "Write", file_path="old"), call(T2, "Write", file_path="new")]
    assert [u["input"]["file_path"] for u in turn.tool_uses(entries, T1)] == ["new"]


@pytest.mark.parametrize("command, changed", [
    ("cat > ~/Coding-Ceria/Project/Project/a/x.py <<'PY'", {"a"}),
    ("cd ~/Coding-Ceria/Project/Project/a && sed -i 's/x/y/' f.py", {"a"}),
    ("Set-Content C:\\Users\\u\\Coding-Ceria\\Project\\Project\\b\\f.txt 'x'", {"b"}),
    ("echo x >> Project/Project/a/log.txt", {"a"}),
    ("cd ~/Coding-Ceria/Project/Project/a && git status", set()),
    ("grep -n x Project/Project/a/f.py 2>/dev/null", set()),
    ("ls Project/Project/a > /dev/null", set()),
    ("ls Project/Project/a >> /dev/null", set()),
    ("cat Project/Project/a/f.py | python -c 'x'", set()),
    ('cd Project/Project/a && grep -n "tmpdir\\|unlink\\|rm(" f.js', set()),
    ("grep -n 'x > y' Project/Project/a/f.py", set()),
    ('rm "Project/Project/a/f.py"', {"a"}),
])
def test_shell_writes(command, changed):
    assert turn.changed_projects([{"name": "Bash", "input": {"command": command}}], Path("/ws/Project/Project")) == changed


def test_edit_tools(tmp_path):
    projects = tmp_path / "Project" / "Project"
    uses = [{"name": "Write", "input": {"file_path": str(projects / "a" / "src" / "x.py")}},
            {"name": "Edit", "input": {"file_path": str(tmp_path / "Project" / "Plan" / "a" / "01.md")}},
            {"name": "Read", "input": {"file_path": str(projects / "b" / "x.py")}}]
    assert turn.changed_projects(uses, projects) == {"a"}


def task(status, hasil=""):
    return f"# T07-001: A\n\n| Item | Nilai |\n|---|---|\n| Status | {status} |\n\n## Tujuan\nx\n\n## Hasil\n{hasil}\n"


def make_ws(tmp_path, status="dikerjakan", hasil=""):
    ws = tmp_path / "ws"
    stage = ws / "Project" / "Plan" / "a" / "tasks" / "tahap-7-x"
    stage.mkdir(parents=True)
    (stage / "T07-001-a.md").write_text(task(status, hasil), encoding="utf-8")
    (ws / "Project" / "Project" / "a").mkdir(parents=True)
    return ws


def write_transcript(tmp_path, entries, name="s.jsonl"):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries) + '{"partial', encoding="utf-8")
    return path


def run_stop(ws, transcript, active=False):
    return hooks.stop({"transcript_path": str(transcript), "stop_hook_active": active}, ws)


def test_stop_reminds_once_when_turn_wrote_project(tmp_path):
    ws = make_ws(tmp_path)
    t = write_transcript(tmp_path, [prompt(T1), call(T2, "Write", file_path=str(ws / "Project/Project/a/x.py"))])
    code, out, err = run_stop(ws, t)
    assert code == 0 and err == ""
    assert json.loads(out)["decision"] == "block" and "a T07-001" in json.loads(out)["reason"]
    assert run_stop(ws, t, active=True) == (0, "", "")


def test_stop_silent_cases(tmp_path):
    ws = make_ws(tmp_path)
    write = call(T2, "Write", file_path=str(ws / "Project/Project/a/x.py"))
    read_only = write_transcript(tmp_path, [prompt(T1), call(T2, "Read", file_path="x")], "r.jsonl")
    earlier_turn = write_transcript(tmp_path, [prompt(T0), write, prompt("2026-12-06T12:00:00.000Z")], "e.jsonl")
    assert run_stop(ws, read_only) == (0, "", "")
    assert run_stop(ws, earlier_turn) == (0, "", "")
    assert run_stop(ws, tmp_path / "missing.jsonl") == (0, "", "")
    filled = make_ws(tmp_path / "filled", hasil="Selesai.")
    t = write_transcript(tmp_path, [prompt(T1), call(T2, "Write", file_path=str(filled / "Project/Project/a/x.py"))],
                         "f.jsonl")
    assert run_stop(filled, t) == (0, "", "")


def test_stop_counts_subagent_writes(tmp_path):
    ws = make_ws(tmp_path)
    t = write_transcript(tmp_path, [prompt(T1), call(T2, "Agent", prompt="build it")])
    write_transcript(tmp_path / "s" / "subagents",
                     [{**prompt(T1), "isSidechain": True}, call(T2, "Edit", file_path=str(ws / "Project/Project/a/x.py"))],
                     "agent-1.jsonl")
    assert json.loads(run_stop(ws, t)[1])["decision"] == "block"


def test_stop_reads_english_doing_task_and_result(tmp_path):
    ws = make_ws(tmp_path, status="done", hasil="ok")
    stage = ws / "Project" / "Plan" / "a" / "tasks" / "stage-8-y"
    stage.mkdir()
    english = "# T08-001: B\n\n| Item | Value |\n|---|---|\n| Stage | 8: y |\n| Status | doing |\n\n## Result\n{}\n"
    (stage / "T08-001-b.md").write_text(english.format(""), encoding="utf-8")
    t = write_transcript(tmp_path, [prompt(T1), call(T2, "Write", file_path=str(ws / "Project/Project/a/x.py"))])
    assert "a T08-001" in json.loads(run_stop(ws, t)[1])["reason"]
    (stage / "T08-001-b.md").write_text(english.format("Finished."), encoding="utf-8")
    assert run_stop(ws, t) == (0, "", "")
