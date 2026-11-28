"""TrueType fonts for Unicode PDF text and report figures."""

import os
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont

_WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
_LINUX_FONTS = Path("/usr/share/fonts/truetype/dejavu")
_BUNDLED_FONTS = Path(__file__).resolve().with_name("fonts")


def report_font_paths(*, bold: bool = False) -> tuple[Path, ...]:
    arial = "arialbd.ttf" if bold else "arial.ttf"
    dejavu = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return _WINDOWS_FONTS / arial, _LINUX_FONTS / dejavu, _BUNDLED_FONTS / dejavu


def register_pdf_font(name: str) -> str:
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    for path in report_font_paths():
        try:
            if not path.is_file():
                continue
            pdfmetrics.registerFont(TTFont(name, str(path)))
        except (OSError, TTFError):
            continue
        return name
    raise ValueError("Không tìm thấy phông chữ hỗ trợ tiếng Việt để xuất PDF. Hãy kiểm tra phông đi kèm ứng dụng.")
