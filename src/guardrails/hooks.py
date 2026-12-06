"""Dipanggil Claude Code. `guard-hook post`: cek file yang baru diedit. `guard-hook pre`: gerbang "mulai" dan cek
perintah shell."""
import json
import sys
from pathlib import Path

from guardrails import cli, report
from guardrails.checks import command, gate, plans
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


def pre(payload: dict, ws: Path = cli.WORKSPACE) -> tuple[int, str, str]:
    """Perintah shell: tolak kill berdasarkan nama. Edit/Write: gerbang "mulai" untuk Project/Project/<p>/."""
    command_text = payload.get("tool_input", {}).get("command")
    if command_text:
        findings = command.kill_by_name(command_text)
        return (2, "", report.format(findings)) if findings else (0, "", "")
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


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    code, out, err = {"post": post, "pre": pre}[sys.argv[1]](payload)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(code)
