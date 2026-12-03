from pydantic import BaseModel, Field

class Quote(BaseModel):
    price: float | None = None
    pe_ttm: float | None = None 
    dividend_yield: float | None = None

class CompanySnapshot(BaseModel):
    symbol: str
    name: str | None = None
    sector: str | None = None
    quote: Quote = Field(default_factory=Quote)
