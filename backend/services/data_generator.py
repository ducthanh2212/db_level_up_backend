from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass
from typing import Any

import numpy as np
from faker import Faker

from models import (
    DimFamilyBackground,
    DimStudents,
    FactAcademicResults,
    FactBehaviorEngagement,
    FactEnrollmentStatus,
)


@dataclass
class GeneratedData:
    students: list[DimStudents]
    family: list[DimFamilyBackground]
    academic: list[FactAcademicResults]
    behavior: list[FactBehaviorEngagement]
    enrollment: list[FactEnrollmentStatus]


_TARGETS = ["Enrolled", "Graduate", "Dropout"]
_TARGET_WEIGHTS_DEFAULT = {"Dropout": 0.15, "Enrolled": 0.50, "Graduate": 0.35}

_ACADEMIC_YEARS = ["2022-2023", "2023-2024", "2024-2025"]
_SEMESTERS = ["HK1", "HK2"]

_DISTANCE_VALUES = ["Gần", "Xa", "Rất xa"]


def _choice_weighted(rng: random.Random, items: list[str], weights: list[float]) -> str:
    return rng.choices(items, weights=weights, k=1)[0]


def _clip(x: float, lo: float, hi: float) -> float:
    return float(max(lo, min(hi, x)))


def _rank_from_gpa(gpa: float) -> int:
    # As per rule: XS>=8.5, Gioi>=7.0, TB>=5.0, Yeu<5.0
    if gpa >= 8.5:
        return 4
    if gpa >= 7.0:
        return 3
    if gpa >= 5.0:
        return 2
    return 1


def _honor_from_gpa(gpa: float) -> int:
    # 2=XS, 1=Gioi, 0=Khong
    if gpa >= 8.5:
        return 2
    if gpa >= 7.0:
        return 1
    return 0


def _gpa_by_target(rng: random.Random, target: str) -> float:
    # BA Appendix rules
    if target == "Dropout":
        gpa = rng.gauss(5.4, 0.7)  # left-skew-ish around 4.0-6.5
        return _clip(gpa, 4.0, 6.5)
    if target == "Graduate":
        gpa = rng.gauss(8.3, 0.6)
        return _clip(gpa, 7.0, 9.5)
    # Enrolled
    gpa = rng.gauss(6.9, 0.8)
    return _clip(gpa, 5.5, 8.5)


def _absent_by_target(rng: random.Random, target: str) -> int:
    if target == "Dropout":
        return int(_clip(rng.gauss(25, 8), 15, 45))
    return int(_clip(rng.gauss(4, 3), 0, 10))


def _engagement_by_target(rng: random.Random, target: str) -> float:
    # [-1, 1]
    if target == "Dropout":
        return round(_clip(rng.uniform(-1.0, -0.2), -1.0, 1.0), 2)
    if target == "Graduate":
        return round(_clip(rng.uniform(0.3, 1.0), -1.0, 1.0), 2)
    return round(_clip(rng.uniform(-0.1, 0.6), -1.0, 1.0), 2)


def _critical_failed_by_target(rng: random.Random, target: str, gpa: float) -> tuple[int, int]:
    # (failed_subjects_count, critical_failed_count)
    if target == "Graduate":
        return 0, 0

    # baseline based on GPA
    # lower GPA -> more fails
    if gpa < 5.0:
        failed = rng.randint(2, 5)
    elif gpa < 6.0:
        failed = rng.randint(1, 3)
    else:
        failed = rng.randint(0, 2)

    if target == "Dropout":
        critical = 1 if rng.random() < 0.55 else 0
    else:
        critical = 1 if rng.random() < 0.10 else 0

    critical = min(critical, failed)
    return int(failed), int(critical)


def _distance_is_orphan_prevretained(rng: random.Random, target: str) -> tuple[str, int, int]:
    # (distance_to_school, is_orphan, previous_retained)
    if target == "Dropout":
        distance = _choice_weighted(rng, _DISTANCE_VALUES, [0.2, 0.45, 0.35])
        is_orphan = 1 if rng.random() < 0.12 else 0
        prev_retained = 1 if rng.random() < 0.40 else 0
    elif target == "Graduate":
        distance = _choice_weighted(rng, _DISTANCE_VALUES, [0.55, 0.35, 0.10])
        is_orphan = 1 if rng.random() < 0.03 else 0
        prev_retained = 1 if rng.random() < 0.02 else 0
    else:
        distance = _choice_weighted(rng, _DISTANCE_VALUES, [0.45, 0.40, 0.15])
        is_orphan = 1 if rng.random() < 0.05 else 0
        prev_retained = 1 if rng.random() < 0.08 else 0

    return distance, is_orphan, prev_retained


