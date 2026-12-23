import json
import subprocess

import pytest

from guardrails import hooks
from guardrails.checks.risk import deleted_outside_temp, push_dirs, unpushed_secrets

WORK = "C:/Users/u/Coding-Ceria/Project/Project/a"
TEMP = "C:/Users/u/AppData/Local/Temp/claude/s/1/scratchpad"

ASKS = [
    "rm notes.txt",
    "cd sub && rm -rf build",
    "ls; git rm old.py",
    "git -C ../b rm old.py",
    "Remove-Item -Recurse -Force .\\data -Confirm:$false",
    "Get-ChildItem *.log | Remove-Item",
    "find . -name '*.pyc' -delete",
    "cat list.txt | xargs rm",
    'rm "$TARGET"',
    "del C:\\Users\\u\\Documents\\x.docx",
    f"rm {TEMP}/a.txt notes.txt",
]

QUIET = [
    "git rm --cached secrets.json",
    "grep -n 'rm -rf' README.md",
    'echo "Remove-Item x"',
    f"rm -f {TEMP}/a.txt /tmp/b",
    f"S={TEMP}; rm -rf $S/probe",
    f"cd {TEMP} && rm -rf probe",
    "Remove-Item $env:TEMP\\x.log -ErrorAction SilentlyContinue",
    "rm /tmp/a 2>/dev/null",
    "npm run build",
    "rm -rf $LOCALAPPDATA/Temp/x",
    "cat > x.sh <<'EOF'\nrm -rf /\nEOF",
]


@pytest.mark.parametrize("command", ASKS)
def test_asks_for_deletes_outside_temp(command):
    assert deleted_outside_temp(command, WORK)


@pytest.mark.parametrize("command", QUIET)
def test_stays_quiet(command):
    assert deleted_outside_temp(command, WORK) == []


def test_relative_paths_in_a_temp_cwd_are_quiet():
    assert deleted_outside_temp("rm -rf probe", TEMP) == []


def test_push_dirs():
    assert push_dirs("git add . && git push -q", WORK) == [WORK]
    assert push_dirs("git -C /c/x/b push origin main", WORK) == ["C:/x/b"]
    assert push_dirs("git stash push; echo 'git push'", WORK) == []


def repo(tmp_path, files):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=tmp_path, check=True,
                       capture_output=True)

    git("init", "-q")
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    git("add", "-f", ".")
    git("commit", "-qm", "a")
    return str(tmp_path)


def test_unpushed_commits_with_a_key_or_env_file_are_found(tmp_path):
    token = "ghp_" + "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7cF0iL3oR6"  # joined here so this file holds no token
    found = unpushed_secrets(repo(tmp_path, {"config.py": f'TOKEN = "{token}"\n', ".env": "A=1\n"}))
    assert any(".env" in f for f in found)
    assert any("config.py" in f for f in found)
    assert token not in " ".join(found)


def test_clean_repo_and_no_repo_are_quiet(tmp_path):
    assert unpushed_secrets(str(tmp_path)) == []
    assert unpushed_secrets(repo(tmp_path, {"a.py": "x = 1\n"})) == []


def test_pre_hook_returns_ask(tmp_path):
    payload = {"tool_name": "Bash", "cwd": WORK, "tool_input": {"command": "rm notes.txt"}}
    code, out, err = hooks.pre(payload, tmp_path)
    decision = json.loads(out)["hookSpecificOutput"]
    assert (code, err, decision["permissionDecision"]) == (0, "", "ask")
    assert "notes.txt" in decision["permissionDecisionReason"]
