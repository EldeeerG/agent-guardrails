"""Dipanggil Claude Code. `guard-hook post`: cek file yang baru diedit. `guard-hook pre`: gerbang persetujuan dan
cek perintah shell. `guard-hook stop`: pengingat Hasil task saat giliran berakhir."""
import json
import sys
from datetime import datetime
from pathlib import Path

from guardrails import cli, report, turn
from guardrails.checks import command, gate, plans, risk
from guardrails.core import Finding


def scope(path: Path, ws: Path) -> Path:
    """Wilayah yang temuannya dilaporkan untuk satu edit: project, folder tahap, atau file itu sendiri."""
    projects = ws / "Project" / "Project"
    if projects in path.parents:
        return projects / path.relative_to(projects).parts[0]
    if path.parent.parent.name == "tasks" and (ws / "Project" / "Plan") in path.parents:
        return path.parent
    return path


def in_scope(f: Finding, area: Path) -> bool:
    p = Path(f.path)
    return p == area or area in p.parents


def post(payload: dict, ws: Path = cli.WORKSPACE) -> tuple[int, str, str]:
    """Kembalikan (exit code, stdout, stderr)."""
    raw = payload.get("tool_input", {}).get("file_path")
    if not raw or not Path(raw).is_file():
        return 0, "", ""
    path = Path(raw).resolve()
    area = scope(path, ws)
    findings = [f for f in cli.check_paths([path], ws) if in_scope(f, area)]
    if not findings:
        return 0, "", ""
    text = report.format(findings)
    if report.has_error(findings):
        return 2, "", text
    context = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}
    return 0, json.dumps(context, ensure_ascii=False), ""


def ask(command_text: str, cwd: str) -> tuple[int, str, str]:
    """Ask the user before a delete outside temp folders, or a push that carries secrets."""
    reasons = []
    deleted = risk.deleted_outside_temp(command_text, cwd)
    if deleted:
        reasons.append(f"Deletes outside temp folders: {', '.join(deleted[:5])}")
    for repo in risk.push_dirs(command_text, cwd):
        found = risk.unpushed_secrets(repo)
        if found:
            reasons.append(f"Unpushed commits in {repo}: {'; '.join(found[:5])}")
    if not reasons:
        return 0, "", ""
    decision = {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                "permissionDecisionReason": ". ".join(reasons)}
    return 0, json.dumps({"hookSpecificOutput": decision}, ensure_ascii=False), ""


def pre(payload: dict, ws: Path = cli.WORKSPACE) -> tuple[int, str, str]:
    """Perintah shell: tolak kill berdasarkan nama. Edit/Write: gerbang persetujuan untuk Project/Project/<p>/."""
    command_text = payload.get("tool_input", {}).get("command")
    if command_text:
        findings = command.kill_by_name(command_text)
        if findings:
            return 2, "", report.format(findings)
        return ask(command_text, payload.get("cwd") or str(ws))
    raw = payload.get("tool_input", {}).get("file_path")
    projects = ws / "Project" / "Project"
    if not raw or projects not in Path(raw).resolve().parents:
        return 0, "", ""
    name = Path(raw).resolve().relative_to(projects).parts[0]
    tasks = ws / "Project" / "Plan" / name / "tasks"
    statuses = [plans.base_status(plans.table(f.read_text(encoding="utf-8")).get("Status", ""))
                for f in tasks.glob("*/T*.md")]
    message = gate.decide(name, statuses)
    return (2, "", message) if message else (0, "", "")


def read_jsonl(path: Path) -> list[dict]:
    """Baris yang belum utuh (transkrip sedang ditulis) dilewati."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def stop(payload: dict, ws: Path = cli.WORKSPACE) -> tuple[int, str, str]:
    """Sekali per giliran: bila giliran ini menulis ke Project/Project/<p>/ dan <p> punya task `dikerjakan` atau
    `doing` dengan Hasil/Result kosong, minta agen mengisi Hasil atau menyebut yang belum selesai. Tulisan subagen
    ikut dihitung."""
    transcript = Path(payload.get("transcript_path", ""))
    if payload.get("stop_hook_active") or not transcript.is_file():
        return 0, "", ""
    entries = read_jsonl(transcript)
    since = turn.prompt_time(entries)
    if since is None:
        return 0, "", ""
    start = datetime.fromisoformat(since).timestamp()
    for f in transcript.with_suffix("").glob("subagents/*.jsonl"):
        if f.stat().st_mtime >= start:
            entries += read_jsonl(f)
    reason = stop_reason(turn.tool_uses(entries, since), ws)
    return (0, json.dumps({"decision": "block", "reason": reason}), "") if reason else (0, "", "")


def stop_reason(uses: list[dict], ws: Path) -> str | None:
    """The reminder for a turn that ran these tool calls, or None."""
    names = turn.changed_projects(uses, ws / "Project" / "Project")
    open_tasks = [f"{name} {task_id}" for name in sorted(names)
                  for task_id in plans.open_task_ids({f.name: f.read_text(encoding="utf-8") for f in
                                                      (ws / "Project" / "Plan" / name / "tasks").glob("*/T*.md")})]
    if not open_tasks:
        return None
    return (f"This turn changed project files, and these in-progress tasks have an empty Hasil or Result "
            f"section: {', '.join(open_tasks)}. Fill in Hasil or Result (what was done, verification results, "
            "deviations) for each finished task; otherwise tell the user what is still unfinished.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    code, out, err = {"post": post, "pre": pre, "stop": stop}[sys.argv[1]](payload)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(code)
