"""Barcode finding + reading, plus multi-frame confirmation."""
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np
import zxingcpp

from isbn import is_isbn13

# Retail barcodes only: books are EAN-13; the others are cheap to include.
_FMT_NAMES = ("EAN13", "EAN8", "UPCA", "UPCE")


def _formats():
    fmts = [getattr(zxingcpp.BarcodeFormat, n) for n in _FMT_NAMES
            if hasattr(zxingcpp.BarcodeFormat, n)]
    if not fmts:
        return None
    if hasattr(zxingcpp, "barcode_formats_list"):  # zxing-cpp >= 3 takes a list/tuple
        return tuple(fmts)
    combined = fmts[0]
    for f in fmts[1:]:
        combined = combined | f  # older zxing-cpp combines with |
    return combined


FORMATS = _formats()


@dataclass
class Hit:
    text: str
    corners: np.ndarray  # 4x2 int points for drawing


def _corners(pos) -> np.ndarray:
    pts = [pos.top_left, pos.top_right, pos.bottom_right, pos.bottom_left]
    return np.array([[p.x, p.y] for p in pts], dtype=np.int32)


def read_codes(frame) -> list[Hit]:
    """Decode retail barcodes. Grayscale + try_invert copes with coloured
    and light-on-dark barcodes; try_rotate handles sideways books."""
    gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    kwargs = dict(try_rotate=True, try_downscale=True, try_invert=True)
    if FORMATS is not None:
        kwargs["formats"] = FORMATS
    try:
        results = zxingcpp.read_barcodes(gray, **kwargs)
    except TypeError:  # older zxing-cpp without some keywords
        results = zxingcpp.read_barcodes(gray)
    hits = []
    for r in results:
        text = "".join(ch for ch in r.text if ch.isdigit())
        if len(text) == 12:  # UPC-A -> EAN-13
            text = "0" + text
        hits.append(Hit(text, _corners(r.position)))
    # Fallback passes: stretched contrast (faded / coloured prints) and
    # an explicit inversion (light bars on a dark cover).
    for alt in (cv2.equalizeHist, cv2.bitwise_not):
        if hits:
            break
        try:
            for r in zxingcpp.read_barcodes(alt(gray), **kwargs):
                text = "".join(ch for ch in r.text if ch.isdigit())
                if len(text) == 12:
                    text = "0" + text
                hits.append(Hit(text, _corners(r.position)))
        except TypeError:
            pass
    return hits


class Locator:
    """Finds barcode-shaped regions even when they can't be read yet,
    so the user gets an 'aim here' box and tick sounds while aligning."""

    def __init__(self):
        self.det = None
        if hasattr(cv2, "barcode") and hasattr(cv2.barcode, "BarcodeDetector"):
            try:
                self.det = cv2.barcode.BarcodeDetector()
            except Exception:
                self.det = None

    def find(self, frame) -> list[np.ndarray]:
        if self.det is None:
            return []
        # Half-size is plenty for finding the stripes and ~4x cheaper.
        small = cv2.resize(frame, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        try:
            ok, pts = self.det.detect(small)
        except Exception:
            return []
        if not ok or pts is None:
            return []
        return [(p * 2).astype(np.int32).reshape(-1, 2) for p in pts]


class Confirmer:
    """An ISBN is accepted only when the same valid number is read in
    `need` of the last `window` frames, which filters out misreads."""

    def __init__(self, need: int = 3, window: int = 6):
        self.need = need
        self.recent: deque[str | None] = deque(maxlen=window)

    def push(self, codes: list[str]) -> str | None:
        valid = [c for c in codes if is_isbn13(c)]
        self.recent.append(valid[0] if valid else None)
        if valid:
            code = valid[0]
            if sum(1 for c in self.recent if c == code) >= self.need:
                return code
        return None

    def reset(self):
        self.recent.clear()
