import datetime as dt

from pydantic import BaseModel, Field


class Quote(BaseModel):
    price: float | None = None
    change_pct: float | None = None
    pe_ttm: float | None = None
    dividend_yield: float | None = None
    change_1y_pct: float | None = None
    market_cap: float | None = None  # PKR thousands


class Period(BaseModel):
    """One year ("2025") or one quarter ("Q3 2026"). Money in PKR thousands."""
    label: str
    sales: float | None = None
    profit_after_tax: float | None = None
    eps: float | None = None


class RatioYear(BaseModel):
    year: str
    gross_margin: float | None = None
    net_margin: float | None = None
    eps_growth: float | None = None
    peg: float | None = None


class Announcement(BaseModel):
    date: dt.date | None = None
    title: str
    category: str = "other"  # results | board_meeting | dividend | other
    url: str | None = None


class CompanySnapshot(BaseModel):
    symbol: str
    name: str | None = None
    sector: str | None = None
    quote: Quote = Field(default_factory=Quote)
    annual: list[Period] = Field(default_factory=list)       # newest first
    quarterly: list[Period] = Field(default_factory=list)    # newest first
    ratios: list[RatioYear] = Field(default_factory=list)    # newest first
    announcements: list[Announcement] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    sample: bool = False
    fetched_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc))


class PricePoint(BaseModel):
    date: dt.date
    close: float
