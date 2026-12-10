from __future__ import annotations

import json
from argparse import Namespace
from pathlib import Path

from cli import execute
from src.fonts import configured_font_paths, font_matches, font_rank, resolve_chinese_font
from src.pdf_renderer import fitted_image_box
from src.paths import get_paths
from src.project_doctor import project_doctor


def test_font_rank_prefers_song_faces_over_generic_cjk_collections() -> None:
    assert font_rank(Path("SimSun.ttc")) < font_rank(Path("NotoSansCJK-Regular.ttc"))
    assert font_rank(Path("NotoSerifSC-Regular.otf")) < font_rank(Path("NotoSansSC-Regular.otf"))
    assert font_matches(Path("wqy-microhei.ttc"))
    assert not font_matches(Path("DejaVuSans.ttf"))


def test_relative_font_candidate_is_resolved_and_invalid_files_fall_back(project_paths) -> None:
    font_dir = project_paths.root / "fonts"
    font_dir.mkdir()
    local_font = font_dir / "local.ttf"
    local_font.write_bytes(b"not-a-font")
    (project_paths.root / "config" / "fonts.json").write_text(
        json.dumps(
            {
                "candidate_paths": ["fonts/local.ttf"],
                "search_system_fonts": False,
                "fallback_pdf_font": "STSong-Light",
            }
        ),
        encoding="utf-8",
    )

    assert configured_font_paths(project_paths) == [project_paths.root / "fonts" / "local.ttf"]
    resolution = resolve_chinese_font(project_paths)
    assert resolution.embedded is False
    assert resolution.source == "cid:STSong-Light"
    assert "local.ttf" in (resolution.warning or "")


def test_contain_border_follows_the_photograph_instead_of_the_reserved_frame() -> None:
    wide = fitted_image_box(10, 20, 100, 50, 2000, 500, "contain")
    assert wide[0] == 10
    assert wide[2] == 100
    assert wide[3] < 50

    tall = fitted_image_box(10, 20, 100, 50, 500, 2000, "contain")
    assert tall[1] == 20
    assert tall[3] == 50
    assert tall[2] < 100

    assert fitted_image_box(10, 20, 100, 50, 2000, 500, "cover") == (10, 20, 100, 50)


def test_project_doctor_reports_font_without_templates(project_paths, monkeypatch) -> None:
    monkeypatch.setattr("cli.get_paths", lambda: project_paths)
    report = project_doctor(project_paths)
    assert report["font"]["embedded"] is False
    assert report["templates"] == []
    assert execute(Namespace(group="project", command="doctor")) == 0


def test_shipped_tree_exposes_the_public_template_to_doctor() -> None:
    report = project_doctor(get_paths())
    ids = [item["template_id"] for item in report["templates"]]
    assert "lined_content_page_candidate" in ids
    assert report["daily_review_launcher"] is True
    assert report["windows_launcher"] is True
    assert report["posix_launcher"] is True
