import json
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage

from shapesnip.history import History
from shapesnip.hotkey import HotkeyError, _Windows, parse
from shapesnip.output import file_name, save_png
from shapesnip.settings import Settings

pytestmark = pytest.mark.usefixtures("qapp")


def tile(color="red"):
    image = QImage(20, 10, QImage.Format.Format_ARGB32)
    image.fill(QColor(color))
    return image


def test_history_search_needs_every_word():
    history = History()
    first, second = history.add(tile()), history.add(tile("blue"))
    history.set_text(first, "Bus leaves at 17:20\nfrom the car park")
    history.set_text(second, "100% wool_blend")
    assert [s.id for s in history.search()] == [second, first]
    assert [s.id for s in history.search("park BUS")] == [first]
    assert [s.id for s in history.search("0%")] == [second]
    assert [s.id for s in history.search("l_b")] == [second]
    assert history.search("%") and not history.search("train")


def test_history_limit_and_delete_remove_files():
    history = History()
    numbers = [history.add(tile(), limit=3) for _ in range(5)]
    kept = history.search()
    assert [s.id for s in kept] == numbers[:1:-1]
    folder = kept[0].file.parent
    assert len(list(folder.iterdir())) == 3
    history.delete([kept[0].id])
    assert len(list(folder.iterdir())) == 2
    history.clear()
    assert not history.search() and not list(folder.iterdir())


def test_settings_round_trip_and_bad_values():
    settings = Settings.load()
    settings.outline = True
    settings.save()
    assert Settings.load().outline is True
    Settings.file().write_text(json.dumps({"outline": "yes", "history_limit": -4, "unknown": 1}), "utf-8")
    loaded = Settings.load()
    assert loaded.outline is False and loaded.history_limit == 1
    Settings.file().write_text("not json", "utf-8")
    assert Settings.load() == Settings()


def test_save_adds_a_number_instead_of_overwriting(tmp_path):
    target = tmp_path / "new" / file_name(datetime(2026, 1, 2, 3, 4, 5))
    saved = [save_png(tile(), target).name for _ in range(3)]
    assert saved == ["snip_20260102_030405.png", "snip_20260102_030405_2.png", "snip_20260102_030405_3.png"]


def test_shortcut_parsing():
    assert parse("Ctrl+Alt+S") == (frozenset({"ctrl", "alt"}), "S")
    assert parse("Print") == (frozenset(), "Print")
    assert parse("Ctrl++") == (frozenset({"ctrl"}), "Plus")
    for bad in ("S", "Shift+A", "Ctrl+", "Hyper+S"):
        with pytest.raises(HotkeyError):
            parse(bad)


def test_windows_key_codes():
    codes = [_Windows.key_code(key) for key in ("S", "7", "F1", "F12", "Print", "Nonsense")]
    assert codes == [0x53, 0x37, 0x70, 0x7B, 0x2C, None]


def test_version_is_mentioned_in_the_changelog():
    from shapesnip import __version__

    changelog = Path(__file__).parent.parent / "CHANGELOG.md"
    assert f"## {__version__}" in changelog.read_text("utf-8")
