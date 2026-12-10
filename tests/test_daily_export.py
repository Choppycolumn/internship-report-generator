from __future__ import annotations

import io
from argparse import Namespace

import pytest
from PIL import Image
from pypdf import PdfReader

from cli import execute
from src.daily_export import export_daily_drafts, resolve_export_dates
from src.daily_material_reader import save_daily_review
from src.daily_report_generator import (
    approve_daily_draft,
    approved_path,
    draft_path,
    generate_daily_draft,
    save_daily_draft,
)
from src.image_processor import process_uploaded_image
from src.models import (
    DailyDraft,
    DailyDraftMetrics,
    DailyDraftSection,
    DailyFactBundle,
    DailyReview,
)
from src.storage import save_json_atomic, utc_now_iso
from src.template_importer import save_template


def _review(project_paths, date: str, notes: str, images=None) -> None:
    save_daily_review(
        project_paths,
        DailyReview(
            date=date,
            topic="装配流程学习",
            notes=notes,
            images=images or [],
            updated_at=utc_now_iso(),
        ),
    )


def _jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1200, 800), (40, 90, 140)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _write_approved(project_paths, date: str, text: str) -> None:
    now = utc_now_iso()
    draft = DailyDraft(
        date=date,
        title="实习记录",
        status="approved",
        source_review_updated_at=now,
        facts=DailyFactBundle(),
        word_count_target=500,
        sections=[DailyDraftSection(id="body", type="paragraph", text=text)],
        metrics=DailyDraftMetrics(
            body_characters=len(text),
            target_characters=500,
            remaining_characters=max(0, 500 - len(text)),
        ),
        created_at=now,
        updated_at=now,
        approved_at=now,
    )
    save_json_atomic(approved_path(project_paths, date), draft)


def test_unapproved_draft_cannot_create_formal_print(project_paths, ready_template) -> None:
    save_template(project_paths, ready_template)
    date = "2026-07-11"
    _review(project_paths, date, "我观察了装配流程。收获是把工序顺序对上了现场。")
    generate_daily_draft(project_paths, date, 500)

    with pytest.raises(ValueError, match="尚未批准"):
        export_daily_drafts(project_paths, [date], ready_template.template_id)

    preview = export_daily_drafts(
        project_paths,
        [date],
        ready_template.template_id,
        preview_only=True,
    )
    assert preview["formal_print_generated"] is False
    assert preview["print"] is None
    assert (project_paths.root / preview["preview"]).is_file()
    assert not (project_paths.output_print / "daily_2026-07-11_print.pdf").exists()


def test_approved_day_exports_text_and_photo(project_paths, ready_template) -> None:
    save_template(project_paths, ready_template)
    date = "2026-07-12"
    image = process_uploaded_image(
        project_paths,
        date,
        1,
        "station.jpg",
        _jpeg_bytes(),
        caption="图1 装配工位",
        generated_text="我在装配工位看了零件怎样传到下一道工序。",
    )
    image.approved = True
    _review(
        project_paths,
        date,
        "我观察了装配流程。收获是把课堂里的工艺顺序对上了现场。",
        [image],
    )
    generate_daily_draft(project_paths, date, 500)
    approve_daily_draft(project_paths, date)

    exported = export_daily_drafts(project_paths, [date], ready_template.template_id)

    assert exported["formal_print_generated"] is True
    assert exported["pages"] >= 1
    print_pdf = project_paths.root / exported["print"]
    preview_pdf = project_paths.root / exported["preview"]
    preview_text = "\n".join(page.extract_text() or "" for page in PdfReader(str(preview_pdf)).pages)
    assert "装配工位" in preview_text
    print_images = _image_count(print_pdf)
    preview_images = _image_count(preview_pdf)
    assert print_images == [1] or sum(print_images) == 1
    assert sum(preview_images) == sum(print_images) + len(preview_images)


def test_date_range_starts_each_day_on_a_new_page(project_paths, ready_template) -> None:
    save_template(project_paths, ready_template)
    _write_approved(project_paths, "2026-07-13", "我今天看了装配线怎样把零件送到下一道工序。")
    _write_approved(project_paths, "2026-07-14", "我今天在检验台核对了一张尺寸记录。")

    selected = resolve_export_dates(project_paths, [], "2026-07-13", "2026-07-14")
    exported = export_daily_drafts(project_paths, selected, ready_template.template_id)

    assert selected == ["2026-07-13", "2026-07-14"]
    assert exported["pages"] == 2
    assert exported["formal_print_generated"] is True
    assert PdfReader(str(project_paths.root / exported["print"])).get_num_pages() == 2


