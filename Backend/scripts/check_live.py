import asyncio
import os
import sys
from pathlib import Path

os.environ["DATA_MODE"] = "live"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.graph import build
from app.config import get_settings
from app.data.provider import get_provider
from app.tools.metrics import compute_metrics

get_settings()


async def main():
    p = get_provider()
    for sym in ["FFC", "EFERT", "LUCK"]:
        s = await p.get_company(sym)
        q = s.quote
        print(f"\n{sym}: {s.name} | {s.sector}")
        print(f"  price {q.price} | P/E {q.pe_ttm} | yield {q.dividend_yield}% | market cap {q.market_cap}")
        print(f"  latest year: {s.annual[0] if s.annual else None}")
        print(f"  missing: {s.missing or 'nothing'}")
        print(f"  metrics: {compute_metrics(s)}")

    prices = await p.get_prices("FFC", 30)
    print("\nFFC last 3 closes (newest last):", [(str(x.date), x.close) for x in prices[-3:]])

    print("\n--- agent on live data ---")
    result = await build().ainvoke({"question": "Compare Fauji Fertilizer and Engro Fertilizers", "user_id": "demo_user"})
    print(result["answer"])


asyncio.run(main())
