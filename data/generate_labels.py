"""
Generates SYNTHETIC "recovered" outcome labels for training/evaluating the
ML risk model.

*** IMPORTANT ***
These labels are simulated from plausible rules + random noise. They are
a stand-in for real historical recovery outcomes, which RecoverAI does not
have. This script must never be mistaken for, or presented as, real data.
See docs/LIMITATIONS.md.

Usage:
    python data/generate_labels.py --in data/processed/features.csv \
        --out data/processed/features_labeled.csv
"""

import argparse
import random

import pandas as pd

BASE_RATE = {
    "network_error": 0.78,
    "bank_decline": 0.50,
    "insufficient_funds": 0.30,
    "card_expired": 0.15,
    "fraud_suspected": 0.03,
    "none": 0.0,
}


def simulate_label(row, rng: random.Random) -> int:
    if row["status"] != "failed":
        return 0
    p = BASE_RATE.get(row["failure_code"], 0.25)
    p -= 0.15 * min(row["failure_rate_30d"], 1.0)
    p -= 0.05 * row["retry_count"]
    p += 0.05 if row["is_subscription"] else 0.0
    p += 0.03 * (row["retry_success_rate_by_code"] - 0.5)
    p = max(0.02, min(0.97, p))
    # add noise
    p = max(0.0, min(1.0, p + rng.gauss(0, 0.08)))
    return 1 if rng.random() < p else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_path", default="data/processed/features.csv")
    parser.add_argument("--out", dest="out_path", default="data/processed/features_labeled.csv")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    df = pd.read_csv(args.in_path)
    df["recovered"] = df.apply(lambda r: simulate_label(r, rng), axis=1)
    df.to_csv(args.out_path, index=False)
    print(f"Wrote {len(df)} labeled rows to {args.out_path}")
    print("Label distribution (failed transactions only):")
    print(df[df["status"] == "failed"]["recovered"].value_counts())


if __name__ == "__main__":
    main()
