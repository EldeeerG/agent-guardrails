import re
from dataclasses import dataclass

from guardrails.config import gitignore_match, gitignore_patterns
from guardrails.core import Finding

KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LEGACY_NAMES = {"Green Pink"}  # CLAUDE.md: folder lama ber-spasi dibiarkan
# Folder lama di Coding-Ceria/Project/ di luar Plan/ dan Project/ (agent-guardrails T02-003): dilewati semua cek.
LEGACY_FOLDERS = {"BI", "Bot", "KRPA", "MyInvestment", "PRW", "SC", "google trends analytics"}
# Bagian README yang ditambahkan user 21 Dec 2026 (agent-delegate T24-001), dengan isi yang diharapkan.
README_SECTIONS = {
    "Runs on": "mesin tempat project jalan, hardware minimum, file model atau data yang dibutuhkan",
    "Data and backup": "data di luar git, lokasinya, dan cara memulihkannya",
    "Known limitations": "batas yang sudah diketahui",
    "Sources and licenses": "kredit dan lisensi untuk kode yang disalin atau diadaptasi, atau none",
}
# Isi Project/Plan/ yang bukan folder project: template, file repo, memori, dan brief handoff (agent-delegate T25-001), audit bulanan (agent-delegate T00-034).
PLAN_FILES = {"_template-task.md", "_template-task-id.md", ".gitignore"}
PLAN_DIRS = {".git", "_audit", "_memory", "_handoff"}
STATUS_VALUES = ("skeleton", "dalam pengerjaan", "selesai", "in progress", "done")
STATUS_LIST = "skeleton / dalam pengerjaan / selesai (atau in progress / done)"
GITHUB_ORIGIN = re.compile(r'\[remote "origin"\][^\[]*\burl\s*=\s*\S*github\.com')


@dataclass(frozen=True)
class Layout:
    """Isi folder yang diatur CLAUDE.md, sebagai nama: `root/`, `Project/`, `Project/Plan/`, `Project/Project/`."""

    root: str
    root_files: list[str]
    plan_files: list[str]
    plan_dirs: list[str]
    project_dirs: list[str]
    top_dirs: list[str] = ()


def check_layout(w: Layout) -> list[Finding]:
    out = []
    for name in w.top_dirs:
        if name not in {"Plan", "Project"} | LEGACY_FOLDERS:
            out.append(Finding("layout", f"{w.root}/Project/{name}", 0, "folder di luar Plan/ dan Project/",
                               "Pindahkan kode ke Project/Project/<nama-project>/ dan plan ke Project/Plan/<nama-project>/"))
    for name in w.root_files:
        if name not in {"AGENTS.md", "CLAUDE.md", ".stignore"}:
            out.append(Finding("layout", f"{w.root}/{name}", 0, "file lepas di root workspace",
                               "Pindahkan ke folder project di Project/Project/<nama-project>/"))
    for name in w.plan_files:
        if name not in PLAN_FILES:
            out.append(Finding("layout", f"{w.root}/Project/Plan/{name}", 0, "file lepas di Project/Plan/",
                               "Pindahkan ke Project/Plan/<nama-project>/"))
    for parent, names in (("Plan", [n for n in w.plan_dirs if n not in PLAN_DIRS]), ("Project", w.project_dirs)):
        for name in names:
            if not KEBAB.match(name) and name not in LEGACY_NAMES:
                out.append(Finding("layout", f"{w.root}/Project/{parent}/{name}", 0,
                                   "nama project bukan kebab-case",
                                   "Ganti nama dengan huruf kecil, angka, dan tanda hubung, sama di Plan/ dan Project/"))
    for name in w.project_dirs:
        if name not in w.plan_dirs:
            out.append(Finding("layout", f"{w.root}/Project/Project/{name}", 0,
                               "project tanpa folder plan dengan nama sama",
                               f"Buat Project/Plan/{name}/ berisi plan induk"))
    return out


