"""Parsing and normalisation helpers shared by every stage.

Everything here is deliberately strict: a parser returns ``None`` rather than
filling in a missing piece (e.g. a date without a year is not a date). The
same functions are used for extraction, grounding checks and evaluation, so
"what counts as the same value" is defined in exactly one place.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any, Iterable

# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_QUOTES = {ord("\u2018"): "'", ord("\u2019"): "'", ord("\u201c"): '"', ord("\u201d"): '"'}


def clean_text(text: str) -> str:
    """Unicode-normalise document text without changing its layout."""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_DASHES).translate(_QUOTES)
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    # Strip trailing whitespace per line; keep internal spacing (it carries
    # column structure in PDF layout dumps).
    return "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")


def squash(text: str) -> str:
    """Lower-case and collapse whitespace: the form used for substring tests."""
    text = clean_text(text).lower()
    return re.sub(r"\s+", " ", text).strip()


def canonical_text(text: str) -> str:
    """Lower-case, drop punctuation, collapse whitespace."""
    text = squash(text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_STOPWORDS = frozenset(
    """a an and are as at be by for from has have in into is it its of on or per
    shall that the this to was were will with all any each new existing provide
    furnish install change order work""".split()
)


def content_words(text: str) -> set[str]:
    words = canonical_text(text).split()
    return {_stem(w) for w in words if w not in _STOPWORDS and len(w) > 2}


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


# --------------------------------------------------------------------------
# Identifiers
# --------------------------------------------------------------------------

_CO_PREFIX = re.compile(r"^(?:CHANGEORDER|CHANGE|ORDER|NO|NUMBER|NUM|CO|C)+")


def canonical_id(value: Any, *, change_order: bool = False) -> str | None:
    """Comparable form of an identifier: 'CO-007', 'C.O. #7' and '7' all map to '7'."""
    if value is None:
        return None
    s = re.sub(r"[^A-Z0-9]", "", clean_text(str(value)).upper())
    if change_order:
        s = _CO_PREFIX.sub("", s)
    s = s.lstrip("0") or ("0" if s else "")
    return s or None


# --------------------------------------------------------------------------
# Money
# --------------------------------------------------------------------------

# A number that is clearly money-shaped: grouped thousands or exactly 2 decimals.
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+\.\d{2}|\d+"
MONEY_RE = re.compile(
    rf"""
    (?P<minus>-\s*)?
    (?P<open>\()?\s*
    (?P<minus2>-\s*)?
    (?P<cur>\$|USD\s?|US\$\s?)
    \s*(?P<minus3>-\s*)?
    (?P<num>{_NUM})
    \s*(?P<close>\))?
    (?:\s*(?P<cr>CR|cr|credit|Credit|CREDIT)\b)?
    """,
    re.X,
)
_BARE_NUMBER_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d,]*\d)")


def _to_float(num: str) -> float:
    return float(num.replace(",", ""))


def parse_money(value: Any) -> float | None:
    """Parse an amount from an LLM value or a document snippet.

    Handles ``"$1,250.00"``, ``"(1,250.00)"``, ``"-$1,250"``, ``"1250 CR"``,
    plain numbers. Returns ``None`` if no single amount can be read.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    s = clean_text(str(value)).strip()
    if not s:
        return None
    negative = bool(
        re.search(r"(?:^|[\s$(])-\s*\$?\s*\d", s)
        or re.search(r"\(\s*\$?\s*[\d,]+(?:\.\d+)?\s*\)", s)
        or re.search(r"\b(?:cr|credit|deduct(?:ion)?)\b", s, re.I)
    )
    nums = re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", s)
    if len(nums) != 1:
        return None
    amount = _to_float(nums[0])
    return round(-amount if negative else amount, 2)


def find_money(text: str) -> list[float]:
    """All currency-marked amounts in ``text`` (signed where the sign is local)."""
    out = []
    for m in MONEY_RE.finditer(text):
        amount = _to_float(m["num"])
        neg = bool(m["minus"] or m["minus2"] or m["minus3"] or m["cr"] or (m["open"] and m["close"]))
        out.append(round(-amount if neg else amount, 2))
    return out


def find_numbers(text: str) -> list[float]:
    """Every number in ``text`` (unsigned), with or without a currency symbol."""
    return [_to_float(n) for n in _BARE_NUMBER_RE.findall(text)]


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_ALT = "|".join(sorted(MONTHS, key=len, reverse=True))
_ORD = r"(?:st|nd|rd|th)?"