def generate_sample_data(
    *,
    n_students: int = 500,
    target_weights: dict[str, float] | None = None,
    seed: int = 42,
) -> GeneratedData:
    """Generate 500 students with realistic correlations (F-013 appendix).

    Output are ORM objects, ready for bulk_save_objects into DB.
    """

    weights = target_weights or _TARGET_WEIGHTS_DEFAULT

    # Normalize weights
    total = sum(weights.values())
    w_dropout = weights.get("Dropout", 0.0) / total
    w_enrolled = weights.get("Enrolled", 0.0) / total
    w_graduate = weights.get("Graduate", 0.0) / total

    rng = random.Random(seed)
    np.random.seed(seed)

    fake = Faker("vi_VN")
    Faker.seed(seed)

    students: list[DimStudents] = []
    family: list[DimFamilyBackground] = []
    academic: list[FactAcademicResults] = []
    behavior: list[FactBehaviorEngagement] = []
    enrollment: list[FactEnrollmentStatus] = []

    # Precompute target list with exact counts (approx) for stability
    n_dropout = int(round(n_students * w_dropout))
    n_graduate = int(round(n_students * w_graduate))
    n_enrolled = n_students - n_dropout - n_graduate

    targets = (["Dropout"] * n_dropout) + (["Graduate"] * n_graduate) + (["Enrolled"] * n_enrolled)
    rng.shuffle(targets)

    for i in range(n_students):
        student_id = f"HS{seed:02d}{i+1:04d}"
        target = targets[i]

        # --- student dims
        dob = fake.date_of_birth(minimum_age=15, maximum_age=18)
        enrollment_age = int(_clip(rng.gauss(15.8, 0.8), 14, 19))
        gender = 1 if rng.random() < 0.48 else 0
        ethnicity_code = 1 if rng.random() < 0.88 else 2

        distance, is_orphan, previous_retained = _distance_is_orphan_prevretained(rng, target)

        s = DimStudents(
            student_id=student_id,
            full_name=fake.name(),
            date_of_birth=dob,
            enrollment_age=enrollment_age,
            gender=gender,
            ethnicity_code=ethnicity_code,
            distance_to_school=distance,
            is_orphan=is_orphan,
        )
        students.append(s)

        # --- family 1-1
        # Occupation codes seeded in init.sql are 101..109; use that range.
        fam = DimFamilyBackground(
            student_id=student_id,
            father_occupation_code=int(rng.choice(list(range(0, 9)))),
            father_age=int(_clip(rng.gauss(44, 6), 28, 65)),
            mother_occupation_code=int(rng.choice(list(range(0, 9)))),
            mother_age=int(_clip(rng.gauss(41, 6), 26, 60)),
        )
        family.append(fam)

        # --- enrollment status (target + consistency)
        if target == "Dropout":
            original_status = "Thôi học"
            dropout_reason = rng.choice(
                [
                    "Khó khăn tài chính",
                    "Gia đình chuyển nơi ở",
                    "Học lực yếu kéo dài",
                    "Đi làm sớm",
                    "Sức khỏe",
                ]
            )
            promotion_result = rng.choice(["Không lên lớp", "Dừng học giữa kỳ", "Chưa xét"]) 
        elif target == "Graduate":
            original_status = "Tốt nghiệp"
            dropout_reason = None
            promotion_result = "Hoàn thành"
        else:
            original_status = "Đang học"
            dropout_reason = None
            promotion_result = rng.choice(["Lên lớp", "Chưa xét"])

        enrollment.append(
            FactEnrollmentStatus(
                student_id=student_id,
                original_status=original_status,
                dropout_reason=dropout_reason,
                promotion_result=promotion_result,
                previous_retained=previous_retained,
                target=target,
            )
        )

        # --- annual academic results (3 years)
        # keep per-student year trend: dropout tends to decline; graduate tends to improve
        base_gpa = _gpa_by_target(rng, target)

        for yi, year in enumerate(_ACADEMIC_YEARS):
            # simulate trend
            if target == "Dropout":
                gpa = _clip(base_gpa - 0.3 * yi + rng.gauss(0, 0.25), 4.0, 9.5)
            elif target == "Graduate":
                gpa = _clip(base_gpa + 0.2 * yi + rng.gauss(0, 0.2), 4.0, 9.5)
            else:
                gpa = _clip(base_gpa + rng.gauss(0, 0.25), 4.0, 9.5)

            # derive subject scores around GPA
            score_math = _clip(gpa + rng.gauss(0.0, 0.7), 0.0, 10.0)
            score_lit = _clip(gpa + rng.gauss(0.0, 0.6), 0.0, 10.0)
            score_eng = _clip(gpa + rng.gauss(0.0, 0.8), 0.0, 10.0)

            failed, critical = _critical_failed_by_target(rng, target, gpa)
            rank_code = _rank_from_gpa(gpa)
            honor_code = _honor_from_gpa(gpa)

            class_id = f"{10+yi}{rng.choice(['A', 'B', 'C'])}{rng.randint(1, 6)}"
            academic.append(
                FactAcademicResults(
                    student_id=student_id,
                    academic_year=year,
                    class_id=class_id,
                    score_math=round(score_math, 2),
                    score_literature=round(score_lit, 2),
                    score_english=round(score_eng, 2),
                    gpa=round(gpa, 2),
                    failed_subjects_count=failed,
                    critical_failed_count=critical,
                    academic_rank_code=rank_code,
                    academic_honor_code=honor_code,
                )
            )

            # --- behavior per semester (HK1+HK2)
            for sem in _SEMESTERS:
                absent = _absent_by_target(rng, target)
                engagement = _engagement_by_target(rng, target)

                # more assignments/time for graduate, least for dropout.
                if target == "Graduate":
                    total_assignments = _clip(rng.gauss(55, 10), 25, 80)
                    total_time = _clip(rng.gauss(9000, 2500), 2000, 14000)
                    conduct = rng.choice([4, 4, 3])
                elif target == "Dropout":
                    total_assignments = _clip(rng.gauss(18, 10), 0, 55)
                    total_time = _clip(rng.gauss(1800, 1200), 0, 7000)
                    conduct = rng.choice([1, 2, 2, 3])
                else:
                    total_assignments = _clip(rng.gauss(38, 12), 10, 70)
                    total_time = _clip(rng.gauss(5500, 2000), 800, 11000)
                    conduct = rng.choice([3, 3, 4, 2])

                behavior.append(
                    FactBehaviorEngagement(
                        student_id=student_id,
                        semester=sem,
                        academic_year=year,
                        absent_days=absent,
                        conduct_rank_code=int(conduct),
                        total_assignments=round(float(total_assignments), 2),
                        total_time_online=round(float(total_time), 2),
                        engagement_trend=round(float(engagement), 2),
                    )
                )

    return GeneratedData(
        students=students,
        family=family,
        academic=academic,
        behavior=behavior,
        enrollment=enrollment,
    )


