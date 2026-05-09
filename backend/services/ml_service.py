from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from imblearn.over_sampling import SMOTE
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder
from sqlalchemy.orm import Session

from models import (
    DimFamilyBackground,
    DimStudents,
    FactAcademicResults,
    FactBehaviorEngagement,
    FactEnrollmentStatus,
    MLModels,
    MLPredictions,
)


@dataclass
class TrainedModelResult:
    model_name: str
    model_id: int
    file_path: str
    f1_score: float
    auc_roc: float
    accuracy: float
    confusion_matrix: list[list[int]]
    smote_applied: bool


def _models_dir() -> Path:
    # docker-compose mounts /app/models; local run uses backend/models folder.
    return Path(os.getenv("MODEL_DIR", "models")).resolve()


# Shared list of numeric feature candidates used across train / predict / simulate.
_NUMERIC_CANDIDATES = [
    "enrollment_age",
    "gender",
    "ethnicity_code",
    "is_orphan",
    "father_occupation_code",
    "father_age",
    "mother_occupation_code",
    "mother_age",
    "previous_retained",
    "score_math",
    "score_literature",
    "score_english",
    "gpa",
    "failed_subjects_count",
    "critical_failed_count",
    "academic_rank_code",
    "academic_honor_code",
    "absent_days",
    "conduct_rank_code",
    "total_assignments",
    "total_time_online",
    "engagement_trend",
]


def _prepare_features(df: pd.DataFrame, bundle: dict) -> tuple[np.ndarray, pd.DataFrame]:
    """Prepare feature matrix from a joined DataFrame, aligned to the model's expected columns.

    Returns (X_encoded, X_dataframe_aligned).

    This handles backward-compatibility: if the model was trained with columns that
    no longer exist in the current _join_dataset output (or vice-versa), we add
    missing columns filled with 0 and drop extra columns so the preprocessor
    always receives exactly the columns it was fitted on.
    """
    preprocessor = bundle["preprocessor"]
    expected_cols: list[str] | None = bundle.get("feature_columns")

    # Fallback for older .pkl files that don't store feature_columns:
    # extract from the preprocessor's transformers
    if expected_cols is None:
        try:
            cat_cols = list(preprocessor.transformers_[0][2])
            num_cols = list(preprocessor.transformers_[1][2])
            expected_cols = cat_cols + num_cols
        except Exception:
            expected_cols = None

    # Create a deep copy to avoid mutating the caller's DataFrame
    X = df.drop(columns=["target", "student_id"], errors="ignore").copy()

    # Data hygiene: coerce numeric columns to proper dtype
    # IMPORTANT: only coerce columns that should be numeric, leave categorical strings alone
    for c in _NUMERIC_CANDIDATES:
        if c in X.columns:
            X[c] = pd.to_numeric(X[c], errors="coerce")

    # Fill NaN for numeric columns only — preserve string columns as-is
    # (fillna(0) on string columns would turn NaN into integer 0, breaking OneHotEncoder)
    for c in X.columns:
        if pd.api.types.is_numeric_dtype(X[c]):
            X[c] = X[c].fillna(0)
        else:
            X[c] = X[c].fillna("")

    # Align columns to what the preprocessor expects
    if expected_cols is not None:
        # Add missing columns
        for col in expected_cols:
            if col not in X.columns:
                # Determine if it should be string or numeric
                if col in {"distance_to_school", "academic_year", "class_id", "semester"}:
                    X[col] = ""
                else:
                    X[col] = 0
        # Keep only expected columns, in the exact order
        X = X[expected_cols]

    X_enc = preprocessor.transform(X)
    return X_enc, X


