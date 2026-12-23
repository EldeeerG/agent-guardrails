import argparse
import functools
import sys
from pathlib import Path

import guardrails.checks  # noqa: F401  (mendaftarkan cek)
from guardrails import config, report
from guardrails.checks import plans, structure
from guardrails.core import Finding, run_file_checks

SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}
WORKSPACE = Path.home() / "Coding-Ceria"


def read_text(path: Path) -> str | None:
    data = path.read_bytes()
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def walk(path: Path):
    """Semua file di bawah `path`, tanpa folder di SKIP_DIRS."""
    for f in sorted(path.rglob("*")):
        if f.is_file() and not SKIP_DIRS.intersection(f.relative_to(path).parts):
            yield f


def iter_files(path: Path):
    if path.is_file():
        yield path
    else:
        yield from walk(path)


@functools.cache
def dir_patterns(d: Path) -> tuple[str, ...]:
    gi = d / ".gitignore"
    return tuple(config.gitignore_patterns(gi.read_text(encoding="utf-8"))) if gi.is_file() else ()


def gitignored(f: Path) -> bool:
    """Cocokkan `f` dengan `.gitignore` setiap folder dari folder `f` naik sampai root project-nya."""
    root = config.find_root(f)
    for d in (f.parent, *f.parent.parents):
        patterns = dir_patterns(d)
        if patterns and config.gitignore_match(f.relative_to(d).as_posix(), list(patterns)):
            return True
        if d == root:
            return False
    return False


def check_file(path: Path) -> list[Finding]:
    text = read_text(path)
    if text is None:
        return []
    root = config.find_root(path)
    abaikan = config.load(root)
    rel = path.relative_to(root).as_posix()
    return run_file_checks(path.as_posix(), text, lambda aturan: config.is_skipped(abaikan, aturan, rel))


def layout_snapshot(ws: Path) -> structure.Layout:
    def names(d: Path, dirs: bool) -> list[str]:
        return sorted(e.name for e in d.iterdir() if e.is_dir() == dirs) if d.is_dir() else []

    plan, proj = ws / "Project" / "Plan", ws / "Project" / "Project"
    return structure.Layout(ws.as_posix(), names(ws, False), names(plan, False), names(plan, True), names(proj, True),
                            names(ws / "Project", True))


def is_legacy(path: Path, ws: Path) -> bool:
    return any(path == d or d in path.parents for d in (ws / "Project" / n for n in structure.LEGACY_FOLDERS))


def project_snapshot(d: Path) -> dict[str, str | None]:
    files = {}
    for f in walk(d):
        rel = f.relative_to(d).as_posix()
        files[rel] = f.read_text(encoding="utf-8") if rel in ("README.md", ".gitignore") else None
    git = d / ".git"
    if git.is_dir() and (git / "config").is_file():
        files[".git/config"] = (git / "config").read_text(encoding="utf-8")
    elif git.is_file():
        files[".git"] = None
    return files


def tree_findings(paths: list[Path], ws: Path = WORKSPACE) -> list[Finding]:
    """Cek struktur untuk path di dalam workspace: layout sekali, lalu tiap project yang tersentuh."""
    projects_dir = ws / "Project" / "Project"
    inside = [p for p in paths if p == ws or ws in p.parents]
    if not inside:
        return []
    projects = set()
    for p in inside:
        if p == projects_dir or p in projects_dir.parents:
            projects |= {d for d in projects_dir.iterdir() if d.is_dir()}
        elif projects_dir in p.parents:
            projects.add(projects_dir / p.relative_to(projects_dir).parts[0])
    out = structure.check_layout(layout_snapshot(ws))
    for d in sorted(projects):
        files, abaikan = project_snapshot(d), config.load(d)
        skipped = {rel for rel in files if config.is_skipped(abaikan, "struktur", rel)}
        out += structure.check_project(d.as_posix(), files, skipped)
    return out + plan_findings(inside, ws)


def stage_dirs(p: Path) -> set[Path]:
    """Folder tahap (`Plan/<p>/tasks/<tahap>/`) yang berada di bawah `p` atau berisi `p`."""
    if p.is_file():
        p = p.parent
    if p.parent.name == "tasks":
        return {p}
    return {d for d in p.rglob("*") if d.is_dir() and d.parent.name == "tasks"}


