from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class OccupationLookup(Base):
    __tablename__ = "occupation_lookup"

    code: Mapped[int] = mapped_column(primary_key=True)
    name_en: Mapped[str | None] = mapped_column(String(100), nullable=True)
    name_vi: Mapped[str | None] = mapped_column(String(100), nullable=True)
    socioeconomic_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
