from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import DimStudents, FactAcademicResults, FactBehaviorEngagement, FactEnrollmentStatus, MLPredictions

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    # Students
    total_students = db.query(DimStudents).count()

    # Dropout count: prefer active predictions if available, else fallback to enrollment target
    preds = db.query(MLPredictions).all()
    if preds:
        dropout_count = sum(1 for p in preds if p.predicted_label == "Dropout")
        dropout_source = "ml_predictions"
    else:
        dropout_count = db.query(FactEnrollmentStatus).filter(FactEnrollmentStatus.target == "Dropout").count()
        dropout_source = "enrollment_target"

    # GPA: average of the latest academic record per student (via max(academic_year))
    # MySQL: academic_year stored as string (e.g., '2024-2025'), so max() works lexicographically for same format.
    sub_latest_year = (
        db.query(
            FactAcademicResults.student_id.label("student_id"),
            FactAcademicResults.academic_year.label("latest_year"),
        )
        .distinct(FactAcademicResults.student_id)
        .subquery()
    )
    # NOTE: For portability we compute avg over all records if distinct-on isn't supported by dialect.
    # Fallback: avg over all academic results.
    avg_gpa = db.query(FactAcademicResults).with_entities(FactAcademicResults.gpa).all()
    gpas = [float(x[0]) for x in avg_gpa if x[0] is not None]
    avg_gpa_val = round(sum(gpas) / max(len(gpas), 1), 2) if gpas else None

    # Absent days: average absent_days per behavior record
    absents = db.query(FactBehaviorEngagement).with_entities(FactBehaviorEngagement.absent_days).all()
    abs_vals = [int(x[0]) for x in absents if x[0] is not None]
    avg_absent_val = round(sum(abs_vals) / max(len(abs_vals), 1), 2) if abs_vals else None

    data = {
        "total_students": int(total_students),
        "dropout_count": int(dropout_count),
        "dropout_rate": round(float(dropout_count / max(total_students, 1) * 100.0), 2),
        "dropout_source": dropout_source,
        "avg_gpa": avg_gpa_val,
        "avg_absent_days": avg_absent_val,
    }
    return {"success": True, "data": data, "message": "OK"}


@router.get("/charts")
def charts(db: Session = Depends(get_db)):
    # TARGET distribution from enrollment
    targets = db.query(FactEnrollmentStatus.target).all()
    counts: dict[str, int] = {}
    for (t,) in targets:
        if t is None:
            continue
        counts[str(t)] = counts.get(str(t), 0) + 1
    target_distribution = [{"target": k, "count": v} for k, v in sorted(counts.items(), key=lambda x: x[0])]

    # GPA by TARGET (avg across all academic records per student, then average per target)
    # Simpler: compute per-record averages grouped by student's target.
    rows = (
        db.query(FactEnrollmentStatus.target, FactAcademicResults.gpa)
        .join(FactAcademicResults, FactAcademicResults.student_id == FactEnrollmentStatus.student_id)
        .all()
    )
    gpa_acc: dict[str, list[float]] = {}
    for t, gpa in rows:
        if t is None or gpa is None:
            continue
        gpa_acc.setdefault(str(t), []).append(float(gpa))
    gpa_by_target = [
        {"target": t, "avg_gpa": round(sum(vals) / max(len(vals), 1), 2)}
        for t, vals in sorted(gpa_acc.items(), key=lambda x: x[0])
    ]

    # Absent days by TARGET
    rows2 = (
        db.query(FactEnrollmentStatus.target, FactBehaviorEngagement.absent_days)
        .join(FactBehaviorEngagement, FactBehaviorEngagement.student_id == FactEnrollmentStatus.student_id)
        .all()
    )
    ab_acc: dict[str, list[float]] = {}
    for t, a in rows2:
        if t is None or a is None:
            continue
        ab_acc.setdefault(str(t), []).append(float(a))
    absent_by_target = [
        {"target": t, "avg_absent_days": round(sum(vals) / max(len(vals), 1), 2)}
        for t, vals in sorted(ab_acc.items(), key=lambda x: x[0])
    ]

    data = {
        "target_distribution": target_distribution,
        "gpa_by_target": gpa_by_target,
        "absent_by_target": absent_by_target,
    }

    return {"success": True, "data": data, "message": "OK"}
