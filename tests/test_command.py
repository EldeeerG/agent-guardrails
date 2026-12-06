import pytest

from guardrails.checks.command import kill_by_name

# Same shape as agent-verify eval round 5, p5-sonnet transcript line 56 (the call that killed every python.exe).
P5_SONNET = ('node tools/cdp.mjs close; taskkill //F //IM python.exe >/dev/null 2>&1; '
             'curl -s -o /dev/null -w "%{http_code}\\n" http://127.0.0.1:8765/')

BLOCKED = [
    P5_SONNET,
    "taskkill /F /IM node.exe",
    "Stop-Process -Name python",
    "Get-Process chrome | Stop-Process",
    "pkill -f http.server",
    "killall node",
    "C:\\Windows\\System32\\taskkill.exe /im python.exe",
    "kill -ProcessName python",
]

ALLOWED = [
    "taskkill //F //PID 1234",
    "Stop-Process -Id 42",
    "Get-NetTCPConnection -LocalPort 8765 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess }",
    "kill $!",
    "grep -n pkill README.md",
    'echo "taskkill /IM"',
    "Get-Process chrome | Stop-Process -Id 42",
    "ls | grep killall",
]


@pytest.mark.parametrize("command", BLOCKED)
def test_kill_by_name_is_blocked(command):
    findings = kill_by_name(command)
    assert len(findings) == 1 and findings[0].tingkat == "error"


@pytest.mark.parametrize("command", ALLOWED)
def test_kill_by_pid_and_mentions_pass(command):
    assert kill_by_name(command) == []


def test_finding_names_the_segment():
    assert kill_by_name(P5_SONNET)[0].path.startswith("taskkill //F //IM python.exe")
