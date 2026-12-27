from sqlalchemy.orm import Session

from app.db import Base, engine
from app.learning import lessons
from app.records import log


def test_lessons_come_only_from_your_own_edits():
    Base.metadata.create_all(engine)
    log("teacher", "p", "human_edit", {"item": "STORY-1", "title": "As a cook, I want x so that y"})
    with Session(engine) as session:
        assert "As a cook" in lessons(session, "teacher")[0]
        assert lessons(session, "someone-else") == []
