from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class DimFamilyBackground(Base):
    __tablename__ = "dim_family_background"
    __table_args__ = (UniqueConstraint("student_id", name="uq_family_student"),)

    family_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    student_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("dim_students.student_id", ondelete="CASCADE"),
        nullable=False,
    )

    father_occupation_code: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("occupation_lookup.code"), nullable=True
    )
    father_age: Mapped[int | None] = mapped_column(Integer, nullable=True)

    mother_occupation_code: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("occupation_lookup.code"), nullable=True
    )
    mother_age: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
