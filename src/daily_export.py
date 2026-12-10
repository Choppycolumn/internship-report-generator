from __future__ import annotations

import json
from pathlib import Path

from .daily_material_reader import validate_date
from .daily_report_generator import load_daily_draft
from .export_manager import ExportManager
from .fonts import resolve_chinese_font
from .layout_engine import LayoutEngine
from .models import DailyDraft, FlowBlock, FlowDocument, PrinterCalibration
from .paths import ProjectPaths
from .printer_calibration import calibration_path
from .storage import save_json_atomic
from .template_importer import load_template


DEFAULT_TEMPLATE_ID = "lined_content_page_candidate"


def export_daily_drafts(
    paths: ProjectPaths,
    dates: list[str],
    template_id: str | None = None,
    *,
    preview_only: bool = False,
    printer_name: str | None = None,
    page_number_start: int = 1,
) -> dict:
    """Lay approved daily drafts onto a measured template and write the three PDFs.

    Unapproved drafts stay out of the formal print file. ``preview_only`` still
    writes the background preview and the coordinate debug PDF.
    """
    if page_number_start < 1:
        raise ValueError("页码起点必须大于或等于 1。")
    normalized = [validate_date(date) for date in dates]
    if not normalized:
        raise ValueError("至少需要一个日期。")
    if len(set(normalized)) != len(normalized):
        raise ValueError("导出日期不能重复。")
    drafts = [load_daily_draft(paths, date) for date in normalized]
    unapproved = [draft.date for draft in drafts if draft.status != "approved"]
    if unapproved and not preview_only:
        listed = "、".join(unapproved)
        raise ValueError(
            f"{listed} 尚未批准，不能生成正式套打。"
            "确认内容后执行 day approve，或加上 --preview-only 只生成预览。"
        )

    selected_template = template_id or _template_id_for_dates(paths, normalized)
    load_template(paths, selected_template)
    flow = _flow_from_drafts(paths, drafts, selected_template, page_number_start)
    document = LayoutEngine(paths).layout(flow)
    configs = {
        page.template_id: load_template(paths, page.template_id)
        for page in document.pages
    }
    flow_path = paths.root / "reports" / "structured" / f"{flow.output_stem}_flow.json"
    save_json_atomic(flow_path, flow)

    calibrations = None
    if printer_name:
        calibrations = {
            page_template: _load_printer_calibration(paths, printer_name, page_template)
            for page_template in configs
        }
    exported = ExportManager(paths).export_paginated_three_pdfs(
        configs,
        document,
        calibrations,
        include_print=not preview_only,
    )
    font = resolve_chinese_font(paths)
    printable = exported["print"] is not None

    def display(path: Path | None) -> str | None:
        if path is None:
            return None
        try:
            return path.relative_to(paths.root).as_posix()
        except ValueError:
            return str(path)

    return {
        "dates": normalized,
        "template_id": selected_template,
        "approved": not unapproved,
        "preview_only": preview_only,
        "pages": len(document.pages),
        "formal_print_generated": printable,
        "preview": display(exported["preview"]),
        "print": display(exported["print"]),
        "debug": display(exported["debug"]),
        "validation_report": display(exported["validation_report"]),
        "flow": display(flow_path),
        "font": font.as_dict(),
    }


def resolve_export_dates(
    paths: ProjectPaths,
    dates: list[str],
    from_date: str | None,
    to_date: str | None,
) -> list[str]:
    if dates and (from_date or to_date):
        raise ValueError("请只指定具体日期，或只指定 --from-date 与 --to-date。")
    if from_date or to_date:
        if not from_date or not to_date:
            raise ValueError("日期范围需要同时提供 --from-date 和 --to-date。")
        start = validate_date(from_date)
        end = validate_date(to_date)
        if start > end:
            raise ValueError("--from-date 晚于 --to-date。")
        found: set[str] = set()
        for folder in ("drafts", "approved"):
            root = paths.root / "reports" / folder
            if not root.exists():
                continue
            for path in root.glob("*.json"):
                try:
                    found.add(validate_date(path.stem))
                except ValueError:
                    continue
        selected = [item for item in sorted(found) if start <= item <= end]
        if not selected:
            raise ValueError(f"{start} 到 {end} 之间没有每日草稿。")
        return selected
    if not dates:
        raise ValueError("请提供至少一个日期，或提供 --from-date 与 --to-date。")
    return [validate_date(item) for item in dates]


