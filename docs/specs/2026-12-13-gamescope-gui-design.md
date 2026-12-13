# gamescope-gui: Design

Date: 2026-12-13

Status: approved

## Intent

A desktop app for Linux (English UI) that helps people build gamescope launch options for Steam without reading `gamescope --help` or the Arch Wiki. The user clicks together what they want, every option is explained in plain language, and the app outputs a ready-to-paste Steam launch options string (`gamescope ... -- %command%`).

Why: gamescope is powerful (FSR/NIS upscaling, FPS limits, HDR, fixing resolution issues) but its help text is terse and assumes prior knowledge. The tool is meant for other people too, including first-time gamescope users, so it must hold their hand.

## Goals

- Users who know *what they want to achieve* ("upscale with FSR", "cap at 60 fps") get there without knowing flag names.
- Every option has a plain-language explanation, a "When do I need this?" hint and, where relevant, warnings.
- The output is always a valid Steam launch options string that can be copied with one click.
- The app adapts to the installed gamescope version and the user's monitor.
- Option data is easy to maintain when gamescope changes (data file, not code).

## Non-goals

- The app never launches games, gamescope or anything else. It only generates text.
- No output formats other than Steam launch options (no Lutris/Heroic/.desktop output, no plain terminal command) in v1.
- No editing of Steam's config files (`localconfig.vdf`); the user pastes the string themselves.
- No support for embedded/session mode setup (running gamescope as a full session), VR configuration or debug tooling beyond exposing the flags in Advanced.

## Anti-goals (would count as failure even if it works)

- A wall of 100 checkboxes that mirrors `--help`. Beginners must not be overwhelmed.
- Generating a string that silently does nothing or breaks the game launch (e.g. FSR selected but game resolution equals output resolution, or flags the installed gamescope does not know).
- Explanations that just restate the flag name.

## Constraints

- Framework: Python + PySide6 (Qt Widgets). User decision.
- UI language: English.
- Target: Linux desktop (KDE, GNOME, SteamOS desktop mode). Reference gamescope version at time of writing: 3.17.0.
- gamescope may not be installed on the machine running the app. The app must still work (with a notice) using the full option schema.

## Approaches considered

- **A) Schema-driven, Qt Widgets** (chosen by the user). All options and presets live in a data file; the form is generated from it. New gamescope versions mean editing data, not code; explanation texts can be improved by non-programmers via PR; the command builder is pure logic and easy to test. Costs a bit more upfront for the generator; plausibility checks still need code.
- **B) Schema-driven, Qt Quick/QML.** More modern, touch/controller friendly look, but much more complexity (Python/QML bridge), fewer ready form widgets, harder debugging. Not worth it for a form tool.
- **C) Hand-built widgets, no schema.** Fastest first version, but every gamescope change means touching code and explanations are scattered through the code. Works against the goal of a maintained tool for others.

## Design

### Architecture

Three layers, with the core free of Qt so it can be unit tested:

1. **Data** (`data/options.yaml`, `data/presets.yaml`): the option schema and presets.
2. **Core** (pure Python): schema loader/validator, gamescope detection (version + supported flags), state model, command builder, plausibility checks.
3. **UI** (PySide6 Qt Widgets): generated forms, preset picker, explanation panel, warnings, command preview.

### Option schema

One entry per gamescope option. Fields:

- `id`, `flag` (long form preferred, e.g. `--output-width`), `short` (optional, e.g. `-W`)
- `type`: `bool`, `int`, `float`, `enum`, `string`, `path`
- `default` (null = not emitted), `min`/`max`/`step` for numbers, `choices` (value + label + description) for enums
- `category`: e.g. Resolution, Upscaling, Frame rate, Window, Input, HDR, Overlay, Advanced (embedded/VR/debug/reshade/platform)
- `level`: `basic` or `advanced` (advanced hidden until the Advanced toggle is on)
- `label` (human name), `summary` (one line), `explanation` (plain-language paragraph), `when_to_use`, `warnings` (list)
- `since` / `until` (gamescope version range), `requires` (other option ids, e.g. `--hdr-itm-enabled` requires `--hdr-enabled`)
- `detect_default` (optional hook name, e.g. `monitor_width`, `monitor_refresh`)

