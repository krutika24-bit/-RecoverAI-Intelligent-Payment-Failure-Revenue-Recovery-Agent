"""
Wrapper entry point for training the risk model.

Run from the project root:
    python scripts/train_model.py

(This indirection exists so joblib pickles RiskModel under its real module
path `src.scoring.ml_model`, not `__main__` — loading would otherwise fail.)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.scoring.ml_model import train

if __name__ == "__main__":
    train(
        features_labeled_path="data/processed/features_labeled.csv",
        model_out_path="models/risk_model.joblib",
        eval_out_path="models/eval_report.json",
    )