def _template_id_for_dates(paths: ProjectPaths, dates: list[str]) -> str:
    recorded: set[str] = set()
    for date in dates:
        metadata_path = paths.root / "days" / date / "metadata.json"
        if not metadata_path.is_file():
            continue
        try:
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{date} 的 metadata.json 无法读取。") from exc
        template_id = payload.get("template_id") if isinstance(payload, dict) else None
        if isinstance(template_id, str) and template_id.strip():
            recorded.add(template_id.strip())
    if len(recorded) > 1:
        listed = "、".join(sorted(recorded))
        raise ValueError(f"这些日期记录了不同模板（{listed}），请用 --template 指定。")
    if len(recorded) == 1:
        template_id = next(iter(recorded))
        if paths.template_config(template_id).is_file():
            return template_id
        raise ValueError(
            f"日期记录的模板 {template_id} 不存在。请用 --template 指定已导入的模板。"
        )
    if paths.template_config(DEFAULT_TEMPLATE_ID).is_file():
        return DEFAULT_TEMPLATE_ID
    raise ValueError("请用 --template 指定套打模板。")


def _flow_from_drafts(
    paths: ProjectPaths,
    drafts: list[DailyDraft],
    template_id: str,
    page_number_start: int,
) -> FlowDocument:
    blocks: list[FlowBlock] = []
    dates = [draft.date for draft in drafts]
    for index, draft in enumerate(drafts):
        if index:
            blocks.append(FlowBlock(id=f"{draft.date}_page_break", type="page_break"))
        blocks.extend(_blocks_from_draft(paths, draft))
    if not any(block.type != "page_break" for block in blocks):
        raise ValueError("这些日期没有可排版的正文、标题或图片。")
    if len(dates) == 1:
        output_stem = f"daily_{dates[0]}"
    else:
        output_stem = f"daily_{dates[0]}_{dates[-1]}"
    return FlowDocument(
        output_stem=output_stem,
        template_sequence=[template_id],
        blocks=blocks,
        page_number_start=page_number_start,
        show_page_numbers=True,
    )


def _blocks_from_draft(paths: ProjectPaths, draft: DailyDraft) -> list[FlowBlock]:
    blocks: list[FlowBlock] = []
    title = draft.title.strip()
    heading = draft.date if not title or title == draft.date else f"{draft.date} {title}"
    blocks.append(
        FlowBlock(
            id=f"{draft.date}_title",
            type="heading",
            level=2,
            text=heading,
            keep_with_next=True,
        )
    )
    for section in draft.sections:
        block_id = f"{draft.date}_{section.id}"
        if section.type == "heading":
            text = section.text.strip()
            if not text:
                continue
            blocks.append(
                FlowBlock(
                    id=block_id,
                    type="heading",
                    level=section.level or 1,
                    text=text,
                    keep_with_next=True,
                )
            )
        elif section.type == "paragraph":
            text = section.text.strip()
            if not text:
                continue
            blocks.append(FlowBlock(id=block_id, type="paragraph", text=text))
        elif section.type == "image":
            relative = _project_image_path(paths, section.path or "")
            caption = section.caption.strip()
            blocks.append(
                FlowBlock(
                    id=block_id,
                    type="image",
                    image_paths=[relative],
                    captions=[caption] if caption else [],
                )
            )
        else:
            raise ValueError(f"不支持的草稿段落类型：{section.type}")
    return blocks


def _project_image_path(paths: ProjectPaths, relative: str) -> str:
    raw = Path(relative)
    if not relative or raw.is_absolute() or any(part == ".." for part in raw.parts):
        raise ValueError(f"图片路径必须位于项目目录内：{relative}")
    resolved = (paths.root / raw).resolve()
    root = paths.root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"图片路径必须位于项目目录内：{relative}")
    if not resolved.is_file():
        raise FileNotFoundError(f"找不到草稿中的图片：{relative}")
    return raw.as_posix()


def _load_printer_calibration(
    paths: ProjectPaths, printer_name: str, template_id: str
) -> PrinterCalibration:
    path = calibration_path(paths, printer_name, template_id)
    if not path.is_file():
        raise ValueError(
            f"没有找到打印机“{printer_name}”在模板 {template_id} 上的校准。"
            "请先运行 printer set-calibration。"
        )
    return PrinterCalibration.model_validate_json(path.read_text(encoding="utf-8"))
