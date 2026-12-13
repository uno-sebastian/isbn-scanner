"""Popup that shows a live preview of every camera so the user can pick one.

Click a preview (or press its number) to choose it, Esc to cancel.
The choice is remembered in .camera.json and pre-selected next time.
"""
import json
import os
import sys

import cv2
import numpy as np

WINDOW = "Pick a camera"
TILE_W, TILE_H, COLS = 320, 240, 3
SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".camera.json")


def backend() -> int:
    # DirectShow opens fast and its indices match the device names on Windows.
    return cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY


def camera_names() -> dict[int, str]:
    """Friendly names, if the optional cv2-enumerate-cameras package is installed."""
    try:
        from cv2_enumerate_cameras import enumerate_cameras
        cams = list(enumerate_cameras(backend()))
        return {i: c.name for i, c in enumerate(cams)}
    except Exception:
        return {}


def load_saved() -> int | None:
    try:
        with open(SAVE_FILE, encoding="utf-8") as f:
            return int(json.load(f)["camera"])
    except Exception:
        return None


def save_choice(index: int):
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({"camera": index}, f)
    except OSError:
        pass


def probe(max_index: int = 6) -> list[tuple[int, cv2.VideoCapture]]:
    found = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i, backend())
        if cap.isOpened() and cap.read()[0]:
            found.append((i, cap))
        else:
            cap.release()
    return found


def pick_camera() -> int | None:
    print("Looking for cameras...")
    cams = probe()
    if not cams:
        return None
    if len(cams) == 1:
        idx = cams[0][0]
        cams[0][1].release()
        return idx

    names = camera_names()
    saved = load_saved()
    rows = (len(cams) + COLS - 1) // COLS
    cols = min(COLS, len(cams))
    state = {"choice": None}

    def on_mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN:
            n = (y // TILE_H) * cols + (x // TILE_W)
            if 0 <= n < len(cams) and x < cols * TILE_W:
                state["choice"] = cams[n][0]

    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(WINDOW, on_mouse)
    last = {}
    try:
        while state["choice"] is None:
            grid = np.zeros((rows * TILE_H, cols * TILE_W, 3), np.uint8)
            for n, (idx, cap) in enumerate(cams):
                ok, frame = cap.read()
                if ok:
                    last[idx] = cv2.resize(frame, (TILE_W, TILE_H))
                tile = last.get(idx, np.zeros((TILE_H, TILE_W, 3), np.uint8))
                r, c = divmod(n, cols)
                y0, x0 = r * TILE_H, c * TILE_W
                grid[y0:y0 + TILE_H, x0:x0 + TILE_W] = tile
                color = (0, 255, 0) if idx == saved else (255, 255, 255)
                cv2.rectangle(grid, (x0, y0), (x0 + TILE_W - 1, y0 + TILE_H - 1), color, 2)
                label = f"{n + 1}: {names.get(idx, f'Camera {idx}')}"[:34]
                cv2.putText(grid, label, (x0 + 8, y0 + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(grid, label, (x0 + 8, y0 + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1, cv2.LINE_AA)
                if idx == saved:
                    cv2.putText(grid, "last used - Enter", (x0 + 8, y0 + TILE_H - 12),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
            cv2.imshow(WINDOW, grid)
            key = cv2.waitKey(30) & 0xFF
            if key == 27:
                break
            if key == 13 and saved in dict(cams):
                state["choice"] = saved
            if ord("1") <= key <= ord("9") and key - ord("1") < len(cams):
                state["choice"] = cams[key - ord("1")][0]
            if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        for _, cap in cams:
            cap.release()
        cv2.destroyWindow(WINDOW)

    if state["choice"] is not None:
        save_choice(state["choice"])
    return state["choice"]


if __name__ == "__main__":
    print("Chosen camera:", pick_camera())
