# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Colour rules shared by themes and projects."""
from __future__ import annotations

import colorsys
import re

from core.errors import AgendaError

_HEX = re.compile(r"#[0-9a-f]{6}")
_CODE = re.compile(r"[A-Z0-9]{1,6}")
# page, menu, text, table: for users who have not chosen their own colours
DEFAULT_THEME = ("#ffffff", "#f3f4f6", "#1f2937", "#ffffff")
# WCAG asks 4.5 for small text; 3 still reads and leaves more freedom.
MIN_CONTRAST = 3.0
# How far the second colour sits from the first on the colour wheel (1 = full circle).
HARMONIES = {"same": 0, "near": 1 / 12, "opposite": 1 / 2}


def color(value: str) -> str:
    """Checked strictly because the value ends up inside CSS."""
    value = value.strip().lower()
    if not _HEX.fullmatch(value):
        raise AgendaError("Warna harus berformat #rrggbb.")
    return value


def code(value: str) -> str:
    value = value.strip().upper()
    if not _CODE.fullmatch(value):
        raise AgendaError("Kode proyek 1-6 karakter: huruf atau angka, tanpa spasi.")
    return value


def scheme(base: str, harmony: str, dark: bool) -> tuple[str, str, str, str]:
    """A full theme (page, menu, text, table) from one colour. The menu keeps the chosen colour."""
    base = color(base)
    if harmony not in HARMONIES:
        raise AgendaError("Gaya skema tidak dikenal.")
    hue, _, saturation = colorsys.rgb_to_hls(*_parts(base))
    second = (hue + HARMONIES[harmony]) % 1
    saturation = min(saturation, 0.6)  # full saturation is tiring on large areas
    page, text, table = (0.12, 0.94, 0.21) if dark else (0.97, 0.16, 0.92)
    return _from_hls(hue, page, saturation), base, _from_hls(hue, text, saturation), _from_hls(second, table, saturation)


def readable_on(background: str) -> str:
    """Black or white, whichever is easier to read on this background."""
    return max("#111827", "#ffffff", key=lambda text: contrast(text, background))


def check_readable(text: str, background: str, where: str) -> None:
    if contrast(text, background) < MIN_CONTRAST:
        raise AgendaError(f"Tulisan sulit dibaca di {where}. Pilih warna yang lebih berbeda.")


def contrast(first: str, second: str) -> float:
    """WCAG contrast ratio: 1 (same) to 21 (black on white)."""
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _luminance(value: str) -> float:
    red, green, blue = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in _parts(value))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _parts(value: str) -> list[float]:
    return [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _from_hls(hue: float, lightness: float, saturation: float) -> str:
    return "#" + "".join(f"{round(p * 255):02x}" for p in colorsys.hls_to_rgb(hue, lightness, saturation))