def describe_distribution(data: GeneratedData) -> dict[str, Any]:
    """Small helper: compute basic distribution to validate correlations."""

    targets = [e.target for e in data.enrollment]
    total = len(targets)

    counts = {t: targets.count(t) for t in _TARGETS}

    # GPA and absent summary by target
    gpa_by_target: dict[str, list[float]] = {t: [] for t in _TARGETS}
    absent_by_target: dict[str, list[int]] = {t: [] for t in _TARGETS}
    engagement_by_target: dict[str, list[float]] = {t: [] for t in _TARGETS}

    # Map targets by student_id
    tmap = {e.student_id: e.target for e in data.enrollment}

    for a in data.academic:
        gpa_by_target[tmap[a.student_id]].append(float(a.gpa or 0))

    for b in data.behavior:
        absent_by_target[tmap[b.student_id]].append(int(b.absent_days or 0))
        engagement_by_target[tmap[b.student_id]].append(float(b.engagement_trend or 0))

    def _avg(xs: list[float | int]) -> float:
        return float(sum(xs) / max(len(xs), 1))

    return {
        "counts": counts,
        "rates": {k: round(v / max(total, 1) * 100.0, 2) for k, v in counts.items()},
        "gpa_avg": {k: round(_avg(v), 2) for k, v in gpa_by_target.items()},
        "absent_avg": {k: round(_avg(v), 2) for k, v in absent_by_target.items()},
        "engagement_avg": {k: round(_avg(v), 2) for k, v in engagement_by_target.items()},
    }
