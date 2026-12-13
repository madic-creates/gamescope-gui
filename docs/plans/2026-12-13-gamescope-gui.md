# gamescope-gui Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A PySide6 desktop app that lets beginners build gamescope Steam launch options from presets and explained options, adapted to their installed gamescope (native or Flatpak Steam).

**Architecture:** Option data lives in YAML (`options.yaml`, `presets.yaml`). A Qt-free core (`gamescope_gui.core`) loads and validates it, detects the installed gamescope, holds state, builds the command and runs plausibility checks. A Qt Widgets UI (`gamescope_gui.ui`) generates the form from the schema and shows explanations, warnings and a live preview.

**Tech Stack:** Python >= 3.11, PySide6, PyYAML, uv, pytest, pytest-qt, ruff.

**Spec:** `docs/specs/2026-12-13-gamescope-gui-design.md`

## Global Constraints

- UI text is English. Explanations must be plain language, never a restatement of the flag name.
- The app never launches games, gamescope or Steam. The only subprocesses allowed are read-only probes (`gamescope --help`, `flatpak info ...`, `flatpak run --command=gamescope com.valvesoftware.Steam --help`), each with a 5 s timeout.
- Output is only a Steam launch options string: `[env vars] gamescope <flags> -- [wrappers] %command% [args]`.
- Reference gamescope version: 3.17.0. Full support for 3.17+; older versions get unsupported flags greyed out plus an update banner, no old-syntax mapping.
- Flags not in the installed gamescope's `--help` are never emitted.
- Detected monitor values are suggestions; an untouched form emits nothing for them.
- `core` must not import PySide6.
- License: MIT.
- Commit messages: conventional style (`feat:`, `test:`, `chore:`), no attribution lines.

## Review Focus

1. Pasted launch options with unbalanced quotes (e.g. `FOO="bar %command%`): must not crash; show a warning and append the raw text unchanged after `gamescope ... --` instead of splitting it. Test in Task 5.
2. Existing args after `%command%` (`mangohud %command% -novid -dx11`) must survive exactly. Test in Task 5.
3. gamescope probe that hangs, exits non-zero, or prints help on stderr with ANSI colour codes: parse stdout+stderr with ANSI stripped; on timeout/failure fall back to "unknown version" (schema as-is, banner). Test in Task 4.
4. Floats must be emitted with `.` regardless of locale (`-s 1.5`, never `1,5`), and ints without `.0`. Test in Task 5.
5. A profile or restored state containing flags the current gamescope lacks: values kept in state, shown greyed out, not emitted. Test in Task 5 (builder) and Task 8 (profile round trip).

______________________________________________________________________

## File Structure

```
pyproject.toml                     uv project, deps, entry point gamescope-gui = gamescope_gui.__main__:main
LICENSE                            MIT
README.md                          install + usage
packaging/aur/PKGBUILD
src/gamescope_gui/__init__.py
src/gamescope_gui/__main__.py      main(): QApplication + MainWindow
src/gamescope_gui/data/options.yaml
src/gamescope_gui/data/presets.yaml
src/gamescope_gui/core/schema.py   Option, Choice, load_options, SchemaError, CATEGORIES
src/gamescope_gui/core/helpparse.py parse_version, parse_help, HelpFlag, strip_ansi
src/gamescope_gui/core/detect.py   SteamInstall, GamescopeInfo, detect_installs, probe_gamescope, inside_gamescope_session
src/gamescope_gui/core/state.py    State, Monitor
src/gamescope_gui/core/command.py  LaunchParts, split_launch_options, build_command, import_gamescope_args, format_value
src/gamescope_gui/core/presets.py  Preset, load_presets, apply_preset
src/gamescope_gui/core/checks.py   Issue, CheckContext, run_checks
src/gamescope_gui/core/profiles.py save_profile, load_profile, list_profiles, delete_profile
src/gamescope_gui/ui/option_widgets.py  make_option_widget (per type)
src/gamescope_gui/ui/main_window.py     MainWindow
src/gamescope_gui/ui/side_panel.py      presets + category navigation
src/gamescope_gui/ui/explanation_panel.py
src/gamescope_gui/ui/command_bar.py     warnings, other launch options, preview, Copy/Reset
tests/fixtures/help-3.17.0.txt     raw `gamescope --help` output (stderr+stdout, with ANSI) from 3.17.0
tests/core/test_*.py
tests/ui/test_*.py
```