Detected values are **suggestions, not set values** (my call): they appear as placeholder text and in a "Use my monitor" button, but an untouched form emits nothing for them. A preset that needs them (e.g. FSR needs the output resolution) explicitly sets them from the detected monitor, which makes them real values. Plausibility checks treat detected-but-unset values as known for comparison purposes. Saved user presets store only real values, so applying one on another monitor never silently changes it.

The schema is validated on load (unknown fields, bad types) so a broken PR fails tests, not the app.

### Presets

Goal-oriented starting points, defined in `presets.yaml` as a name, description and a set of option values. Initial set (builder may refine):

- Upscale with FSR (game renders lower, upscaled to monitor resolution)
- Upscale with NIS
- Pixel-perfect / integer scaling (retro and pixel art games)
- Limit FPS
- Fix resolution / ultrawide or games that pick the wrong resolution
- HDR gaming
- Performance overlay (MangoHud via `--mangoapp`)
- Fullscreen borderless window

Choosing a preset fills values; the user can then tweak anything. Presets can be combined where they don't conflict (e.g. FSR + Limit FPS); conflicting values from a later preset override and are highlighted.

### System detection

- **gamescope version:** run `gamescope --version` (version is printed on stderr in a log line) and parse it.
- **Supported flags:** parse `gamescope --help` and compare against the schema. Flags missing in the installed version are shown greyed out with "Not available in your gamescope version (x.y.z)" and never emitted. Flags present in `--help` but not in the schema are listed in an "Unknown options" section in Advanced (flag + raw help text, as free input) so the app does not lag behind new releases.
- **Monitor:** use Qt `QScreen` for resolution and refresh rate of each screen; default output width/height/refresh come from the screen the app window is on, with a picker if there are multiple screens.
- **Flatpak Steam (user decision):** the app checks which Steam installations exist: native Steam and/or Flatpak Steam (`com.valvesoftware.Steam`). Flatpak Steam uses its own gamescope from the `com.valvesoftware.Steam.Utility.gamescope` extension, so version and `--help` are read from that one (e.g. by running gamescope inside the Steam Flatpak's environment; exact mechanism is the builder's to verify). If only one Steam is installed, its gamescope is used automatically. If both are installed, a "Steam installation: Native / Flatpak" selector appears in the header. If Flatpak Steam is installed but the gamescope extension is not, show a hint with the install command (`flatpak install flathub com.valvesoftware.Steam.Utility.gamescope`). Generating for another device (manual target version/monitor) is out of scope for v1.
- **gamescope not installed:** show a banner ("gamescope not found; showing all options for version 3.17.0"), use the schema as-is.
- **Supported version range (my call):** the schema targets 3.17+. Older versions get no special syntax mappings (e.g. the old `-U`/`-Y` FSR/NIS flags); options missing from their `--help` are simply greyed out, plus a banner recommending an update. `since`/`until` stay per option, not per enum choice. Keeps the schema simple and avoids researching per-release flag history.
- **Already running inside gamescope (my call):** if `GAMESCOPE_WAYLAND_DISPLAY` is set or the session is SteamOS Game Mode, show a warning that adding gamescope to launch options nests it and is usually not what you want.

### UI layout

```
+----------------------------------------------------------------+
| gamescope-gui                       [ ] Show advanced options  |
+----------------+-----------------------------------------------+
| Presets        |  Resolution                                    |
|  Upscale (FSR) |   Output resolution  [2560] x [1440]  (i)      |
|  Limit FPS     |   Game resolution    [1920] x [1080]  (i)      |
|  HDR gaming    |  Upscaling                                     |
|  ...           |   Scaler  [fit v]   Filter [FSR v]  (i)        |
| -------------- |   Sharpness  [---o------] 5                     |
| Categories     |  Frame rate                                    |
|  Resolution    |   ...                                          |
|  Upscaling     +-----------------------------------------------+
|  Frame rate    | Explanation: (selected option)                 |
|  HDR ...       | What it does / When to use it / Warnings       |
+----------------+-----------------------------------------------+
| ! FSR has no effect: game resolution equals output resolution  |
| Other launch options: [mangohud                        ]       |
| gamescope -W 2560 -H 1440 -w 1920 -h 1080 -F fsr -- %command%  |
|                                        [Copy] [Reset]          |
+----------------------------------------------------------------+
```