def plan_findings(paths: list[Path], ws: Path) -> list[Finding]:
    plan_dir = ws / "Project" / "Plan"
    templates = {}
    for name in plans.TEMPLATE_NAMES.values():
        f = plan_dir / name
        if f.exists():
            text = f.read_text(encoding="utf-8")
            templates[plans.language(text)] = text
    if not templates:
        return []
    stages = set()
    for p in paths:
        if p == plan_dir or plan_dir in p.parents:
            stages |= stage_dirs(p)
        elif p in plan_dir.parents:
            stages |= stage_dirs(plan_dir)
    out = []
    for d in sorted(stages):
        statuses = {}
        for f in sorted(d.glob("*.md")):
            if f.name == "_index.md":
                continue
            text = f.read_text(encoding="utf-8")
            statuses[f.name] = plans.table(text).get("Status", "")
            out += plans.check_task(f.as_posix(), text, templates)
        index = d / "_index.md"
        if index.exists():
            out += plans.check_index(index.as_posix(), index.read_text(encoding="utf-8"), statuses)
        else:
            out.append(Finding("plan", d.as_posix(), 0, "folder tahap tanpa _index.md",
                               "Buat _index.md berisi ID, judul, dependensi, dan status tiap task"))
    masters = sorted(plan_dir.glob("*/[0-9][0-9]-*.md"))
    if any(f == p or p in f.parents for f in masters for p in paths):
        out += plans.wip_findings({f.as_posix(): plans.plan_status_word(f.read_text(encoding="utf-8"))
                                   for f in masters})
    return out + retired_findings(paths, plan_dir)


def retired_findings(paths: list[Path], plan_dir: Path) -> list[Finding]:
    """Open tasks in the retired projects that `paths` touch."""
    out = []
    for d in sorted(p for p in plan_dir.iterdir() if p.is_dir()):
        if not any(d == p or d in p.parents or p in d.parents for p in paths):
            continue
        words = [plans.plan_status_word(f.read_text(encoding="utf-8")) for f in d.glob("[0-9][0-9]-*.md")]
        if plans.is_retired(words):
            found = (plans.retired_finding(f.as_posix(), d.name, f.read_text(encoding="utf-8"))
                     for f in sorted(d.glob("tasks/*/T*.md")))
            out += [f for f in found if f]
    return out


def check_paths(paths: list[Path], ws: Path = WORKSPACE) -> list[Finding]:
    paths = [p.resolve() for p in paths if not is_legacy(p.resolve(), ws)]
    files = [f for p in paths for f in iter_files(p) if not is_legacy(f, ws) and not gitignored(f)]
    return [finding for f in files for finding in check_file(f)] + tree_findings(paths, ws)


def focus_box(text: str) -> tuple[int, int, int, int]:
    """`x,y,w,h`; fractions are rounded, as getBoundingClientRect returns them."""
    try:
        x, y, w, h = (float(n) for n in text.split(","))
        return round(x), round(y), round(w), round(h)
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError(f"expected x,y,w,h, got {text!r}") from None


def ui(screenshot: Path, box: tuple[int, int, int, int]) -> int:
    from PIL import Image  # imported here so the hooks do not pay for Pillow

    from guardrails.ui import measure

    try:
        with Image.open(screenshot) as image:
            r = measure.measure(image, box)
    except (OSError, ValueError) as e:
        print(f"guard ui: {e}", file=sys.stderr)
        return 2
    print(f"squint: peak {'inside' if r.peak_in_focus else 'outside'} the focus box, ratio {r.ratio:.2f} "
          f"(min {measure.MIN_RATIO})")
    print(f"background saturation: {r.background_saturation:.2f} (under {measure.MAX_BACKGROUND_SATURATION})")
    print(f"accent outside focus: {r.accent_percent:.1f}% (max {measure.MAX_ACCENT_PERCENT}%)")
    for failure in r.failures:
        print(f"- {failure}")
    print("PASS" if r.passed else "FAIL")
    return 0 if r.passed else 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="guard")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").add_argument("paths", nargs="+", type=Path)
    ui_parser = sub.add_parser("ui", help="measure a screenshot: squint test, 60-30-10")
    ui_parser.add_argument("screenshot", type=Path)
    ui_parser.add_argument("--fokus", required=True, type=focus_box, metavar="x,y,w,h",
                           help="the screen's focus target, in screenshot pixels")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.cmd == "ui":
        sys.exit(ui(args.screenshot, args.fokus))
    findings = check_paths(args.paths)
    if findings:
        print(report.format(findings))
    sys.exit(1 if report.has_error(findings) else 0)