def test_image_path_cannot_escape_the_project(project_paths, ready_template) -> None:
    save_template(project_paths, ready_template)
    date = "2026-07-15"
    _write_approved(project_paths, date, "我今天只写了这段可以排版的正文。")
    draft = DailyDraft.model_validate_json(approved_path(project_paths, date).read_text(encoding="utf-8"))
    draft.sections.append(
        DailyDraftSection(id="outside", type="image", path="../secret.jpg", caption="越界图片")
    )
    save_json_atomic(draft_path(project_paths, date), draft)

    with pytest.raises(ValueError, match="项目目录内"):
        export_daily_drafts(project_paths, [date], ready_template.template_id)


def test_provisional_page_size_still_blocks_formal_print(project_paths, ready_template) -> None:
    ready_template.physical_size_source = "user_confirmed_estimate"
    save_template(project_paths, ready_template)
    date = "2026-07-18"
    _write_approved(project_paths, date, "我今天只用估计尺寸核对了预览。")

    exported = export_daily_drafts(project_paths, [date], ready_template.template_id)

    assert exported["formal_print_generated"] is False
    assert exported["print"] is None
    assert (project_paths.root / exported["preview"]).is_file()
    assert not (project_paths.output_print / f"daily_{date}_print.pdf").exists()


def test_missing_printer_calibration_is_reported(project_paths, ready_template) -> None:
    save_template(project_paths, ready_template)
    date = "2026-07-17"
    _write_approved(project_paths, date, "我今天核对了打印偏移还没有保存。")

    with pytest.raises(ValueError, match="set-calibration"):
        export_daily_drafts(
            project_paths,
            [date],
            ready_template.template_id,
            printer_name="未校准的打印机",
        )


def test_export_command_uses_recorded_template(project_paths, ready_template, monkeypatch) -> None:
    monkeypatch.setattr("cli.get_paths", lambda: project_paths)
    save_template(project_paths, ready_template)
    date = "2026-07-16"
    _review(project_paths, date, "我观察了装配流程。收获是把工序顺序对上了现场。")
    draft = generate_daily_draft(project_paths, date, 500)
    draft.facts.pending_confirmation = []
    for section in draft.sections:
        section.requires_confirmation = False
        if "【待确认】" in section.text:
            section.text = "我把现场看到的工序和课堂里的顺序对了一遍。"
    save_daily_draft(project_paths, draft)
    approve_daily_draft(project_paths, date)
    metadata = project_paths.root / "days" / date / "metadata.json"
    metadata.write_text(
        metadata.read_text(encoding="utf-8").replace(
            "lined_content_page_candidate", ready_template.template_id
        ),
        encoding="utf-8",
    )

    code = execute(
        Namespace(
            group="day",
            command="export",
            dates=[date],
            from_date=None,
            to_date=None,
            template=None,
            printer_name=None,
            page_start=1,
            preview_only=False,
        )
    )

    assert code == 0
    assert (project_paths.output_print / f"daily_{date}_print.pdf").is_file()


def test_template_validate_exits_nonzero_when_print_is_blocked(
    project_paths, ready_template, monkeypatch
) -> None:
    monkeypatch.setattr("cli.get_paths", lambda: project_paths)
    save_template(project_paths, ready_template)
    assert (
        execute(
            Namespace(group="template", command="validate", template_id=ready_template.template_id)
        )
        == 0
    )
    ready_template.physical_size_source = "user_confirmed_estimate"
    save_template(project_paths, ready_template)
    assert (
        execute(
            Namespace(group="template", command="validate", template_id=ready_template.template_id)
        )
        == 1
    )


def _image_count(path) -> list[int]:
    counts = []
    for page in PdfReader(str(path)).pages:
        resources = page.get("/Resources") or {}
        xobjects = resources.get("/XObject") or {}
        counts.append(
            sum(
                1
                for reference in xobjects.values()
                if reference.get_object().get("/Subtype") == "/Image"
            )
        )
    return counts
