from langchain_core.messages import AIMessage

from app.agent.calc_agent import run_calc_agent


class FakeToolModel:
    """Plays back AI messages in order, like a model that calls tools."""

    def __init__(self, replies):
        self.replies = iter(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return next(self.replies)


def call(name, args, i="1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": i, "type": "tool_call"}])


async def run(final_text):
    steps, events = [], []
    llm = FakeToolModel([
        call("get_quote", {"company": "FFC"}, "1"),                                   # fixture: price 410.5, yield 11.5
        call("dividend_income", {"amount_pkr": 100000, "price": 410.5, "dividend_yield_pct": 11.5}, "2"),
        AIMessage(content=final_text),
    ])
    text = await run_calc_agent(llm, "If I put Rs 100,000 into FFC, what dividends would I get?",
                                lambda label, status="running": steps.append((label, status)),
                                lambda kind, **d: events.append((kind, d)))
    return text, steps, events


async def test_tools_run_and_good_answer_passes():
    text, steps, events = await run("You could buy 243 shares, which would pay about Rs 11,471.42 a year.")
    assert [e[1]["name"] for e in events] == ["get_quote", "dividend_income"]
    assert events[1][1]["result"]["shares"] == 243
    assert text.startswith("You could buy 243 shares")
    assert ("All numbers verified", "done") in steps


async def test_made_up_number_falls_back_to_the_calculation():
    text, steps, _ = await run("You would earn Rs 50,000 a year.")  # 50,000 is not in any tool result
    assert "yearly income pkr: 11471.42" in text
