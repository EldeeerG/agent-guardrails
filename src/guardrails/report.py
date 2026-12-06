from guardrails.core import Finding


def format(findings: list[Finding]) -> str:
    lines = []
    for f in sorted(findings, key=lambda f: (f.path, f.baris, f.aturan)):
        label = f.aturan if f.tingkat == "error" else f"{f.aturan} (peringatan)"
        loc = f"{f.path}:{f.baris}" if f.baris else f.path
        lines.append(f"{label}: {loc}: {f.pesan}. {f.saran}.")
    return "\n".join(lines)


def has_error(findings: list[Finding]) -> bool:
    return any(f.tingkat == "error" for f in findings)
