import pytest

from gamescope_gui.core.resolution import aspect_name, same_shape, suggest_game_resolutions
from gamescope_gui.core.state import Monitor


@pytest.mark.parametrize(
    ("size", "name"),
    [
        ((1920, 1080), "16:9"),
        ((2560, 1440), "16:9"),
        ((1366, 768), "16:9"),
        ((3440, 1440), "21:9"),
        ((2560, 1080), "21:9"),
        ((5120, 1440), "32:9"),
        ((1920, 1200), "16:10"),
        ((1024, 768), "4:3"),
        ((1280, 1024), "5:4"),
        ((3000, 2000), "3:2"),
        ((1000, 1000), "1:1"),
        ((1998, 1080), "37:20"),
        ((1999, 1080), "1.85:1"),
    ],
)
def test_aspect_name(size, name):
    assert aspect_name(*size) == name


def test_aspect_name_invalid():
    assert aspect_name(0, 1080) == ""


def test_same_shape():
    assert same_shape((1920, 1080), (2560, 1440))
    assert same_shape((3440, 1440), (2648, 1108))
    assert not same_shape((3440, 1440), (2560, 1440))


def sizes(group):
    return [(s.width, s.height) for s in group.sizes]


def test_suggestions_for_ultrawide():
    groups = suggest_game_resolutions(Monitor(3440, 1440, 144))
    assert [g.title for g in groups] == [
        "Same shape as your monitor (21:9)",
        "16:9 with black bars",
        "16:10 with black bars",
        "4:3 with black bars",
    ]
    assert sizes(groups[0]) == [(3440, 1440), (2648, 1108), (2304, 964), (1720, 720)]
    assert [s.label for s in groups[0].sizes][:2] == ["3440 x 1440 (100%)", "2648 x 1108 (77%)"]
    assert sizes(groups[1])[0] == (2560, 1440)
    assert (1920, 1080) in sizes(groups[1])
    assert sizes(groups[2])[0] == (2304, 1440)
    assert sizes(groups[3])[0] == (1920, 1440)


def test_suggestions_for_16_9_skip_own_shape():
    groups = suggest_game_resolutions(Monitor(1920, 1080, 60))
    titles = [g.title for g in groups]
    assert titles[0] == "Same shape as your monitor (16:9)"
    assert "16:9 with black bars" not in titles
    # Narrower shapes on a 16:9 screen keep the height.
    four_three = next(g for g in groups if g.title.startswith("4:3"))
    assert sizes(four_three)[0] == (1440, 1080)


def test_suggestions_for_16_10_keeps_width_for_wider_shape():
    groups = suggest_game_resolutions(Monitor(1920, 1200, 60))
    sixteen_nine = next(g for g in groups if g.title.startswith("16:9"))
    assert sizes(sixteen_nine)[0] == (1920, 1080)


def test_suggestions_without_monitor():
    groups = suggest_game_resolutions(None)
    assert [g.title for g in groups] == ["16:9", "21:9", "16:10", "4:3"]
    assert (2560, 1440) in sizes(groups[0])
    assert (3440, 1440) in sizes(groups[1])
