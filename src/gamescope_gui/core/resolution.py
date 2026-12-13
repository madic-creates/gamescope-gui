"""Aspect ratios and game resolution suggestions (Qt-free)."""

from __future__ import annotations

from dataclasses import dataclass
from math import gcd

from gamescope_gui.core.state import Monitor

# Common names, checked nearest first; 21:9 also covers 64:27, 43:18 and 12:5 panels.
_NAMED = {
    "1:1": 1.0,
    "5:4": 5 / 4,
    "4:3": 4 / 3,
    "3:2": 3 / 2,
    "16:10": 16 / 10,
    "16:9": 16 / 9,
    "21:9": 64 / 27,
    "32:9": 32 / 9,
}
_NAME_TOLERANCE = 0.03
_SHAPE_TOLERANCE = 0.01
_SCALES = (1.0, 0.77, 0.67, 0.5)
# Other shapes offered with bars, and their usual sizes.
_BAR_SHAPES = {
    "16:9": [(1920, 1080), (1600, 900), (1280, 720)],
    "16:10": [(1920, 1200), (1680, 1050), (1440, 900), (1280, 800)],
    "4:3": [(1600, 1200), (1024, 768), (800, 600)],
}
_COMMON = {
    "16:9": [(3840, 2160), (2560, 1440), (1920, 1080), (1600, 900), (1280, 720)],
    "21:9": [(3440, 1440), (2560, 1080)],
    "16:10": [(2560, 1600), (1920, 1200), (1680, 1050), (1280, 800)],
    "4:3": [(1600, 1200), (1024, 768), (800, 600)],
}


@dataclass(frozen=True)
class Suggestion:
    width: int
    height: int
    label: str


@dataclass(frozen=True)
class SuggestionGroup:
    title: str
    sizes: list[Suggestion]


def aspect_name(width: int, height: int) -> str:
    """Familiar name like "16:9" or "21:9"; else the reduced ratio; "" if not a size."""
    if width <= 0 or height <= 0:
        return ""
    ratio = width / height
    name, named = min(_NAMED.items(), key=lambda item: abs(item[1] - ratio))
    if abs(named - ratio) / named <= _NAME_TOLERANCE:
        return name
    d = gcd(width, height)
    w, h = width // d, height // d
    if w <= 50 and h <= 50:
        return f"{w}:{h}"
    return f"{ratio:.2f}:1"


def same_shape(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """True when two sizes have the same aspect ratio (within 1%)."""
    ra, rb = a[0] / a[1], b[0] / b[1]
    return abs(ra - rb) / rb <= _SHAPE_TOLERANCE


def _even(value: float) -> int:
    return round(value / 2) * 2


def _fit(width: int, height: int, ratio: float) -> tuple[int, int]:
    """Largest size of this ratio that fits on the screen; the rest becomes bars."""
    if width / height >= ratio:
        return _even(height * ratio), height
    return width, _even(width / ratio)


def _label(width: int, height: int, note: str = "") -> str:
    return f"{width} x {height}" + (f" ({note})" if note else "")


def suggest_game_resolutions(monitor: Monitor | None) -> list[SuggestionGroup]:
    """Game sizes worth offering for this monitor, grouped by shape."""
    if monitor is None:
        return [
            SuggestionGroup(name, [Suggestion(w, h, _label(w, h)) for w, h in sizes])
            for name, sizes in _COMMON.items()
        ]
    width, height = monitor.width, monitor.height
    own = [
        Suggestion(
            _even(width * s),
            _even(height * s),
            _label(_even(width * s), _even(height * s), f"{s:.0%}"),
        )
        for s in _SCALES
    ]
    groups = [SuggestionGroup(f"Same shape as your monitor ({aspect_name(width, height)})", own)]
    for name, usual in _BAR_SHAPES.items():
        ratio = usual[0][0] / usual[0][1]
        if same_shape((width, height), usual[0]):
            continue
        fit_w, fit_h = _fit(width, height, ratio)
        sizes = [Suggestion(fit_w, fit_h, _label(fit_w, fit_h, "largest that fits"))]
        sizes += [
            Suggestion(w, h, _label(w, h))
            for w, h in usual
            if w <= fit_w and h <= fit_h and (w, h) != (fit_w, fit_h)
        ]
        groups.append(SuggestionGroup(f"{name} with black bars", sizes))
    return groups
