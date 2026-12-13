"""Book details from the Open Library Books API (free, no key).

https://openlibrary.org/dev/docs/api/books
Open Library allows 1 request/second for anonymous clients, so every lookup
waits until at least MIN_GAP seconds have passed since the previous one.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://openlibrary.org/api/books"
MIN_GAP = 1.0     # seconds between requests
TIMEOUT = 10.0    # seconds before giving up on a lookup
USER_AGENT = "isbn-scanner/1.0 (https://github.com/uno-sebastian/isbn-scanner)"

# Every field the Books API returns, flattened to one CSV column each.
FIELDS = [
    "title", "subtitle", "authors", "by_statement",
    "publishers", "publish_date", "publish_places",
    "number_of_pages", "pagination", "weight",
    "subjects", "subject_places", "subject_people", "subject_times",
    "dewey_decimal_class", "lc_classifications",
    "lccn", "oclc", "goodreads", "librarything", "amazon", "openlibrary_id",
    "openlibrary_url", "cover_url", "first_sentence", "notes",
    "table_of_contents", "links", "ebook_url", "ebook_availability",
]

_last_request = 0.0


def _names(items):
    return "; ".join(i.get("name", "") for i in items or [] if i.get("name"))


def _ids(d, key):
    return "; ".join(x for x in d.get(key, []) or [] if x)  # skips blanks like "amazon": [""]


def flatten(book: dict) -> dict:
    """Turn one Open Library 'data' record into flat strings for the CSV."""
    ids = book.get("identifiers", {}) or {}
    cls = book.get("classifications", {}) or {}
    cover = book.get("cover", {}) or {}
    excerpts = book.get("excerpts", []) or []
    first = next((e.get("text", "") for e in excerpts if e.get("first_sentence")),
                 excerpts[0].get("text", "") if excerpts else "")
    ebooks = book.get("ebooks", []) or []
    notes = book.get("notes", "")
    if isinstance(notes, dict):
        notes = notes.get("value", "")
    toc = "; ".join(t.get("title", "") for t in book.get("table_of_contents", []) or [] if t.get("title"))
    links = "; ".join(l.get("url", "") for l in book.get("links", []) or [] if l.get("url"))
    return {
        "title": book.get("title", ""),
        "subtitle": book.get("subtitle", ""),
        "authors": _names(book.get("authors")),
        "by_statement": book.get("by_statement", ""),
        "publishers": _names(book.get("publishers")),
        "publish_date": book.get("publish_date", ""),
        "publish_places": _names(book.get("publish_places")),
        "number_of_pages": str(book.get("number_of_pages", "")),
        "pagination": book.get("pagination", ""),
        "weight": book.get("weight", ""),
        "subjects": _names(book.get("subjects")),
        "subject_places": _names(book.get("subject_places")),
        "subject_people": _names(book.get("subject_people")),
        "subject_times": _names(book.get("subject_times")),
        "dewey_decimal_class": _ids(cls, "dewey_decimal_class"),
        "lc_classifications": _ids(cls, "lc_classifications"),
        "lccn": _ids(ids, "lccn"),
        "oclc": _ids(ids, "oclc"),
        "goodreads": _ids(ids, "goodreads"),
        "librarything": _ids(ids, "librarything"),
        "amazon": _ids(ids, "amazon"),
        "openlibrary_id": _ids(ids, "openlibrary"),
        "openlibrary_url": book.get("url", ""),
        "cover_url": cover.get("large") or cover.get("medium") or cover.get("small") or "",
        "first_sentence": first,
        "notes": notes.strip() if isinstance(notes, str) else "",
        "table_of_contents": toc,
        "links": links,
        "ebook_url": (ebooks[0].get("preview_url", "") if ebooks else ""),
        "ebook_availability": (ebooks[0].get("availability", "") if ebooks else ""),
    }


def lookup(isbn13: str) -> tuple[str, dict]:
    """Returns (status, fields). status is 'found', 'not_found' or 'error: ...'.
    Blocks for up to MIN_GAP (rate limit) + TIMEOUT seconds."""
    global _last_request
    wait = MIN_GAP - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    query = urllib.parse.urlencode({"bibkeys": f"ISBN:{isbn13}", "format": "json", "jscmd": "data"})
    req = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    empty = {f: "" for f in FIELDS}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return f"error: HTTP {e.code}", empty
    except Exception as e:  # offline, DNS, timeout...
        reason = getattr(e, "reason", e)
        return f"error: {reason}", empty
    finally:
        _last_request = time.monotonic()
    book = data.get(f"ISBN:{isbn13}")
    if not book:
        return "not_found", empty
    return "found", flatten(book)
