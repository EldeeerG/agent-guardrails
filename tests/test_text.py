from pathlib import Path

from guardrails.checks import text

FIX = Path(__file__).parent / "fixtures" / "text"


def run(check, name):
    return check(name, (FIX / name).read_text(encoding="utf-8"))


def lines(findings):
    return [f.baris for f in findings]


def test_clean_file_passes():
    for check in (text.emoji, text.dash, text.ai_words):
        assert run(check, "bersih.md") == []


def test_emoji_found_including_variation_selector():
    assert lines(run(text.emoji, "slop.md")) == [1, 7]


def test_dashes_found():
    assert lines(run(text.dash, "slop.md")) == [3, 4, 5]


def test_ai_words_are_warnings():
    fs = run(text.ai_words, "slop.md")
    assert [f.pesan.split("'")[1] for f in fs] == ["delve", "crucial", "vibrant"]
    assert {f.tingkat for f in fs} == {"peringatan"}


def test_code_and_urls_are_not_prose():
    assert run(text.dash, "kode.md") == []


def test_ai_words_whole_word_only():
    assert text.ai_words("a.md", "factual cruciality enhancer") == []


ID_TEXT = ("Project ini membuat cek otomatis untuk aturan workspace. Cek jalan setiap kali agen mengedit file, "
           "dan pelanggaran dikembalikan ke agen sebagai pesan yang harus diperbaiki. Hasilnya disimpan di folder "
           "data yang tidak ikut repo, dan bisa dibaca ulang dari sesi lain. Ini juga berlaku untuk plan yang sudah "
           "selesai, karena aturan itu tidak berubah.\n")
EN_TEXT = ("This project adds automatic checks for workspace rules. A check runs every time the agent edits a file, "
           "and violations go back to the agent as messages it has to fix. Results are stored in a data folder that "
           "is not part of the repo, and can be read again from another session. The same holds for finished "
           "plans, because the rules do not change.\n")


def test_doc_language_applies_to_project_docs_only():
    from pathlib import PurePosixPath as P
    assert text.is_project_doc(P("/w/Project/Project/demo/README.md"))
    assert text.is_project_doc(P("/w/Project/Project/demo/docs/guide/setup.md"))
    assert not text.is_project_doc(P("/w/Project/Project/demo/src/README.md"))
    assert not text.is_project_doc(P("/w/Project/Plan/demo/01-rencana.md"))
    assert not text.is_project_doc(P("/w/Project/Project/demo/docs/diagram.svg"))


def test_doc_language_warns_on_indonesian():
    fs = text.doc_language("README.md", ID_TEXT)
    assert [f.tingkat for f in fs] == ["peringatan"]


def test_doc_language_passes_english_and_code_blocks():
    assert text.doc_language("README.md", EN_TEXT) == []
    assert text.doc_language("README.md", EN_TEXT + "\n```markdown\n" + ID_TEXT + "```\n") == []


def test_doc_language_skips_short_files():
    assert text.doc_language("README.md", "Status: dalam pengerjaan, dan ini belum selesai.\n") == []
