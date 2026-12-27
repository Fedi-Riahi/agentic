from app.records import recall, remember


def test_memory_is_scoped_to_user_and_project():
    remember("u1", "p1", "When are holidays?", "July")
    assert "July" in recall("u1", "p1")[0]
    assert recall("u2", "p1") == [] and recall("u1", "p2") == []
