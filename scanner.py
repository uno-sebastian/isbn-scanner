"""ISBN barcode scanner: point a USB camera at book barcodes, get a CSV.

    python scanner.py                 # pick a camera in a popup, writes isbns.csv
    python scanner.py --camera 1 --csv my_books.csv --unique

Keys in the window:  q / Esc = quit,  m = mute,  u = undo last scan
"""
import argparse
import csv
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np

from camera_picker import pick_camera
from decoder import Confirmer, Locator, read_codes
from isbn import is_isbn13, isbn13_to_isbn10
from sounds import Beeper

HEADER = ["timestamp", "isbn13", "isbn10"]
WINDOW = "ISBN Scanner"


def load_existing(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()
    with open(path, newline="", encoding="utf-8") as f:
        return {row["isbn13"] for row in csv.DictReader(f) if row.get("isbn13")}


def append_row(path: str, isbn13: str) -> list[str]:
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    row = [datetime.now().isoformat(timespec="seconds"), isbn13, isbn13_to_isbn10(isbn13)]
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(HEADER)
        w.writerow(row)
    return row


def remove_last_row(path: str) -> str | None:
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if len(rows) <= 1:
        return None
    removed = rows.pop()
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    return removed[1]


def open_camera(index: int, width: int, height: int):
    # DirectShow opens much faster than the default backend on Windows.
    backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # always use the newest frame
    return cap


def put_text(img, text, org, color, scale=0.6):
    """Text on a dark translucent label so it reads over any background."""
    thick = max(1, round(scale * 1.6))
    (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    x, y = org
    m = max(2, int(4 * scale))
    x0, y0 = max(0, x - m), max(0, y - th - m)
    x1, y1 = min(img.shape[1], x + tw + m), min(img.shape[0], y + base + m)
    if x1 > x0 and y1 > y0:
        img[y0:y1, x0:x1] = (img[y0:y1, x0:x1] * 0.35).astype(np.uint8)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def window_size(frame) -> tuple[int, int]:
    """Current inner size of the preview window (falls back to the frame size)."""
    try:
        _, _, w, h = cv2.getWindowImageRect(WINDOW)
        if w > 20 and h > 20:
            return w, h
    except cv2.error:
        pass
    return frame.shape[1], frame.shape[0]


def render(frame, size, hits, boxes, locked_code, mirror, flash, status):
    """Fit the camera image into the window (keeping its shape, black bars
    if needed), then draw boxes and text at a size that suits the window,
    so the overlay stays readable whether the window is tiny or fullscreen."""
    win_w, win_h = size
    fh, fw = frame.shape[:2]
    k = min(win_w / fw, win_h / fh)
    new_w, new_h = max(1, int(fw * k)), max(1, int(fh * k))
    interp = cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR
    img = cv2.resize(cv2.flip(frame, 1) if mirror else frame, (new_w, new_h), interpolation=interp)
    canvas = np.zeros((win_h, win_w, 3), np.uint8)
    ox, oy = (win_w - new_w) // 2, (win_h - new_h) // 2
    canvas[oy:oy + new_h, ox:ox + new_w] = img

    def to_view(pts):
        pts = pts.astype(np.float32)
        if mirror:
            pts[:, 0] = fw - 1 - pts[:, 0]
        return (pts * k + (ox, oy)).astype(np.int32)

    short = min(win_w, win_h)
    scale = float(np.clip(short / 700, 0.4, 1.1))  # text size follows the window
    line = max(2, round(short / 200))              # box line width too
    pad = max(6, int(14 * scale))

    for b in boxes:
        cv2.polylines(canvas, [to_view(b)], True, (0, 255, 255), line)  # yellow: seen, not readable
    for h in hits:
        good = is_isbn13(h.text)
        color = (0, 255, 0) if h.text == locked_code else (255, 200, 0) if good else (0, 0, 255)
        pts = to_view(h.corners)
        cv2.polylines(canvas, [pts], True, color, line + 1)
        x, y = pts.min(axis=0)
        label = h.text + ("" if good else " (not ISBN)")
        put_text(canvas, label, (max(0, int(x)), max(int(28 * scale), int(y) - pad // 2)), color, scale)

    if flash:
        text, color = flash
        cv2.rectangle(canvas, (0, 0), (win_w - 1, win_h - 1), color, max(4, line * 3))
        put_text(canvas, text, (pad, int(40 * scale) + pad), color, scale * 1.5)
    if win_w < 420:  # compact footer for small windows
        status = status.replace("this session", "new").replace("   ", "  ")
        help_text = "q quit  m mute  u undo"
    else:
        help_text = "q quit   m mute   u undo"
    put_text(canvas, status, (pad, win_h - pad - int(30 * scale)), (255, 255, 255), scale)
    put_text(canvas, help_text, (pad, win_h - pad), (200, 200, 200), scale * 0.85)
    return canvas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=None,
                    help="camera index; leave out to choose from a popup with live previews")
    ap.add_argument("--csv", default="isbns.csv", help="CSV file to append to")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--frames", type=int, default=3, help="matching reads needed to accept an ISBN")
    ap.add_argument("--rearm", type=float, default=1.5,
                    help="seconds a barcode must be out of view before the same ISBN can be scanned again")
    ap.add_argument("--unique", action="store_true", help="skip ISBNs already in the CSV")
    ap.add_argument("--mute", action="store_true")
    ap.add_argument("--mirror", action="store_true", help="flip the preview horizontally")
    args = ap.parse_args()

    if args.camera is None:
        args.camera = pick_camera()
        if args.camera is None:
            sys.exit("No camera chosen (or none found).")
    print(f"Using camera {args.camera}")
    cap = open_camera(args.camera, args.width, args.height)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {args.camera}. Run without --camera to pick one.")

    beeper = Beeper(enabled=not args.mute)
    locator = Locator()
    confirmer = Confirmer(need=args.frames, window=args.frames * 2)
    seen = load_existing(args.csv)
    session_count = 0
    locked_code, last_seen_at = None, 0.0   # code just registered + when it was last visible
    last_tick = 0.0
    flash_until, flash_text, flash_color = 0.0, "", (0, 255, 0)
    frame_no = 0
    fps, fps_t = 0.0, time.time()

    print(f"Scanning... appending to {os.path.abspath(args.csv)} ({len(seen)} ISBNs already there)")
    # Freely resizable; render() draws at the window's real size.
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_FREERATIO | cv2.WINDOW_GUI_NORMAL)
    cv2.resizeWindow(WINDOW, 960, 540)

    while True:
        ok, frame = cap.read()
        if not ok:
            time.sleep(0.05)
            continue
        frame_no += 1
        now = time.time()

        hits = read_codes(frame)
        codes = [h.text for h in hits]
        # Only look for unreadable barcodes when nothing decoded (saves CPU).
        boxes = locator.find(frame) if not hits and frame_no % 3 == 0 else []

        if locked_code and locked_code in codes:
            last_seen_at = now
        if locked_code and now - last_seen_at > args.rearm:
            locked_code = None  # book removed: allow the same ISBN again

        confirmed = confirmer.push(codes)
        if confirmed and confirmed != locked_code:
            locked_code, last_seen_at = confirmed, now
            confirmer.reset()
            if args.unique and confirmed in seen:
                beeper.duplicate()
                flash_text, flash_color = f"Already have {confirmed}", (0, 165, 255)
            else:
                append_row(args.csv, confirmed)
                seen.add(confirmed)
                session_count += 1
                beeper.success()
                flash_text, flash_color = f"Saved {confirmed}", (0, 255, 0)
                print(f"[{session_count}] {confirmed}")
            flash_until = now + 1.5
        elif (hits or boxes) and not locked_code and now - last_tick > 0.25:
            beeper.tick()  # alignment feedback while we wait for a solid read
            last_tick = now

        if frame_no % 15 == 0:
            fps, fps_t = 15 / (now - fps_t + 1e-9), now
        status = (f"this session: {session_count}   total: {len(seen)}   {fps:.0f} fps"
                  f"{'   [muted]' if not beeper.enabled else ''}")
        flash = (flash_text, flash_color) if now < flash_until else None
        view = render(frame, window_size(frame), hits, boxes, locked_code, args.mirror, flash, status)
        cv2.imshow(WINDOW, view)

        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            break
        if key == ord("m"):
            beeper.enabled = not beeper.enabled
        if key == ord("u"):
            removed = remove_last_row(args.csv)
            if removed:
                seen = load_existing(args.csv)
                session_count = max(0, session_count - 1)
                flash_text, flash_color, flash_until = f"Removed {removed}", (0, 0, 255), now + 1.5
                print(f"undo: removed {removed}")
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            break  # window closed with the X button

    cap.release()
    cv2.destroyAllWindows()
    print(f"Done. {session_count} scanned this session, CSV at {os.path.abspath(args.csv)}")


if __name__ == "__main__":
    main()
