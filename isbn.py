"""ISBN helpers: validate EAN-13 book codes and convert to ISBN-10."""


def ean13_check_ok(code: str) -> bool:
    if len(code) != 13 or not code.isdigit():
        return False
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(code[:12]))
    return (10 - total % 10) % 10 == int(code[12])


def is_isbn13(code: str) -> bool:
    """Books use EAN-13 starting with 978 or 979 ("Bookland")."""
    return code[:3] in ("978", "979") and ean13_check_ok(code)


def isbn13_to_isbn10(code: str) -> str:
    """Only 978- ISBNs have an ISBN-10 form; returns '' otherwise."""
    if not code.startswith("978") or len(code) != 13:
        return ""
    core = code[3:12]
    total = sum(int(d) * (10 - i) for i, d in enumerate(core))
    check = (11 - total % 11) % 11
    return core + ("X" if check == 10 else str(check))
