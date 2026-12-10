from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from daily_review_app import HTML, make_handler
from src.daily_report_generator import approved_path
from src.models import DailyDraft, DailyDraftMetrics, DailyDraftSection, DailyFactBundle
from src.storage import save_json_atomic, utc_now_iso
from src.template_importer import save_template


def test_daily_review_html_has_navigation_and_full_approval_buttons() -> None:
    assert 'id="previousDay"' in HTML
    assert 'id="nextDay"' in HTML
    assert 'id="fullyApproveDay"' in HTML
    assert 'id="exportPreview"' in HTML
    assert 'id="exportPrint"' in HTML
    assert "/api/fully-approve-draft" in HTML
    assert "/api/export-day" in HTML


def _request(base: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = None
    headers = {}
    method = "GET"
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        method = "POST"
    request = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_daily_review_http_draft_and_approval_flow(project_paths) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(project_paths))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    date = "2026-07-06"
    try:
        status, saved = _request(
            base,
            "/api/save-day",
            {
                "date": date,
                "topic": "设备检测流程",
                "notes": "观察了检测流程。认识到规范记录有助于质量追溯。",
                "status": "reviewed",
                "images": [],
            },
        )
        assert status == 200
        assert saved["review"]["date"] == date

        status, generated = _request(base, "/api/generate-draft", {"date": date})
        assert status == 200
        draft = generated["draft"]
        assert draft["facts"]["confirmed_facts"]
        assert any(section["requires_confirmation"] for section in draft["sections"])

        status, blocked = _request(base, "/api/approve-draft", {"date": date})
        assert status == 400
        assert "Formal approval blocked" in blocked["error"]

        draft["facts"]["pending_confirmation"] = []
        for section in draft["sections"]:
            if section["requires_confirmation"]:
                section["requires_confirmation"] = False
                section["text"] = "已根据当天记录补充并确认本段内容。"
        status, saved_draft = _request(base, "/api/save-draft", {"draft": draft})
        assert status == 200
        assert saved_draft["draft"]["status"] == "draft"

        status, approved = _request(base, "/api/approve-draft", {"date": date})
        assert status == 200
        assert approved["draft"]["status"] == "approved"

        status, loaded = _request(base, f"/api/draft?date={date}")
        assert status == 200
        assert loaded["draft"]["approved_at"]

        loaded["draft"]["status"] = "draft"
        status, rejected = _request(base, "/api/save-draft", {"draft": loaded["draft"]})
        assert status == 400
        assert "approved locked draft" in rejected["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_daily_review_http_full_approval_clears_confirmation_flags(project_paths) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(project_paths))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    date = "2026-07-07"
    try:
        status, _ = _request(
            base,
            "/api/save-day",
            {
                "date": date,
                "topic": "岗位规范学习",
                "notes": "学习了岗位工作规范。",
                "status": "draft",
                "images": [],
            },
        )
        assert status == 200
        status, generated = _request(base, "/api/generate-draft", {"date": date})
        assert status == 200
        draft = generated["draft"]
        for section in draft["sections"]:
            if section["requires_confirmation"]:
                section["text"] = "今天我结合岗位要求整理了当天的学习内容。"
        status, _ = _request(base, "/api/save-draft", {"draft": draft})
        assert status == 200

        status, approved = _request(base, "/api/fully-approve-draft", {"date": date})

        assert status == 200
        assert approved["draft"]["status"] == "approved"
        assert approved["draft"]["facts"]["pending_confirmation"] == []
        assert not any(item["requires_confirmation"] for item in approved["draft"]["sections"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_daily_review_export_endpoint_blocks_unapproved_and_writes_print(project_paths, ready_template) -> None:
    save_template(project_paths, ready_template)
    approved_date = "2026-07-20"
    draft_date = "2026-07-21"
    now = utc_now_iso()
    save_json_atomic(
        approved_path(project_paths, approved_date),
        DailyDraft(
            date=approved_date,
            title="审核页导出",
            status="approved",
            source_review_updated_at=now,
            facts=DailyFactBundle(),
            word_count_target=500,
            sections=[DailyDraftSection(id="body", type="paragraph", text="我在审核页确认了这段可以套打的正文。")],
            metrics=DailyDraftMetrics(body_characters=20, target_characters=500, remaining_characters=480),
            created_at=now,
            updated_at=now,
            approved_at=now,
        ),
    )
    save_json_atomic(
        project_paths.root / "reports" / "drafts" / f"{draft_date}.json",
        DailyDraft(
            date=draft_date,
            title="尚未批准",
            status="draft",
            source_review_updated_at=now,
            facts=DailyFactBundle(),
            word_count_target=500,
            sections=[DailyDraftSection(id="body", type="paragraph", text="我还没有批准这段文字。")],
            metrics=DailyDraftMetrics(body_characters=12, target_characters=500, remaining_characters=488),
            created_at=now,
            updated_at=now,
        ),
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(project_paths))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        status, blocked = _request(
            base,
            "/api/export-day",
            {"date": draft_date, "template": ready_template.template_id},
        )
        assert status == 400
        assert "尚未批准" in blocked["error"]

        status, exported = _request(
            base,
            "/api/export-day",
            {"date": approved_date, "template": ready_template.template_id},
        )
        assert status == 200
        assert exported["export"]["formal_print_generated"] is True
        assert (project_paths.root / exported["export"]["print"]).is_file()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
