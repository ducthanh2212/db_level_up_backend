from __future__ import annotations

import numpy as np
import pandas as pd

from services.simulation_service import _ensure_distance_km, apply_modifications


def test_bus_support_applies_to_all_with_no_condition():
    df = pd.DataFrame(
        {
            "student_id": ["S1", "S2", "S3"],
            "distance_to_school": ["Gần", "Xa", "Rất xa"],
        }
    )
    _ensure_distance_km(df)

    affected = apply_modifications(
        df,
        [
            {
                "field": "distance_km",
                "condition": {},
                "new_value": 1,
            }
        ],
    )

    assert affected == 3
    assert np.allclose(df["distance_km"].values, np.array([1.0, 1.0, 1.0]))