______________________________________________________________________

### Task 1: Project scaffold and option schema loader

**Files:**

- Create: `pyproject.toml`, `LICENSE`, `.gitignore`, `src/gamescope_gui/__init__.py`, `src/gamescope_gui/core/__init__.py`, `src/gamescope_gui/core/schema.py`, `src/gamescope_gui/data/options.yaml` (3 seed options only: `output_width`, `filter`, `fullscreen`)
- Test: `tests/core/test_schema.py`

**Interfaces:**

- Produces:

  - `CATEGORIES: tuple[str, ...] = ("Resolution", "Upscaling", "Frame rate", "Window", "Input", "HDR", "Overlay", "Advanced")`
  - `@dataclass(frozen=True) Choice(value: str, label: str, description: str)`
  - `@dataclass(frozen=True) Option(id: str, flag: str, short: str | None, type: Literal["bool","int","float","enum","string","path"], label: str, summary: str, explanation: str, when_to_use: str, category: str, level: Literal["basic","advanced"], default: Any = None, min: float | None = None, max: float | None = None, step: float | None = None, choices: tuple[Choice, ...] = (), warnings: tuple[str, ...] = (), since: str | None = None, until: str | None = None, requires: tuple[str, ...] = (), detect_default: str | None = None)`
  - `class SchemaError(ValueError)` (message names the option id and field)
  - `load_options(path: Path | None = None) -> list[Option]` (default: packaged `data/options.yaml` via `importlib.resources`; order preserved)
  - `DETECT_HOOKS = {"monitor_width", "monitor_height", "monitor_refresh"}`

- [ ] **Step 1: Scaffold.** `uv init --lib --name gamescope-gui`, src layout, add deps `pyside6`, `pyyaml`; dev deps `pytest`, `pytest-qt`, `ruff`. MIT `LICENSE`. Package data must include `data/*.yaml`.

- [ ] **Step 2: Write failing tests** in `tests/core/test_schema.py`:

  - `test_loads_packaged_options`: `load_options()` returns options with ids `["output_width","filter","fullscreen"]` in file order.
  - `test_enum_choices_parsed`: `filter` has a choice with `value == "fsr"`.
  - `test_unknown_field_rejected`: YAML with an extra key `foo` raises `SchemaError` mentioning the id and `foo`.
  - `test_bad_type_rejected`: `type: number` raises `SchemaError`.
  - `test_enum_without_choices_rejected`, `test_unknown_category_rejected`, `test_duplicate_id_rejected`, `test_requires_unknown_id_rejected`, `test_unknown_detect_hook_rejected`.

- [ ] **Step 3: Run** `uv run pytest tests/core/test_schema.py -v`. Expected: FAIL (module missing).

- [ ] **Step 4: Implement** `schema.py` and the 3 seed options (real explanations, flags from 3.17 help: `--output-width`/`-W`, `--filter`/`-F` with choices linear, nearest, fsr, nis, pixel, sgsr, `--fullscreen`/`-f`).

- [ ] **Step 5: Run** tests. Expected: PASS. `uv run ruff check` clean.

- [ ] **Step 6: Commit** `feat: project scaffold and option schema loader`.

### Task 2: Help and version parsing

**Files:**

- Create: `src/gamescope_gui/core/helpparse.py`, `tests/fixtures/help-3.17.0.txt`
- Test: `tests/core/test_helpparse.py`

**Interfaces:**

