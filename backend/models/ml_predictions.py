from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, DECIMAL, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class MLPredictions(Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (UniqueConstraint("student_id", name="uq_prediction_student"),)

    prediction_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    student_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("dim_students.student_id", ondelete="CASCADE"),
        nullable=False,
    )

    model_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ml_models.model_id", ondelete="SET NULL"), nullable=True
    )

    prob_dropout: Mapped[float | None] = mapped_column(DECIMAL(5, 4), nullable=True)
    prob_enrolled: Mapped[float | None] = mapped_column(DECIMAL(5, 4), nullable=True)
    prob_graduate: Mapped[float | None] = mapped_column(DECIMAL(5, 4), nullable=True)

    predicted_label: Mapped[str | None] = mapped_column(String(20), nullable=True)

    top_features: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    predicted_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
