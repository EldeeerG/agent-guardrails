"""Shell commands that need the user's yes: deletes outside temp folders, and pushes that carry secrets.
agent-delegate T33-010."""
import json
import posixpath
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

DELETE = {"rm", "rmdir", "rd", "del", "erase", "unlink", "remove-item", "ri"}
VALUE_FLAGS = {"-erroraction", "-include", "-exclude", "-filter", "-warningaction"}
TEMP = re.compile(r"(^/tmp(/|$))|((appdata/local|localappdata\}?)/temp(/|$))|(^\$\{?(env:)?(temp|tmp|tmpdir)\}?(/|$))", re.IGNORECASE)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?\n.*?^\s*\2\s*$|@(['\"])\r?\n.*?^\3@", re.DOTALL | re.MULTILINE)
ASSIGN = re.compile(r"^\$?([A-Za-z_]\w*)=(.*)$")


def commands(text: str) -> list[tuple[str, list[str]]]:
    """(separator before it, words) for each simple command. Quoted text stays one word; heredoc bodies are dropped."""
    out = []
    for line in HEREDOC.sub(" ", text).splitlines():
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|<>()")
        lexer.escape = ""  # keep Windows backslashes
        lexer.whitespace_split = True
        try:
            tokens = list(lexer)
        except ValueError:  # unbalanced quote: a string that spans lines
            continue
        sep, words, redirect = "", [], False
        for token in tokens + [";"]:
            if set(token) <= set(";&|()"):
                if words:
                    out.append((sep, words))
                sep, words, redirect = token, [], False
            elif set(token) <= set("<>&"):
                redirect = True
                if words and words[-1].isdigit():
                    words.pop()
            elif redirect:
                redirect = False
            else:
                words.append(token)
    return out


def normal(path: str, cwd: str) -> str:
    """Absolute forward-slash path; `/c/x` becomes `C:/x`."""
    path = path.replace("\\", "/")
    path = re.sub(r"^/([a-z])(/|$)", lambda m: f"{m[1].upper()}:/", path)
    if not re.match(r"^([A-Za-z]:|/|~|\$)", path):
        path = posixpath.join(cwd.replace("\\", "/"), path)
    return posixpath.normpath(path)


def walk(text: str, cwd: str):
    """(separator, program, arguments, cwd) for each command, following `cd` and simple variable assignments."""
    names: dict[str, str] = {}
    for sep, words in commands(text):
        if len(words) >= 3 and words[0].startswith("$") and words[1] == "=":
            names[words[0][1:]] = words[2]
            continue
        assigned = ASSIGN.match(words[0])
        if assigned:
            names[assigned[1]] = assigned[2]
            words = words[1:]
            if not words:
                continue
        words = [re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: names.get(m[1], m[0]), w) for w in words]
        program = words[0].replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
        if program in ("cd", "set-location", "pushd") and len(words) > 1:
            cwd = normal(words[-1], cwd)
            continue
        yield sep, program, words[1:], cwd


def targets(args: list[str]) -> list[str]:
    out, skip = [], False
    for arg in args:
        if skip or arg.startswith("-"):
            skip = not skip and arg.lower() in VALUE_FLAGS
        elif not re.fullmatch(r"/[a-zA-Z]", arg):  # cmd switches such as /q
            out.append(arg)
    return out


def git_args(args: list[str], cwd: str) -> tuple[list[str], str]:
    """Arguments from the subcommand on, and the folder git runs in."""
    while args and args[0].startswith("-"):
        if args[0] == "-C" and len(args) > 1:
            cwd = normal(args[1], cwd)
        args = args[2:] if args[0] in ("-C", "-c") else args[1:]
    return args, cwd


def deleted_outside_temp(command: str, cwd: str) -> list[str]:
    """What a command would delete outside temp folders. Targets that cannot be known count as outside."""
    out = []
    for sep, program, args, here in walk(command, cwd):
        if program == "git":
            args, here = git_args(args, here)
            if args[:1] != ["rm"] or "--cached" in args:
                continue
            program, args = "rm", args[1:]
        elif program == "xargs" and any(a in DELETE for a in args):
            out.append("files named by a pipe (xargs)")
            continue
        elif program == "find" and "-delete" in args:
            program, args = "rm", args[:1] if args and not args[0].startswith("-") else ["."]
        if program not in DELETE:
            continue
        found = targets(args)
        if not found and sep == "|":
            out.append(f"files named by a pipe ({program})")
        out += [path for path in (normal(t, here) for t in found) if not TEMP.search(path)]
    return out


def push_dirs(command: str, cwd: str) -> list[str]:
    out = []
    for _, program, args, here in walk(command, cwd):
        if program == "git":
            args, here = git_args(args, here)
            if args[:1] == ["push"]:
                out.append(here)
    return out


def unpushed_secrets(repo: str) -> list[str]:
    """Keys, tokens, and .env files in commits that no remote has. Secret values are not returned."""
    if not Path(repo).is_dir():
        return []
    log = subprocess.run(["git", "-C", repo, "log", "--branches", "--not", "--remotes", "--name-only",
                          "--pretty=format:"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if log.returncode != 0 or not log.stdout.strip():
        return []
    out = [f".env file: {p}" for p in sorted(set(log.stdout.split("\n"))) if re.search(r"(^|/)\.env$", p)]
    if not shutil.which("gitleaks"):
        return out + ["not scanned: gitleaks is not installed"]
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.json"
        scan = subprocess.run(["gitleaks", "git", "--log-opts=--branches --not --remotes", "--redact", "--no-banner",
                               "--report-format", "json", "--report-path", str(report), repo], capture_output=True)
        if not report.is_file():
            return out + [f"not scanned: gitleaks failed with exit {scan.returncode}"]
        found = json.loads(report.read_text(encoding="utf-8") or "[]")
    return out + sorted({f"{f['RuleID']}: {f['File']}" for f in found})
