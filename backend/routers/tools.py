from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import (
    DimFamilyBackground,
    DimStudents,
    FactAcademicResults,
    FactBehaviorEngagement,
    FactEnrollmentStatus,
)
from services.data_generator import describe_distribution, generate_sample_data

router = APIRouter(prefix="/tools", tags=["tools"])


TABLE_MAP: dict[str, Any] = {
    "dim_students": DimStudents,
    "dim_family": DimFamilyBackground,
    "fact_academic": FactAcademicResults,
    "fact_behavior": FactBehaviorEngagement,
    "fact_enrollment": FactEnrollmentStatus,
}


TABLE_TEMPLATE_HEADERS: dict[str, list[str]] = {
    "dim_students": [
        "student_id",
        "full_name",
        "date_of_birth",
        "enrollment_age",
        "gender",
        "ethnicity_code",
        "distance_to_school",
        "is_orphan",
    ],
    "dim_family": [
        "student_id",
        "father_occupation_code",
        "father_age",
        "mother_occupation_code",
        "mother_age",
    ],
    "fact_academic": [
        "student_id",
        "academic_year",
        "class_id",
        "score_math",
        "score_literature",
        "score_english",
        "gpa",
        "failed_subjects_count",
        "critical_failed_count",
        "academic_rank_code",
        "academic_honor_code",
    ],
    "fact_behavior": [
        "student_id",
        "academic_year",
        "semester",
        "absent_days",
        "conduct_rank_code",
        "total_assignments",
        "total_time_online",
        "engagement_trend",
    ],
    "fact_enrollment": [
        "student_id",
        "original_status",
        "dropout_reason",
        "promotion_result",
        "previous_retained",
        "target",
    ],
}


def _parse_csv(file_bytes: bytes) -> list[dict[str, str]]:
    # UTF-8 with optional BOM
    text = file_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV has no header")
    return [dict(row) for row in reader]


def _coerce_value(model_cls: Any, field: str, raw: str | None):
    if raw is None:
        return None
    raw = raw.strip()
    if raw == "":
        return None

    # simple coercion by column type name where possible
    col = model_cls.__table__.columns.get(field)
    if col is None:
        return raw

    t = col.type
    tname = t.__class__.__name__.lower()

    try:
        if "integer" in tname:
            return int(float(raw))
        if "decimal" in tname or "numeric" in tname:
            return float(raw)
        if "date" in tname and "time" not in tname:
            # Expect YYYY-MM-DD
            return raw
        return raw
    except Exception:
        return raw


class GenerateRequest(BaseModel):
    n_students: int = Field(500, ge=10, le=5000)
    seed: int = Field(42, ge=0, le=10_000_000)
    target_weights: dict[str, float] | None = None
    force_reset: bool = False


@router.post("/import/{table}")
async def import_csv(table: str, file: UploadFile, db: Session = Depends(get_db)):
    if table not in TABLE_MAP:
        raise HTTPException(status_code=400, detail="Unknown table")

    model_cls = TABLE_MAP[table]

    try:
        content = await file.read()
        rows = _parse_csv(content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid CSV: {e}")

    success = 0
    failed = 0
    errors: list[dict[str, Any]] = []

    for idx, row in enumerate(rows, start=2):  # CSV line number (header is 1)
        savepoint = db.begin_nested()  # SAVEPOINT per row
        try:
            payload: dict[str, Any] = {}
            for k, v in row.items():
                if k is None or k == "":
                    continue
                if k not in model_cls.__table__.columns:
                    continue
                payload[k] = _coerce_value(model_cls, k, v)

            obj = model_cls(**payload)
            db.add(obj)
            db.flush()  # validate FK/unique early
            savepoint.commit()
            success += 1
        except IntegrityError as e:
            savepoint.rollback()
            failed += 1
            errors.append({"row": idx, "reason": "INTEGRITY_ERROR", "detail": str(e.orig)})
        except Exception as e:
            savepoint.rollback()
            failed += 1
            errors.append({"row": idx, "reason": "VALIDATION_ERROR", "detail": str(e)})

    db.commit()

    return {
        "success": True,
        "data": {"table": table, "success": success, "failed": failed, "errors": errors[:50]},
        "message": "OK",
    }


@router.get("/import/template/{table}")
def import_template(table: str):
    if table not in TABLE_TEMPLATE_HEADERS:
        raise HTTPException(status_code=400, detail="Unknown table")

    headers = TABLE_TEMPLATE_HEADERS[table]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerow(["" for _ in headers])
    buf.seek(0)

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=template_{table}.csv"},
    )


@router.get("/export/{table}")
def export_csv(table: str, db: Session = Depends(get_db)):
    if table not in TABLE_MAP:
        raise HTTPException(status_code=400, detail="Unknown table")

    model_cls = TABLE_MAP[table]
    headers = TABLE_TEMPLATE_HEADERS.get(table)
    if not headers:
        # fallback: export all columns
        headers = [c.name for c in model_cls.__table__.columns]

    def _iter_csv():
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headers)
        yield out.getvalue()
        out.seek(0)
        out.truncate(0)

        for obj in db.query(model_cls).all():
            writer.writerow([getattr(obj, h, "") for h in headers])
            yield out.getvalue()
            out.seek(0)
            out.truncate(0)

    return StreamingResponse(
        _iter_csv(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={table}.csv"},
    )


@router.post("/generate")
def generate(payload: GenerateRequest, db: Session = Depends(get_db)):
    # Optional reset for demo/dev: delete existing mock data (safe order)
    if payload.force_reset:
        db.query(FactEnrollmentStatus).delete()
        db.query(FactBehaviorEngagement).delete()
        db.query(FactAcademicResults).delete()
        db.query(DimFamilyBackground).delete()
        db.query(DimStudents).delete()
        db.commit()

    data = generate_sample_data(
        n_students=payload.n_students,
        target_weights=payload.target_weights,
        seed=payload.seed,
    )

    # Avoid collisions when calling generate multiple times:
    # prefix student_id with seed so each run has unique ids.
    seed_prefix = f"S{payload.seed}-"
    for s in data.students:
        s.student_id = seed_prefix + str(s.student_id)
    for fam in data.family:
        fam.student_id = seed_prefix + str(fam.student_id)
    for a in data.academic:
        a.student_id = seed_prefix + str(a.student_id)
    for b in data.behavior:
        b.student_id = seed_prefix + str(b.student_id)
    for enr in data.enrollment:
        enr.student_id = seed_prefix + str(enr.student_id)

    # Insert in safe order (FK)
    try:
        db.bulk_save_objects(data.students)
        db.flush()
        db.bulk_save_objects(data.family)
        db.bulk_save_objects(data.academic)
        db.bulk_save_objects(data.behavior)
        db.bulk_save_objects(data.enrollment)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        # MySQL integrity errors are common when generating twice; surface details.
        raise HTTPException(
            status_code=409,
            detail=f"Insert conflict: {str(e.orig) if getattr(e, 'orig', None) else str(e)}",
        )

    summary = describe_distribution(data)
    return {
        "success": True,
        "data": {
            "inserted": {
                "students": len(data.students),
                "family": len(data.family),
                "academic": len(data.academic),
                "behavior": len(data.behavior),
                "enrollment": len(data.enrollment),
            },
            "summary": summary,
        },
        "message": "OK",
    }
