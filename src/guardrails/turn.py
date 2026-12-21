"""Project yang diubah pada giliran terakhir, dibaca dari entri transkrip Claude Code (JSONL). Dipakai hook Stop."""
import re
from pathlib import Path

EDIT_TOOLS = ("Edit", "Write", "MultiEdit")
SHELL_TOOLS = ("Bash", "PowerShell")
PROJECT_PATH = re.compile(r"Project[/\\]+Project[/\\]+([\w.-]+)")
# Tanda perintah shell yang menulis file. Redirect ke /dev/null, $null, atau NUL tidak dihitung.
SHELL_WRITE = re.compile(
    r"(?:^|[\s;&|(])(?:>>?+(?!\s*(?:&|/dev/null|\$null|NUL\b))|(?:sed\s+-i|tee|cp|mv|rm|mkdir|touch|Set-Content|"
    r"Add-Content|Out-File|New-Item|Copy-Item|Move-Item|Remove-Item)\b)",
    re.I,
)
# Quoted text (grep patterns, arguments) is blanked before searching for SHELL_WRITE.
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")


def is_prompt(entry: dict) -> bool:
    """Pesan yang membuka giliran: dari user, bukan hasil tool, bukan sisipan meta, bukan milik subagen."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain"):
        return False
    content = entry.get("message", {}).get("content")
    return isinstance(content, str) or not any(b.get("type") == "tool_result" for b in content or [])


def prompt_time(entries: list[dict]) -> str | None:
    """Timestamp prompt terakhir, yaitu awal giliran sekarang."""
    return next((e.get("timestamp") for e in reversed(entries) if is_prompt(e)), None)


def tool_uses(entries: list[dict], since: str) -> list[dict]:
    """Blok tool_use dari pesan assistant dengan timestamp >= `since` (timestamp ISO UTC, sebanding sebagai teks)."""
    return [b for e in entries
            if e.get("type") == "assistant" and e.get("timestamp", "") >= since
            and isinstance(e.get("message", {}).get("content"), list)
            for b in e["message"]["content"] if b.get("type") == "tool_use"]


def changed_projects(uses: list[dict], projects: Path) -> set[str]:
    """Nama folder di `projects` yang ditulis oleh Edit/Write/MultiEdit atau oleh perintah shell yang menulis file."""
    out = set()
    for use in uses:
        args = use.get("input", {})
        if use.get("name") in EDIT_TOOLS and args.get("file_path"):
            path = Path(args["file_path"]).resolve()
            if projects in path.parents:
                out.add(path.relative_to(projects).parts[0])
        elif use.get("name") in SHELL_TOOLS and SHELL_WRITE.search(QUOTED.sub("''", args.get("command", ""))):
            out |= set(PROJECT_PATH.findall(args["command"]))
    return out