- Left: presets on top, category navigation below.
- Center: generated form for the categories, only basic options unless Advanced is on.
- Explanation panel: shows the focused/hovered option's explanation, when-to-use and warnings. Tooltips carry the one-line summary.
- Bottom: warnings list, extra launch options field, live command preview (read-only, monospace), Copy and Reset buttons.
- Options that are set (differ from "not emitted") are visibly marked so users see what will end up in the command.

### Command builder

- Emits only options whose value differs from "not set", in a stable order (schema order), long or short flags per a setting (default: short where available, since that's what most guides use; builder's call).
- Output form: `[env vars] gamescope <flags> -- [wrappers] %command% [args]`.
- **Other launch options field:** free text the user already had in Steam. The builder splits it into: environment variables (`KEY=value` tokens at the start) which go before `gamescope`, wrappers (e.g. `mangohud`, `gamemoderun`) which go after `--` and before `%command%`, and anything after an existing `%command%` which stays after it. If the user pastes a string that already contains `gamescope ... --`, the app offers to import those flags into the form instead.
- Quoting: values with spaces or shell metacharacters are quoted (`shlex.quote`).

### Plausibility checks

Implemented in code, each with a severity (info/warning) and a message shown in the warnings list and next to the affected option. Initial set:

- Upscaling filter set but game resolution is not lower than output resolution (no effect).
- Game resolution larger than output resolution.
- Only one of width/height set.
- `requires` not satisfied (e.g. inverse tone mapping without HDR).
- HDR enabled: reminder about the Gamescope WSI layer and that the display must support HDR.
- Mangohud in other launch options while `--mangoapp` is set (double overlay).
- Frame rate limit / refresh values that do not make sense against the monitor refresh rate.

### Persistence

- The last state is restored on start (Qt `QSettings`).
- Users can save the current settings as their own preset (e.g. "Elden Ring"); it appears at the end of the preset list and is applied like any preset (merged into the current settings, its other launch options replace the field when set). Stored as JSON in `~/.config/gamescope-gui/presets/`. Changed on 2026-12-13 by user decision: this replaces the earlier separate "Profiles" menu.

### Packaging

- v1: runnable via `pipx`/`uv tool` from the repo and an AUR package. Flatpak later (needs `flatpak-spawn --host` for reading `gamescope --help`; monitor detection works inside the sandbox).

### Testing

- Core is unit tested with pytest: schema validation, help parsing (with a stored `--help` fixture from 3.17.0), command builder (including the launch options splitting and quoting), plausibility checks, preset merging.
- UI: smoke tests with `pytest-qt` (app starts, preset fills form, preview updates, copy puts text on clipboard).

## Decided by the user

- PySide6, English UI, meant for other people, so lots of hand-holding.
- Output: Steam launch options only. The app never launches anything.
- Approach A: schema-driven with Qt Widgets.
- License: MIT.
- Detect both native and Flatpak Steam's gamescope; no manual target device in v1.

## My calls (correct me)

- Presets as the main entry point, Advanced toggle hiding embedded/VR/debug/reshade/platform options.
- Version-aware via `--help` parsing, with greyed-out unsupported flags and an "Unknown options" fallback.
- "Other launch options" field with env/wrapper splitting and import of existing gamescope strings.
- Own presets (formerly named profiles) stored in `~/.config/gamescope-gui/presets/`.
- Packaging order: pipx/uv + AUR first, Flatpak later.
- Full support for gamescope 3.17+, older versions only get greyed-out flags.
- Monitor-detected values are suggestions until a preset or the user sets them.
- Warning when running inside a gamescope session (Steam Deck Game Mode).

## Left to the builder

- Exact project layout, YAML vs. JSON for the schema, tooling (uv, ruff).
- Final wording of explanations (must meet the "plain language, not a restatement" bar; sources: gamescope README/--help and the Arch Wiki page).
- Visual polish, icons, exact widget choice per type.
- Short vs. long flags default.
