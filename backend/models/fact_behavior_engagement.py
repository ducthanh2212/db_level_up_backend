from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, DECIMAL, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class FactBehaviorEngagement(Base):
    __tablename__ = "fact_behavior_engagement"
    __table_args__ = (
        UniqueConstraint(
            "student_id", "academic_year", "semester", name="uq_behavior_student_year_sem"
        ),
    )

    behavior_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    student_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("dim_students.student_id", ondelete="CASCADE"),
        nullable=False,
    )

    semester: Mapped[str] = mapped_column(String(10), nullable=False)
    academic_year: Mapped[str] = mapped_column(String(15), nullable=False)

    absent_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    conduct_rank_code: Mapped[int | None] = mapped_column(Integer, nullable=True)

    total_assignments: Mapped[float | None] = mapped_column(DECIMAL(5, 2), nullable=True)
    total_time_online: Mapped[float | None] = mapped_column(DECIMAL(10, 2), nullable=True)
    engagement_trend: Mapped[float | None] = mapped_column(DECIMAL(4, 2), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
