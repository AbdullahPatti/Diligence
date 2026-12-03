"""Look at real PSX data. Run on your laptop (needs internet)."""

from pathlib import Path

import psxdata
from bs4 import BeautifulSoup
from psxdata.scrapers.base import BaseScraper

# 1. The screener: one row per listed company
df = psxdata.screener()
print("Screener:", df.shape[0], "companies")
print("Columns:", df.columns.tolist())
print("\nFFC row:")
print(df[df["symbol"] == "FFC"].T)

# 2. Daily prices
prices = psxdata.stocks("FFC", start="2026-11-01")
print("\nLast 3 days of FFC prices:")
print(prices.tail(3))

# 3. The company page: save it and list its tables
html = BaseScraper()._request("GET", "https://dps.psx.com.pk/company/FFC").text
out = Path("tests/data/FFC.html")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html, encoding="utf-8")
print(f"\nSaved company page: {out} ({len(html):,} characters)")

soup = BeautifulSoup(html, "lxml")
tables = soup.find_all("table")
print(f"\nFound {len(tables)} tables:")
for i, t in enumerate(tables):
    text = t.get_text(" ", strip=True)[:90]
    # the nearest parent that has an id or class tells us which section the table is in
    parent = next((p for p in t.parents if p.get("id") or p.get("class")), None)
    where = f"{parent.name}#{parent.get('id')}.{'.'.join(parent.get('class') or [])}" if parent else "?"
    print(f"  [{i}] {where} | {text}")
