from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, DECIMAL, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class FactAcademicResults(Base):
    __tablename__ = "fact_academic_results"
    __table_args__ = (
        UniqueConstraint("student_id", "academic_year", name="uq_academic_student_year"),
    )

    record_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    student_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("dim_students.student_id", ondelete="CASCADE"),
        nullable=False,
    )

    academic_year: Mapped[str] = mapped_column(String(15), nullable=False)
    class_id: Mapped[str | None] = mapped_column(String(10), nullable=True)

    score_math: Mapped[float | None] = mapped_column(DECIMAL(4, 2), nullable=True)
    score_literature: Mapped[float | None] = mapped_column(DECIMAL(4, 2), nullable=True)
    score_english: Mapped[float | None] = mapped_column(DECIMAL(4, 2), nullable=True)
    gpa: Mapped[float | None] = mapped_column(DECIMAL(4, 2), nullable=True)

    failed_subjects_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    critical_failed_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )

    academic_rank_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    academic_honor_code: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