- Produces:

  - `strip_ansi(text: str) -> str`
  - `parse_version(text: str) -> tuple[int, int, int] | None` (regex `gamescope version (\d+)\.(\d+)\.(\d+)`)
  - `@dataclass(frozen=True) HelpFlag(long: str, short: str | None, aliases: tuple[str, ...], text: str)`
  - `parse_help(text: str) -> dict[str, HelpFlag]` keyed by long flag (`"--output-width"`); aliases also keyed (`"--fsr-sharpness"` maps to the same HelpFlag as `"--sharpness"`).

- [ ] **Step 1: Capture fixture:** `gamescope --help > tests/fixtures/help-3.17.0.txt 2>&1` (keep ANSI codes as-is).

- [ ] **Step 2: Write failing tests:**

  - `test_parse_version_from_fixture == (3, 17, 0)`; `test_parse_version_none` on `"foo"`.
  - `test_short_and_long`: `parse_help(fixture)["--output-width"].short == "-W"`.
  - `test_alias`: `"--fsr-sharpness"` and `"--sharpness"` both present, same `long`.
  - `test_continuation_lines`: `"--filter"` text contains `"AMD FidelityFX"`.
  - `test_sections_covered`: `"--vr-scrolls-speed"`, `"--hdr-debug-heatmap"`, `"--keep-alive"`, `"--mura-map"` present.
  - `test_keyboard_shortcuts_ignored`: no key starts with `"Super"`; total count between 100 and 120.
  - `test_tab_separated_line`: `"--vr-app-overlay-key"` present (fixture line uses tabs).

- [ ] **Step 3: Run** `uv run pytest tests/core/test_helpparse.py -v`. Expected: FAIL.

- [ ] **Step 4: Implement.** A flag line is indented and starts with `-`; columns may be separated by spaces or tabs; continuation lines are deeper-indented lines that do not start with `-`. Stop at the `Keyboard shortcuts:` header.

- [ ] **Step 5: Run** tests. Expected: PASS.

- [ ] **Step 6: Commit** `feat: parse gamescope help and version`.

### Task 3: Full option data for 3.17

**Files:**

- Modify: `src/gamescope_gui/data/options.yaml`
- Test: `tests/core/test_options_data.py`

**Interfaces:**

- Consumes: `load_options`, `parse_help`.

- Produces: option ids used by later tasks (must exist exactly): `output_width`, `output_height`, `nested_width`, `nested_height`, `nested_refresh`, `scaler`, `filter`, `sharpness`, `framerate_limit`, `fullscreen`, `borderless`, `grab`, `force_grab_cursor`, `mouse_sensitivity`, `hide_cursor_delay`, `hdr_enabled`, `hdr_itm_enabled` (requires `hdr_enabled`), `hdr_sdr_content_nits`, `hdr_itm_sdr_nits`, `hdr_itm_target_nits`, `mangoapp`, `adaptive_sync`, `expose_wayland`, `force_windows_fullscreen`, `backend`, `steam`, `rt`. Everything else from the 3.17 help (embedded, VR, debug, reshade, Steam Deck, platform, `--cursor`, `--ready-fd`, `--stats-path`, etc.) is `level: advanced`, `category: Advanced`.

- [ ] **Step 1: Write failing tests:**

  - `test_every_help_flag_covered`: every long flag in `parse_help(fixture)` (minus `--help`, minus aliases) is the `flag` of some option.
  - `test_every_option_in_help`: every option flag exists in the fixture.
  - `test_short_flags_match_help`: option `short` equals the help's short.
  - `test_explanations_meaningful`: for every option, `len(explanation) >= 60`, `explanation.lower() != label.lower()`, `when_to_use` non-empty.
  - `test_basic_ids_present`: the id list above exists with `level == "basic"`.
  - `test_detect_hooks`: `output_width.detect_default == "monitor_width"`, `output_height` `monitor_height`, `nested_refresh` `monitor_refresh`.

- [ ] **Step 2: Run** `uv run pytest tests/core/test_options_data.py -v`. Expected: FAIL.

