from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import DimFamilyBackground
from schemas.common import APIResponse, PaginatedResponse, PageMeta
from schemas.family import FamilyCreate, FamilyOut, FamilyUpdate

router = APIRouter(prefix="/family", tags=["family"])


@router.get("", response_model=PaginatedResponse[FamilyOut])
def list_family(
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    student_id: str | None = Query(None),
):
    q = db.query(DimFamilyBackground)
    if student_id:
        q = q.filter(DimFamilyBackground.student_id == student_id)
    total = q.count()
    items = (
        q.order_by(DimFamilyBackground.family_id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": items, "meta": PageMeta(page=page, limit=limit, total=total), "message": "OK"}


@router.get("/{family_id}", response_model=APIResponse[FamilyOut])
def get_family(family_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(DimFamilyBackground, family_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Family record not found")
    return {"success": True, "data": obj, "message": "OK"}


@router.post("", response_model=APIResponse[FamilyOut], status_code=201)
def create_family(payload: FamilyCreate, db: Annotated[Session, Depends(get_db)]):
    # unique student_id
    exists = (
        db.query(DimFamilyBackground)
        .filter(DimFamilyBackground.student_id == payload.student_id)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Family record for student already exists")
    obj = DimFamilyBackground(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Created"}


@router.put("/{family_id}", response_model=APIResponse[FamilyOut])
def update_family(
    family_id: int,
    payload: FamilyUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    obj = db.get(DimFamilyBackground, family_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Family record not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return {"success": True, "data": obj, "message": "Updated"}


@router.delete("/{family_id}", response_model=APIResponse[dict])
def delete_family(family_id: int, db: Annotated[Session, Depends(get_db)]):
    obj = db.get(DimFamilyBackground, family_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Family record not found")
    db.delete(obj)
    db.commit()
    return {"success": True, "data": {"deleted": True}, "message": "Deleted"}
