from guardrails import cli
from guardrails.checks import plans

TEMPLATE = """# T<NN>-<NNN>: <Judul>

| Item | Nilai |
|---|---|
| Tahap | <N>: <nama> |
| Status | belum |

## Tujuan
x

## Hasil
"""


def task(status="belum", hasil="", tujuan=True, extra=""):
    body = "## Tujuan\nx\n\n" if tujuan else ""
    return (f"# T01-001: A\n\n| Item | Nilai |\n|---|---|\n| Tahap | 1: a |\n| Status | {status} |\n\n"
            f"{body}{extra}## Hasil\n{hasil}\n")


def msgs(findings):
    return sorted(f.pesan for f in findings)


def test_task_clean_and_extra_sections_allowed():
    assert plans.check_task("d/T01-001-a.md", task(extra="## Catatan\ny\n\n"), {"id": TEMPLATE}) == []
    assert plans.check_task("d/T01-001-a.md", task("selesai", "dikerjakan"), {"id": TEMPLATE}) == []


def test_task_violations():
    assert msgs(plans.check_task("d/t1.md", task("beres", tujuan=False), {"id": TEMPLATE})) == [
        "bagian Tujuan tidak ada",
        "nama file task tidak sesuai pola",
        "status 'beres' tidak dikenal",
    ]
    assert msgs(plans.check_task("d/T01-001-a.md", task("selesai"), {"id": TEMPLATE})) == [
        "task selesai tapi bagian Hasil/Result kosong"
    ]
    swapped = task().replace("## Tujuan\nx\n\n", "") + "## Tujuan\nx\n"
    assert msgs(plans.check_task("d/T01-001-a.md", swapped, {"id": TEMPLATE})) == ["urutan bagian berbeda dari template"]
    no_table = task().replace("| Tahap | 1: a |\n", "")
    assert msgs(plans.check_task("d/T01-001-a.md", no_table, {"id": TEMPLATE})) == ["tabel task tanpa baris Tahap"]


INDEX = """| ID | Judul | Dependensi | Status |
|---|---|---|---|
| T01-001 | [A](T01-001-a.md) | tidak ada | selesai |
| T01-002 | [B](T01-002-b.md) | T01-001 | belum |
"""


def test_index_in_sync():
    assert plans.check_index("i", INDEX, {"T01-001-a.md": "selesai", "T01-002-b.md": "belum"}) == []


def test_index_out_of_sync():
    assert msgs(plans.check_index("i", INDEX, {"T01-001-a.md": "dikerjakan", "T01-003-c.md": "belum"})) == [
        "T01-003-c.md tidak tercantum di indeks",
        "menunjuk T01-002-b.md yang tidak ada",
        "status T01-001-a.md di indeks 'selesai', di file 'dikerjakan'",
    ]


def test_plan_findings_on_disk(tmp_path):
    ws = tmp_path
    plan = ws / "Project" / "Plan"
    stage = plan / "p" / "tasks" / "tahap-1-x"
    stage.mkdir(parents=True)
    (plan / "_template-task.md").write_text(TEMPLATE, encoding="utf-8")
    (stage / "T01-001-a.md").write_text(task("selesai", "ok"), encoding="utf-8")
    (stage / "_index.md").write_text(INDEX.replace("| T01-002", "x"), encoding="utf-8")
    assert cli.plan_findings([stage / "T01-001-a.md"], ws) == []
    (stage / "_index.md").unlink()
    assert msgs(cli.plan_findings([ws], ws)) == ["folder tahap tanpa _index.md"]


def test_index_with_order_column_like_foobar():
    index = ("| Urutan | ID | Judul | Dependensi | Estimasi | Status |\n|---|---|---|---|---|---|\n"
             "| 1 | T02-001 | [A](T02-001-a.md) | tidak ada | 30 menit | selesai |\n"
             "| 10a | T02-029 | [B](T02-029-b.md) | T02-001 | 45 menit | belum |\n")
    assert plans.check_index("i", index, {"T02-001-a.md": "selesai", "T02-029-b.md": "belum"}) == []


def test_index_without_links_like_bug_hunting():
    index = ("| ID | Judul | Dependensi | Status |\n|---|---|---|---|\n"
             "| T01-001 | Skeleton project | tidak ada | selesai |\n"
             "| T01-002 | Script audit | T01-001 | belum |\n"
             "| T01-009 | Hilang | T01-001 | belum |\n")
    statuses = {"T01-001-skeleton.md": "selesai", "T01-002-script.md": "dikerjakan"}
    assert msgs(plans.check_index("i", index, statuses)) == [
        "menunjuk T01-009 yang tidak ada",
        "status T01-002-script.md di indeks 'belum', di file 'dikerjakan'",
    ]


