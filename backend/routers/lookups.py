from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from models import OccupationLookup


router = APIRouter(prefix="/lookups", tags=["lookups"])


@router.get("/occupations")
def occupations(
    db: Annotated[Session, Depends(get_db)],
    lang: str = Query("vi", pattern="^(vi|en)$"),
):
    rows = db.query(OccupationLookup).order_by(OccupationLookup.code.asc()).all()
    data = [
        {
            "code": int(r.code),
            "name": (r.name_vi if lang == "vi" else r.name_en) or r.name_vi or r.name_en or str(r.code),
            "name_vi": r.name_vi,
            "name_en": r.name_en,
            "socioeconomic_level": r.socioeconomic_level,
        }
        for r in rows
    ]
    return {"success": True, "data": data, "message": "OK"}
