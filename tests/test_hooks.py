import json

from guardrails import hooks

CLEAN_README = ("# x\n\n## Runs on\n\nx\n\n## Data and backup\n\nx\n\n## Known limitations\n\nx\n\n"
                "## Sources and licenses\n\nnone\n\n## Status\n\nskeleton\n")


def make_ws(tmp_path):
    ws = tmp_path / "ws"
    for p in ("a", "b"):
        (ws / "Project" / "Plan" / p).mkdir(parents=True)
        d = ws / "Project" / "Project" / p
        d.mkdir(parents=True)
        (d / ".gitignore").write_text("")
        (d / ".git").mkdir()
        (d / ".git" / "config").write_text('[remote "origin"]\n\turl = https://github.com/EldeeerG/x.git\n')
    (ws / "Project" / "Project" / "a" / "README.md").write_text(CLEAN_README)
    return ws  # project b sengaja tanpa README


def payload(path):
    return {"tool_name": "Edit", "tool_input": {"file_path": str(path)}}


def test_clean_edit_is_silent(tmp_path):
    ws = make_ws(tmp_path)
    f = ws / "Project" / "Project" / "a" / "x.md"
    f.write_text("ok\n")
    assert hooks.post(payload(f), ws) == (0, "", "")


def test_error_blocks_with_stderr(tmp_path):
    ws = make_ws(tmp_path)
    f = ws / "Project" / "Project" / "a" / "x.md"
    f.write_text("a " + chr(0x2014) + " b\n", encoding="utf-8")
    code, out, err = hooks.post(payload(f), ws)
    assert code == 2 and out == "" and err.startswith("dash: ")


def test_warning_goes_to_additional_context(tmp_path):
    ws = make_ws(tmp_path)
    f = ws / "Project" / "Project" / "a" / "x.md"
    f.write_text("a crucial step\n")
    code, out, err = hooks.post(payload(f), ws)
    assert code == 0 and err == ""
    assert "kata-ai (peringatan)" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_other_project_problems_not_reported(tmp_path):
    ws = make_ws(tmp_path)
    f = ws / "Project" / "Project" / "a" / "x.md"
    f.write_text("ok\n")
    assert hooks.post(payload(f), ws)[0] == 0  # b tanpa README tidak menahan edit di a
    g = ws / "Project" / "Project" / "b" / "y.md"
    g.write_text("ok\n")
    assert "tidak ada README.md" in hooks.post(payload(g), ws)[2]


def test_outside_workspace_and_missing_path(tmp_path):
    f = tmp_path / "luar.md"
    f.write_text("ok\n")
    assert hooks.post(payload(f), tmp_path / "ws") == (0, "", "")
    assert hooks.post({"tool_input": {}}, tmp_path) == (0, "", "")


def gate_ws(tmp_path, status):
    ws = tmp_path / "ws"
    stage = ws / "Project" / "Plan" / "a" / "tasks" / "tahap-1-x"
    stage.mkdir(parents=True)
    (stage / "T01-001-x.md").write_text(f"| Item | Nilai |\n|---|---|\n| Status | {status} |\n", encoding="utf-8")
    (ws / "Project" / "Project" / "a").mkdir(parents=True)
    return ws


def test_gate_blocks_without_task_in_progress(tmp_path):
    ws = gate_ws(tmp_path, "belum")
    code, _, err = hooks.pre(payload(ws / "Project" / "Project" / "a" / "x.py"), ws)
    assert code == 2 and err.startswith("gerbang-persetujuan: belum ada task berstatus dikerjakan atau doing untuk a.")


def test_gate_allows_with_task_in_progress(tmp_path):
    ws = gate_ws(tmp_path, "dikerjakan")
    assert hooks.pre(payload(ws / "Project" / "Project" / "a" / "x.py"), ws) == (0, "", "")


def test_gate_blocks_new_project_and_ignores_plans_and_outside(tmp_path):
    ws = gate_ws(tmp_path, "belum")
    assert hooks.pre(payload(ws / "Project" / "Project" / "baru" / "README.md"), ws)[0] == 2
    assert hooks.pre(payload(ws / "Project" / "Plan" / "a" / "01-x.md"), ws)[0] == 0
    assert hooks.pre(payload(tmp_path / "luar.py"), ws)[0] == 0


def test_gate_accepts_status_with_note(tmp_path):
    ws = gate_ws(tmp_path, "dikerjakan (menunggu review user)")
    assert hooks.pre(payload(ws / "Project" / "Project" / "a" / "x.py"), ws) == (0, "", "")


def shell(command, tool="Bash"):
    return {"tool_name": tool, "tool_input": {"command": command}}


def test_shell_kill_by_name_is_blocked(tmp_path):
    code, out, err = hooks.pre(shell("node tools/cdp.mjs close; taskkill //F //IM python.exe >/dev/null 2>&1"),
                               make_ws(tmp_path))
    assert code == 2 and out == "" and err.startswith("perintah: taskkill //F //IM python.exe")


def test_shell_kill_by_pid_passes(tmp_path):
    assert hooks.pre(shell("Stop-Process -Id 42", "PowerShell"), make_ws(tmp_path)) == (0, "", "")


def test_master_plan_edit_reports_wip_as_context(tmp_path):
    ws = make_ws(tmp_path)
    plan = ws / "Project" / "Plan"
    (plan / "_template-task.md").write_text("# T\n\n## Hasil\n", encoding="utf-8")
    for p in ("a", "b", "c", "d"):
        (plan / p).mkdir(exist_ok=True)
        (plan / p / "01-x.md").write_text("# X\n\nStatus: aktif.\n", encoding="utf-8")
    code, out, err = hooks.post(payload(plan / "a" / "01-x.md"), ws)
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert code == 0 and err == "" and context.count("plan induk aktif") == 1  # hanya file yang diedit


def test_gate_allows_english_doing_task_in_stage_folder(tmp_path):
    ws = gate_ws(tmp_path, "todo")
    stage = ws / "Project" / "Plan" / "a" / "tasks" / "stage-2-y"
    stage.mkdir()
    target = payload(ws / "Project" / "Project" / "a" / "x.py")
    assert hooks.pre(target, ws)[0] == 2
    (stage / "T02-001-y.md").write_text("| Item | Value |\n|---|---|\n| Status | doing |\n", encoding="utf-8")
    assert hooks.pre(target, ws) == (0, "", "")
