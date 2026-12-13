"""Tests run without a camera: synthetic barcodes in various colours."""
import os
import sys

import cv2
import numpy as np
import zxingcpp

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from decoder import Confirmer, read_codes  # noqa: E402
from isbn import is_isbn13, isbn13_to_isbn10  # noqa: E402

ISBN = "9780306406157"


def make_barcode(code, fg=(0, 0, 0), bg=(255, 255, 255), angle=0):
    bc = zxingcpp.create_barcode(code, zxingcpp.BarcodeFormat.EAN13)
    img = np.array(bc.to_image(scale=3, add_quiet_zones=True))
    mask = img < 128
    out = np.zeros((*img.shape, 3), np.uint8)
    out[:] = bg
    out[mask] = fg
    canvas = np.full((720, 1280, 3), 150, np.uint8)  # grey "book cover"
    h, w = out.shape[:2]
    y, x = (720 - h) // 2, (1280 - w) // 2
    canvas[y:y + h, x:x + w] = out
    if angle:
        m = cv2.getRotationMatrix2D((640, 360), angle, 1.0)
        canvas = cv2.warpAffine(canvas, m, (1280, 720), borderValue=(150, 150, 150))
    return canvas


def test_isbn_math():
    assert is_isbn13(ISBN)
    assert not is_isbn13("9780306406158")
    assert not is_isbn13("0123456789012")  # valid EAN, not a book
    assert isbn13_to_isbn10(ISBN) == "0306406152"
    assert isbn13_to_isbn10("9780804429573") == "080442957X"
    assert isbn13_to_isbn10("9791032300824") == ""  # 979 books have no ISBN-10


def test_reads_coloured_and_rotated():
    cases = [
        dict(),
        dict(fg=(120, 20, 20), bg=(200, 240, 255)),   # dark blue on cream
        dict(fg=(30, 30, 160), bg=(180, 220, 180)),   # red on green
        dict(fg=(255, 255, 255), bg=(0, 0, 0)),       # inverted
        dict(angle=90),
        dict(angle=12),
    ]
    for c in cases:
        frame = make_barcode(ISBN, **c)
        frame = cv2.GaussianBlur(frame, (3, 3), 0)  # mild camera softness
        assert ISBN in [h.text for h in read_codes(frame)], c


def test_confirmer_needs_several_frames():
    conf = Confirmer(need=3, window=6)
    assert conf.push([ISBN]) is None
    assert conf.push([]) is None
    assert conf.push([ISBN]) is None
    assert conf.push([ISBN]) == ISBN
    conf.reset()
    assert conf.push(["9780306406158"]) is None  # bad checksum never confirms
