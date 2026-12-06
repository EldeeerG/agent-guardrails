import re

from guardrails.core import Finding

TASK_ID = re.compile(r"^T\d{2}-\d{3}$")
TASK_NAME = re.compile(r"^T\d{2}-\d{3}-[a-z0-9]+(-[a-z0-9]+)*\.md$")
STATUS_VALUES = ("belum", "dikerjakan", "selesai", "dibatalkan")
ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$")
STATUS = re.compile(r"^(\S+)(?: \(.+\))?$")
MASTER_STATUS_VALUES = ("aktif", "ditunda", "selesai", "digantikan")
MASTER_STATUS = re.compile(r"^>?\s*Status:\s*\**(\w+)", re.M)
WIP_LIMIT = 3


def base_status(value: str) -> str:
    """`dikerjakan (menunggu review user)` -> `dikerjakan`. Nilai tanpa bentuk itu dikembalikan apa adanya."""
    m = STATUS.match(value)
    return m.group(1) if m else value


def headings(text: str) -> list[tuple[int, str]]:
    return [(n, l[3:].strip()) for n, l in enumerate(text.splitlines(), 1) if l.startswith("## ")]


def table(text: str) -> dict[str, str]:
    """Baris tabel dua kolom di atas heading pertama, sebagai {kunci: nilai}."""
    out = {}
    for line in text.split("\n## ")[0].splitlines():
        m = ROW.match(line)
        if m and not set(m.group(1)) <= {"-"} and m.group(1) != "Item":
            out[m.group(1)] = m.group(2)
    return out


def section(text: str, name: str) -> str:
    parts = re.split(r"^## ", text, flags=re.M)
    return next((p.split("\n", 1)[1].strip() if "\n" in p else "" for p in parts if p.split("\n")[0].strip() == name), "")


def check_task(path: str, isi: str, template: str) -> list[Finding]:
    out = []
    name = path.rsplit("/", 1)[-1]
    if not TASK_NAME.match(name):
        out.append(Finding("plan", path, 0, "nama file task tidak sesuai pola",
                           "Pakai T<NN>-<NNN>-<slug>.md, slug kebab-case"))
    missing_keys = [k for k in table(template) if k not in table(isi)]
    if missing_keys:
        out.append(Finding("plan", path, 0, f"tabel task tanpa baris {', '.join(missing_keys)}",
                           "Salin tabel dari _template-task.md"))
    want = [h for _, h in headings(template)]
    have = [h for _, h in headings(isi)]
    missing = [h for h in want if h not in have]
    if missing:
        out.append(Finding("plan", path, 0, f"bagian {', '.join(missing)} tidak ada",
                           "Ikuti urutan bagian di _template-task.md"))
    elif [h for h in have if h in want] != want:
        out.append(Finding("plan", path, 0, "urutan bagian berbeda dari template",
                           f"Urutkan: {', '.join(want)}"))
    status = table(isi).get("Status", "")
    if status and base_status(status) not in STATUS_VALUES:
        out.append(Finding("plan", path, 0, f"status {status!r} tidak dikenal",
                           f"Pakai salah satu: {' / '.join(STATUS_VALUES)}, boleh diikuti (catatan)"))
    if base_status(status) == "selesai" and "Hasil" in have and not section(isi, "Hasil"):
        out.append(Finding("plan", path, 0, "task selesai tapi bagian Hasil kosong",
                           "Isi Hasil: apa yang dikerjakan, hasil verifikasi, penyimpangan dan alasannya"))
    return out


def check_index(path: str, index: str, statuses: dict[str, str]) -> list[Finding]:
    """`statuses`: nama file task di folder tahap -> nilai Status di file itu."""
    out, listed = [], set()
    for n, line in enumerate(index.splitlines(), 1):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        task_id = next((c for c in cells if TASK_ID.match(c)), None)  # sel ID pertama; dependensi datang sesudahnya
        if not line.lstrip().startswith("|") or not task_id:
            continue
        link = re.search(r"\]\(([^)]+\.md)\)", line)
        target = link.group(1) if link else next((s for s in statuses if s.startswith(task_id + "-")), task_id)
        listed.add(target)
        status = cells[-1]
        if target not in statuses:
            out.append(Finding("plan", path, n, f"menunjuk {target} yang tidak ada", "Perbaiki link atau hapus barisnya"))
        elif base_status(status) != base_status(statuses[target]):
            out.append(Finding("plan", path, n, f"status {target} di indeks {status!r}, di file {statuses[target]!r}",
                               "Samakan status di _index.md dengan file task"))
    for name in sorted(set(statuses) - listed):
        out.append(Finding("plan", path, 0, f"{name} tidak tercantum di indeks", "Tambahkan barisnya ke _index.md"))
    return out


def plan_status_word(text: str) -> str | None:
    """Kata baku di baris `Status:` pertama plan induk, atau None bila tidak ada."""
    m = MASTER_STATUS.search(text)
    return m.group(1) if m and m.group(1) in MASTER_STATUS_VALUES else None


def wip_findings(statuses: dict[str, str | None]) -> list[Finding]:
    """`statuses`: path plan induk -> hasil `plan_status_word`. Semua temuan berupa peringatan."""
    out = [Finding("plan", path, 0, "plan induk tanpa kata status baku",
                   f"Awali baris Status dengan salah satu: {' / '.join(MASTER_STATUS_VALUES)}", "peringatan")
           for path, word in statuses.items() if word is None]
    active = sorted(path for path, word in statuses.items() if word == "aktif")
    if len(active) > WIP_LIMIT:
        out += [Finding("plan", path, 0, f"{len(active)} plan induk aktif, batas {WIP_LIMIT}",
                        "Ubah plan yang tidak sedang dikerjakan jadi ditunda", "peringatan") for path in active]
    return out


def open_task_ids(texts: dict[str, str]) -> list[str]:
    """`texts`: nama file task -> isi. ID task berstatus dikerjakan dengan bagian Hasil kosong."""
    return sorted(name[:7] for name, text in texts.items()
                  if base_status(table(text).get("Status", "")) == "dikerjakan" and not section(text, "Hasil"))
