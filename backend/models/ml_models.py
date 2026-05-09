from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, DECIMAL, JSON, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class MLModels(Base):
    __tablename__ = "ml_models"

    model_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    model_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    f1_score: Mapped[float | None] = mapped_column(DECIMAL(5, 4), nullable=True)
    auc_roc: Mapped[float | None] = mapped_column(DECIMAL(5, 4), nullable=True)
    accuracy: Mapped[float | None] = mapped_column(DECIMAL(5, 4), nullable=True)

    confusion_matrix: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    is_active: Mapped[int] = mapped_column(nullable=False, server_default="0")
    smote_applied: Mapped[int | None] = mapped_column(nullable=True)

    trained_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
