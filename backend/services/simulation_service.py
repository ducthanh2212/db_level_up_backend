from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import joblib
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from models import MLModels
from services.ml_service import _join_dataset, _prepare_features  # reuse join + feature prep logic


@dataclass
class SimulationResult:
    before: dict[str, Any]
    after: dict[str, Any]
    delta: dict[str, Any]
    affected_students: int
    prob_metrics: dict[str, Any]


def _load_active_model(db: Session):
    active = db.query(MLModels).filter(MLModels.is_active == 1).first()
    if not active:
        raise ValueError("No active model")

    bundle = joblib.load(active.file_path)
    return active, bundle


def _apply_single_modification(df: pd.DataFrame, mod: dict[str, Any]) -> int:
    """Apply one modification to df in-place. Returns affected row count.

    Contract (from technical design):
    {
      "table": "dim_students",
      "field": "distance_to_school",
      "condition": { "current_value": ["Xa", "Rất xa"] },
      "new_value": "Gần"
    }

    Extended conditions for aggregated numeric data:
    - "min_value": match rows where field >= min_value
    - "max_value": match rows where field <= max_value
    - "current_value": match rows where field is in the given list (exact match)

    Note: since df is already a flattened join, we match by column name `field`.
    """

    field = mod.get("field")
    if not field or field not in df.columns:
        raise ValueError(f"Unknown field: {field}")

    condition = mod.get("condition") or {}

    mask = pd.Series(True, index=df.index)

    series = df[field]

    # --- current_value condition (exact match) ---
    if "current_value" in condition:
        current = condition["current_value"]
        if isinstance(current, list):
            if pd.api.types.is_numeric_dtype(series):
                numeric_vals = []
                for x in current:
                    try:
                        numeric_vals.append(float(x))
                    except (ValueError, TypeError):
                        pass
                mask &= series.isin(numeric_vals)
            else:
                str_vals = [str(x).strip() for x in current]
                mask &= series.astype(str).str.strip().isin(str_vals)
        else:
            if pd.api.types.is_numeric_dtype(series):
                try:
                    mask &= series == float(current)
                except (ValueError, TypeError):
                    mask &= series.astype(str).str.strip() == str(current).strip()
            else:
                mask &= series.astype(str).str.strip() == str(current).strip()

    # --- min_value condition (field >= min_value) ---
    if "min_value" in condition:
        min_val = condition["min_value"]
        if pd.api.types.is_numeric_dtype(series):
            mask &= series >= float(min_val)
        else:
            # Try to convert series to numeric for comparison
            numeric_series = pd.to_numeric(series, errors="coerce")
            mask &= numeric_series >= float(min_val)

    # --- max_value condition (field <= max_value) ---
    if "max_value" in condition:
        max_val = condition["max_value"]
        if pd.api.types.is_numeric_dtype(series):
            mask &= series <= float(max_val)
        else:
            numeric_series = pd.to_numeric(series, errors="coerce")
            mask &= numeric_series <= float(max_val)

    # --- student_id condition ---
    if "student_id" in condition:
        ids = condition["student_id"]
        if isinstance(ids, list):
            mask &= df["student_id"].astype(str).isin([str(x) for x in ids])
        else:
            mask &= df["student_id"].astype(str) == str(ids)

    affected = int(mask.sum())
    if affected == 0:
        return 0

    new_value = mod.get("new_value")

    # Type coercion: if column is numeric, try to convert new_value to number
    if pd.api.types.is_numeric_dtype(series):
        try:
            new_value = float(new_value)
        except (ValueError, TypeError):
            pass

    df.loc[mask, field] = new_value
    return affected


def apply_modifications(df: pd.DataFrame, modifications: Iterable[dict[str, Any]]) -> int:
    affected_total = 0
    for mod in modifications:
        affected_total += _apply_single_modification(df, mod)
    return affected_total


def _ensure_distance_km(df: pd.DataFrame) -> None:
    """Ensure a numeric `distance_km` column exists.

    Some models were trained primarily on numeric inputs. When simulating a policy
    like "bus support", changing the categorical `distance_to_school` string may
    have very small effect (or none) depending on the trained model.

    To support experiments that define a measurable change in distance, we derive
    a numeric proxy from `distance_to_school` if `distance_km` is missing.
    """
    if "distance_km" in df.columns:
        return
    if "distance_to_school" not in df.columns:
        return

    mapping = {
        "Gần": 1.0,
        "Trung bình": 3.0,
        "Xa": 6.0,
        "Rất xa": 10.0,
    }
    s = df["distance_to_school"].astype(str).str.strip()
    df["distance_km"] = s.map(mapping).fillna(pd.to_numeric(s, errors="coerce")).fillna(0.0)


def _dropout_summary_from_proba(student_ids: pd.Series, proba: np.ndarray, classes: list[str]) -> dict[str, Any]:
    prob_dropout_idx = classes.index("Dropout") if "Dropout" in classes else None

    if prob_dropout_idx is None:
        # fallback: treat class 0 as dropout
        prob_dropout_idx = 0

    probs = proba[:, prob_dropout_idx]

    # aggregate per student by max prob across multiple rows
    tmp = pd.DataFrame({"student_id": student_ids.astype(str), "prob_dropout": probs})
    tmp = tmp.groupby("student_id", as_index=False)["prob_dropout"].max()

    dropout_count = int((tmp["prob_dropout"] >= 0.5).sum())
    dropout_rate = float(dropout_count / max(len(tmp), 1) * 100.0)

    return {
        "dropout_count": dropout_count,
        "dropout_rate": round(dropout_rate, 2),
        "students": int(len(tmp)),
    }


