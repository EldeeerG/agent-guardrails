from guardrails.checks.plans import IN_PROGRESS


def decide(project: str, statuses: list[str]) -> str | None:
    """Pesan penolakan jika tidak ada task `dikerjakan` atau `doing` untuk project ini, selain itu None."""
    if set(IN_PROGRESS) & set(statuses):
        return None
    return (f"gerbang-persetujuan: belum ada task berstatus dikerjakan atau doing untuk {project}. "
            f"Bila user sudah menyetujui tahap atau usulan ini, atau perubahannya kecil dan bisa dibatalkan di "
            f"project bergit (jalur cepat T00-NNN), tulis atau pilih task di Plan/{project}/tasks/ lalu ubah "
            f"statusnya ke dikerjakan (task berbahasa Inggris: doing). Bila belum, tunjukkan rencananya ke user "
            f"dan tunggu persetujuan.")
