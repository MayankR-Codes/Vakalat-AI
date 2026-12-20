"""Private question-and-answer histories, stored separately for each feature."""
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError

from ..db.database import Base


class ChatTurn:
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    query = Column(Text, nullable=False)
    language = Column(String(10), nullable=False)
    input_mode = Column(String(10), nullable=False)
    response = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class TutorTurn(ChatTurn, Base):
    __tablename__ = "law_tutor_history"


class OffenseTurn(ChatTurn, Base):
    __tablename__ = "offense_identifier_history"


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    query: str
    response: dict
    language: str
    input_mode: str
    created_at: datetime


def save_turn(db, table, user_id, query, language, input_mode, result):
    db.add(table(user_id=user_id, query=query, language=language, input_mode=input_mode,
                 response=result.model_dump(mode="json")))
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise RuntimeError("The answer could not be saved to history.") from None


def list_turns(db, table, user_id, limit, before_id):
    rows = db.query(table).filter(table.user_id == user_id)
    if before_id is not None:
        rows = rows.filter(table.id < before_id)
    return rows.order_by(table.id.desc()).limit(limit).all()