def _student_level_probabilities(student_ids: pd.Series, proba: np.ndarray, classes: list[str]) -> pd.DataFrame:
    """Return student-level max prob_dropout across rows.

    Output columns: student_id, prob_dropout
    """
    prob_dropout_idx = classes.index("Dropout") if "Dropout" in classes else None
    if prob_dropout_idx is None:
        prob_dropout_idx = 0

    probs = proba[:, prob_dropout_idx]
    tmp = pd.DataFrame({"student_id": student_ids.astype(str), "prob_dropout": probs})
    tmp = tmp.groupby("student_id", as_index=False)["prob_dropout"].max()
    return tmp


def run_simulation(
    db: Session,
    *,
    scenario_name: str | None,
    modifications: list[dict[str, Any]],
) -> SimulationResult:
    """Flow 2: copy dataset -> apply modifications -> predict again -> compare.

    IMPORTANT: does NOT write any changes to DB tables.

        Baseline:
        - Always compute baseline using *active model* on the original joined dataset.
            (Using `ml_predictions` can mix different models / stale predictions and make
            the comparison misleading.)
    """

    active, bundle = _load_active_model(db)
    preprocessor = bundle["preprocessor"]
    estimator = bundle["estimator"]
    classes: list[str] = bundle["classes"]

    df = _join_dataset(db)
    if df.empty:
        raise ValueError("No data to simulate")

    # ensure derived numeric features used by scenarios / some experiment slides
    _ensure_distance_km(df)

    # --- baseline (before) computed from active model on original data
    X0_enc, X0_aligned = _prepare_features(df, bundle)
    proba0 = estimator.predict_proba(X0_enc)
    summary0 = _dropout_summary_from_proba(df["student_id"], proba0, classes)
    probs0 = _student_level_probabilities(df["student_id"], proba0, classes)
    before = {
        **summary0,
        "source": "active_model_computed",
        "model_id": active.model_id,
        "scenario_name": scenario_name,
    }

    # --- modified (after)
    df_mod = df.copy(deep=True)

    # Re-create derived columns on modified df as well (in case modifications touched sources)
    _ensure_distance_km(df_mod)
    affected = apply_modifications(df_mod, modifications)

    X1_enc, X1_aligned = _prepare_features(df_mod, bundle)
    proba1 = estimator.predict_proba(X1_enc)
    probs1 = _student_level_probabilities(df_mod["student_id"], proba1, classes)

    summary1 = _dropout_summary_from_proba(df_mod["student_id"], proba1, classes)
    after = {
        **summary1,
        "model_id": active.model_id,
        "scenario_name": scenario_name,
    }

    delta = {
        "dropout_change": int(after["dropout_count"] - before["dropout_count"]),
        "rate_change": round(float(after["dropout_rate"] - before["dropout_rate"]), 2),
    }

    # prob-level metrics (useful when dropout_count doesn't change due to thresholding)
    merged = probs0.merge(probs1, on="student_id", how="inner", suffixes=("_before", "_after"))
    merged["delta_prob_dropout"] = merged["prob_dropout_after"] - merged["prob_dropout_before"]

    avg_before = float(merged["prob_dropout_before"].mean()) if len(merged) else 0.0
    avg_after = float(merged["prob_dropout_after"].mean()) if len(merged) else 0.0
    avg_delta = float(merged["delta_prob_dropout"].mean()) if len(merged) else 0.0

    # how many students changed meaningfully
    changed_eps = 1e-6
    changed_count = int((merged["delta_prob_dropout"].abs() > changed_eps).sum())

    # top 10 improved (delta negative) / worsened (delta positive)
    improved = (
        merged.sort_values("delta_prob_dropout", ascending=True)
        .head(10)
        .loc[:, ["student_id", "prob_dropout_before", "prob_dropout_after", "delta_prob_dropout"]]
    )
    worsened = (
        merged.sort_values("delta_prob_dropout", ascending=False)
        .head(10)
        .loc[:, ["student_id", "prob_dropout_before", "prob_dropout_after", "delta_prob_dropout"]]
    )

    prob_metrics = {
        "avg_prob_dropout_before": round(avg_before, 6),
        "avg_prob_dropout_after": round(avg_after, 6),
        "avg_prob_dropout_change": round(avg_delta, 6),
        "students_with_prob_change": changed_count,
        "top_improved": improved.to_dict(orient="records"),
        "top_worsened": worsened.to_dict(orient="records"),
    }

    # Debug info to help diagnose simulation issues
    # Note: X0_enc / X1_enc are often scipy sparse matrices. Comparing them with !=
    # doesn't reliably produce a boolean mask and can be extremely expensive.
    # Here we use a cheap, reliable check: number of non-zero entries and shape.
    try:
        nnz0 = int(getattr(X0_enc, "nnz", -1))
        nnz1 = int(getattr(X1_enc, "nnz", -1))
        encoding_diff = (X0_enc.shape != X1_enc.shape) or (nnz0 != nnz1)
    except Exception:
        encoding_diff = None

    debug = {
        "affected_rows_by_modification": affected,
        "df_columns": list(df.columns),
        "X0_shape": list(X0_enc.shape),
        "X1_shape": list(X1_enc.shape),
        "encoding_diff": encoding_diff,
    }

    return SimulationResult(
        before=before,
        after=after,
        delta=delta,
        affected_students=int(affected),
        prob_metrics={**prob_metrics, "debug": debug},
    )
