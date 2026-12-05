"""A short sound when a scan ends, so nobody has to watch the progress bar of a long scan."""

import sys

# (frequency in Hz, duration in ms)
DONE_TONES = [(880, 150), (1320, 250)]  # rising: the scan worked
FAILED_TONES = [(330, 600)]  # one low tone: it failed, or every view was deleted


def play(tones) -> None:
    try:
        import winsound

        for frequency, duration in tones:
            winsound.Beep(frequency, duration)
        return
    except (ImportError, RuntimeError):
        pass
    # anywhere else (or without a sound device) the terminal bell is the best there is
    sys.stdout.write("\a" * len(tones))
    sys.stdout.flush()


def scan_finished(success: bool) -> None:
    play(DONE_TONES if success else FAILED_TONES)
