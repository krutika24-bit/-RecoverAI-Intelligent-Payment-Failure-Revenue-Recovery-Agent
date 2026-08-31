"""
Runs the full RecoverAI pipeline on a freshly-generated (unseen) synthetic
batch and reports how the agent behaved: decision mix, confidence by
action, and calibration sanity-check against simulated ground truth.

Run from the project root:
    python tests/evaluation/run_eval.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pandas as pd

from data.generate_sample_data import gen_row
from src.agent import orchestrator
from src.audit import audit_log
from src.features.build_features import build_features
from src.ingestion.validate import validate_dataframe
from src.scoring.ml_model import load_model
import csv
import random


def generate_unseen_batch(n=500, seed=999) -> pd.DataFrame:
    """Different seed than the training/dev data generator."""
    random.seed(seed)
    n_customers = max(50, n // 8)
    rows = [gen_row(i, n_customers, messy=True) for i in range(n)]
    return pd.DataFrame(rows)


def main():
    raw_df = generate_unseen_batch(n=500, seed=999)
    clean_df, rejected_df, quality_report = validate_dataframe(raw_df.astype(str))
    features = build_features(clean_df)

    model = None
    try:
        model = load_model("models/risk_model.joblib")
    except Exception as e:
        print(f"WARNING: could not load ML model, evaluating rule-based-only: {e}")

    conn = audit_log.get_connection("data/eval_results/eval_audit.db")
    results = orchestrator.process_batch(features, conn, ml_model=model)

    decision_counts = results["decision"].value_counts().to_dict()
    action_counts = results["action_taken"].value_counts().to_dict()
    avg_conf_by_action = results.groupby("action_taken")["combined_confidence"].mean().round(3).to_dict()

    # Sanity-check: merge back simulated recovery labels for failed transactions
    # to see if higher predicted confidence roughly tracks simulated outcomes.
    from data.generate_labels import simulate_label
    import random as _r
    rng = _r.Random(123)
    failed = features[features["status"] == "failed"].copy()
    failed["recovered_sim"] = failed.apply(lambda r: simulate_label(r, rng), axis=1)
    merged = results.merge(failed[["transaction_id", "recovered_sim"]], on="transaction_id", how="inner")
    calibration = (
        merged.assign(conf_bucket=pd.cut(merged["combined_confidence"], bins=[0, 0.3, 0.6, 1.0]))
        .groupby("conf_bucket", observed=True)["recovered_sim"]
        .mean()
        .round(3)
        .to_dict()
    )
    calibration = {str(k): v for k, v in calibration.items()}

    # Flag high disagreement cases for manual inspection
    high_disagreement = []
    for _, row in results.iterrows():
        trail = audit_log.get_audit_trail(conn, row["transaction_id"])
        if trail:
            r_score = trail[-1]["rule_based_score"]
            m_score = trail[-1]["ml_score"]
            if r_score is not None and m_score is not None and abs(r_score - m_score) > 0.3:
                high_disagreement.append({
                    "transaction_id": row["transaction_id"],
                    "rule_based_score": r_score,
                    "ml_score": m_score,
                    "decision": row["decision"],
                })

    summary = {
        "n_generated": len(raw_df),
        "n_after_validation": len(clean_df),
        "n_rejected_in_validation": len(rejected_df),
        "decision_counts": decision_counts,
        "action_counts": action_counts,
        "avg_confidence_by_action": avg_conf_by_action,
        "calibration_by_confidence_bucket_simulated": calibration,
        "n_high_disagreement_cases": len(high_disagreement),
        "high_disagreement_sample": high_disagreement[:10],
        "note": "Evaluated on a FRESH synthetic batch (seed=999, different from dev data). "
                "Calibration numbers are against SIMULATED labels only — see docs/LIMITATIONS.md.",
    }

    Path("data/eval_results").mkdir(parents=True, exist_ok=True)
    with open("data/eval_results/eval_summary.json", "w") as f:
        json.dump(summary, f, indent=2, default=str)

    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