def test_status_with_note():
    assert plans.base_status("dikerjakan (menunggu review user)") == "dikerjakan"
    assert plans.check_task("d/T01-001-a.md", task("dikerjakan (menunggu review user)"), {"id": TEMPLATE}) == []
    assert msgs(plans.check_task("d/T01-001-a.md", task("beres (x)"), {"id": TEMPLATE})) == ["status 'beres (x)' tidak dikenal"]
    assert msgs(plans.check_task("d/T01-001-a.md", task("selesai (dicek)"), {"id": TEMPLATE})) == [
        "task selesai tapi bagian Hasil/Result kosong"
    ]
    index = "| T01-001 | [A](T01-001-a.md) | tidak ada | dikerjakan |\n"
    assert plans.check_index("i", index, {"T01-001-a.md": "dikerjakan (menunggu review user)"}) == []


def test_plan_status_word():
    assert plans.plan_status_word("# A\n\nStatus: aktif. ditulis 6 Des\n") == "aktif"
    assert plans.plan_status_word("# A\n\n> Status: **selesai.** x\n") == "selesai"
    assert plans.plan_status_word("# A\n\nStatus: draf, menunggu review\n") is None
    assert plans.plan_status_word("# A\n\nTanpa baris status\n") is None


def test_wip_findings():
    three = {"a/01.md": "aktif", "b/01.md": "aktif", "c/01.md": "aktif", "d/01.md": "ditunda"}
    assert plans.wip_findings(three) == []
    four = three | {"d/01.md": "aktif"}
    found = plans.wip_findings(four)
    assert {f.path for f in found} == set(four) and {f.tingkat for f in found} == {"peringatan"}
    assert {f.pesan for f in found} == {"4 plan induk aktif, batas 3"}
    assert msgs(plans.wip_findings({"a/01.md": None, "b/01.md": "selesai"})) == ["plan induk tanpa kata status baku"]


def test_wip_on_disk_only_when_master_plan_is_covered(tmp_path):
    ws = tmp_path
    plan = ws / "Project" / "Plan"
    plan.mkdir(parents=True)
    (plan / "_template-task.md").write_text(TEMPLATE, encoding="utf-8")
    for p in "abcd":
        (plan / p).mkdir()
        (plan / p / "01-x.md").write_text("# X\n\nStatus: aktif.\n", encoding="utf-8")
    assert msgs(cli.plan_findings([plan / "a" / "01-x.md"], ws)) == ["4 plan induk aktif, batas 3"] * 4
    assert len(cli.plan_findings([ws], ws)) == 4
    (plan / "d" / "01-x.md").write_text("# X\n\nStatus: ditunda.\n", encoding="utf-8")
    assert cli.plan_findings([plan], ws) == []
    stage = plan / "a" / "tasks" / "tahap-1-x"
    stage.mkdir(parents=True)
    (stage / "_index.md").write_text("", encoding="utf-8")
    (plan / "d" / "01-x.md").write_text("# X\n\nStatus: aktif.\n", encoding="utf-8")
    assert cli.plan_findings([stage], ws) == []  # folder tahap saja: WIP tidak dihitung


def test_is_retired():
    assert plans.is_retired(["selesai", "digantikan"]) and plans.is_retired(["superseded"])
    assert not plans.is_retired(["digantikan", "ditunda"]) and not plans.is_retired(["superseded", "active"])
    assert not plans.is_retired(["selesai"]) and not plans.is_retired(["digantikan", None]) and not plans.is_retired([])


def test_retired_project_with_open_task(tmp_path):
    ws = tmp_path
    plan = ws / "Project" / "Plan"
    stage = plan / "a" / "tasks" / "tahap-1-x"
    stage.mkdir(parents=True)
    (plan / "_template-task.md").write_text(TEMPLATE, encoding="utf-8")
    master, file = plan / "a" / "01-x.md", stage / "T01-001-a.md"
    master.write_text("# X\n\nStatus: digantikan oleh b.\n", encoding="utf-8")
    file.write_text(task(), encoding="utf-8")
    (stage / "_index.md").write_text("| T01-001 | [A](T01-001-a.md) | belum |\n", encoding="utf-8")
    for covered in (master, file, plan):
        found = cli.plan_findings([covered], ws)
        assert [(f.path, f.tingkat) for f in found] == [(file.as_posix(), "error")]
    master.write_text("# X\n\nStatus: ditunda.\n", encoding="utf-8")
    assert cli.plan_findings([master], ws) == []
    master.write_text("# X\n\nStatus: digantikan oleh b.\n", encoding="utf-8")
    file.write_text(task("dibatalkan (diganti b)"), encoding="utf-8")
    assert cli.retired_findings([master], plan) == []


def test_open_task_ids():
    texts = {"T01-001-a.md": task("dikerjakan"), "T01-002-b.md": task("dikerjakan", "sudah"),
             "T01-003-c.md": task("belum"), "T01-004-d.md": task("dikerjakan (menunggu review user)")}
    assert plans.open_task_ids(texts) == ["T01-001", "T01-004"]


TEMPLATE_EN = """# T<NN>-<NNN>: <Title>

| Item | Value |
|---|---|
| Stage | <N>: <name> |
| Status | todo |

## Goal
x

## Result
"""


