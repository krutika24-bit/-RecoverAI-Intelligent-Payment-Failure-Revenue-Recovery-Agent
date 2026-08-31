"""
ML-based recovery probability model.

Trains a GradientBoostingClassifier on (synthetic) labeled data and
exposes a predict() function returning a probability plus the top
contributing features, for use by the agent orchestrator.

NOTE: training labels come from data/generate_labels.py and are SYNTHETIC.
See docs/LIMITATIONS.md before treating this model's metrics as meaningful
for a real deployment.
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder

CATEGORICAL_COLS = ["failure_code", "payment_method", "clv_bucket", "currency"]
NUMERIC_COLS = [
    "amount", "retry_count", "customer_tenure_days", "previous_successful_payments",
    "hour_of_day", "day_of_week", "amount_vs_customer_avg", "days_since_last_failure",
    "failure_rate_30d", "retry_success_rate_by_code", "is_high_risk_failure_code",
]


class RiskModel:
    """Wraps preprocessing + classifier so it can be saved/loaded as one artifact."""

    def __init__(self):
        self.encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
        self.clf = GradientBoostingClassifier(random_state=42, n_estimators=150, max_depth=3)
        self.feature_names_ = None

    def _prepare(self, df: pd.DataFrame, fit: bool = False) -> np.ndarray:
        cat = df[CATEGORICAL_COLS].astype(str)
        if fit:
            cat_enc = self.encoder.fit_transform(cat)
        else:
            cat_enc = self.encoder.transform(cat)
        num = df[NUMERIC_COLS].astype(float).values
        X = np.hstack([num, cat_enc])
        if fit:
            cat_feature_names = self.encoder.get_feature_names_out(CATEGORICAL_COLS)
            self.feature_names_ = NUMERIC_COLS + list(cat_feature_names)
        return X

    def fit(self, df: pd.DataFrame, y: pd.Series):
        X = self._prepare(df, fit=True)
        self.clf.fit(X, y)

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        X = self._prepare(df, fit=False)
        return self.clf.predict_proba(X)[:, 1]

    def top_features(self, n=3):
        importances = self.clf.feature_importances_
        idx = np.argsort(importances)[::-1][:n]
        return [(self.feature_names_[i], round(float(importances[i]), 4)) for i in idx]


def train(features_labeled_path: str, model_out_path: str, eval_out_path: str):
    df = pd.read_csv(features_labeled_path)
    df = df[df["status"] == "failed"].reset_index(drop=True)  # only failed txns are recovery candidates

    y = df["recovered"]
    X_train_df, X_test_df, y_train, y_test = train_test_split(
        df, y, test_size=0.25, random_state=42, stratify=y
    )

    model = RiskModel()
    model.fit(X_train_df, y_train)

    proba = model.predict_proba(X_test_df)
    preds = (proba >= 0.5).astype(int)

    report = {
        "n_train": len(X_train_df),
        "n_test": len(X_test_df),
        "accuracy": round(accuracy_score(y_test, preds), 4),
        "precision": round(precision_score(y_test, preds, zero_division=0), 4),
        "recall": round(recall_score(y_test, preds, zero_division=0), 4),
        "auc": round(roc_auc_score(y_test, proba), 4) if len(set(y_test)) > 1 else None,
        "confusion_matrix": confusion_matrix(y_test, preds).tolist(),
        "top_features_overall": model.top_features(5),
        "note": "Trained on SYNTHETIC labels — see docs/LIMITATIONS.md",
    }

    Path(model_out_path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_out_path)

    Path(eval_out_path).parent.mkdir(parents=True, exist_ok=True)
    with open(eval_out_path, "w") as f:
        json.dump(report, f, indent=2)

    print(json.dumps(report, indent=2))
    return model, report


def load_model(model_path: str) -> RiskModel:
    return joblib.load(model_path)


def predict(model: RiskModel, features_row: Dict[str, Any]) -> Dict[str, Any]:
    """Single-row prediction with top contributing features."""
    df = pd.DataFrame([features_row])
    for col in CATEGORICAL_COLS:
        if col not in df.columns:
            df[col] = "none"
    for col in NUMERIC_COLS:
        if col not in df.columns:
            df[col] = 0.0
    proba = model.predict_proba(df)[0]
    return {
        "recovery_probability": round(float(proba), 4),
        "top_contributing_features": model.top_features(3),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_path", default="data/processed/features_labeled.csv")
    parser.add_argument("--model-out", default="models/risk_model.joblib")
    parser.add_argument("--eval-out", default="models/eval_report.json")
    args = parser.parse_args()
    train(args.in_path, args.model_out, args.eval_out)


if __name__ == "__main__":
    raise SystemExit(
        "Do not run this file directly — it breaks joblib's pickling of RiskModel "
        "(the class ends up registered under '__main__'). Use the wrapper instead:\n"
        "    python scripts/train_model.py"
    )
