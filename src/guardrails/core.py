from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class Finding:
    aturan: str
    path: str
    baris: int
    pesan: str
    saran: str
    tingkat: str = "error"


@dataclass(frozen=True)
class FileCheck:
    """Cek satu file: `fungsi(path, isi)`. `berlaku(path)` memilih file yang dicek."""

    nama: str
    fungsi: Callable[[str, str], list[Finding]]
    berlaku: Callable[[PurePosixPath], bool]


FILE_CHECKS: list[FileCheck] = []


def file_check(nama: str, berlaku: Callable[[PurePosixPath], bool]):
    def daftar(fungsi):
        FILE_CHECKS.append(FileCheck(nama, fungsi, berlaku))
        return fungsi

    return daftar


def run_file_checks(path: str, isi: str, dilewati: Callable[[str], bool]) -> list[Finding]:
    p = PurePosixPath(path)
    findings = []
    for check in FILE_CHECKS:
        if check.berlaku(p) and not dilewati(check.nama):
            findings += check.fungsi(path, isi)
    return findings
