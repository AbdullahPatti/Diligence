from app.tools.search import how_sure, search_companies

COMPANIES = {
    "LUCK": "Lucky Cement Limited",
    "ENGRO": "Engro Corporation Limited",
    "EFERT": "Engro Fertilizers Limited",
    "EPCL": "Engro Polymer & Chemicals Limited",
    "MEBL": "Meezan Bank Limited",
}


def test_typo_still_found():
    m = search_companies("Lucky Cemnt", COMPANIES)
    assert m[0]["symbol"] == "LUCK" and how_sure(m) == "sure"


def test_full_name_is_sure():
    m = search_companies("Meezan Bank", COMPANIES)
    assert m[0]["symbol"] == "MEBL" and how_sure(m) == "sure"


def test_engro_alone_is_unclear():
    assert how_sure(search_companies("Engro", COMPANIES)) == "unclear"


def test_nonsense_finds_nothing():
    assert how_sure(search_companies("xqzpt", COMPANIES)) == "none"
