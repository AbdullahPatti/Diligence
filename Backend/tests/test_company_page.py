from pathlib import Path

from app.data.company_page import parse_company_page
from app.data.parsing import parse_number

HTML = (Path(__file__).parent / "data" / "FFC.html").read_text(encoding="utf-8")


def test_parse_number():
    assert parse_number("1,234.5") == 1234.5
    assert parse_number("(8.43)") == -8.43
    assert parse_number("17.0%") == 17.0
    assert parse_number("-") is None


def test_yearly_results():
    r = parse_company_page(HTML)
    assert r["annual"][0].label == "2025"
    assert r["annual"][0].sales == 432_410_443  # from the explore output


def test_quarterly_results():
    r = parse_company_page(HTML)
    assert r["quarterly"][0].label == "Q3 2026"
    assert r["quarterly"][0].sales == 127_685_554


def test_ratios():
    r = parse_company_page(HTML)
    assert r["ratios"][0].year == "2025"
    assert r["ratios"][0].gross_margin == 30.21


def test_announcements_newest_first():
    anns = parse_company_page(HTML)["announcements"]
    assert len(anns) > 5
    dates = [a.date for a in anns if a.date]
    assert dates == sorted(dates, reverse=True)


def test_market_cap():
    assert parse_company_page(HTML)["market_cap"] == 829_927_885.89
