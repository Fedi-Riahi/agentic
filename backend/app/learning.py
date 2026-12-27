"""Turn a user's own corrections into guidance for their later backlogs."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Feedback, Interaction


def lessons(session: Session, user_id: str, limit: int = 3) -> list[str]:
    edits = session.scalars(
        select(Interaction).where(Interaction.user_id == user_id,
                                  Interaction.kind == "human_edit")
        .order_by(Interaction.created_at.desc())
    )
    examples = [
        "Story the reviewer rewrote: " + " ".join(
            [e.payload["title"], *e.payload.get("criteria", [])])[:600]
        for e in edits
        if e.payload["item"].startswith("STORY") and "title" in e.payload
    ][:limit]
    comments = session.scalars(
        select(Feedback.comment).where(
            Feedback.user_id == user_id, Feedback.target == "backlog", Feedback.comment != "")
    ).all()
    return examples + [f"Reviewer comment: {c[:300]}" for c in comments[-limit:]]
