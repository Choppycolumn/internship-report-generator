from __future__ import annotations

import sys

from .fonts import resolve_chinese_font
from .paths import ProjectPaths
from .template_importer import load_template
from .validators import validate_template


def project_doctor(paths: ProjectPaths) -> dict:
    """Report whether this checkout can preview and print without guessing."""
    font = resolve_chinese_font(paths).as_dict()
    templates: list[dict] = []
    for config_path in sorted(paths.templates_config.glob("*.json")):
        try:
            config = load_template(paths, config_path.stem)
            issues = validate_template(config)
        except Exception as exc:
            templates.append(
                {
                    "template_id": config_path.stem,
                    "loaded": False,
                    "error": str(exc),
                }
            )
            continue
        errors = [issue for issue in issues if issue.severity.value == "error"]
        templates.append(
            {
                "template_id": config.template_id,
                "loaded": True,
                "status": config.status.value,
                "physical_size_source": config.physical_size_source,
                "valid_for_print": not errors,
                "error_codes": [issue.code for issue in errors],
            }
        )
    root = paths.root
    return {
        "python": sys.version.split()[0],
        "font": font,
        "templates": templates,
        "daily_review_launcher": (root / "launch_daily_review.py").is_file(),
        "windows_launcher": (root / "start_daily_review.cmd").is_file(),
        "posix_launcher": (root / "start_daily_review.sh").is_file(),
    }
