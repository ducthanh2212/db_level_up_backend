from __future__ import annotations

import datetime as dt

from sqlalchemy import Date, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class DimStudents(Base):
    __tablename__ = "dim_students"

    student_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)

    date_of_birth: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    enrollment_age: Mapped[int | None] = mapped_column(nullable=True)
    gender: Mapped[int | None] = mapped_column(nullable=True)  # 0/1
    ethnicity_code: Mapped[int | None] = mapped_column(nullable=True)
    distance_to_school: Mapped[str | None] = mapped_column(String(20), nullable=True)

    is_orphan: Mapped[int] = mapped_column(nullable=False, server_default="0")

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
