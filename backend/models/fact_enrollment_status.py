from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class FactEnrollmentStatus(Base):
    __tablename__ = "fact_enrollment_status"
    __table_args__ = (UniqueConstraint("student_id", name="uq_enrollment_student"),)

    status_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    student_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("dim_students.student_id", ondelete="CASCADE"),
        nullable=False,
    )

    original_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    dropout_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    promotion_result: Mapped[str | None] = mapped_column(String(50), nullable=True)
    previous_retained: Mapped[int] = mapped_column(nullable=False, server_default="0")

    target: Mapped[str] = mapped_column(String(20), nullable=False)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
