from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_gitignore_excludes_local_todos():
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert ".todos/" in lines