_DATE_PATTERNS = [
    # 2025-03-04, 2025/3/4, 2025.03.04
    ("ymd", re.compile(r"\b(?P<y>(?:19|20)\d{2})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})\b")),
    # March 4, 2025 / Mar. 4th 2025
    ("mdy_name", re.compile(rf"\b(?P<mon>{_MONTH_ALT})\.?\s+(?P<d>\d{{1,2}}){_ORD},?\s+(?P<y>(?:19|20)\d{{2}})\b", re.I)),
    # 4 March 2025 / 4th of March, 2025
    ("dmy_name", re.compile(rf"\b(?P<d>\d{{1,2}}){_ORD}\s+(?:of\s+)?(?P<mon>{_MONTH_ALT})\.?,?\s+(?P<y>(?:19|20)\d{{2}})\b", re.I)),
    # 03/04/2025, 3-4-25 (US order unless the first part cannot be a month)
    ("numeric", re.compile(r"(?<![\d/.-])(?P<a>\d{1,2})[/.-](?P<b>\d{1,2})[/.-](?P<y>\d{4}|\d{2})(?![\d/.-])")),
]


def _year(y: str) -> int:
    n = int(y)
    if len(y) == 2:
        n += 2000 if n < 70 else 1900
    return n


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def find_dates(text: str) -> list[date]:
    """Every complete calendar date in ``text``, in order of appearance."""
    found: list[tuple[int, date]] = []
    taken: list[tuple[int, int]] = []
    for kind, pat in _DATE_PATTERNS:
        for m in pat.finditer(text):
            span = m.span()
            if any(s < span[1] and span[0] < e for s, e in taken):
                continue
            if kind == "ymd":
                dt = _safe_date(int(m["y"]), int(m["m"]), int(m["d"]))
            elif kind in ("mdy_name", "dmy_name"):
                dt = _safe_date(int(m["y"]), MONTHS[m["mon"].lower()], int(m["d"]))
            else:
                a, b, y = int(m["a"]), int(m["b"]), _year(m["y"])
                dt = _safe_date(y, a, b) if a <= 12 else _safe_date(y, b, a)
            if dt:
                found.append((span[0], dt))
                taken.append(span)
    return [d for _, d in sorted(found, key=lambda t: t[0])]


def parse_date(value: Any) -> date | None:
    """Parse one complete date. ``None`` for partial dates ("March 2025")."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    dates = find_dates(clean_text(str(value)))
    return dates[0] if dates else None


def is_ambiguous_numeric_date(text: str) -> bool:
    """True for dates like 03/04/2025 where day and month could be swapped."""
    for m in _DATE_PATTERNS[3][1].finditer(text):
        a, b = int(m["a"]), int(m["b"])
        if a <= 12 and b <= 12 and a != b:
            return True
    return False


# --------------------------------------------------------------------------
# Days
# --------------------------------------------------------------------------

NUMBER_WORDS = {
    "zero": 0, "no": 0, "none": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
_UNITS = "one|two|three|four|five|six|seven|eight|nine"
_WORDS = "|".join(sorted((w for w in NUMBER_WORDS if w not in ("no", "none")), key=len, reverse=True))
# a number as digits or words: "14", "fourteen", "twenty-one"
NUM_ALT = rf"\d+|(?:{_TENS})[- ](?:{_UNITS})|{_WORDS}"
# "fourteen (14) calendar days", "2 weeks", "three months"
_DURATION_RE = re.compile(
    rf"\b(?P<num>{NUM_ALT})\b(?:\s*\(\s*(?P<num2>\d+)\s*\))?(?:\s*(?:calendar|working|business))?\s*(?P<unit>days?|weeks?|wks?|months?)\b"
)
DAYS_PER_UNIT = {"d": 1, "w": 7}  # months: no fixed length -> never converted


def number_value(token: str) -> int | None:
    token = token.strip().lower().replace(" ", "-")
    if token.isdigit():
        return int(token)
    if "-" in token:
        tens, _, unit = token.partition("-")
        if tens in NUMBER_WORDS and unit in NUMBER_WORDS:
            return NUMBER_WORDS[tens] + NUMBER_WORDS[unit]
        return None
    return NUMBER_WORDS.get(token)


def duration_to_days(n: int, unit: str | None) -> int | None:
    """Convert ``n`` units to days. Weeks are exact (x7); months are not, so None."""
    factor = DAYS_PER_UNIT.get((unit or "d")[0].lower())
    return None if factor is None else n * factor


def parse_days(value: Any) -> int | None:
    """Parse a signed whole number of days: 5, "+5", "14 calendar days", "two (2) weeks".

    Weeks convert to days; months return None because a month is not a fixed
    number of days (the caller flags it for review instead of guessing).
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    s = clean_text(str(value)).strip().lower()
    m = re.fullmatch(
        rf"(?P<sign>[+-])?\s*(?P<num>{NUM_ALT})(?:\s*\(\s*(?P<num2>\d+)\s*\))?"
        rf"(?:\s*(?:calendar|working|business))?(?:\s*(?P<unit>days?|weeks?|wks?|months?))?",
        s,
    )
    if not m:
        return None
    n = int(m["num2"]) if m["num2"] else number_value(m["num"])
    days = duration_to_days(n, m["unit"]) if n is not None else None
    if days is None:
        return None
    return -days if m["sign"] == "-" else days


