"""Sale sounds: a synthesized jingle for the computer's speaker and a rhythm for the Pixoo's buzzer."""

from __future__ import annotations

import math
import shutil
import struct
import time
import wave

RATE = 44100

# The Pixoo's buzzer has one pitch, so a "tune" can only be a rhythm.
# Each step: (beep ms, gap ms, total ms). Steps play one after another.
BUZZER_PATTERNS = {
    "fanfare": [(70, 50, 360), (90, 60, 150), (450, 10, 450)],      # ta-ta-ta, ta, taaa
    "double":  [(90, 70, 320)],
    "beeps":   [(120, 80, 600)],                                     # the original three beeps
}


# Command line players, best first: macOS, then Linux with PipeWire, PulseAudio, FFmpeg or plain ALSA.
PLAYERS = [["afplay"], ["pw-play"], ["paplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"],
           ["aplay", "-q"]]


def player_command(path):
    """The command that plays this sound file on this computer, or None if no player is installed."""
    for player in PLAYERS:
        if player[0] == "aplay" and not str(path).lower().endswith(".wav"):
            continue                                    # aplay plays an MP3 as loud noise
        if shutil.which(player[0]):
            return [*player, str(path)]
    return None


def play_buzzer(pixoo, pattern="fanfare"):
    for on_ms, off_ms, total_ms in BUZZER_PATTERNS.get(pattern, BUZZER_PATTERNS["fanfare"]):
        pixoo.buzz(on_ms, off_ms, total_ms)
        time.sleep(total_ms / 1000 + 0.07)


def _bell(samples, start, freq, length, volume):
    """Add a bell-like note: a few slightly detuned partials with a fast attack and long decay."""
    first = int(start * RATE)
    for n in range(int(length * RATE)):
        if first + n >= len(samples):
            break
        t = n / RATE
        env = min(1.0, t / 0.004) * math.exp(-t * 5.0 / length)
        tone = (math.sin(2 * math.pi * freq * t)
                + 0.45 * math.sin(2 * math.pi * freq * 2.01 * t)
                + 0.22 * math.sin(2 * math.pi * freq * 3.02 * t))
        samples[first + n] += volume * env * tone


def write_jingle(path):
    """Write a 1.6 s celebration jingle: a rising arpeggio, a coin "ching" and a bright chord."""
    samples = [0.0] * int(1.6 * RATE)
    c6, e6, g6, c7, e7, g7 = 1046.5, 1318.5, 1568.0, 2093.0, 2637.0, 3136.0
    for n, freq in enumerate((c6, e6, g6, c7)):                 # rising arpeggio
        _bell(samples, n * 0.075, freq, 0.35, 0.5)
    for freq, vol in ((c7, 0.5), (e7, 0.4), (g7, 0.3)):         # bright chord
        _bell(samples, 0.34, freq, 1.2, vol)
    _bell(samples, 0.34, 4186.0, 0.5, 0.25)                     # coin "ching" on top
    _bell(samples, 0.46, 5274.0, 0.6, 0.18)
    peak = max(abs(s) for s in samples) or 1.0
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(b"".join(struct.pack("<h", int(s / peak * 0.8 * 32767)) for s in samples))
    return path
