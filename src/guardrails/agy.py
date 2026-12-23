"""Antigravity CLI (`agy`) adapter: `python -m guardrails.agy pre|post|stop`.

Translates the agy hook payload to the checks in hooks.py and the answer back. agy ignores a hook that crashes or exits
non-zero, so this always exits 0 and denies the call when a check itself fails. Only the standard library is imported
at the top, so a broken check module is caught too. Outside the workspace it answers `{}` without loading the checks.
"""
import json
import sys
from pathlib import Path

WORKSPACE = Path.home() / "Coding-Ceria"
WRITE_TOOLS = ("write_file", "edit_file")
# Argument that carries shell text. `manage_task` sends input to a command that is already running.
SHELL_ARGS = {"run_command": "CommandLine", "manage_task": "Input"}


def inside(path: str, ws: Path) -> bool:
    if not path:
        return False
    resolved = Path(path).resolve()
    return resolved == ws or ws in resolved.parents


def target(payload: dict) -> str:
    """Absolute path of the file a write tool is about to change, else ""."""
    call = payload.get("toolCall", {})
    raw = call.get("args", {}).get("Path")
    if call.get("name") not in WRITE_TOOLS or not raw:
        return ""
    return str(Path(payload.get("cwd") or ".", raw))


def in_workspace(payload: dict, ws: Path) -> bool:
    """A write counts by the file it changes; a command or a turn counts by where the session works."""
    if payload.get("toolCall", {}).get("name") in WRITE_TOOLS:
        return inside(target(payload), ws)
    return any(inside(p, ws) for p in [payload.get("cwd"), *payload.get("workspacePaths", [])])


def pre(payload: dict, ws: Path) -> dict:
    from guardrails import hooks

    call = payload["toolCall"]
    if call["name"] in WRITE_TOOLS:
        tool_input = {"file_path": target(payload)}
    else:
        tool_input = {"command": call.get("args", {}).get(SHELL_ARGS.get(call["name"], ""))}
    code, out, err = hooks.pre({"tool_input": tool_input, "cwd": payload.get("cwd")}, ws)
    if code:
        return {"decision": "deny", "reason": err}
    if out:  # the only other answer is "ask the user"
        return {"decision": "force_ask", "reason": json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]}
    return {}


def post(payload: dict, ws: Path) -> dict:
    """agy has no separate channel for feedback after a tool, so the findings are appended to the tool result."""
    from guardrails import hooks

    if payload.get("error") or not target(payload):
        return {}
    code, out, err = hooks.post({"tool_input": {"file_path": target(payload)}}, ws)
    findings = err if code else json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""
    if not findings:
        return {}
    heading = "Fix these before you continue:" if code else "Warnings:"
    return {"overwriteResult": f"{payload.get('result', '')}\n\n{heading}\n{findings}"}


def turn_uses(entries: list[dict]) -> list[dict]:
    """Tool calls since the last user message, in the shape turn.changed_projects reads."""
    start = max((i for i, e in enumerate(entries) if e.get("type") == "USER_INPUT"), default=0)
    uses = []
    for call in (c for e in entries[start:] for c in e.get("tool_calls") or []):
        args = call.get("args", {})
        if call.get("name") in WRITE_TOOLS:
            uses.append({"name": "Edit", "input": {"file_path": args.get("Path", "")}})
        elif call.get("name") == "run_command":
            uses.append({"name": "PowerShell", "input": {"command": args.get("CommandLine", "")}})
    return uses


def stop(payload: dict, ws: Path) -> dict:
    from guardrails import hooks

    transcript = Path(payload.get("transcriptPath", ""))
    if payload.get("continuationActive") or not payload.get("fullyIdle") or not transcript.is_file():
        return {}
    reason = hooks.stop_reason(turn_uses(hooks.read_jsonl(transcript)), ws)
    return {"decision": "continue", "reason": reason} if reason else {}


def answer(mode: str, raw: bytes, ws: Path = WORKSPACE) -> dict:
    try:
        payload = json.loads(raw.decode("utf-8"))
        if not in_workspace(payload, ws):
            return {}
        return {"pre": pre, "post": post, "stop": stop}[mode](payload, ws)
    except Exception as error:  # noqa: BLE001  (a crash would let the call through)
        reason = f"guardrails hook failed, so this is not checked: {type(error).__name__}: {error}"
        print(reason, file=sys.stderr)
        return {"decision": "deny", "reason": reason} if mode == "pre" else {}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    print(json.dumps(answer(sys.argv[1], sys.stdin.buffer.read()), ensure_ascii=False))


if __name__ == "__main__":
    main()
