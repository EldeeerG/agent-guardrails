import re

from guardrails.core import Finding, file_check

# Karakter yang tampil sebagai emoji secara default (Emoji_Presentation), ditambah U+FE0F yang mengubah
# simbol biasa seperti tanda centang atau hati menjadi emoji.
_EMOJI_RANGES = [
    (0x1F000, 0x1FAFF), (0x231A, 0x231B), (0x23E9, 0x23EC), (0x23F0, 0x23F0), (0x23F3, 0x23F3),
    (0x25FD, 0x25FE), (0x2614, 0x2615), (0x2648, 0x2653), (0x267F, 0x267F), (0x2693, 0x2693),
    (0x26A1, 0x26A1), (0x26AA, 0x26AB), (0x26BD, 0x26BE), (0x26C4, 0x26C5), (0x26CE, 0x26CE),
    (0x26D4, 0x26D4), (0x26EA, 0x26EA), (0x26F2, 0x26F3), (0x26F5, 0x26F5), (0x26FA, 0x26FA),
    (0x26FD, 0x26FD), (0x2705, 0x2705), (0x270A, 0x270B), (0x2728, 0x2728), (0x274C, 0x274C),
    (0x274E, 0x274E), (0x2753, 0x2755), (0x2757, 0x2757), (0x2795, 0x2797), (0x27B0, 0x27B0),
    (0x27BF, 0x27BF), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50), (0x2B55, 0x2B55), (0xFE0F, 0xFE0F),
]
EMOJI = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in _EMOJI_RANGES) + "]")

DASH = re.compile("[" + chr(0x2014) + chr(0x2013) + "]| -- ")

# humanizer §12, tanpa kata yang oleh skill itu dibatasi ke arti kiasan atau kelas kata tertentu
# (gate, highlight, key, landscape, robust, tapestry, underscore): regex tidak bisa membedakannya.
AI_WORDS = re.compile(
    r"\b(actually|additionally|align(?:s|ed|ing)? with|bolstered|crucial|deep dives?|delv(?:e|es|ed|ing)"
    r"|enduring|enhanc(?:e|es|ed|ing|ement)|garner(?:s|ed|ing)?|interplay|intricate|intricac(?:y|ies)"
    r"|meticulous(?:ly)?|pivotal|quietly|showcas(?:e|es|ed|ing)|testament|valuable|vibrant)\b",
    re.IGNORECASE,
)

# Kata fungsi bahasa Indonesia untuk cek bahasa dokumentasi (plan 02). Ambang dari pengukuran T04-002: dokumen
# berbahasa Indonesia di workspace 6,6% sampai 14,3%, dokumen berbahasa Inggris 0%.
ID_FUNCTION_WORDS = {"yang", "dan", "untuk", "dengan", "tidak", "ini", "itu", "dari", "pada", "adalah", "atau", "juga",
                     "sudah", "akan", "bisa"}
ID_MIN_WORDS = 40
ID_MIN_RATIO = 0.04
WORD = re.compile(r"[a-z]+")

FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`]*`")
URL = re.compile(r"https?://\S+|<[^>\s]+://[^>]*>")


def is_markdown(path) -> bool:
    return path.suffix.lower() in {".md", ".markdown"}


def prose_lines(isi: str) -> list[tuple[int, str]]:
    """Baris prosa Markdown dengan blok kode, inline code, dan URL dibuang."""
    out, in_fence = [], False
    for n, line in enumerate(isi.splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((n, URL.sub("", INLINE_CODE.sub("", line))))
    return out


@file_check("emoji", lambda path: True)
def emoji(path: str, isi: str) -> list[Finding]:
    return [
        Finding("emoji", path, n, f"emoji {m.group()!r}",
                "Hapus emoji; pakai label teks atau ikon dari set ikon project")
        for n, line in enumerate(isi.splitlines(), 1)
        for m in [EMOJI.search(line)]
        if m
    ]


@file_check("dash", is_markdown)
def dash(path: str, isi: str) -> list[Finding]:
    return [
        Finding("dash", path, n, f"dash {m.group().strip()!r} di prosa",
                "Ganti dengan titik, koma, titik dua, atau kurung")
        for n, line in prose_lines(isi)
        for m in [DASH.search(line)]
        if m
    ]


def is_project_doc(path) -> bool:
    """README.md di root project, atau .md di docs/, untuk project di Project/Project/<p>/."""
    parts = path.parts
    for i in range(len(parts) - 3):
        if parts[i] == "Project" and parts[i + 1] == "Project":
            rest = parts[i + 3:]
            return rest == ("README.md",) or (rest[0] == "docs" and is_markdown(path))
    return False


@file_check("bahasa", is_project_doc)
def doc_language(path: str, isi: str) -> list[Finding]:
    words = [w for _, line in prose_lines(isi) for w in WORD.findall(line.lower())]
    hits = sum(w in ID_FUNCTION_WORDS for w in words)
    if len(words) < ID_MIN_WORDS or hits / len(words) < ID_MIN_RATIO:
        return []
    return [Finding("bahasa", path, 0, "dokumentasi project berbahasa Indonesia",
                    "Tulis README dan docs/ dalam bahasa Inggris (aturan 30 Nov 2026); plan tetap bahasa Indonesia",
                    "peringatan")]


@file_check("kata-ai", is_markdown)
def ai_words(path: str, isi: str) -> list[Finding]:
    return [
        Finding("kata-ai", path, n, f"kata {m.group()!r} termasuk kata AI yang terlalu sering dipakai",
                "Pakai kata yang lebih spesifik, atau hapus", "peringatan")
        for n, line in prose_lines(isi)
        for m in AI_WORDS.finditer(line)
    ]
