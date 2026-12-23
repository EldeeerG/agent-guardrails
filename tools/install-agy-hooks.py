"""Add the agent-guardrails hooks for Antigravity CLI (`agy`) to ~/.gemini/config/hooks.json.

  uv run python tools/install-agy-hooks.py            # install or update
  uv run python tools/install-agy-hooks.py --remove   # undo

Only the entry named NAME is changed; other hooks stay.
"""
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent.as_posix()
HOOKS = Path.home() / ".gemini" / "config" / "hooks.json"
NAME = "coding-ceria-guardrails"


def handler(mode: str) -> dict:
    # agy runs this through cmd.exe on Windows.
    return {"type": "command", "command": f'uv run --quiet --project "{PROJECT}" python -m guardrails.agy {mode}',
            "timeout": 30}


def entry() -> dict:
    return {
        "PreToolUse": [{"matcher": "write_file|edit_file|run_command|manage_task", "hooks": [handler("pre")]}],
        "PostToolUse": [{"matcher": "write_file|edit_file", "hooks": [handler("post")]}],
        "Stop": [handler("stop")],
    }


def main() -> None:
    hooks = json.loads(HOOKS.read_text(encoding="utf-8")) if HOOKS.is_file() else {}
    if "--remove" in sys.argv:
        hooks.pop(NAME, None)
    else:
        hooks[NAME] = entry()
    HOOKS.parent.mkdir(parents=True, exist_ok=True)
    HOOKS.write_text(json.dumps(hooks, indent=2) + "\n", encoding="utf-8")
    print(f"{HOOKS}: {', '.join(hooks) or 'no hooks'}")


if __name__ == "__main__":
    main()