- [ ] **Step 3: Write the data.** Sources: fixture help text, gamescope README (https://github.com/ValveSoftware/gamescope), Arch Wiki Gamescope page. Ranges from help where given (sharpness 0..20 where 0 is sharpest, hdr nits defaults/max). Warnings, e.g. `hdr_enabled`: needs the Gamescope WSI layer and an HDR display; `mangoapp`: do not also run mangohud.

- [ ] **Step 4: Run** tests. Expected: PASS.

- [ ] **Step 5: Commit** `feat: option data for gamescope 3.17`.

### Task 4: System detection

**Files:**

- Create: `src/gamescope_gui/core/detect.py`
- Test: `tests/core/test_detect.py`

**Interfaces:**

- Consumes: `strip_ansi`, `parse_version`, `parse_help`, `HelpFlag`.

- Produces:

  - `class SteamInstall(Enum): NATIVE = "native"; FLATPAK = "flatpak"`
  - `@dataclass(frozen=True) ProbeResult(returncode: int, output: str)`; `Runner = Callable[[list[str]], ProbeResult]`; `default_runner(cmd) -> ProbeResult` (subprocess, stdout+stderr merged, 5 s timeout; timeout/OSError gives `ProbeResult(-1, "")`)
  - `@dataclass(frozen=True) GamescopeInfo(install: SteamInstall, available: bool, version: tuple[int,int,int] | None, flags: dict[str, HelpFlag] | None, hint: str | None)` (`flags is None` means unknown: treat all schema flags as available)
  - `detect_installs(runner: Runner = default_runner, which: Callable[[str], str | None] = shutil.which) -> list[SteamInstall]`
  - `probe_gamescope(install: SteamInstall, runner: Runner = default_runner, which=shutil.which) -> GamescopeInfo`
  - `inside_gamescope_session(env: Mapping[str, str]) -> bool`
  - `FLATPAK_EXTENSION_INSTALL = "flatpak install flathub com.valvesoftware.Steam.Utility.gamescope"`

- [ ] **Step 1: Write failing tests** (fake runner/which, no real subprocess):

  - `test_native_only`: `which("steam")` set, `flatpak info com.valvesoftware.Steam` rc 1 -> `[NATIVE]`.
  - `test_both`: -> `[NATIVE, FLATPAK]`; `test_none` -> `[]`.
  - `test_probe_native_parses_fixture`: runner returns fixture for `["gamescope","--help"]` -> `version == (3,17,0)`, `"--output-width" in flags`.
  - `test_probe_native_missing`: `which("gamescope") is None` -> `available False`, `flags None`, hint mentions installing gamescope.
  - `test_probe_flatpak_without_extension`: `flatpak info com.valvesoftware.Steam.Utility.gamescope` rc 1 -> `available False`, `hint == FLATPAK_EXTENSION_INSTALL`.
  - `test_probe_flatpak_uses_steam_env`: runner records `["flatpak","run","--command=gamescope","com.valvesoftware.Steam","--help"]`.
  - `test_probe_timeout`: runner returns `ProbeResult(-1, "")` -> `available True` (binary exists), `version None`, `flags None`.
  - `test_probe_nonzero_with_help_on_stderr`: rc 1 but fixture output -> flags parsed (gamescope may exit non-zero on `--help`).
  - `test_inside_session`: `{"GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"}` -> True; `{"XDG_CURRENT_DESKTOP": "gamescope"}` -> True; `{}` -> False.

- [ ] **Step 2: Run** `uv run pytest tests/core/test_detect.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement.**

- [ ] **Step 4: Run** tests. Expected: PASS.

- [ ] **Step 5: Manual check of the Flatpak mechanism** (spec leaves it to verify). On a machine with Flatpak Steam + extension run `flatpak run --command=gamescope com.valvesoftware.Steam --help`. If it fails, find the working invocation and adjust `probe_gamescope` and its test. If no such machine is available, log it as an open item in td and the README "Known limitations".

- [ ] **Step 6: Commit** `feat: detect native and Flatpak Steam gamescope`.

### Task 5: State and command builder

**Files:**

- Create: `src/gamescope_gui/core/state.py`, `src/gamescope_gui/core/command.py`
- Test: `tests/core/test_command.py`

**Interfaces:**

- Consumes: `Option`, `load_options`, `HelpFlag`.

- Produces:

  - `@dataclass(frozen=True) Monitor(width: int, height: int, refresh: int)`
  - `@dataclass State(values: dict[str, Any] = {}, extra_flags: dict[str, str] = {}, other_launch_options: str = "")` (`values` holds only set options; `extra_flags` maps unknown long flag to value, `""` for no value). Methods: `to_dict() -> dict`, `State.from_dict(d) -> State`.
  - `format_value(option: Option, value: Any) -> str` (float: `repr`-style with `.`, trailing `.0` removed only for ints; enum: choice value)
  - `@dataclass(frozen=True) LaunchParts(env: list[str], wrappers: list[str], after_command: list[str], gamescope_args: list[str] | None, raw: str, parse_error: str | None)`
  - `split_launch_options(text: str) -> LaunchParts`
  - `build_command(options: list[Option], state: State, available_flags: Mapping[str, HelpFlag] | None, prefer_short: bool = True) -> str`
  - `import_gamescope_args(options: list[Option], args: list[str]) -> tuple[dict[str, Any], dict[str, str]]` (known values, unknown flags)

- [ ] **Step 1: Write failing tests:**

  - `test_empty_state`: `build_command(opts, State(), None) == "gamescope -- %command%"`.
  - `test_basic`: values `{output_width:2560, output_height:1440, nested_width:1920, nested_height:1080, filter:"fsr"}` -> `"gamescope -W 2560 -H 1440 -w 1920 -h 1080 -F fsr -- %command%"` (schema order).
  - `test_long_flags`: `prefer_short=False` -> `--output-width 2560 ...`.
  - `test_bool_flag`: `fullscreen: True` -> `-f`; `False` -> omitted.
  - `test_float_format`: `mouse_sensitivity: 1.5` -> `-s 1.5` under `locale.setlocale(LC_NUMERIC, "de_DE.UTF-8")` if available (skip otherwise); `sharpness: 5` -> `--sharpness 5`.
  - `test_unavailable_not_emitted`: `available_flags` without `--hdr-enabled`, `hdr_enabled: True` -> no `--hdr-enabled`; value still in `state.values`.
  - `test_quoting`: path option with space -> `shlex.quote`d.
  - `test_extra_flags`: `{"--new-flag": "3", "--toggle": ""}` -> `--new-flag 3 --toggle` appended after schema flags.
  - `test_env_and_wrappers`: other = `"PROTON_LOG=1 DXVK_HUD=fps mangohud gamemoderun %command% -novid -dx11"` -> `"PROTON_LOG=1 DXVK_HUD=fps gamescope -f -- mangohud gamemoderun %command% -novid -dx11"`.
  - `test_wrappers_without_command`: `"mangohud"` -> `... -- mangohud %command%`.
  - `test_existing_gamescope_detected`: `"gamescope -W 1920 -f -- %command%"` -> `gamescope_args == ["-W","1920","-f"]`.
  - `test_unbalanced_quotes`: `'FOO="bar %command%'` -> `parse_error` set, no exception; `build_command` appends the raw text after `-- ` without `%command%` duplication.
  - `test_import_args`: `["-W","1920","-F","fsr","-f","--weird","2"]` -> `({"output_width":1920,"filter":"fsr","fullscreen":True}, {"--weird":"2"})`.
  - `test_state_roundtrip`: `State.from_dict(s.to_dict()) == s`.

- [ ] **Step 2: Run** `uv run pytest tests/core/test_command.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** `split_launch_options`: `shlex.split`; leading `KEY=value` tokens are env; if a `gamescope` token appears, the tokens up to `--` are `gamescope_args`; tokens before `%command%` are wrappers, after are `after_command`; no `%command%` means all non-env tokens are wrappers. On `ValueError` from shlex set `parse_error`.

- [ ] **Step 4: Run** tests. Expected: PASS.

- [ ] **Step 5: Commit** `feat: state model and command builder`.

### Task 6: Presets

**Files:**

- Create: `src/gamescope_gui/core/presets.py`, `src/gamescope_gui/data/presets.yaml`
- Test: `tests/core/test_presets.py`

**Interfaces:**

- Consumes: `Option`, `State`, `Monitor`.

- Produces:

  - `@dataclass(frozen=True) Preset(id: str, name: str, description: str, values: dict[str, Any])`. A value may be a string `"$monitor_width"`, `"$monitor_height"`, `"$monitor_refresh"`, or `"$monitor_width*0.67"`-style scaled hook (rounded to even int).
  - `load_presets(options: list[Option], path: Path | None = None) -> list[Preset]` (validates ids against options; raises `SchemaError`)
  - `apply_preset(state: State, preset: Preset, monitor: Monitor | None) -> tuple[State, list[str]]` returns new state and ids whose existing value was overridden. Hooks with `monitor is None` are skipped.

- [ ] **Step 1: Write failing tests:**

  - `test_packaged_presets`: ids exactly `["fsr","nis","integer","limit_fps","fix_resolution","hdr","overlay","borderless_fullscreen"]`.
  - `test_fsr_uses_monitor`: monitor 2560x1440@144 -> `output_width 2560`, `output_height 1440`, `nested_width` < 2560 and even, `filter "fsr"`, `fullscreen True`.
  - `test_combine_no_conflict`: fsr then limit_fps -> both sets present, conflicts `[]`.
  - `test_conflict_reported`: fsr then nis -> `filter == "nis"`, conflicts contains `"filter"`.
  - `test_no_monitor`: fsr with `None` -> no width/height keys, filter set.
  - `test_unknown_option_rejected`: preset referencing `nope` raises `SchemaError`.

- [ ] **Step 2: Run** `uv run pytest tests/core/test_presets.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement** and write `presets.yaml` (names/descriptions in beginner language; integer preset: `scaler: integer`, `filter: pixel`; limit_fps: `nested_refresh: 60` (the `-r` game refresh rate caps the game's FPS), description tells users to adjust the number).

- [ ] **Step 4: Run** tests. Expected: PASS.

- [ ] **Step 5: Commit** `feat: goal-oriented presets`.

### Task 7: Plausibility checks

**Files:**

- Create: `src/gamescope_gui/core/checks.py`
- Test: `tests/core/test_checks.py`

**Interfaces:**

- Consumes: `Option`, `State`, `Monitor`, `split_launch_options`.

- Produces:

  - `@dataclass(frozen=True) Issue(severity: Literal["info","warning"], message: str, option_ids: tuple[str, ...])`
  - `@dataclass(frozen=True) CheckContext(monitor: Monitor | None, inside_gamescope: bool, version: tuple[int,int,int] | None)`
  - `run_checks(options: list[Option], state: State, ctx: CheckContext) -> list[Issue]`

- [ ] **Step 1: Write failing tests** (one per rule, plus a clean state returning `[]`):

  - `test_upscale_no_effect`: filter fsr, nested == output -> warning on `("filter",)`; also when output unset but monitor 1920x1080 and nested 1920x1080 (monitor counts as known).
  - `test_game_larger_than_output` -> warning.
  - `test_only_width_set` (output and nested pairs) -> warning.
  - `test_requires`: `hdr_itm_enabled` without `hdr_enabled` -> warning naming both.
  - `test_hdr_reminder` -> info mentioning "WSI".
  - `test_double_overlay`: `mangoapp` + `"mangohud %command%"` -> warning.
  - `test_refresh_above_monitor`: `nested_refresh 240` with monitor 144 -> info.
  - `test_inside_gamescope` -> warning about nesting.
  - `test_old_version`: version (3,14,0) -> info recommending update to 3.17+.
  - `test_launch_options_parse_error` -> warning.
  - `test_clean`: empty state, monitor, not inside -> `[]`.

- [ ] **Step 2: Run** `uv run pytest tests/core/test_checks.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement** each rule as a small function; `run_checks` concatenates in a fixed order.

- [ ] **Step 4: Run** tests. Expected: PASS.

- [ ] **Step 5: Commit** `feat: plausibility checks`.

### Task 8: Profiles

**Files:**

- Create: `src/gamescope_gui/core/profiles.py`
- Test: `tests/core/test_profiles.py`

**Interfaces:**

- Consumes: `State`.

- Produces: `profiles_dir() -> Path` (`$XDG_CONFIG_HOME/gamescope-gui/profiles`, fallback `~/.config/...`); `save_profile(name: str, state: State, directory: Path | None = None) -> Path`; `load_profile(name: str, directory=None) -> State`; `list_profiles(directory=None) -> list[str]` (sorted); `delete_profile(name: str, directory=None) -> None`. Files are `<slug>.json` containing `{"name": ..., "state": State.to_dict(), "format": 1}`.

- [ ] **Step 1: Write failing tests** (tmp_path): round trip; name with spaces/slashes (`"Elden Ring / DX12"`) saved and listed by display name; overwrite same name; delete; corrupt JSON file is skipped by `list_profiles` and `load_profile` raises `ValueError`; profile with a flag unknown to current available flags loads with value intact.

- [ ] **Step 2: Run** `uv run pytest tests/core/test_profiles.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement.**

- [ ] **Step 4: Run** tests. Expected: PASS.

- [ ] **Step 5: Commit** `feat: named profiles`.

### Task 9: Generated form and live preview

**Files:**

- Create: `src/gamescope_gui/__main__.py`, `src/gamescope_gui/ui/__init__.py`, `src/gamescope_gui/ui/option_widgets.py`, `src/gamescope_gui/ui/main_window.py`, `src/gamescope_gui/ui/command_bar.py`
- Test: `tests/ui/test_form.py`

**Interfaces:**

- Consumes: everything in core.

- Produces:

  - `class OptionWidget(QWidget)`: signal `value_changed(str, object)` (id, value or `None` when cleared); `set_value(value: Any | None)`; `set_available(available: bool, reason: str | None)`; `set_suggestion(value: Any | None)` (placeholder text, not a value); property `option: Option`. Every widget has a clear button; "set" widgets are visibly marked (bold label).
  - `make_option_widget(option: Option) -> OptionWidget` (bool: QCheckBox; int/float: spin box + clear, `None` until touched; enum: QComboBox with leading "(not set)"; string/path: QLineEdit, path with browse button).
  - `class MainWindow(QMainWindow)`: `__init__(options, presets, infos: list[GamescopeInfo], monitor: Monitor | None, env: Mapping[str,str], settings: QSettings | None = None)`; `state() -> State`; `set_state(State)`; `command_text() -> str`; `option_widget(id) -> OptionWidget`; `show_advanced(bool)`.
  - `class CommandBar(QWidget)`: preview (read-only monospace QPlainTextEdit), other launch options QLineEdit, issues list, Copy and Reset buttons.
  - `main()` in `__main__.py`: builds QApplication, loads data, runs detection, takes monitor from `QGuiApplication.primaryScreen()`.

- [ ] **Step 1: Write failing tests** (pytest-qt `qtbot`, fake infos with fixture flags, monitor 2560x1440@144):

  - `test_form_has_basic_only`: advanced options hidden until `show_advanced(True)`.
  - `test_preview_updates`: set `output_width` widget to 1920 -> `command_text()` contains `-W 1920`.
  - `test_untouched_emits_nothing`: fresh window -> `command_text() == "gamescope -- %command%"`; `output_width` shows suggestion `2560`.
  - `test_unavailable_greyed`: infos without `--hdr-enabled` -> widget disabled, tooltip mentions version.
  - `test_copy`: click Copy -> `QGuiApplication.clipboard().text() == command_text()`.
  - `test_reset`: Reset -> state empty.
  - `test_other_launch_options`: typing `mangohud %command%` -> preview ends with `-- mangohud %command%`.

- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen uv run pytest tests/ui/test_form.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** Form: one QGroupBox per category inside a QScrollArea; options in schema order.

- [ ] **Step 4: Run** tests. Expected: PASS. Also `uv run gamescope-gui` starts and shows the form (manual).

- [ ] **Step 5: Commit** `feat: generated option form with live preview`.

### Task 10: Hand-holding UI (presets, explanations, warnings, installs, persistence)

**Files:**

- Create: `src/gamescope_gui/ui/side_panel.py`, `src/gamescope_gui/ui/explanation_panel.py`
- Modify: `src/gamescope_gui/ui/main_window.py`, `src/gamescope_gui/ui/command_bar.py`
- Test: `tests/ui/test_handholding.py`

**Interfaces:**

- Consumes: Task 9 classes, `apply_preset`, `run_checks`, `import_gamescope_args`, profiles API.

- Produces: `MainWindow.apply_preset(preset_id: str)`, `MainWindow.selected_install() -> SteamInstall | None`, `ExplanationPanel.show_option(option: Option)`, `MainWindow.issues() -> list[Issue]`.

- [ ] **Step 1: Write failing tests:**

  - `test_preset_fills_form`: clicking "Upscale with FSR" sets filter fsr and output 2560x1440; overridden ids from a second conflicting preset are highlighted (widget property `overridden == True`).
  - `test_explanation_on_focus`: focusing the `filter` widget shows its explanation, when-to-use and warnings in the panel.
  - `test_issues_shown`: fsr with equal resolutions -> issue listed in the command bar and marker on `filter` widget.
  - `test_install_selector`: infos for native+flatpak -> selector visible; switching to flatpak re-evaluates availability. Single install -> selector hidden.
  - `test_banners`: gamescope missing -> banner text contains "gamescope not found"; flatpak without extension -> banner contains `FLATPAK_EXTENSION_INSTALL`; inside session -> nesting warning.
  - `test_import_offer`: other launch options `gamescope -W 1920 -- %command%` -> "Import" button appears; clicking moves `-W 1920` into the form and removes it from the field.
  - `test_unknown_options_section`: flag in help but not in schema shows in Advanced "Unknown options" with raw help text; entering a value adds it to `extra_flags`.
  - `test_state_restored`: with a temp `QSettings`, closing and reopening the window restores state.
  - `test_profiles`: save as "Test", reset, load "Test" restores values (profiles dir monkeypatched to tmp_path).

- [ ] **Step 2: Run** `QT_QPA_PLATFORM=offscreen uv run pytest tests/ui/test_handholding.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** Layout per spec mockup: left side panel (presets list on top, category list below scrolls the form), center form, explanation panel under the form, command bar at the bottom, header with Advanced toggle and install selector. Profiles via a "Profiles" menu (Save as, Load, Delete).

- [ ] **Step 4: Run** full suite `QT_QPA_PLATFORM=offscreen uv run pytest -v`. Expected: PASS. Manual: start the app, apply FSR preset, copy, paste into Steam launch options of a game, game starts in gamescope.

- [ ] **Step 5: Commit** `feat: presets, explanations, warnings and profiles in UI`.

### Task 11: Packaging and README

**Files:**

- Create: `README.md`, `packaging/aur/PKGBUILD`, `src/gamescope_gui/data/gamescope-gui.desktop`
- Modify: `pyproject.toml`

**Interfaces:**

- Consumes: entry point `gamescope-gui`.

- [ ] **Step 1:** README: what it does, screenshot placeholder, install via `uv tool install git+<repo>` and `pipx`, AUR, usage (paste into Steam > game > Properties > Launch Options), known limitations (Flatpak mechanism if unverified, no Flatpak package yet), MIT.

- [ ] **Step 2:** PKGBUILD (`python-build`, `python-installer`, deps `pyside6 python-yaml`, optdepends `gamescope`), installs the .desktop file.

- [ ] **Step 3: Verify:** `uv build` produces wheel containing `data/options.yaml` (`unzip -l dist/*.whl | grep options.yaml`); `uv tool install dist/*.whl && gamescope-gui` starts; `makepkg -si` in a temp copy of `packaging/aur` builds (if an Arch system is available).

- [ ] **Step 4: Commit** `chore: packaging and README`.
