from app.agent.memory import extract


def test_name_interest_goal_and_explicit_facts():
    facts = extract("Hi, my name is Abdullah. I'm interested in cement and banks. I am saving for a house. Remember that I hold 200 FFC shares")
    assert ("name", "Abdullah") in facts
    assert ("interest", "Interested in cement and banks") in facts
    assert ("fact", "Investing for a house") in facts
    assert ("fact", "I hold 200 FFC shares") in facts


def test_ordinary_questions_store_nothing():
    assert extract("How is Lucky Cement doing?") == []
    assert extract("I am interested") == []


def test_questions_about_memory_are_not_saved_as_facts():
    assert extract("What do you remember about me?") == []
