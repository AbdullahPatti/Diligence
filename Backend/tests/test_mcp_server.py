from app.mcp_server import server


async def test_tools_are_listed():
    names = {t.name for t in await server.list_tools()}
    assert names == {"search_companies", "get_company", "compare_companies", "get_price_history"}


async def test_compare_through_mcp():
    result = await server.call_tool("compare_companies", {"symbols": ["FFC", "EFERT"]})
    text = str(result)
    assert "pe_ttm" in text and "FFC" in text
