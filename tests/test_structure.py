from guardrails import cli
from guardrails.checks.structure import Layout, check_layout, check_project, check_readme_status

GITHUB_CONFIG = '[core]\n\tbare = false\n[remote "origin"]\n\turl = https://github.com/EldeeerG/p.git\n'
GOOD_README = "# x\n\n## Status\n\nDalam pengerjaan: tahap 1.\n"


def msgs(findings):
    return sorted(f.pesan for f in findings)


def test_layout_clean():
    w = Layout("ws", ["CLAUDE.md"], ["_template-task.md"], ["a-b", "kantor"], ["a-b"])
    assert check_layout(w) == []


def test_layout_violations():
    w = Layout("ws", ["notes.txt"], ["draft.md"], ["Bad_Name", "Green Pink"], ["Bad_Name", "tanpa-plan"])
    assert msgs(check_layout(w)) == [
        "file lepas di Project/Plan/",
        "file lepas di root workspace",
        "nama project bukan kebab-case",
        "nama project bukan kebab-case",
        "project tanpa folder plan dengan nama sama",
    ]


def test_project_clean():
    files = {"README.md": GOOD_README, ".gitignore": ".env\n", ".env": None, ".env.example": None,
             "pyproject.toml": None, "src/a.py": None, ".git/config": GITHUB_CONFIG}
    assert check_project("p", files) == []


def test_project_violations():
    files = {".env": None, "tools/x.py": None, ".git/config": GITHUB_CONFIG}
    assert msgs(check_project("p", files)) == [
        ".env tidak di-gitignore",
        "ada .env tanpa .env.example",
        "ada file Python tanpa pyproject.toml",
        "tidak ada .gitignore",
        "tidak ada README.md",
    ]


def test_agent_local_settings_must_be_ignored():
    base = {"README.md": GOOD_README, ".git/config": GITHUB_CONFIG,
            ".claude/settings.local.json": None, "CLAUDE.local.md": None}
    assert msgs(check_project("p", {**base, ".gitignore": "data/\n"})) == [
        ".claude/settings.local.json tidak di-gitignore",
        "CLAUDE.local.md tidak di-gitignore",
    ]
    assert check_project("p", {**base, ".gitignore": ".claude/\nCLAUDE.local.md\n"}) == []
    assert check_project("p", {**base, ".gitignore": "settings.local.json\n*.local.md\n"}) == []


def test_readme_status():
    assert check_readme_status("r", GOOD_README) == []
    assert check_readme_status("r", "## Status\n\nskeleton\n") == []
    assert check_readme_status("r", "## Status\n\nTahap 1 selesai, tahap 2 berjalan.\n")[0].baris == 1
    assert msgs(check_readme_status("r", "# x\n")) == ["README tanpa bagian Status"]


def test_readme_status_english():
    assert check_readme_status("r", "## Status\n\nIn progress. Stage 1 done.\n") == []
    assert check_readme_status("r", "## Status\n\nDone.\n") == []
    assert check_readme_status("r", "## Status\n\nWIP\n")[0].baris == 1


def test_tree_findings_scope(tmp_path):
    ws = tmp_path / "ws"
    (ws / "Project" / "Plan" / "ok").mkdir(parents=True)
    (ws / "Project" / "Project" / "ok").mkdir(parents=True)
    (ws / "Project" / "Project" / "rusak").mkdir()
    ok = ws / "Project" / "Project" / "ok"
    (ok / "README.md").write_text(GOOD_README)
    (ok / ".gitignore").write_text("")
    (ok / ".git").mkdir()
    (ok / ".git" / "config").write_text(GITHUB_CONFIG)

    one = cli.tree_findings([ok / "README.md"], ws)
    assert msgs(one) == ["project tanpa folder plan dengan nama sama"]  # layout tetap dicek, project rusak tidak
    everything = cli.tree_findings([ws], ws)
    assert "tidak ada README.md" in msgs(everything)
    assert cli.tree_findings([tmp_path / "luar"], ws) == []


def test_new_top_level_folder_flagged_legacy_not():
    w = Layout("ws", [], [], [], [], ["Plan", "Project", "Bot", "baru"])
    assert [(f.path, f.pesan) for f in check_layout(w)] == [("ws/Project/baru", "folder di luar Plan/ dan Project/")]


def test_legacy_folders_skipped(tmp_path):
    ws = tmp_path / "ws"
    for d in ("Project/Plan", "Project/Project", "Project/Bot/x"):
        (ws / d).mkdir(parents=True)
    bad = ws / "Project" / "Bot" / "x" / "app.py"
    bad.write_text("print('" + chr(0x2728) + "')\n", encoding="utf-8")
    assert cli.check_paths([bad], ws) == []
    assert cli.check_paths([ws / "Project"], ws) == []


def test_project_git_and_github():
    base = {"README.md": GOOD_README, ".gitignore": ""}
    assert check_project("p", {**base, ".git/config": GITHUB_CONFIG}) == []
    assert check_project("p", {**base, ".git": None}) == []
    no_git = check_project("p", base)
    assert msgs(no_git) == ["project tanpa git"] and no_git[0].tingkat == "peringatan"
    other_host = GITHUB_CONFIG.replace("github.com", "gitlab.com")
    assert msgs(check_project("p", {**base, ".git/config": other_host})) == ["project tanpa remote GitHub"]
    assert msgs(check_project("p", {**base, ".git/config": "[core]\n\tbare = false\n"})) == ["project tanpa remote GitHub"]


def test_both_task_templates_allowed_in_plan_root():
    w = Layout("ws", ["CLAUDE.md"], ["_template-task.md", "_template-task-id.md"], ["a-b"], ["a-b"])
    assert check_layout(w) == []
