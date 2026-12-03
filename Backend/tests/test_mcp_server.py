from app.mcp_server import server


async def test_tools_are_listed():
    names = {t.name for t in await server.list_tools()}
    assert {"search_companies", "get_company", "compare_companies", "get_price_history", "market_movers",
            "dividend_income", "total_return", "future_value", "export_comparison_csv",
            "save_note", "list_notes", "export_note_markdown"} <= names


async def test_calculator_through_mcp():
    result = await server.call_tool("dividend_income", {"amount_pkr": 100000, "price": 500, "dividend_yield_pct": 10})
    assert "10000" in str(result)


async def test_compare_through_mcp():
    result = await server.call_tool("compare_companies", {"symbols": ["FFC", "EFERT"]})
    text = str(result)
    assert "pe_ttm" in text and "FFC" in text
