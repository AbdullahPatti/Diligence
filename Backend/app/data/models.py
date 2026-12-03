from pydantic import BaseModel, Field

class Quote(BaseModel):
    price: float | None = None
    pe_ttm: float | None = None 
    dividend_yield: float | None = None


class Period(BaseModel):
    """Results for one year, like "2025". Money is in PKR thousands, as PSX reports it."""
    label: str
    sales: float | None = None
    profit_after_tax: float | None = None
    eps: float | None = None


class CompanySnapshot(BaseModel):
    symbol: str
    name: str | None = None
    sector: str | None = None
    quote: Quote = Field(default_factory=Quote)
    annual: list[Period] = Field(default_factory=list)  # newest year first