def find_day_counts(text: str) -> set[int]:
    """Day counts that ``text`` supports, in days.

    "two (2) weeks" supports 14, not 2; "3 months" supports nothing. Bare
    numbers with no unit (e.g. a table cell) are kept as candidates.
    """
    low = squash(text)
    out: set[int] = set()
    consumed: list[tuple[int, int]] = []
    for m in _DURATION_RE.finditer(low):
        n = int(m["num2"]) if m["num2"] else number_value(m["num"])
        days = duration_to_days(n, m["unit"]) if n is not None else None
        if days is not None:
            out.add(days)
        consumed.append(m.span())
    for m in re.finditer(rf"\b(?:{NUM_ALT})\b", low):
        if any(s <= m.start() < e for s, e in consumed):
            continue
        n = number_value(m.group(0))
        if n is not None:
            out.add(n)
    if re.search(r"\b(?:no|none)\b", low):
        out.add(0)
    return out


# --------------------------------------------------------------------------
# Approval status
# --------------------------------------------------------------------------

STATUS_VALUES = ("approved", "pending", "rejected")
_STATUS_WORDS = {
    "rejected": r"\b(?:reject(?:ed|ion)?|denied|deny|declined|disapproved|not\s+approved)\b",
    "approved": r"\b(?:approved?|accepted|authori[sz]ed|executed|go\s+ahead|proceed|signed)\b|/s/",
    "pending": r"\b(?:pending|submitted|awaiting|under\s+review|for\s+(?:review|approval)|proposed|draft|not\s+yet|not\s+(?:yet\s+)?signed|unsigned)\b",
}


def parse_status(value: Any) -> str | None:
    if value is None:
        return None
    s = squash(str(value))
    if s in STATUS_VALUES:
        return s
    for status in ("rejected", "pending", "approved"):  # order matters: "not approved"
        if re.search(_STATUS_WORDS[status], s):
            return status
    return None


def status_words_in(text: str) -> set[str]:
    s = squash(text)
    found = {st for st, pat in _STATUS_WORDS.items() if re.search(pat, s)}
    # "not approved" / "not signed" must not also count as approval evidence
    if re.search(_STATUS_WORDS["approved"], re.sub(r"\bnot\s+(?:yet\s+)?(?:signed|approved)\b", " ", s)) is None:
        found.discard("approved")
    return found


# --------------------------------------------------------------------------
# Field-aware comparison (used for extractor agreement and for evaluation)
# --------------------------------------------------------------------------

def canonical(field: str, value: Any) -> Any:
    if value is None:
        return None
    if field == "amount":
        return parse_money(value)
    if field == "date":
        d = parse_date(value)
        return d.isoformat() if d else None
    if field == "schedule_impact_days":
        return parse_days(value)
    if field == "approval_status":
        return parse_status(value)
    if field == "change_order_number":
        return canonical_id(value, change_order=True)
    if field == "contract_number":
        return canonical_id(value)
    return canonical_text(str(value)) or None


def text_similarity(a: str, b: str) -> float:
    """Overlap coefficient of content words (robust to one side being longer)."""
    wa, wb = content_words(a), content_words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


def same_value(field: str, a: Any, b: Any) -> bool:
    ca, cb = canonical(field, a), canonical(field, b)
    if ca is None or cb is None:
        return ca is None and cb is None
    if field == "amount":
        return abs(ca - cb) < 0.005
    if field == "description":
        return text_similarity(a, b) >= 0.6
    if field in ("project_name", "requested_by"):
        if ca == cb:
            return True
        shorter, longer = sorted((ca, cb), key=len)
        # "Acme Electric" vs "Acme Electric, Inc." / "Owner" vs "Owner (City of X)"
        return len(shorter) >= 4 and f" {shorter} " in f" {longer} "
    return ca == cb


def first(items: Iterable[Any]) -> Any:
    return next(iter(items), None)
