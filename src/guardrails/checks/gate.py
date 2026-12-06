def decide(project: str, statuses: list[str]) -> str | None:
    """Pesan penolakan jika tidak ada task `dikerjakan` untuk project ini, selain itu None."""
    if "dikerjakan" in statuses:
        return None
    return (f"gerbang-mulai: belum ada task berstatus dikerjakan untuk {project}. "
            f"Tulis atau pilih task di Plan/{project}/tasks/, tunggu user bilang mulai, "
            f"lalu ubah statusnya ke dikerjakan.")
