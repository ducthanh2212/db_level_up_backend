from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import FactAcademicResults
from schemas.academic import AcademicCreate, AcademicOut, AcademicUpdate
from schemas.common import APIResponse, PaginatedResponse, PageMeta

router = APIRouter(prefix="/academic", tags=["academic"])


def _compute_derived_fields(obj: FactAcademicResults) -> None:
    """Auto-compute GPA, failed_subjects_count, critical_failed_count from scores (BR-002)."""
    scores = []
    for attr in ("score_math", "score_literature", "score_english"):
        val = getattr(obj, attr, None)
        if val is not None:
            scores.append(float(val))

    if scores:
        # GPA = average of available subject scores
        obj.gpa = round(sum(scores) / len(scores), 2)
        # failed = number of subjects < 5.0
        obj.failed_subjects_count = sum(1 for s in scores if s < 5.0)
        # critical = number of subjects < 3.5
        obj.critical_failed_count = sum(1 for s in scores if s < 3.5)

        # Derive academic_rank_code from GPA (BR-002 / appendix rules)
        gpa = obj.gpa
        if gpa >= 8.5:
            obj.academic_rank_code = 4  # Xuất sắc
        elif gpa >= 7.0:
            obj.academic_rank_code = 3  # Giỏi
        elif gpa >= 5.0:
            obj.academic_rank_code = 2  # Trung bình
        else:
            obj.academic_rank_code = 1  # Yếu

        # Derive academic_honor_code
        if gpa >= 8.5:
            obj.academic_honor_code = 2  # XS
        elif gpa >= 7.0:
            obj.academic_honor_code = 1  # Giỏi
        else:
            obj.academic_honor_code = 0  # Không


@router.get("", response_model=PaginatedResponse[AcademicOut])
def list_academic(
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    student_id: str | None = Query(None),
    academic_year: str | None = Query(None),
):
    q = db.query(FactAcademicResults)
    if student_id:
        q = q.filter(FactAcademicResults.student_id == student_id)
    if academic_year:
        q = q.filter(FactAcademicResults.academic_year == academic_year)
    total = q.count()
    items = (
        q.order_by(FactAcademicResults.record_id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": items, "meta": PageMeta(page=page, limit=limit, total=total), "message": "OK"}


@router.get("/{record_id}", response_model=APIResponse[AcademicOut])
def get_academic(record_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(FactAcademicResults, record_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Academic record not found")
    return {"success": True, "data": obj, "message": "OK"}


@router.post("", response_model=APIResponse[AcademicOut], status_code=201)
def create_academic(payload: AcademicCreate, db: Annotated[Session, Depends(get_db)]):
    # Unique (student_id, academic_year)
    exists = (
        db.query(FactAcademicResults)
        .filter(
            FactAcademicResults.student_id == payload.student_id,
            FactAcademicResults.academic_year == payload.academic_year,
        )
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Academic record already exists for this student/year")
    obj = FactAcademicResults(**payload.model_dump())
    _compute_derived_fields(obj)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Created"}


@router.put("/{record_id}", response_model=APIResponse[AcademicOut])
def update_academic(
    record_id: int,
    payload: AcademicUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    obj = db.get(FactAcademicResults, record_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Academic record not found")

    updates = payload.model_dump(exclude_unset=True)

    # student_id is not editable via this endpoint.
    new_year = updates.get("academic_year", obj.academic_year)
    if new_year != obj.academic_year:
        conflict = (
            db.query(FactAcademicResults)
            .filter(
                FactAcademicResults.student_id == obj.student_id,
                FactAcademicResults.academic_year == new_year,
                FactAcademicResults.record_id != record_id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(status_code=409, detail="Unique constraint conflict for student/year")

    for k, v in updates.items():
        setattr(obj, k, v)
    _compute_derived_fields(obj)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Updated"}


@router.delete("/{record_id}", response_model=APIResponse[dict])
def delete_academic(record_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(FactAcademicResults, record_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Academic record not found")
    db.delete(obj)
    db.commit()
    return {"success": True, "data": {"deleted": True}, "message": "Deleted"}
