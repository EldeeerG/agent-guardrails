# agent-guardrails

Automatic checks for the rules in my `~/.claude/CLAUDE.md`. The checks run as Claude Code hooks every time an agent
edits a file or runs a shell command, and every violation goes back to the agent as a message it has to fix before it
continues.

The rules are those of my own workspace, so the check messages are in Indonesian and some checks assume its folder
layout (`Project/Plan/<project>/` for plans, `Project/Project/<project>/` for code). The plans for this repo live in
that workspace under `Project/Plan/agent-guardrails/`.

## What it checks

| Check | When | What it catches |
|---|---|---|
| `emoji`, `dash`, `ai_words` | after Edit/Write | Emoji, dashes used as punctuation in Markdown prose, and stock AI phrasing |
| `doc_language` | after Edit/Write | README and `docs/` files written in Indonesian instead of English |
| layout and structure | after Edit/Write | Projects without a plan folder, non kebab-case names, missing README, `.gitignore`, `pyproject.toml`, or GitHub remote |
| plans | after Edit/Write | Task files that do not follow the template, `_index.md` out of sync, more than three active master plans |
| approval gate | before Edit/Write | Writes to a project's code while none of its tasks is in status `dikerjakan` (a task starts once the user approves its stage, or right away for a small reversible fix) |
| shell command | before Bash/PowerShell | Commands that kill processes by program name instead of by PID or port owner |
| shell command | before Bash/PowerShell | Asks the user before a delete outside temp folders, or a `git push` whose unpushed commits hold a key, a token, or `.env` (needs `gitleaks`) |
| Stop | end of a turn | A reminder when the turn changed a project whose `dikerjakan` task still has an empty Hasil section |

Antigravity CLI (`agy`) runs the same checks through `agy.py`, only for work inside `~/Coding-Ceria`: writes and
edits are gated and then checked (findings are appended to the tool result), shell commands and input sent to running
tasks are checked, and the Stop reminder applies. It does not see files written by a shell command, and `agy` lets a
call through when the hook times out or `uv` cannot start.

## Measuring a screenshot

`guard ui` checks the color and composition rules on a screenshot of a running app. It is a command, not a hook.

```
uv run guard ui <screenshot.png> --fokus <x,y,w,h>
```

`--fokus` is the box of the one thing the screen is about, in screenshot pixels, for example from
`getBoundingClientRect` (scale it if the device pixel ratio is not 1). Skip screens without a single focus, such as
lists and settings.

| Measure | Passes when |
|---|---|
| Squint test: the screenshot is shrunk and blurred, leaving large light-dark differences | the strongest contrast is in the focus box, and the box scores at least 1.4 times the strongest area outside it |
| Background: mean chroma (largest minus smallest RGB channel, 0 to 1) outside the focus box | under 0.14 |
| Accent: pixels outside the focus box with saturation above 0.45 and brightness above 0.5 | at most 10% |

Exit code 0 means pass, 1 means fail, 2 means the screenshot or the box could not be read. The blur sizes and the
factor 1.4 were set on the screenshots in `tests/fixtures/ui/`.

Exceptions go in a `[abaikan]` table in `guardrails.toml` at a project root, with the reason in a comment.

## Structure

```
src/guardrails/
├── checks/      pure check functions (no I/O)
├── ui/          screenshot measurements for guard ui (needs Pillow, never loaded by the hooks)
├── report.py    message format
├── cli.py       guard check <path...>, guard ui <screenshot>
├── turn.py      projects changed in one turn, read from the transcript (Stop hook)
├── hooks.py     guard-hook pre/post/stop, called by Claude Code
└── agy.py       the same checks for Antigravity CLI
tests/
tools/
├── install-hooks.py       adds the hook entries to ~/.claude/settings.json
└── install-agy-hooks.py   adds them to ~/.gemini/config/hooks.json, `--remove` undoes it
```

## Install, run, test

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.

```
uv sync
uv run python tools/install-hooks.py   # register the hooks
uv run python tools/install-agy-hooks.py   # the same for agy
uv run guard check <path...>           # run every check on files or folders
uv run pytest
```

## Runs on

- Advan, Windows, with Python 3.13 and uv (`pyproject.toml`).
- `tools/install-hooks.py` adds the hooks to `~/.claude/settings.json`. The checks assume the workspace at
  `~/Coding-Ceria` (`src/guardrails/cli.py`).

## Data and backup

Nothing lives outside git except the gitignored scan reports `docs/audit-*.txt` and `.venv`. Restore with `uv sync`
and `tools/install-hooks.py`. The reports are not synced to another laptop, because `guard check` writes them again.

## Known limitations

- `guard ui` judges light-dark contrast only: two areas of different hue but equal brightness look alike to it.
- Anything within about 7% of the screenshot width of the focus box counts as part of the focus.
- `guard ui` does not check the limit of two focus points on one reading line.
- Finding messages are in Indonesian and assume the workspace layout in the global CLAUDE.md.
- The README section check looks for headings only, not for what is under them.

## Sources and licenses

No code copied. Own license: MIT (see License).

## Status

In progress. Stages 1 to 8 are done: text, layout, plan, approval gate, shell command, Stop checks, and the
screenshot measurements (stage 3).

## License

MIT, see [LICENSE](LICENSE).
