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