def check_project(path: str, files: dict[str, str | None], skipped: set[str] = frozenset()) -> list[Finding]:
    """`files`: path relatif (posix) semua file project; isi hanya untuk README.md, .gitignore, dan .git/config.
    `.git` dengan nilai None berarti `.git` berupa file (worktree). `skipped`: file yang `[abaikan]` lewati untuk
    `struktur`; tidak ikut dihitung sebagai file Python (misalnya salinan skill pihak ketiga)."""
    out = []
    readme = files.get("README.md")
    if readme is None:
        out.append(Finding("struktur", path, 0, "tidak ada README.md",
                           "Buat README berisi tujuan, link plan, struktur, cara install/run/test, "
                           f"{', '.join(README_SECTIONS)}, dan Status"))
    else:
        out += check_readme_status(f"{path}/README.md", readme) + check_readme_sections(f"{path}/README.md", readme)
    gitignore = files.get(".gitignore")
    if gitignore is None:
        out.append(Finding("struktur", path, 0, "tidak ada .gitignore",
                           "Buat .gitignore; data runtime dan rahasia harus di-gitignore"))
    if ".env" in files:
        if not gitignore_match(".env", gitignore_patterns(gitignore or "")):
            out.append(Finding("struktur", f"{path}/.env", 0, ".env tidak di-gitignore", "Tambahkan .env ke .gitignore"))
        if ".env.example" not in files:
            out.append(Finding("struktur", path, 0, "ada .env tanpa .env.example",
                               "Buat .env.example berisi nama variabel tanpa nilai rahasia"))
    # Per-user agent settings: "Don't ask again" stores whole commands here, secrets included.
    for local in (".claude/settings.local.json", "CLAUDE.local.md"):
        if local in files and not gitignore_match(local, gitignore_patterns(gitignore or "")):
            out.append(Finding("struktur", f"{path}/{local}", 0, f"{local} tidak di-gitignore",
                               f"Tambahkan {local} ke .gitignore"))
    if any(f.endswith(".py") for f in files.keys() - skipped) and "pyproject.toml" not in files:
        out.append(Finding("struktur", path, 0, "ada file Python tanpa pyproject.toml",
                           "Pakai uv: jalankan uv init dan kelola dependensi di pyproject.toml"))
    return out + check_git(path, files)


def check_git(path: str, files: dict[str, str | None]) -> list[Finding]:
    """Plan 05: setiap project punya git dengan remote origin di GitHub. Worktree (`.git` berupa file) dilewati."""
    if ".git" in files:
        return []
    saran = "Buat repo GitHub privat lewat task di plan project ini (plan agent-guardrails 05)"
    if ".git/config" not in files:
        return [Finding("struktur", path, 0, "project tanpa git", saran, "peringatan")]
    if not GITHUB_ORIGIN.search(files[".git/config"] or ""):
        return [Finding("struktur", path, 0, "project tanpa remote GitHub", saran, "peringatan")]
    return []


def check_readme_sections(path: str, readme: str) -> list[Finding]:
    """Bagian baseline README (agent-delegate T24-001): heading level apa pun, huruf besar kecil diabaikan."""
    have = {m.group(1).strip().lower() for m in re.finditer(r"^#+\s*(.+?)\s*$", readme, re.M)}
    return [Finding("struktur", path, 0, f"README tanpa bagian {name}", f"Tambahkan heading {name}: {hint}")
            for name, hint in README_SECTIONS.items() if name.lower() not in have]


def check_readme_status(path: str, readme: str) -> list[Finding]:
    lines = readme.splitlines()
    for n, line in enumerate(lines, 1):
        if re.match(r"^#+\s*status\s*$", line, re.IGNORECASE):
            value = next((l.strip() for l in lines[n:] if l.strip()), "")
            if value.lower().startswith(STATUS_VALUES):
                return []
            return [Finding("struktur", path, n, f"bagian Status tidak diawali {STATUS_LIST}",
                            "Awali baris pertama bagian Status dengan salah satu nilai itu, lalu rinciannya")]
    return [Finding("struktur", path, 0, "README tanpa bagian Status",
                    f"Tambahkan heading Status berisi {STATUS_LIST}")]
