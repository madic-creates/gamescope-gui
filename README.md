# gamescope-gui

A small desktop app that helps you build the Steam launch options for [gamescope](https://github.com/ValveSoftware/gamescope), the game compositor. It is made for beginners: every option comes with a plain-language explanation of what it does and when you would want it, and ready-made presets give you a good starting point.

gamescope-gui only produces a text string. It never launches games, gamescope or Steam. You copy the result and paste it into Steam yourself.

![gamescope-gui with the "16:9 on a wide screen (black bars)" preset applied on a 21:9 monitor](docs/images/screenshot.png)

## Features

- Plain-language explanations for every option, including warnings about combinations that do not work.
- Presets for common setups, which you can tweak afterwards, and your own presets saved from the current settings.
- Resolution suggestions with the aspect ratio shown, e.g. a 16:9 game with black bars on a 21:9 monitor.
- Detects your monitor and installed gamescope version, and greys out options your gamescope does not support.
- Output is always a single Steam launch options line: `[env vars] gamescope <flags> -- [wrappers] %command% [args]`.

## Install

You need Python 3.11 or newer and, to actually use the result, gamescope.

With [uv](https://docs.astral.sh/uv/):

```
uv tool install git+https://github.com/madic-creates/gamescope-gui
```

With pipx:

```
pipx install git+https://github.com/madic-creates/gamescope-gui
```

On Arch Linux, install [gamescope-gui](https://aur.archlinux.org/packages/gamescope-gui) from the AUR, for example with `paru` (or any other AUR helper):

```
paru -S gamescope-gui
```

If you want the newest changes before they are released, install [gamescope-gui-git](https://aur.archlinux.org/packages/gamescope-gui-git) instead. It builds the latest `main` branch.

Then start it with `gamescope-gui` or from your application menu.

## Usage

1. Start `gamescope-gui` and pick a preset or adjust the options. Hover or read the explanations if you are unsure.
2. Copy the generated launch options.
3. In Steam, right-click the game, choose Properties, then General, and paste the string into the Launch Options field.
4. Start the game from Steam as usual.

## Contributing explanation texts

All options and their texts live in `src/gamescope_gui/data/options.yaml`, and presets in `src/gamescope_gui/data/presets.yaml`. Improving an explanation is just a YAML edit, no Python needed. Each option has a short `summary`, a longer `explanation`, a `when_to_use` hint and optional `warnings`. Write for someone who has never heard of the flag, and never just restate the flag name. The order of entries in `options.yaml` is the order flags appear in the output.

Run the tests with `uv run pytest`.

## Known limitations

- The Flatpak probe (`flatpak run --command=gamescope com.valvesoftware.Steam --help`) is unverified: it was developed on a machine without Flatpak Steam. Please report if it fails on yours.
- There is no Flatpak package of gamescope-gui yet.
- Developed against gamescope 3.17. Older versions get unsupported options greyed out and an update banner; old flag syntax is not translated.

## License

MIT, see [LICENSE](LICENSE).
