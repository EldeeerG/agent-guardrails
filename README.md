# agent-guardrails

Cek otomatis untuk aturan di `~/.claude/CLAUDE.md`. Cek jalan lewat hook Claude Code setiap kali agen mengedit file,
dan pelanggaran dikembalikan ke agen sebagai pesan yang harus diperbaiki.

Plan: [`Plan/agent-guardrails/01-rencana-awal.md`](../../Plan/agent-guardrails/01-rencana-awal.md)

## Struktur

```
src/guardrails/
├── checks/      fungsi cek murni (command.py: cek perintah shell)
├── report.py    format pesan
├── cli.py       guard check <path...>
├── turn.py      project yang diubah satu giliran, dibaca dari transkrip (untuk hook Stop)
└── hooks.py     guard-hook pre/post/stop, dipanggil Claude Code
tests/
tools/
```

## Install, run, test

```
uv sync
uv run guard check <path...>
uv run pytest
```

## Status

Dalam pengerjaan: Tahap 1 selesai (22 Nov 2026), hook terpasang di `~/.claude/settings.json` lewat
`uv run python tools/install-hooks.py`. Tahap 2 selesai (22 Nov 2026): audit workspace turun dari 468 baris
(`docs/audit-T01-009.txt`) ke 1 (`docs/audit-T02-008.txt`, dash di README bug-hunting yang menunggu task
bug-hunting). Tahap 3 (verifikasi UI terukur) belum direncanakan per task. Tahap 4 (bahasa dokumentasi, plan 02) selesai
(30 Nov 2026): Status README menerima `in progress` / `done`, dan cek `bahasa` memberi peringatan untuk README dan `docs/`
berbahasa Indonesia. Tahap 5 (hook perintah shell, plan 03) selesai (6 Des 2026): perintah Bash dan PowerShell yang
mematikan proses berdasarkan nama program ditolak sebelum jalan. Tahap 6 (project bergit, plan 05) selesai (6 Des 2026).
Tahap 7 (WIP dan Stop hook, dari agent-delegate plan 04) selesai (6 Des 2026): peringatan bila plan induk tanpa kata
status baku atau lebih dari tiga plan induk `aktif`, dan hook `Stop` yang mengingatkan sekali per giliran bila giliran
itu mengubah project yang masih punya task `dikerjakan` dengan Hasil kosong.
