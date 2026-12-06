import tomllib
from fnmatch import fnmatch
from pathlib import Path

ROOT_MARKERS = ("guardrails.toml", "pyproject.toml", "package.json", "README.md", ".git")


def find_root(path: Path) -> Path:
    start = path if path.is_dir() else path.parent
    for d in (start, *start.parents):
        if any((d / m).exists() for m in ROOT_MARKERS):
            return d
    return start


def parse(text: str) -> dict[str, list[str]]:
    """`[abaikan]` berisi `aturan = [glob, ...]`; kunci `"*"` berlaku untuk semua aturan."""
    return tomllib.loads(text).get("abaikan", {})


def load(root: Path) -> dict[str, list[str]]:
    f = root / "guardrails.toml"
    return parse(f.read_text(encoding="utf-8")) if f.exists() else {}


def gitignore_patterns(text: str) -> list[str]:
    """Pola apa adanya, termasuk awalan `!` dan akhiran `/`; baris kosong dan komentar dibuang."""
    lines = (l.strip() for l in text.splitlines())
    return [l for l in lines if l and not l.startswith("#")]


def _pattern_match(pattern: str, path: str, is_dir: bool) -> bool:
    if pattern.endswith("/"):
        if not is_dir:
            return False
        pattern = pattern.rstrip("/")
    if "/" in pattern:
        return fnmatch(path, pattern.lstrip("/"))
    return fnmatch(path.rsplit("/", 1)[-1], pattern)


def gitignore_match(relpath: str, patterns: list[str]) -> bool:
    """Semantik git untuk pola sederhana: pola terakhir yang cocok menang dan `!` membatalkan pengabaian. Folder induk
    dievaluasi lebih dulu; file di folder yang diabaikan tidak bisa dibuka lagi."""
    parts = relpath.split("/")
    for i in range(1, len(parts) + 1):
        path, is_dir = "/".join(parts[:i]), i < len(parts)
        ignored = False
        for p in patterns:
            negate = p.startswith("!")
            if _pattern_match(p[1:] if negate else p, path, is_dir):
                ignored = not negate
        if ignored:
            return True
    return False


def is_skipped(abaikan: dict[str, list[str]], aturan: str, relpath: str) -> bool:
    globs = abaikan.get(aturan, []) + abaikan.get("*", [])
    return any(fnmatch(relpath, g) for g in globs)
