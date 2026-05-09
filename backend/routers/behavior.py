from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import FactBehaviorEngagement
from schemas.behavior import BehaviorCreate, BehaviorOut, BehaviorUpdate
from schemas.common import APIResponse, PaginatedResponse, PageMeta

router = APIRouter(prefix="/behavior", tags=["behavior"])


@router.get("", response_model=PaginatedResponse[BehaviorOut])
def list_behavior(
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    student_id: str | None = Query(None),
    academic_year: str | None = Query(None),
    semester: str | None = Query(None),
):
    q = db.query(FactBehaviorEngagement)
    if student_id:
        q = q.filter(FactBehaviorEngagement.student_id == student_id)
    if academic_year:
        q = q.filter(FactBehaviorEngagement.academic_year == academic_year)
    if semester:
        q = q.filter(FactBehaviorEngagement.semester == semester)
    total = q.count()
    items = (
        q.order_by(FactBehaviorEngagement.behavior_id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": items, "meta": PageMeta(page=page, limit=limit, total=total), "message": "OK"}


@router.get("/{behavior_id}", response_model=APIResponse[BehaviorOut])
def get_behavior(behavior_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(FactBehaviorEngagement, behavior_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Behavior record not found")
    return {"success": True, "data": obj, "message": "OK"}


@router.post("", response_model=APIResponse[BehaviorOut], status_code=201)
def create_behavior(payload: BehaviorCreate, db: Annotated[Session, Depends(get_db)]):
    exists = (
        db.query(FactBehaviorEngagement)
        .filter(
            FactBehaviorEngagement.student_id == payload.student_id,
            FactBehaviorEngagement.academic_year == payload.academic_year,
            FactBehaviorEngagement.semester == payload.semester,
        )
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Behavior record already exists for this student/year/semester")
    obj = FactBehaviorEngagement(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Created"}


@router.put("/{behavior_id}", response_model=APIResponse[BehaviorOut])
def update_behavior(
    behavior_id: int,
    payload: BehaviorUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    obj = db.get(FactBehaviorEngagement, behavior_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Behavior record not found")

    updates = payload.model_dump(exclude_unset=True)

    # student_id is not editable via this endpoint.
    new_year = updates.get("academic_year", obj.academic_year)
    new_sem = updates.get("semester", obj.semester)
    if (new_year != obj.academic_year) or (new_sem != obj.semester):
        conflict = (
            db.query(FactBehaviorEngagement)
            .filter(
                FactBehaviorEngagement.student_id == obj.student_id,
                FactBehaviorEngagement.academic_year == new_year,
                FactBehaviorEngagement.semester == new_sem,
                FactBehaviorEngagement.behavior_id != behavior_id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(status_code=409, detail="Unique constraint conflict for student/year/semester")

    for k, v in updates.items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Updated"}


@router.delete("/{behavior_id}", response_model=APIResponse[dict])
def delete_behavior(behavior_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(FactBehaviorEngagement, behavior_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Behavior record not found")
    db.delete(obj)
    db.commit()
    return {"success": True, "data": {"deleted": True}, "message": "Deleted"}