def _join_dataset(db: Session) -> pd.DataFrame:
    """Join 5 bảng và aggregate thành 1 row per student cho ML.

    Thay vì join trực tiếp (tạo cartesian product N academic × M behavior),
    ta aggregate academic và behavior theo student_id rồi merge lại.
    Sử dụng dữ liệu năm học gần nhất (latest) cho academic,
    và trung bình/max cho behavior — phản ánh tình trạng tổng thể của học sinh.
    """

    # 1. Students + Family + Enrollment (1-1 relationships)
    q_base = (
        db.query(
            DimStudents.student_id.label("student_id"),
            DimStudents.enrollment_age.label("enrollment_age"),
            DimStudents.gender.label("gender"),
            DimStudents.ethnicity_code.label("ethnicity_code"),
            DimStudents.distance_to_school.label("distance_to_school"),
            DimStudents.is_orphan.label("is_orphan"),
            DimFamilyBackground.father_occupation_code.label("father_occupation_code"),
            DimFamilyBackground.father_age.label("father_age"),
            DimFamilyBackground.mother_occupation_code.label("mother_occupation_code"),
            DimFamilyBackground.mother_age.label("mother_age"),
            FactEnrollmentStatus.previous_retained.label("previous_retained"),
            FactEnrollmentStatus.target.label("target"),
        )
        .join(DimFamilyBackground, DimFamilyBackground.student_id == DimStudents.student_id, isouter=True)
        .join(FactEnrollmentStatus, FactEnrollmentStatus.student_id == DimStudents.student_id)
    )

    base_rows = q_base.all()
    df_base = pd.DataFrame(base_rows)
    if df_base.empty:
        return df_base

    # 2. Academic: aggregate per student — use latest year's record
    q_acad = db.query(
        FactAcademicResults.student_id.label("student_id"),
        FactAcademicResults.academic_year.label("academic_year"),
        FactAcademicResults.score_math.label("score_math"),
        FactAcademicResults.score_literature.label("score_literature"),
        FactAcademicResults.score_english.label("score_english"),
        FactAcademicResults.gpa.label("gpa"),
        FactAcademicResults.failed_subjects_count.label("failed_subjects_count"),
        FactAcademicResults.critical_failed_count.label("critical_failed_count"),
        FactAcademicResults.academic_rank_code.label("academic_rank_code"),
    )
    acad_rows = q_acad.all()
    df_acad = pd.DataFrame(acad_rows)

    if not df_acad.empty:
        # Keep only the latest academic year per student
        df_acad["academic_year"] = df_acad["academic_year"].astype(str)
        df_acad = df_acad.sort_values("academic_year", ascending=False)
        df_acad = df_acad.drop_duplicates(subset=["student_id"], keep="first")
        df_acad = df_acad.drop(columns=["academic_year"])
    else:
        df_acad = pd.DataFrame(columns=["student_id"])

    # 3. Behavior: aggregate per student — use mean absent_days, min engagement_trend (worst),
    #    mean total_assignments, mean total_time_online, latest conduct_rank_code
    q_behav = db.query(
        FactBehaviorEngagement.student_id.label("student_id"),
        FactBehaviorEngagement.academic_year.label("academic_year"),
        FactBehaviorEngagement.semester.label("semester"),
        FactBehaviorEngagement.absent_days.label("absent_days"),
        FactBehaviorEngagement.conduct_rank_code.label("conduct_rank_code"),
        FactBehaviorEngagement.total_assignments.label("total_assignments"),
        FactBehaviorEngagement.total_time_online.label("total_time_online"),
        FactBehaviorEngagement.engagement_trend.label("engagement_trend"),
    )
    behav_rows = q_behav.all()
    df_behav = pd.DataFrame(behav_rows)

    if not df_behav.empty:
        # Convert to numeric
        for c in ["absent_days", "conduct_rank_code", "total_assignments", "total_time_online", "engagement_trend"]:
            if c in df_behav.columns:
                df_behav[c] = pd.to_numeric(df_behav[c], errors="coerce")

        # Aggregate: mean for most, min for engagement_trend (captures worst trend)
        df_behav_agg = df_behav.groupby("student_id", as_index=False).agg(
            absent_days=("absent_days", "mean"),
            conduct_rank_code=("conduct_rank_code", "min"),
            total_assignments=("total_assignments", "mean"),
            total_time_online=("total_time_online", "mean"),
            engagement_trend=("engagement_trend", "min"),
        )
    else:
        df_behav_agg = pd.DataFrame(columns=["student_id"])

    # 4. Merge all
    df = df_base.merge(df_acad, on="student_id", how="left")
    df = df.merge(df_behav_agg, on="student_id", how="left")

    # Ensure target is string
    df["target"] = df["target"].astype(str)

    return df


