from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class StudentBase(BaseModel):
    full_name: str = Field(..., max_length=100)
    date_of_birth: dt.date | None = None
    enrollment_age: int | None = None
    gender: int | None = Field(default=None, description="1=Nam, 0=Nữ")
    ethnicity_code: int | None = None
    distance_to_school: str | None = Field(default=None, max_length=20)
    is_orphan: int = 0


class StudentCreate(StudentBase):
    student_id: str = Field(..., max_length=20)


class StudentUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=100)
    date_of_birth: dt.date | None = None
    enrollment_age: int | None = None
    gender: int | None = None
    ethnicity_code: int | None = None
    distance_to_school: str | None = Field(default=None, max_length=20)
    is_orphan: int | None = None


class StudentOut(StudentBase):
    student_id: str
    gpa: float | None = None
    target: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True
