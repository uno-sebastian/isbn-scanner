# ISBN Scanner

Turn any USB webcam into a book barcode scanner. Point it at the barcode on the
back of a book: a live preview helps you aim, ticks tell you a barcode is in
view, and a two-tone beep means the ISBN was saved to a CSV file.

No machine-learning models: barcode reading uses [zxing-cpp](https://github.com/zxing-cpp/zxing-cpp)
(a few MB, runs at full frame rate on a low-end tablet or Raspberry Pi), and
OpenCV's built-in barcode detector draws an "aim here" box when a barcode is
visible but not readable yet.

## Install

### Windows: one-click install

Double-click **`install.bat`** in the project folder. Or, without downloading
anything first, paste this into PowerShell:

```powershell
irm https://raw.githubusercontent.com/uno-sebastian/isbn-scanner/main/install.ps1 | iex
```

The installer:

1. Finds Python 3.9+ or installs Python 3.12 for your user account (no admin needed).
2. Downloads the project to `%USERPROFILE%\isbn-scanner` if it isn't already there.
3. Creates a `.venv` and installs the requirements.
4. Adds an **ISBN Scanner** shortcut to your desktop and offers to start it.

Running it again is safe: any step that's already done is skipped, and the
packages get updated. After that, start the scanner from the desktop shortcut
or with `run.bat` (e.g. `run.bat --unique`).

### Manual install (any OS)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python scanner.py                     # pick a camera from live previews, appends to isbns.csv
python scanner.py --camera 1          # skip the picker and use camera 1
python scanner.py --unique            # skip books already in the CSV
python scanner.py --csv shelf2.csv --mirror
```

With more than one camera, a popup shows a live preview of each: click the one
you want (or press its number). Your choice is remembered and highlighted next
time, so Enter reuses it.

The preview window can be dragged to any size; the image keeps its shape and
the labels resize to stay readable.

Keys: `q`/`Esc` quit · `m` mute · `u` undo the last scan.

| Sound | Meaning |
|---|---|
| short tick | a barcode is in view, keep it steady |
| rising two-tone | ISBN confirmed and saved |
| low tone | already in the CSV (`--unique` only) |

| Box colour | Meaning |
|---|---|
| yellow | barcode found, not readable yet: move closer / refocus |
| cyan | read a valid ISBN, confirming over a few frames |
| green | saved |
| red | read a barcode that isn't an ISBN (e.g. a price add-on or store sticker) |

## How it avoids bad reads and duplicates

- Only EAN-13 codes starting with 978/979 and passing the checksum count as ISBNs.
- The same ISBN has to be read in 3 of the last 6 frames (`--frames`) before it is saved.
- Holding a book in view saves it once. To scan the same ISBN again (a second
  copy), move it out of view for 1.5 s (`--rearm`) first.
- Coloured and light-on-dark barcodes are handled by reading in grayscale with
  contrast-stretched and inverted fallback passes.

## Book details (Open Library)

After each scan the scanner looks the ISBN up in the free
[Open Library Books API](https://openlibrary.org/dev/docs/api/books) (no key
needed). The window shows "Looking up..." and then the title, author and year.
Lookups usually take under a second, sometimes up to ~3 s. There's always at
least a 1-second gap between requests, which keeps within Open Library's
limit of 1 request per second.

This needs an internet connection. When offline, the ISBN is still saved with
`lookup_status` set to the error, and a low tone plays instead of the details.
How complete a record is depends on the book: popular titles have subjects,
classifications and covers, while others only have a title and author.

## CSV format

The file is appended to and flushed on every scan, so you can stop and restart any time.
Multiple values in a field are separated by `; `.

| Column | Example |
|---|---|
| timestamp, isbn13, isbn10 | 2026-12-13T13:05:28, 9780312427184, 0312427182 |
| lookup_status | `found`, `not_found`, or `error: ...` |
| title, subtitle, authors, by_statement | Violence, six sideways reflections, Slavoj Žižek |
| publishers, publish_date, publish_places | Picador, 2008, New York |
| number_of_pages, pagination, weight | 262, "vi, 262 p." |
| subjects, subject_places, subject_people, subject_times | Philosophy; Violence; ... |
| dewey_decimal_class, lc_classifications | 303.6; 179.7 |
| lccn, oclc, goodreads, librarything, amazon, openlibrary_id | other catalogue IDs |
| openlibrary_url, cover_url, ebook_url, ebook_availability | links (cover is the large image) |
| first_sentence, notes, table_of_contents, links | text from the record |

`isbn10` is empty for 979- books, which have no ISBN-10. A CSV from an older
version (different columns) gets renamed to `isbns_old_<date>.csv` and a new
file is started.

## Tips

- Most webcams focus poorly up close; hold the book 15–25 cm away and let the barcode fill about a third of the frame.
- Light from the side avoids glare on glossy covers.
- If the window is slow on a weak device, try `--width 640 --height 480`.

## Tests

```bash
pip install pytest
pytest
```

The tests use generated barcodes, so no camera is needed.
