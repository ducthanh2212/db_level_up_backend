from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from models import DimStudents, FactAcademicResults, FactEnrollmentStatus
from schemas.common import APIResponse, PaginatedResponse, PageMeta
from schemas.students import StudentCreate, StudentOut, StudentUpdate

router = APIRouter(prefix="/students", tags=["students"])


@router.get("", response_model=PaginatedResponse[StudentOut])
def list_students(
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    search: str | None = Query(None, description="Search by student_id or full_name"),
    gender: int | None = Query(None, description="0/1"),
    ethnicity_code: int | None = Query(None),
    distance_to_school: str | None = Query(None),
    is_orphan: int | None = Query(None, description="0/1"),
):
    # Return a richer list for UI: student core + target + latest GPA.
    # We keep it as a single query using correlated subquery for latest GPA.
    latest_year_subq = (
        db.query(FactAcademicResults.academic_year)
        .filter(FactAcademicResults.student_id == DimStudents.student_id)
        .order_by(FactAcademicResults.academic_year.desc())
        .limit(1)
        .correlate(DimStudents)
        .scalar_subquery()
    )

    latest_gpa_subq = (
        db.query(FactAcademicResults.gpa)
        .filter(
            (FactAcademicResults.student_id == DimStudents.student_id)
            & (FactAcademicResults.academic_year == latest_year_subq)
        )
        .order_by(FactAcademicResults.gpa.desc())
        .limit(1)
        .correlate(DimStudents)
        .scalar_subquery()
    )

    q = (
        db.query(
            DimStudents,
            FactEnrollmentStatus.target.label("target"),
            latest_gpa_subq.label("gpa"),
        )
        .join(FactEnrollmentStatus, FactEnrollmentStatus.student_id == DimStudents.student_id)
    )
    if search:
        like = f"%{search}%"
        q = q.filter(or_(DimStudents.student_id.like(like), DimStudents.full_name.like(like)))
    if gender is not None:
        q = q.filter(DimStudents.gender == gender)
    if ethnicity_code is not None:
        q = q.filter(DimStudents.ethnicity_code == ethnicity_code)
    if distance_to_school is not None:
        q = q.filter(DimStudents.distance_to_school == distance_to_school)
    if is_orphan is not None:
        q = q.filter(DimStudents.is_orphan == is_orphan)

    total = q.count()
    items = (
        q.order_by(DimStudents.student_id.asc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    data = []
    for s, target, gpa in items:
        d = StudentOut.model_validate(s).model_dump()
        d["target"] = target
        d["gpa"] = float(gpa) if gpa is not None else None
        data.append(d)

    return {"success": True, "data": data, "meta": PageMeta(page=page, limit=limit, total=total), "message": "OK"}


@router.get("/{student_id}", response_model=APIResponse[StudentOut])
def get_student(student_id: str, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(DimStudents, student_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Student not found")

    # Attach target + latest GPA for detail usage
    enr = (
        db.query(FactEnrollmentStatus)
        .filter(FactEnrollmentStatus.student_id == student_id)
        .one_or_none()
    )
    latest = (
        db.query(FactAcademicResults)
        .filter(FactAcademicResults.student_id == student_id)
        .order_by(FactAcademicResults.academic_year.desc())
        .first()
    )

    d = StudentOut.model_validate(obj).model_dump()
    d["target"] = enr.target if enr else None
    d["gpa"] = float(latest.gpa) if (latest and latest.gpa is not None) else None

    return {"success": True, "data": d, "message": "OK"}


@router.post("", response_model=APIResponse[StudentOut], status_code=201)
def create_student(payload: StudentCreate, db: Annotated[Session, Depends(get_db)]):
    if db.get(DimStudents, payload.student_id):
        raise HTTPException(status_code=409, detail="student_id already exists")
    obj = DimStudents(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Created"}


@router.put("/{student_id}", response_model=APIResponse[StudentOut])
def update_student(
    student_id: str,
    payload: StudentUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    obj = db.get(DimStudents, student_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Student not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Updated"}


@router.delete("/{student_id}", response_model=APIResponse[dict])
def delete_student(student_id: str, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(DimStudents, student_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Student not found")
    db.delete(obj)
    db.commit()
    return {"success": True, "data": {"deleted": True}, "message": "Deleted"}
