from pathlib import PurePosixPath

import pytest

from guardrails import cli, config, core, report
from guardrails.core import Finding


@pytest.fixture
def fake_check(monkeypatch):
    """Cek palsu: menandai tiap baris berisi BAD di file .txt."""
    monkeypatch.setattr(core, "FILE_CHECKS", [])

    @core.file_check("palsu", lambda p: p.suffix == ".txt")
    def palsu(path, isi):
        return [
            Finding("palsu", path, n, "ada BAD", "hapus BAD")
            for n, line in enumerate(isi.splitlines(), 1)
            if "BAD" in line
        ]


def test_format_and_order():
    fs = [
        Finding("b", "z.md", 1, "pesan", "saran"),
        Finding("a", "a.md", 9, "pesan", "saran", "peringatan"),
        Finding("a", "a.md", 2, "pesan", "saran"),
    ]
    assert report.format(fs) == (
        "a: a.md:2: pesan. saran.\n"
        "a (peringatan): a.md:9: pesan. saran.\n"
        "b: z.md:1: pesan. saran."
    )


def test_has_error_ignores_warnings():
    assert not report.has_error([Finding("a", "x", 1, "p", "s", "peringatan")])
    assert report.has_error([Finding("a", "x", 1, "p", "s")])


def test_registry_selects_by_path(fake_check):
    assert core.run_file_checks("x.txt", "ok\nBAD", lambda a: False)[0].baris == 2
    assert core.run_file_checks("x.md", "BAD", lambda a: False) == []


def test_skip_rules():
    abaikan = config.parse('[abaikan]\npalsu = ["tests/fixtures/*"]\n"*" = ["docs/*"]\n')
    assert config.is_skipped(abaikan, "palsu", "tests/fixtures/a.txt")
    assert config.is_skipped(abaikan, "lain", "docs/a.txt")
    assert not config.is_skipped(abaikan, "lain", "tests/fixtures/a.txt")


def test_cli_exit_codes(fake_check, tmp_path, monkeypatch, capsys):
    (tmp_path / "README.md").write_text("x")
    (tmp_path / "ok.txt").write_text("ok")
    monkeypatch.setattr("sys.argv", ["guard", "check", str(tmp_path)])
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 0

    (tmp_path / "bad.txt").write_text("BAD")
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 1
    assert "palsu: " in capsys.readouterr().out


def test_cli_respects_guardrails_toml_and_gitignore(fake_check, tmp_path):
    (tmp_path / "guardrails.toml").write_text('[abaikan]\npalsu = ["skip/*"]\n')
    (tmp_path / ".gitignore").write_text("build/\n")
    for d in ("skip", "build", ".venv"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "bad.txt").write_text("BAD")
    assert cli.check_paths([tmp_path]) == []


def test_binary_file_skipped(fake_check, tmp_path):
    (tmp_path / "README.md").write_text("x")
    (tmp_path / "b.txt").write_bytes(b"BAD\0\x01")
    assert cli.check_paths([tmp_path]) == []


def test_path_predicate_gets_posix_path(fake_check):
    assert core.FILE_CHECKS[0].berlaku(PurePosixPath("a/b.txt"))


def test_child_project_gitignore_respected_from_parent_scan(fake_check, tmp_path):
    child = tmp_path / "induk" / "anak"
    (child / "data").mkdir(parents=True)
    (child / "README.md").write_text("x")
    (child / ".gitignore").write_text("data/\n")
    (child / "data" / "out.txt").write_text("BAD")
    (child / "src.txt").write_text("BAD")
    found = cli.check_paths([tmp_path / "induk"])
    assert [f.path.rsplit("/", 1)[-1] for f in found] == ["src.txt"]


def test_gitignore_allowlist_with_negation(fake_check, tmp_path):
    (tmp_path / "README.md").write_text("x")
    (tmp_path / ".gitignore").write_text("*\n!*/\n!*.txt\n")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "catatan.txt").write_text("BAD")
    (tmp_path / "sub" / "uji.log").write_text("BAD")
    assert not cli.gitignored(tmp_path / "sub" / "catatan.txt")
    assert cli.gitignored(tmp_path / "sub" / "uji.log")
    assert [f.path.rsplit("/", 1)[-1] for f in cli.check_paths([tmp_path])] == ["catatan.txt"]


def test_gitignore_dir_pattern_does_not_match_file():
    assert config.gitignore_match("build/a.txt", config.gitignore_patterns("build/\n"))
    assert not config.gitignore_match("build", config.gitignore_patterns("build/\n"))


def test_gitignore_negation_cannot_reinclude_file_in_ignored_dir():
    patterns = config.gitignore_patterns("data/\n!data/a.txt\n!*.md\n")
    assert config.gitignore_match("data/a.txt", patterns)
    assert config.gitignore_match("data/b.md", patterns)
    assert not config.gitignore_match("b.md", patterns)


def test_gitignore_pattern_with_slash_is_anchored():
    patterns = config.gitignore_patterns("docs/*.txt\n")
    assert config.gitignore_match("docs/a.txt", patterns)
    assert not config.gitignore_match("src/docs/a.txt", patterns)


def test_gitignored_file_edited_directly_is_skipped(fake_check, tmp_path):
    (tmp_path / "README.md").write_text("x")
    (tmp_path / ".gitignore").write_text("data/\n")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "out.txt").write_text("BAD")
    assert cli.check_paths([tmp_path / "data" / "out.txt"]) == []
