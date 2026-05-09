from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import FactEnrollmentStatus
from schemas.common import APIResponse, PaginatedResponse, PageMeta
from schemas.enrollment import EnrollmentCreate, EnrollmentOut, EnrollmentUpdate

router = APIRouter(prefix="/enrollment", tags=["enrollment"])


@router.get("", response_model=PaginatedResponse[EnrollmentOut])
def list_enrollment(
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    student_id: str | None = Query(None),
    target: str | None = Query(None, description="Dropout/Enrolled/Graduate"),
):
    q = db.query(FactEnrollmentStatus)
    if student_id:
        q = q.filter(FactEnrollmentStatus.student_id == student_id)
    if target:
        q = q.filter(FactEnrollmentStatus.target == target)
    total = q.count()
    items = (
        q.order_by(FactEnrollmentStatus.status_id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": items, "meta": PageMeta(page=page, limit=limit, total=total), "message": "OK"}


@router.get("/{status_id}", response_model=APIResponse[EnrollmentOut])
def get_enrollment(status_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(FactEnrollmentStatus, status_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Enrollment status not found")
    return {"success": True, "data": obj, "message": "OK"}


@router.post("", response_model=APIResponse[EnrollmentOut], status_code=201)
def create_enrollment(payload: EnrollmentCreate, db: Annotated[Session, Depends(get_db)]):
    exists = (
        db.query(FactEnrollmentStatus)
        .filter(FactEnrollmentStatus.student_id == payload.student_id)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Enrollment status already exists for this student")
    obj = FactEnrollmentStatus(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Created"}


@router.put("/{status_id}", response_model=APIResponse[EnrollmentOut])
def update_enrollment(
    status_id: int,
    payload: EnrollmentUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    obj = db.get(FactEnrollmentStatus, status_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Enrollment status not found")
    updates = payload.model_dump(exclude_unset=True)
    # if student_id were to be editable we'd need conflict checks; schema doesn't include it.
    for k, v in updates.items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Updated"}


@router.delete("/{status_id}", response_model=APIResponse[dict])
def delete_enrollment(status_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(FactEnrollmentStatus, status_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Enrollment status not found")
    db.delete(obj)
    db.commit()
    return {"success": True, "data": {"deleted": True}, "message": "Deleted"}
