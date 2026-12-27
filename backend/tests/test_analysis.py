from app.analysis import PREFIXES, Analysis, Item, Review, build_analysis_graph, finalise


def empty(**fields):
    return Analysis(**{name: fields.get(name, []) for name in PREFIXES})


def test_reflection_loop_is_bounded_and_keeps_findings():
    calls = []

    def fake(schema, system, user, config=None):
        calls.append(schema)
        return Review(findings=["missed limit"]) if schema is Review else empty()

    state = build_analysis_graph(fake).invoke({"spec": "x", "guidelines": "y"})
    assert calls.count(Analysis) == 3 and calls.count(Review) == 3
    assert state["findings"] == ["missed limit"]


def test_accepted_analysis_stops_after_one_pass():
    def fake(schema, system, user, config=None):
        return Review(findings=[]) if schema is Review else empty()

    assert build_analysis_graph(fake).invoke({"spec": "x", "guidelines": "y"})["revisions"] == 0


def test_ids_and_unknown_sources():
    analysis = empty(functional=[Item(text="a", source="S1"), Item(text="b", source="S9")])
    items = finalise(analysis, {"S1": "Loans"})["functional"]
    assert [(i["id"], i["section"]) for i in items] == [
        ("FR1", "Loans"), ("FR2", "source not verified")
    ]