def train_models(
    db: Session,
    *,
    test_size: float = 0.2,
    random_state: int = 42,
    apply_smote: bool = True,
) -> list[TrainedModelResult]:
    """Join 5 bảng → encode (OneHot) → SMOTE → train RF/XGBoost/LR → lưu .pkl + insert ml_models."""

    df = _join_dataset(db)
    if df.empty:
        raise ValueError("No data to train. Generate sample data first.")

    if len(df) < 50:
        raise ValueError(f"Need at least 50 students to train (currently have {len(df)}). Generate more data.")

    y = df["target"].copy()
    # `student_id` is an identifier, not a feature. `previous_retained` is included as a feature.
    X = df.drop(columns=["target", "student_id"], errors="ignore")

    # --- Data hygiene for sklearn / imblearn ---
    # SQLAlchemy joins can yield object dtype columns for numeric fields when NULLs exist.
    # SMOTE (and scipy sparse) can't handle object dtype.
    for c in _NUMERIC_CANDIDATES:
        if c in X.columns:
            X[c] = pd.to_numeric(X[c], errors="coerce")

    # Fill NaN: numeric with 0, string/categorical with ""
    for c in X.columns:
        if pd.api.types.is_numeric_dtype(X[c]):
            X[c] = X[c].fillna(0)
        else:
            X[c] = X[c].fillna("")

    # Split features by dtype — after aggregation, only distance_to_school is categorical
    categorical_cols = [
        c
        for c in X.columns
        if X[c].dtype == object or c in {"distance_to_school"}
    ]
    numerical_cols = [c for c in X.columns if c not in categorical_cols]

    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), categorical_cols),
            ("num", "passthrough", numerical_cols),
        ]
    )

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=test_size,
        random_state=random_state,
        stratify=y if y.nunique() > 1 else None,
    )

    # SMOTE in imblearn expects numeric labels for some versions.
    label_to_int = {lbl: i for i, lbl in enumerate(sorted(y.unique().tolist()))}
    int_to_label = {i: lbl for lbl, i in label_to_int.items()}
    y_train_int = y_train.map(label_to_int)
    y_test_int = y_test.map(label_to_int)

    # Apply SMOTE after encoding -> need numpy arrays.
    X_train_enc = preprocessor.fit_transform(X_train)
    X_test_enc = preprocessor.transform(X_test)

    if apply_smote:
        smote = SMOTE(random_state=random_state)
        X_train_final, y_train_final = smote.fit_resample(X_train_enc, y_train_int)
    else:
        X_train_final, y_train_final = X_train_enc, y_train_int

    models_to_train: list[tuple[str, Any]] = [
        ("RandomForest", RandomForestClassifier(n_estimators=300, random_state=random_state)),
        (
            "LogisticRegression",
            LogisticRegression(max_iter=2000, n_jobs=-1),
        ),
    ]

    # XGBoost optional import
    try:
        from xgboost import XGBClassifier  # type: ignore

        models_to_train.append(
            (
                "XGBoost",
                XGBClassifier(
                    n_estimators=500,
                    max_depth=6,
                    learning_rate=0.05,
                    subsample=0.9,
                    colsample_bytree=0.9,
                    objective="multi:softprob",
                    eval_metric="mlogloss",
                    random_state=random_state,
                ),
            )
        )
    except Exception:
        # not installed or incompatible
        pass

    out_dir = _models_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[TrainedModelResult] = []

    classes = sorted(y.unique().tolist())

    for model_name, clf in models_to_train:
        clf.fit(X_train_final, y_train_final)

        y_pred_int = clf.predict(X_test_enc)
        # Decode for reporting
        y_pred = pd.Series(y_pred_int).map(int_to_label)
        acc = float(accuracy_score(y_test, y_pred))
        f1 = float(f1_score(y_test, y_pred, average="macro"))

        # AUC-ROC for multi-class: one-vs-rest
        try:
            y_proba = clf.predict_proba(X_test_enc)
            auc = float(roc_auc_score(y_test_int, y_proba, multi_class="ovr"))
        except Exception:
            auc = 0.0

        cm = confusion_matrix(y_test, y_pred, labels=classes).tolist()

        # Save pipeline bundle: preprocessor + estimator + class order + feature columns
        bundle = {
            "preprocessor": preprocessor,
            "estimator": clf,
            "classes": classes,
            "label_to_int": label_to_int,
            "feature_columns": list(X.columns),
        }
        filename = f"{model_name}.pkl"
        file_path = str(out_dir / filename)
        joblib.dump(bundle, file_path)

        # Persist to DB
        db_model = MLModels(
            model_name=model_name,
            file_path=file_path,
            f1_score=f1,
            auc_roc=auc,
            accuracy=acc,
            confusion_matrix={"labels": classes, "matrix": cm},
            is_active=0,
            smote_applied=1 if apply_smote else 0,
            trained_at=datetime.utcnow(),
        )
        db.add(db_model)
        db.commit()
        db.refresh(db_model)

        results.append(
            TrainedModelResult(
                model_name=model_name,
                model_id=db_model.model_id,
                file_path=file_path,
                f1_score=f1,
                auc_roc=auc,
                accuracy=acc,
                confusion_matrix=cm,
                smote_applied=apply_smote,
            )
        )

    return results


