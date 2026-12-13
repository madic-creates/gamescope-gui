# Resolution suggestions and aspect ratio

Date: 2026-12-13

Status: approved in conversation

## Intent

Main use case (user): play a 16:9 game on a 21:9 monitor with black bars left and right, without distortion. In gamescope that means output = monitor size, game = 16:9 size of the same height, scaling mode `fit`. Users should not have to work out these numbers or know that `fit` is needed.

## Goals

1. Show the aspect ratio of the output and the game resolution in the Resolution group (e.g. "Output 3440 x 1440 (21:9)", "Game 2560 x 1440 (16:9)"). An unset output counts as the detected monitor.
2. A "Suggest a game resolution" menu in the Resolution group that sets game width and height in one step. Entries are grouped: same shape as the monitor (100%, 77%, 67%, 50%), then other shapes (16:9, 16:10, 4:3) at the largest size that fits on the monitor, so they show bars instead of distortion. Shapes equal to the monitor's are not repeated. Without a detected monitor it lists common sizes.
3. When game and output shapes differ, a hint says what happens. Verified in gamescope's `calc_scale_factor_scaler`: Auto (without `--max-scale`), Fit, Integer and Fill all keep the proportions from game resolution to output, so the hint is an info about black bars; Stretch distorts, so it is a warning and a button "Keep proportions (Fit)" sets scaling mode to `fit`. Fit and Integer set explicitly show no hint. (Changed 2026-12-13: the first version wrongly assumed Auto might distort and Fill would crop to the output.)
4. A built-in preset "16:9 on a wide screen (black bars)": fullscreen, scaling mode fit, output = monitor, game height = monitor height, game width = monitor height x 16/9.

## Non-goals

Multi-monitor handling, changing the game's own settings, vertical bars for monitors narrower than 16:9 beyond what the fit computation gives.

## Approaches

Considered: (a) preset only, (b) suggestion menu + aspect display only, (c) both plus hint. User picked (c), all four parts.

## Builder's calls

- Aspect names: the nearest of 1:1, 5:4, 4:3, 3:2, 16:10, 16:9, 21:9, 32:9 within 3%, else the reduced ratio (or "1.85:1" when the reduced numbers are large). 21:9 covers 64:27, 43:18 and 12:5 panels.
- Two sizes count as the same shape within 1%.
- Computed sizes are rounded to even numbers, like the preset hooks.
- Logic lives in Qt-free `core/resolution.py`; the widget in `ui/resolution_helper.py`.