def task_en(status="todo", result="", goal=True):
    body = "## Goal\nx\n\n" if goal else ""
    return (f"# T01-001: A\n\n| Item | Value |\n|---|---|\n| Stage | 1: a |\n| Status | {status} |\n\n"
            f"{body}## Result\n{result}\n")


BOTH = {"id": TEMPLATE, "en": TEMPLATE_EN}


def test_english_task_checked_against_english_template():
    assert plans.language(task_en()) == "en" and plans.language(task()) == "id"
    for status in ("todo", "doing", "doing (waiting for review)", "cancelled"):
        assert plans.check_task("d/T01-001-a.md", task_en(status), BOTH) == []
    assert plans.check_task("d/T01-001-a.md", task_en("done", "ok"), BOTH) == []
    assert plans.check_task("d/T01-001-a.md", task("selesai", "ok"), BOTH) == []
    assert msgs(plans.check_task("d/T01-001-a.md", task_en(goal=False), BOTH)) == ["bagian Goal tidak ada"]
    assert msgs(plans.check_task("d/T01-001-a.md", task_en("done"), BOTH)) == [
        "task selesai tapi bagian Hasil/Result kosong"
    ]


def test_device_row_of_the_template_is_optional():
    template = TEMPLATE_EN.replace("| Status | todo |\n", "| Status | todo |\n| Device | advan |\n| Depends on | none |\n")
    findings = plans.check_task("d/T01-001-a.md", task_en(), {"en": template})
    assert msgs(findings) == ["tabel task tanpa baris Depends on"]


def test_english_task_without_english_template_checks_status_only():
    assert plans.check_task("d/T01-001-a.md", task_en("doing", goal=False), {"id": TEMPLATE}) == []
    assert msgs(plans.check_task("d/T01-001-a.md", task_en("beres"), {"id": TEMPLATE})) == [
        "status 'beres' tidak dikenal"
    ]


def test_status_words_belong_to_their_language():
    assert msgs(plans.check_task("d/T01-001-a.md", task("done", "ok"), BOTH)) == [
        "status 'done' tidak dikenal", "task mencampur bahasa Indonesia dan Inggris"
    ]
    assert msgs(plans.check_task("d/T01-001-a.md", task_en("dikerjakan"), BOTH)) == [
        "status 'dikerjakan' tidak dikenal", "task mencampur bahasa Indonesia dan Inggris"
    ]


def test_mixed_headings_flagged():
    mixed = task_en("doing").replace("## Result", "## Hasil")
    assert "task mencampur bahasa Indonesia dan Inggris" in msgs(plans.check_task("d/T01-001-a.md", mixed, BOTH))
    assert not plans.mixed(task_en("done", "ok")) and not plans.mixed(task("selesai", "ok"))


def test_open_task_ids_both_languages():
    texts = {"T01-001-a.md": task_en("doing"), "T01-002-b.md": task_en("doing", "finished"),
             "T01-003-c.md": task_en("todo"), "T01-004-d.md": task("dikerjakan")}
    assert plans.open_task_ids(texts) == ["T01-001", "T01-004"]


def test_master_plan_english_status_words():
    assert plans.plan_status_word("# A\n\nStatus: active, approved 21 Dec\n") == "active"
    assert plans.plan_status_word("# A\n\nStatus: superseded by 08\n") == "superseded"
    four = {"a/01.md": "active", "b/01.md": "aktif", "c/01.md": "active", "d/01.md": "aktif", "e/01.md": "paused"}
    assert {f.pesan for f in plans.wip_findings(four)} == {"4 plan induk aktif, batas 3"}


def test_plan_findings_with_both_templates_and_stage_folder(tmp_path):
    ws = tmp_path
    plan = ws / "Project" / "Plan"
    old, new = plan / "p" / "tasks" / "tahap-1-x", plan / "p" / "tasks" / "stage-2-y"
    old.mkdir(parents=True)
    new.mkdir(parents=True)
    (plan / "_template-task.md").write_text(TEMPLATE_EN, encoding="utf-8")
    (plan / "_template-task-id.md").write_text(TEMPLATE, encoding="utf-8")
    (old / "T01-001-a.md").write_text(task("selesai", "ok"), encoding="utf-8")
    (old / "_index.md").write_text("| T01-001 | [A](T01-001-a.md) | tidak ada | selesai |\n", encoding="utf-8")
    (new / "T02-001-b.md").write_text(task_en("doing").replace("T01-001", "T02-001"), encoding="utf-8")
    (new / "_index.md").write_text("| T02-001 | [B](T02-001-b.md) | none | doing |\n", encoding="utf-8")
    assert cli.plan_findings([ws], ws) == []
    (new / "T02-001-b.md").write_text(task_en("doing", goal=False), encoding="utf-8")
    assert msgs(cli.plan_findings([new], ws)) == ["bagian Goal tidak ada"]