def predict_all(db: Session, model_id: int) -> dict[str, Any]:
    """Load .pkl → predict toàn bộ dataset → upsert ml_predictions + set active model."""

    model_row = db.get(MLModels, model_id)
    if not model_row:
        raise ValueError("Model not found")

    bundle = joblib.load(model_row.file_path)
    preprocessor = bundle["preprocessor"]
    estimator = bundle["estimator"]
    classes: list[str] = bundle["classes"]

    df = _join_dataset(db)
    if df.empty:
        raise ValueError("No data to predict")

    student_ids = df["student_id"].astype(str).tolist()

    X_enc, _ = _prepare_features(df, bundle)

    proba = estimator.predict_proba(X_enc)
    pred_idx = np.argmax(proba, axis=1)
    predicted = [classes[i] for i in pred_idx]

    # Mark active model
    db.query(MLModels).update({MLModels.is_active: 0})
    model_row.is_active = 1
    db.commit()

    # Since _join_dataset now returns 1 row per student, upsert directly
    upserted = 0
    now = datetime.utcnow()

    # Build probability column mapping
    class_to_idx = {c.lower(): i for i, c in enumerate(classes)}
    dropout_idx = class_to_idx.get("dropout", 0)
    enrolled_idx = class_to_idx.get("enrolled", 1)
    graduate_idx = class_to_idx.get("graduate", 2)

    for i, sid in enumerate(student_ids):
        existing = (
            db.query(MLPredictions)
            .filter(MLPredictions.student_id == sid)
            .one_or_none()
        )
        payload = {
            "model_id": model_id,
            "prob_dropout": float(proba[i, dropout_idx]) if dropout_idx < proba.shape[1] else 0.0,
            "prob_enrolled": float(proba[i, enrolled_idx]) if enrolled_idx < proba.shape[1] else 0.0,
            "prob_graduate": float(proba[i, graduate_idx]) if graduate_idx < proba.shape[1] else 0.0,
            "predicted_label": predicted[i],
            "top_features": None,
            "predicted_at": now,
        }
        if existing:
            for k, v in payload.items():
                setattr(existing, k, v)
        else:
            db.add(MLPredictions(student_id=sid, **payload))
        upserted += 1

    db.commit()

    return {"model_id": model_id, "predicted": upserted}


def get_shap_values(db: Session, student_id: str) -> dict[str, Any]:
    """SHAP explanation cho 1 học sinh, dựa trên active model."""

    active = db.query(MLModels).filter(MLModels.is_active == 1).first()
    if not active:
        raise ValueError("No active model")

    bundle = joblib.load(active.file_path)
    preprocessor = bundle["preprocessor"]
    estimator = bundle["estimator"]
    classes: list[str] = bundle["classes"]

    df = _join_dataset(db)
    df_student = df[df["student_id"].astype(str) == str(student_id)].copy()
    if df_student.empty:
        raise ValueError("Student not found in dataset")

    X_enc, X_aligned = _prepare_features(df_student, bundle)

    # Build feature names for interpretability
    cat_cols = [c for c in X_aligned.columns if X_aligned[c].dtype == object or c in {"distance_to_school"}]
    num_cols = [c for c in X_aligned.columns if c not in cat_cols]
    try:
        cat_encoder = preprocessor.named_transformers_["cat"]
        cat_feature_names = list(cat_encoder.get_feature_names_out(cat_cols))
    except Exception:
        cat_feature_names = [f"cat_{i}" for i in range(X_enc.shape[1] - len(num_cols))]
    feature_names = cat_feature_names + num_cols

    # SHAP: for tree models use TreeExplainer; otherwise fallback to KernelExplainer
    try:
        explainer = shap.TreeExplainer(estimator)
        shap_values = explainer.shap_values(X_enc)
    except Exception:
        # KernelExplainer needs a background dataset; use a small sample
        X_all_enc, _ = _prepare_features(df, bundle)
        background = shap.sample(X_all_enc, min(50, X_all_enc.shape[0]))
        explainer = shap.KernelExplainer(estimator.predict_proba, background)
        shap_values = explainer.shap_values(X_enc, nsamples=150)

    # Choose class = Dropout if exists else class 0.
    target_class_idx = classes.index("Dropout") if "Dropout" in classes else 0

    # shap_values can be list[n_classes] arrays or array
    if isinstance(shap_values, list):
        sv = shap_values[target_class_idx]
    else:
        sv = shap_values

    # sv shape: (n_samples, n_features)
    contrib = np.abs(np.array(sv)[0])
    top_idx = contrib.argsort()[-3:][::-1].tolist()
    top = [
        {
            "feature_index": int(i),
            "feature_name": feature_names[i] if i < len(feature_names) else f"feature_{i}",
            "abs_shap": round(float(contrib[i]), 4),
        }
        for i in top_idx
    ]

    pred = db.query(MLPredictions).filter(MLPredictions.student_id == str(student_id)).one_or_none()
    if pred:
        pred.top_features = top
        db.commit()

    return {
        "student_id": str(student_id),
        "model_id": active.model_id,
        "class_explained": classes[target_class_idx],
        "top_features": top,
    }
