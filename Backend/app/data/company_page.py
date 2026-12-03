"""Reads the PSX company page: dps.psx.com.pk/company/SYMBOL

The tables have no ids, so each one is recognised by what it contains:
  - a header of years (2025 2024 ...) and a "Sales" row  -> yearly results
  - a header of quarters (Q3 2026 ...) and a "Sales" row -> quarterly results
  - a "Net Profit Margin" row                            -> ratios
  - "Date" and "Title" headers                           -> announcements
"""

import re

from bs4 import BeautifulSoup, Tag

from .models import Announcement, Period, RatioYear
from .parsing import classify_announcement, parse_date, parse_number

BASE_URL = "https://dps.psx.com.pk"

RESULT_ROWS = {"sales": "sales", "profit after tax": "profit_after_tax", "eps": "eps"}
RATIO_ROWS = {"gross profit margin": "gross_margin", "net profit margin": "net_margin",
              "eps growth": "eps_growth", "peg": "peg"}


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def table_rows(table: Tag) -> list[list[str]]:
    """The table as a list of rows, each a list of cell texts."""
    rows = []
    for tr in table.find_all("tr"):
        cells = [clean(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
        if cells:
            rows.append(cells)
    return rows


def row_field(label: str, mapping: dict[str, str]) -> str | None:
    """'Profit after Taxation' -> 'profit_after_tax'. Longest key first, so 'eps growth' beats 'eps'."""
    lab = re.sub(r"\(.*?\)", "", label).strip().lower()  # drop "(%)" and similar
    for key in sorted(mapping, key=len, reverse=True):
        if lab.startswith(key):
            return mapping[key]
    return None


def column_labels(rows: list[list[str]]) -> list[str]:
    header, first = rows[0], rows[1]
    # the header may or may not have an empty first cell above the row labels
    return header[1:] if len(header) == len(first) else header


def parse_results(rows: list[list[str]]) -> tuple[str, list[Period]] | None:
    labels = [r[0].lower() for r in rows[1:]]
    if not any(lab.startswith("sales") for lab in labels):
        return None
    cols = column_labels(rows)
    periods = [Period(label=c) for c in cols]
    for r in rows[1:]:
        field = row_field(r[0], RESULT_ROWS)
        if field:
            for i, cell in enumerate(r[1:len(periods) + 1]):
                setattr(periods[i], field, parse_number(cell))
    kind = "quarterly" if any(re.match(r"Q[1-4]\b", c) for c in cols) else "annual"
    return kind, periods


def parse_ratios(rows: list[list[str]]) -> list[RatioYear] | None:
    if not any(r[0].lower().startswith("net profit margin") for r in rows[1:]):
        return None
    years = [RatioYear(year=c) for c in column_labels(rows)]
    for r in rows[1:]:
        field = row_field(r[0], RATIO_ROWS)
        if field:
            for i, cell in enumerate(r[1:len(years) + 1]):
                setattr(years[i], field, parse_number(cell))
    return years


def parse_announcements(table: Tag) -> list[Announcement] | None:
    rows = table.find_all("tr")
    if not rows:
        return None
    header = [clean(c.get_text(" ")).lower() for c in rows[0].find_all(["th", "td"])]
    if "date" not in header or "title" not in header:
        return None
    d, t = header.index("date"), header.index("title")
    out = []
    for tr in rows[1:]:
        cells = tr.find_all(["td", "th"])
        if len(cells) <= max(d, t):
            continue
        title = clean(cells[t].get_text(" "))
        if not title or title.lower() == "no record found":
            continue
        link = tr.find("a", href=True)
        url = link["href"] if link else None
        if url and url.startswith("/"):
            url = BASE_URL + url
        out.append(Announcement(date=parse_date(clean(cells[d].get_text(" "))), title=title,
                                category=classify_announcement(title), url=url))
    return out


def parse_company_page(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    result: dict = {"annual": [], "quarterly": [], "ratios": [], "announcements": []}

    name = soup.select_one(".quote__name") or soup.find("h1")
    result["name"] = clean(name.get_text(" ")) if name else None

    # Equity profile is label/value divs, not a table. The label's "s" sits in its own <span>,
    # so match on the label's text and read the value div next to it.
    result["market_cap"] = None
    for item in soup.select(".stats_item"):
        label, value = item.select_one(".stats_label"), item.select_one(".stats_value")
        if label and value and label.get_text().strip().lower().startswith("market cap"):
            result["market_cap"] = parse_number(value.get_text())
            break

    seen = set()
    for table in soup.find_all("table"):
        rows = table_rows(table)
        if len(rows) < 2:
            continue
        ratios = parse_ratios(rows)  # check ratios FIRST: its "EPS Growth" row looks like "EPS"
        if ratios:
            result["ratios"] = ratios
            continue
        res = parse_results(rows)
        if res:
            kind, periods = res
            result[kind] = periods
            continue
        anns = parse_announcements(table)
        for a in anns or []:
            if (a.date, a.title) not in seen:  # the same item can appear in two tabs
                seen.add((a.date, a.title))
                result["announcements"].append(a)

    result["announcements"].sort(key=lambda a: a.date.toordinal() if a.date else 0, reverse=True)
    return result
