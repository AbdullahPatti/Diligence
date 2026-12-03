from app.agent.guardrails import find_advice, ungrounded_numbers


def test_finds_advice():
    assert find_advice("You should buy FFC now")
    assert find_advice("Our target price is high")
    assert not find_advice("EFERT has a higher dividend yield than FFC.")


def test_numbers_must_come_from_data():
    allowed = {17.56, 12.8, 2025.0}
    assert ungrounded_numbers("Margin is 17.56% and yield 12.8% in 2025.", allowed) == []
    assert ungrounded_numbers("Margin is about 17.6%.", allowed) == []  # rounding is fine
    assert ungrounded_numbers("Target 999.", allowed) == ["999"]
    assert ungrounded_numbers("In 2025, sales were 1,234.5 and Q3 was fine.", {2025.0, 1234.5}) == []
