"""Plausibility checks: hints about settings that are likely to be pointless or broken."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from os.path import basename
from typing import Literal

from gamescope_gui.core.command import is_valid_value, split_launch_options
from gamescope_gui.core.helpparse import HelpFlag
from gamescope_gui.core.resolution import aspect_name, same_shape
from gamescope_gui.core.schema import Option
from gamescope_gui.core.state import Monitor, State

RECOMMENDED_VERSION = (3, 17, 0)
UPSCALING_FILTERS = ("fsr", "nis", "sgsr", "pixel")


@dataclass(frozen=True)
class Issue:
    severity: Literal["info", "warning"]
    message: str
    option_ids: tuple[str, ...]


@dataclass(frozen=True)
class CheckContext:
    monitor: Monitor | None
    inside_gamescope: bool
    version: tuple[int, int, int] | None
    # Flags of the installed gamescope; None means unknown (everything counts as available).
    available_flags: Mapping[str, HelpFlag] | None = None


def _is_set(state: State, option_id: str) -> bool:
    return state.values.get(option_id) not in (None, False, "")


def _size(state: State, ctx: CheckContext, prefix: str) -> tuple[int, int] | None:
    """Output or game size; the monitor counts as the output size when unset."""
    w = state.values.get(f"{prefix}_width")
    h = state.values.get(f"{prefix}_height")
    if prefix == "output" and w is None and h is None and ctx.monitor is not None:
        return ctx.monitor.width, ctx.monitor.height
    if w is None or h is None:
        return None
    return int(w), int(h)


def _upscale_no_effect(options, state, ctx):
    if state.values.get("filter") not in UPSCALING_FILTERS:
        return []
    game, out = _size(state, ctx, "nested"), _size(state, ctx, "output")
    if game is None or out is None or game != out:
        return []
    return [
        Issue(
            "warning",
            "The upscaling filter does nothing because the game already renders at the "
            "output size. Lower the game width and height to get a benefit, or remove "
            "the filter.",
            ("filter",),
        )
    ]


def _game_larger_than_output(options, state, ctx):
    game, out = _size(state, ctx, "nested"), _size(state, ctx, "output")
    if game is None or out is None or (game[0] <= out[0] and game[1] <= out[1]):
        return []
    return [
        Issue(
            "warning",
            "The game resolution is larger than the output resolution, so the picture is "
            "scaled down and costs performance for no gain. Lower the game width and "
            "height, or raise the output size.",
            ("nested_width", "nested_height", "output_width", "output_height"),
        )
    ]


def _shape_mismatch(options, state, ctx):
    game, out = _size(state, ctx, "nested"), _size(state, ctx, "output")
    if game is None or out is None or min(*game, *out) <= 0 or same_shape(game, out):
        return []
    scaler = state.values.get("scaler")
    if scaler in ("fit", "integer"):
        return []
    shapes = (
        f"The game ({aspect_name(*game)}) and the output ({aspect_name(*out)}) have a "
        "different shape"
    )
    if scaler == "stretch":
        severity = "warning"
        text = f"{shapes}, so Stretch makes the picture look distorted. Use Fit for black bars."
    elif scaler == "fill":
        severity = "info"
        text = f"{shapes}, so Fill cuts off the edges that do not fit. Use Fit for black bars."
    else:
        severity = "info"
        text = (
            f"{shapes}. Set Scaling mode to Fit to be sure the picture keeps its proportions, "
            "with black bars."
        )
    return [Issue(severity, text, ("scaler",))]


def _requires(options, state, ctx):
    labels = {o.id: o.label for o in options}
    issues = []
    for opt in options:
        if not _is_set(state, opt.id):
            continue
        for req in opt.requires:
            if _is_set(state, req):
                continue
            extra = (
                " Gamescope will not start like this."
                if req
                in (
                    "output_height",
                    "nested_height",
                )
                else ""
            )
            issues.append(
                Issue(
                    "warning",
                    f"'{labels[opt.id]}' only works together with '{labels[req]}'. "
                    f"Set '{labels[req]}' as well, or clear '{labels[opt.id]}'.{extra}",
                    (opt.id, req),
                )
            )
    return issues


def _hdr_reminder(options, state, ctx):
    if not _is_set(state, "hdr_enabled"):
        return []
    return [
        Issue(
            "info",
            "HDR needs more than this switch: gamescope sets ENABLE_GAMESCOPE_WSI itself, "
            "but the Gamescope WSI Vulkan layer must be installed (it usually ships with "
            "gamescope), and both your display and the game must support HDR.",
            ("hdr_enabled",),
        )
    ]


def _double_overlay(options, state, ctx):
    if not _is_set(state, "mangoapp"):
        return []
    parts = split_launch_options(state.other_launch_options)
    if parts.parse_error is not None:
        return []
    wrapper = any(basename(t) == "mangohud" for t in parts.wrappers)
    env = any(_mangohud_env_on(t) for t in parts.env)
    if not (wrapper or env):
        return []
    return [
        Issue(
            "warning",
            "Both --mangoapp and MangoHud (a mangohud wrapper or MANGOHUD=1) are set, so "
            "you would get two performance overlays. Remove 'mangohud' or MANGOHUD=1 from "
            "your other launch options, or turn off mangoapp.",
            ("mangoapp",),
        )
    ]


def _mangohud_env_on(token: str) -> bool:
    name, _, value = token.partition("=")
    return name == "MANGOHUD" and value.strip("'\"") not in ("", "0")


def _refresh_above_monitor(options, state, ctx):
    refresh = state.values.get("nested_refresh")
    if refresh is None or ctx.monitor is None or refresh <= ctx.monitor.refresh:
        return []
    return [
        Issue(
            "info",
            f"Game refresh rate (-r) is set to {refresh} Hz, higher than your monitor's "
            f"{ctx.monitor.refresh} Hz, so you will not see the extra frames. Lower it "
            "unless you have a reason.",
            ("nested_refresh",),
        )
    ]


def _inside_gamescope(options, state, ctx):
    if not ctx.inside_gamescope:
        return []
    return [
        Issue(
            "warning",
            "This app is running inside gamescope already (for example in Steam Game "
            "Mode). Nesting another gamescope usually causes problems, so leave gamescope "
            "out of the launch options there.",
            (),
        )
    ]


def _old_version(options, state, ctx):
    if ctx.version is None or ctx.version >= RECOMMENDED_VERSION:
        return []
    found = ".".join(map(str, ctx.version))
    return [
        Issue(
            "info",
            f"Your gamescope is version {found}. Please update to 3.17 or newer; some "
            "options are unavailable on older versions.",
            (),
        )
    ]


def _launch_options_parse_error(options, state, ctx):
    parts = split_launch_options(state.other_launch_options)
    if parts.parse_error is None:
        return []
    return [
        Issue(
            "warning",
            "The other launch options could not be read (likely an unclosed quote). "
            "Fix the quotes; until then they are passed through unchanged.",
            (),
        )
    ]


_RULES: tuple[Callable[[list[Option], State, CheckContext], list[Issue]], ...] = (
    _inside_gamescope,
    _old_version,
    _requires,
    _upscale_no_effect,
    _game_larger_than_output,
    _shape_mismatch,
    _hdr_reminder,
    _double_overlay,
    _refresh_above_monitor,
    _launch_options_parse_error,
)


def _emitted_only(options: list[Option], state: State, ctx: CheckContext) -> State:
    """Drop values that build_command leaves out (flag not available or invalid value)."""
    by_id = {o.id: o for o in options}
    flags = ctx.available_flags

    def emitted(option_id: str, value) -> bool:
        opt = by_id.get(option_id)
        if opt is None:
            return True
        return (flags is None or opt.flag in flags) and is_valid_value(opt, value)

    values = {k: v for k, v in state.values.items() if emitted(k, v)}
    return replace(state, values=values)


def run_checks(options: list[Option], state: State, ctx: CheckContext) -> list[Issue]:
    """Hints only look at what ends up in the command."""
    state = _emitted_only(options, state, ctx)
    issues: list[Issue] = []
    for rule in _RULES:
        issues.extend(rule(options, state, ctx))
    return issues
