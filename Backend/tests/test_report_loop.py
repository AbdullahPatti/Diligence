from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

import app.agent.graph as g


async def test_rewrite_removes_made_up_numbers_and_advice(monkeypatch):
    bad = "FFC looks great, target price 999. You should buy FFC."
    good = "EFERT has the higher dividend yield at 12.8%, while FFC's is 11.5%."
    # A fake LLM that answers with `bad` first, then `good`
    fake = GenericFakeChatModel(messages=iter([AIMessage(content=bad), AIMessage(content=good)]))
    monkeypatch.setattr(g, "get_llm", lambda: fake)

    graph = g.build(InMemorySaver())  # in-memory saving: no Postgres needed for tests
    result = await graph.ainvoke(
        {"question": "Compare FFC and EFERT", "user_id": "test_user"},
        {"configurable": {"thread_id": "test-1"}},
    )
    assert result["rewrites"] == 1       # it rewrote once
    assert result["problems"] == []      # the second draft passed
    assert result["answer"].startswith(good)
    assert "Data as of" in result["answer"]   # every report says how fresh the data is



COMPANIES = {"ENGRO": "Engro Corporation Limited", "EFERT": "Engro Fertilizers Limited",
             "EFOODS": "Engro Foods Limited", "FFC": "Fauji Fertilizer Company Limited"}


async def run_resolve(monkeypatch, mentions):
    """Run only the resolve node, with a small company list."""
    from langgraph.graph import END, START, StateGraph

    class Provider:
        async def companies(self):
            return COMPANIES

    monkeypatch.setattr(g, "get_provider", lambda: Provider())
    b = StateGraph(g.State)
    b.add_node("resolve", g.resolve)
    b.add_edge(START, "resolve")
    b.add_edge("resolve", END)
    graph = b.compile(checkpointer=InMemorySaver())
    return await graph.ainvoke({"mentions": mentions}, {"configurable": {"thread_id": "r"}})


async def test_name_that_is_also_a_ticker_asks(monkeypatch):
    r = await run_resolve(monkeypatch, ["Engro"])  # "ENGRO" is a ticker, but "Engro" could mean 3 companies
    assert r["__interrupt__"][0].value["action"] == "choose_company"


async def test_tickers_resolve_directly(monkeypatch):
    r = await run_resolve(monkeypatch, ["ENGRO", "ffc"])  # capitals, or lowercase with no name match
    assert r["symbols"] == ["ENGRO", "FFC"]
