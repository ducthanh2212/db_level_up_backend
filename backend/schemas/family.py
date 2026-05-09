from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class FamilyBase(BaseModel):
    student_id: str = Field(..., max_length=20)
    father_occupation_code: int | None = None
    father_age: int | None = None
    mother_occupation_code: int | None = None
    mother_age: int | None = None


class FamilyCreate(FamilyBase):
    pass


class FamilyUpdate(BaseModel):
    father_occupation_code: int | None = None
    father_age: int | None = None
    mother_occupation_code: int | None = None
    mother_age: int | None = None


class FamilyOut(FamilyBase):
    family_id: int
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True
