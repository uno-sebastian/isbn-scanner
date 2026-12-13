"""Non-blocking beeps so the video never stutters.

Uses `sounddevice` if installed (any OS), else `winsound` on Windows,
else the terminal bell.
"""
import queue
import sys
import threading

try:
    import numpy as np
    import sounddevice as sd
except Exception:  # sounddevice is optional
    sd = None

try:
    import winsound
except ImportError:
    winsound = None

RATE = 44100


class Beeper:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._q: "queue.Queue[list[tuple[int, int]]]" = queue.Queue(maxsize=4)
        threading.Thread(target=self._run, daemon=True).start()

    # Each sound is a list of (frequency_hz, duration_ms) notes.
    def tick(self):
        self._play([(1800, 25)])  # short click: "I see a barcode"

    def success(self):
        self._play([(1000, 90), (1500, 140)])  # rising two-tone: registered

    def duplicate(self):
        self._play([(600, 120)])  # low tone: already scanned (with --unique)

    def _play(self, notes):
        if not self.enabled:
            return
        try:
            self._q.put_nowait(notes)
        except queue.Full:
            pass  # drop sounds rather than lag behind

    def _run(self):
        while True:
            notes = self._q.get()
            try:
                if sd is not None:
                    parts = []
                    for freq, ms in notes:
                        t = np.arange(int(RATE * ms / 1000)) / RATE
                        wave = 0.3 * np.sin(2 * np.pi * freq * t)
                        fade = min(len(t) // 4, 200)  # avoid clicks at the edges
                        if fade:
                            ramp = np.linspace(0, 1, fade)
                            wave[:fade] *= ramp
                            wave[-fade:] *= ramp[::-1]
                        parts.append(wave)
                    sd.play(np.concatenate(parts).astype("float32"), RATE, blocking=True)
                elif winsound is not None:
                    for freq, ms in notes:
                        winsound.Beep(freq, ms)
                else:
                    sys.stdout.write("\a")
                    sys.stdout.flush()
            except Exception:
                pass
