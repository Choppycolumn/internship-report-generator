from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont

from .coordinate_mapper import points_to_mm
from .paths import ProjectPaths


FONT_SUFFIXES = {".ttf", ".otf", ".ttc", ".otc"}
# Names are matched after removing spaces, hyphens and underscores.
# Song/serif faces come first because lined report paper is set in 宋体.
_FONT_PREFERENCE = (
    "simsun",
    "nsimsun",
    "songti",
    "stsong",
    "sourcehanserifsc",
    "notoserifsc",
    "uming",
    "sourcehanserif",
    "notoserifcjk",
    "simhei",
    "msyh",
    "microsoftyahei",
    "wqymicrohei",
    "wqyzenhei",
    "notosanssc",
    "sourcehansanssc",
    "pingfang",
    "ukai",
    "notosanscjk",
    "sourcehansans",
)
_RESOLUTION_CACHE: dict[tuple[str, int, int], "ChineseFontResolution"] = {}


@dataclass(frozen=True)
class ChineseFontResolution:
    registered_name: str
    embedded: bool
    source: str
    warning: str | None = None

    def as_dict(self) -> dict[str, str | bool | None]:
        return {
            "name": self.registered_name,
            "embedded": self.embedded,
            "source": self.source,
            "warning": self.warning,
        }


def register_chinese_font(paths: ProjectPaths) -> str:
    return resolve_chinese_font(paths).registered_name


def resolve_chinese_font(paths: ProjectPaths) -> ChineseFontResolution:
    config_path = paths.root / "config" / "fonts.json"
    stamp = config_path.stat().st_mtime_ns if config_path.exists() else 0
    key = (str(paths.root.resolve()), stamp, os.getpid())
    cached = _RESOLUTION_CACHE.get(key)
    if cached is not None:
        return cached
    resolution = _resolve_uncached(paths)
    _RESOLUTION_CACHE[key] = resolution
    return resolution


def configured_font_paths(paths: ProjectPaths, font_config: dict | None = None) -> list[Path]:
    config = font_config if font_config is not None else _load_font_config(paths)
    resolved: list[Path] = []
    for candidate in config.get("candidate_paths", []):
        path = Path(str(candidate)).expanduser()
        if not path.is_absolute():
            path = paths.root / path
        resolved.append(path)
    return resolved


def _normalized_font_name(path: Path) -> str:
    return path.name.lower().replace(" ", "").replace("-", "").replace("_", "")


def font_matches(path: Path) -> bool:
    normalized = _normalized_font_name(path)
    return any(token in normalized for token in _FONT_PREFERENCE)


def font_rank(path: Path) -> tuple[int, int, str]:
    normalized = _normalized_font_name(path)
    for index, token in enumerate(_FONT_PREFERENCE):
        if token in normalized:
            penalty = 0
            if "cjk" in normalized and "sc" not in normalized and path.suffix.lower() in {".ttc", ".otc"}:
                # Region-neutral CJK collections often expose a Japanese face first.
                penalty = len(_FONT_PREFERENCE)
            return (index + penalty, len(normalized), str(path).lower())
    return (len(_FONT_PREFERENCE) + 10, len(normalized), str(path).lower())


def text_width_mm(text: str, font_name: str, font_size_pt: float) -> float:
    return points_to_mm(pdfmetrics.stringWidth(text, font_name, font_size_pt))


def _load_font_config(paths: ProjectPaths) -> dict:
    config_path = paths.root / "config" / "fonts.json"
    if not config_path.is_file():
        return {"candidate_paths": [], "search_system_fonts": True, "fallback_pdf_font": "STSong-Light"}
    loaded = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"Font config must be a JSON object: {config_path}")
    return loaded


def _resolve_uncached(paths: ProjectPaths) -> ChineseFontResolution:
    font_config = _load_font_config(paths)
    failures: list[str] = []
    for path in _existing_font_files(paths, font_config):
        try:
            registered_name = _register_truetype(path)
        except Exception as exc:
            failures.append(f"{path.name}: {exc}")
            continue
        warning = None
        if failures:
            warning = "已跳过无法注册的字体文件：" + "；".join(failures)
        return ChineseFontResolution(
            registered_name=registered_name,
            embedded=True,
            source=str(path),
            warning=warning,
        )

    fallback = str(font_config.get("fallback_pdf_font") or "STSong-Light")
    if fallback not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(fallback))
    detail = "未找到可嵌入的中文字体，PDF 使用未嵌入的 " + fallback + "。"
    detail += "部分打印机和阅读器不会画出汉字。请安装宋体、思源宋体或 Noto Serif CJK，或在 config/fonts.json 的 candidate_paths 中填写字体文件。"
    if failures:
        detail += " 无法注册：" + "；".join(failures)
    return ChineseFontResolution(
        registered_name=fallback,
        embedded=False,
        source=f"cid:{fallback}",
        warning=detail,
    )


def _existing_font_files(paths: ProjectPaths, font_config: dict) -> list[Path]:
    ordered: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        if path.suffix.lower() not in FONT_SUFFIXES:
            return
        try:
            resolved = path.resolve()
        except OSError:
            return
        key = str(resolved)
        if key in seen or not resolved.is_file():
            return
        seen.add(key)
        ordered.append(resolved)

    for path in configured_font_paths(paths, font_config):
        add(path)
    if font_config.get("search_system_fonts", True):
        discovered = _system_font_candidates()
        discovered.sort(key=font_rank)
        for path in discovered:
            add(path)
    return ordered


def _system_font_candidates() -> list[Path]:
    found: list[Path] = []
    windir = os.environ.get("WINDIR", r"C:\Windows")
    roots = [
        Path(windir) / "Fonts",
        Path.home() / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts",
        Path("/System/Library/Fonts"),
        Path("/System/Library/Fonts/Supplemental"),
        Path("/Library/Fonts"),
        Path.home() / "Library" / "Fonts",
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        Path.home() / ".local" / "share" / "fonts",
        Path.home() / ".fonts",
    ]
    for root in roots:
        found.extend(_matching_fonts_under(root))
    found.extend(_fontconfig_paths())
    return found


def _matching_fonts_under(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    matched: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        relative = Path(dirpath).relative_to(root)
        if len(relative.parts) >= 5:
            dirnames.clear()
            continue
        dirnames[:] = [name for name in dirnames if not name.startswith(".")]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() not in FONT_SUFFIXES:
                continue
            if font_matches(path):
                matched.append(path)
    return matched


def _fontconfig_paths() -> list[Path]:
    try:
        completed = subprocess.run(
            ["fc-list", ":lang=zh", "file"],
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    paths: list[Path] = []
    for line in completed.stdout.splitlines():
        file_part = line.split(":", 1)[0].strip().strip('"')
        if file_part:
            paths.append(Path(file_part))
    return paths


def _register_truetype(path: Path) -> str:
    alias = "IRG" + hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:16]
    if alias not in pdfmetrics.getRegisteredFontNames():
        kwargs = {"subfontIndex": 0} if path.suffix.lower() in {".ttc", ".otc"} else {}
        pdfmetrics.registerFont(TTFont(alias, str(path), **kwargs))
    return alias
