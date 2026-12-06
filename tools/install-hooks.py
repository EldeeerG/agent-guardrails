"""Pasang hook agent-guardrails di ~/.claude/settings.json tanpa mengubah isi lain.

  uv run python tools/install-hooks.py

Idempoten: entri lama milik guardrails diganti, entri hook lain dibiarkan. Backup ke settings.json.bak.
"""
import json
import shutil
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent.as_posix()
SETTINGS = Path.home() / ".claude" / "settings.json"
ENTRIES = [  # (event, matcher, guard-hook mode)
    ("PreToolUse", "Edit|Write|MultiEdit", "pre"),
    ("PreToolUse", "Bash|PowerShell", "pre"),
    ("PostToolUse", "Edit|Write|MultiEdit", "post"),
    ("Stop", "", "stop"),  # Stop tidak memakai matcher; "" cocok dengan semua
]


def entry(matcher: str, mode: str) -> dict:
    return {
        "matcher": matcher,
        "hooks": [{
            "type": "command",
            "command": "uv",
            "args": ["run", "--quiet", "--project", PROJECT, "guard-hook", mode],
            "timeout": 30,
        }],
    }


def is_ours(group: dict) -> bool:
    return any("guard-hook" in h.get("args", []) for h in group.get("hooks", []))


def main() -> None:
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    shutil.copyfile(SETTINGS, SETTINGS.with_suffix(".json.bak"))
    hooks = settings.setdefault("hooks", {})
    for event in {e for e, _, _ in ENTRIES}:
        hooks[event] = [g for g in hooks.get(event, []) if not is_ours(g)]
    for event, matcher, mode in ENTRIES:
        hooks[event].append(entry(matcher, mode))
    SETTINGS.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"hook terpasang di {SETTINGS}: {', '.join(f'{e} {m}' for e, m, _ in ENTRIES)}")


if __name__ == "__main__":
    main()
