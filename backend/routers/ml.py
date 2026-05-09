import joblib
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import MLModels, MLPredictions
from services.ml_service import get_shap_values, predict_all as svc_predict_all, train_models

router = APIRouter(prefix="/ml", tags=["ml"])


@router.post("/train")
def train(
    test_size: float = Query(0.2, ge=0.05, le=0.5),
    apply_smote: bool = Query(True),
    db: Session = Depends(get_db),
):
    try:
        results = train_models(db, test_size=test_size, apply_smote=apply_smote)
        return {
            "success": True,
            "data": [r.__dict__ for r in results],
            "message": "Training completed",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/models")
def models(db: Session = Depends(get_db)):
    items = (
        db.query(MLModels)
        .order_by(MLModels.trained_at.desc(), MLModels.model_id.desc())
        .all()
    )
    data = [
        {
            "model_id": m.model_id,
            "model_name": m.model_name,
            "trained_at": m.trained_at,
            "is_active": bool(m.is_active),
            "accuracy": m.accuracy,
            "f1_score": m.f1_score,
            "auc_roc": m.auc_roc,
            "smote_applied": bool(getattr(m, "smote_applied", 0)),
        }
        for m in items
    ]
    return {"success": True, "data": data, "message": "OK"}


@router.post("/predict/all")
def predict_all(model_id: int = Query(..., ge=1), db: Session = Depends(get_db)):
    try:
        data = svc_predict_all(db, model_id)
        return {"success": True, "data": data, "message": "Predictions updated"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/predict/{student_id}")
def predict_one(student_id: str, db: Session = Depends(get_db)):
    pred = (
        db.query(MLPredictions)
        .filter(MLPredictions.student_id == str(student_id))
        .one_or_none()
    )
    if not pred:
        raise HTTPException(status_code=404, detail="Prediction not found")
    data = {
        "student_id": pred.student_id,
        "model_id": pred.model_id,
        "prob_dropout": pred.prob_dropout,
        "prob_enrolled": pred.prob_enrolled,
        "prob_graduate": pred.prob_graduate,
        "predicted_label": pred.predicted_label,
        "top_features": pred.top_features,
        "predicted_at": pred.predicted_at,
    }
    return {"success": True, "data": data, "message": "OK"}


@router.get("/feature-importance")
def feature_importance(db: Session = Depends(get_db)):
    """Global feature importance from the active model (tree-based models only)."""
    active = db.query(MLModels).filter(MLModels.is_active == 1).first()
    if not active:
        return {
            "success": True,
            "data": None,
            "message": "No active model. Train and apply a model first.",
        }

    try:
        bundle = joblib.load(active.file_path)
    except Exception:
        return {"success": True, "data": None, "message": "Could not load model file."}

    preprocessor = bundle["preprocessor"]
    estimator = bundle["estimator"]

    # Get feature names from preprocessor
    try:
        cat_cols = preprocessor.transformers_[0][2]  # categorical columns
        num_cols = preprocessor.transformers_[1][2]  # numerical columns
        cat_encoder = preprocessor.named_transformers_["cat"]
        cat_feature_names = list(cat_encoder.get_feature_names_out(cat_cols))
    except Exception:
        cat_feature_names = []
        num_cols = []

    feature_names = cat_feature_names + list(num_cols)

    # Extract feature importances (works for RF, XGBoost; not LR)
    if hasattr(estimator, "feature_importances_"):
        importances = estimator.feature_importances_.tolist()
    elif hasattr(estimator, "coef_"):
        # For Logistic Regression: use mean absolute coefficient across classes
        import numpy as np
        importances = np.abs(estimator.coef_).mean(axis=0).tolist()
    else:
        return {"success": True, "data": None, "message": "Model does not support feature importance."}

    # Pair names with importances and sort descending
    pairs = list(zip(feature_names, importances))
    pairs.sort(key=lambda x: x[1], reverse=True)

    data = [
        {"feature": name, "importance": round(imp, 4)}
        for name, imp in pairs[:20]  # top 20
    ]

    return {
        "success": True,
        "data": {
            "model_id": active.model_id,
            "model_name": active.model_name,
            "features": data,
        },
        "message": "OK",
    }


@router.get("/explain/{student_id}")
def explain(student_id: str, db: Session = Depends(get_db)):
    try:
        data = get_shap_values(db, student_id)
        return {"success": True, "data": data, "message": "OK"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/early-warning")
def early_warning(
    threshold: float = Query(0.7, ge=0.0, le=1.0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    items = (
        db.query(MLPredictions)
        .filter(MLPredictions.prob_dropout >= threshold)
        .order_by(MLPredictions.prob_dropout.desc())
        .limit(limit)
        .all()
    )
    data = [
        {
            "student_id": p.student_id,
            "prob_dropout": p.prob_dropout,
            "predicted_label": p.predicted_label,
            "predicted_at": p.predicted_at,
        }
        for p in items
    ]
    return {"success": True, "data": data, "message": "OK"}
