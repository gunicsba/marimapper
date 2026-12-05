import sys
import types

from marimapper import sound


def test_scan_finished_plays_rising_tones_or_one_low_one(monkeypatch):
    played = []
    monkeypatch.setitem(
        sys.modules, "winsound", types.SimpleNamespace(Beep=lambda f, d: played.append(f))
    )

    sound.scan_finished(True)
    assert played == [880, 1320]

    played.clear()
    sound.scan_finished(False)
    assert played == [330]


def test_falls_back_to_the_terminal_bell(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "winsound", None)  # import fails
    sound.scan_finished(True)
    assert capsys.readouterr().out == "\a\a"
