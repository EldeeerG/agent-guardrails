"""Checks on shell commands (Bash, PowerShell) before they run. Plan 03, T05-002."""
import re

from guardrails.core import Finding

SEPARATOR = re.compile(r"(&&|\|\||;|\||\n)")
TASKKILL_BY_IMAGE = re.compile(r"(^|\s)/{1,2}im\b", re.IGNORECASE)
BY_NAME_PARAM = re.compile(r"\s-(name|processname)\b", re.IGNORECASE)
BY_ID_PARAM = re.compile(r"\s-(id|inputobject)\b", re.IGNORECASE)
STOP_PROCESS = {"stop-process", "spps", "kill"}
GET_PROCESS = {"get-process", "gps"}
KILL_BY_NAME = {"pkill", "killall"}


def segments(command: str) -> list[tuple[str, str]]:
    """(separator before the segment, segment text) for each segment of a command line."""
    out, sep = [], ""
    for part in SEPARATOR.split(command):
        if SEPARATOR.fullmatch(part):
            sep = part
        elif part.strip():
            out.append((sep, part.strip()))
    return out


def command_word(segment: str) -> str:
    """First word of a segment, lowercased, without path or .exe: `C:\\x\\taskkill.exe` -> `taskkill`."""
    words = segment.lstrip("&({ ").split(maxsplit=1)
    if not words:
        return ""
    return words[0].replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def kills_by_name(segment: str, word: str, piped_from: str | None) -> bool:
    if word in KILL_BY_NAME:
        return True
    if word == "taskkill":
        return bool(TASKKILL_BY_IMAGE.search(segment))
    if word in STOP_PROCESS:
        if BY_NAME_PARAM.search(segment):
            return True
        return piped_from in GET_PROCESS and not BY_ID_PARAM.search(segment)
    return False


def kill_by_name(command: str) -> list[Finding]:
    findings, previous = [], None
    for sep, segment in segments(command):
        word = command_word(segment)
        if kills_by_name(segment, word, previous if sep == "|" else None):
            findings.append(Finding(
                "perintah", segment[:120], 0, "perintah mematikan proses berdasarkan nama program",
                "Matikan per PID: Stop-Process -Id <pid>, atau PID pemilik port lewat "
                "Get-NetTCPConnection -LocalPort <port>"))
        previous = word
    return findings
