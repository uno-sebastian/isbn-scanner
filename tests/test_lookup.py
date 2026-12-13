"""Flattening real Open Library responses (trimmed copies of books scanned
during development). Records vary a lot: most fields are optional."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lookup import FIELDS, flatten  # noqa: E402
from scanner import ascii_text, book_lines  # noqa: E402

with open(os.path.join(os.path.dirname(__file__), "fixtures", "openlibrary_sample.json"), encoding="utf-8") as f:
    SAMPLE = json.load(f)


def test_every_record_gives_every_column():
    for key, book in SAMPLE.items():
        flat = flatten(book)
        assert list(flat) == FIELDS, key
        assert all(isinstance(v, str) for v in flat.values()), key


def test_rich_record():
    v = flatten(SAMPLE["ISBN:9780312427184"])
    assert v["title"] == "Violence" and v["subtitle"] == "six sideways reflections"
    assert v["authors"] == "Slavoj Žižek"
    assert v["dewey_decimal_class"] == "303.6; 179.7"
    assert v["number_of_pages"] == "262"
    assert v["notes"].startswith('"A Picador')
    assert v["table_of_contents"].endswith("Divine violence")
    assert v["cover_url"].endswith("-L.jpg")
    assert v["ebook_availability"] == "restricted"


def test_sparse_and_odd_records():
    codes = flatten(SAMPLE["ISBN:9780744004922"])
    assert codes["amazon"] == ""  # API sends [""]
    heaven = flatten(SAMPLE["ISBN:9781401308582"])
    assert heaven["first_sentence"].startswith("ESTE RELATO")
    assert heaven["links"].startswith("https://en.wikipedia.org")
    assert heaven["cover_url"] == "" and heaven["subjects"] == ""
    sublime = flatten(SAMPLE["ISBN:9781844673001"])
    assert sublime["oclc"] == "843629477; 227016674"
    assert sublime["number_of_pages"] == ""


def test_display_lines():
    v = flatten(SAMPLE["ISBN:9780312427184"])
    lines = book_lines("9780312427184", "found", v)
    assert lines[0] == "Violence: six sideways reflections"
    assert ascii_text(lines[1]) == "Slavoj Zizek - 2008"
    assert book_lines("9780000000000", "error: timed out", {f: "" for f in FIELDS})[1].startswith("lookup failed")
