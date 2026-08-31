# RecoverAI — Limitations

This document is intentionally blunt about what is real and what is
simulated in this build, so it is not mistaken for a production-validated
system.

## What is SYNTHETIC in this build

- **All transaction data** (`data/generate_sample_data.py`) is randomly
  generated. It approximates plausible payment failure patterns but is
  not drawn from, or validated against, real merchant data.
- **All "recovered" outcome labels** used to train the ML model
  (`data/generate_labels.py`) are simulated from hand-picked base rates
  plus noise. They are a placeholder for real historical recovery
  outcomes, which this project does not have access to. Any accuracy,
  precision, recall, or AUC numbers reported by `scripts/train_model.py`
  or `tests/evaluation/run_eval.py` describe how well the model fits
  these synthetic labels — **not real-world recovery behavior.**
- **All action executors are simulated.** `retry_payment.py` does not
  call a real payment gateway; `send_reminder.py` does not send a real
  email/SMS; both are stubbed with clearly marked `TODO` integration
  points and a `"simulated": True` flag in their output.

## What would need to change before production use

1. **Real historical labels.** Before trusting the ML model's
   probabilities, it needs to be retrained on actual recovered vs.
   not-recovered outcomes from real failed payments, with proper
   time-based train/test splits (the current split is a simple random
   split, not time-ordered, which risks optimistic bias on truly
   sequential data).
2. **Real gateway integration.** `retry_payment.py` needs to call the
   actual payment gateway's retry/charge API with idempotency keys and
   correct error-code mapping (see the `TODO` in that file).
3. **Real notification integration.** `send_reminder.py` needs a real
   email/SMS/push provider, unsubscribe handling, and rate limiting per
   regulatory/compliance requirements for the relevant region.
4. **Fraud handling review.** The current rule that `fraud_suspected`
   always escalates to a human is a reasonable default, but any real
   deployment should have this reviewed by whoever owns fraud/risk
   policy at the merchant or PSP.
5. **Guardrail thresholds need real calibration.** The values in
   `config/guardrails.yaml` (confidence floor, amount caps, retry caps)
   are reasonable starting points for a conservative default, not
   values derived from real cost/benefit analysis of false
   positives/negatives.
6. **Feature leakage review.** `amount_vs_customer_avg` in
   `src/features/build_features.py` currently uses each customer's
   full-history average (including transactions after the one being
   scored), which is fine for offline batch demos but would leak
   future information in a live, streaming system — this needs to be
   changed to a point-in-time (as-of) average before production use.

## What is real / working as designed

- The validation, feature engineering, rule-based scoring, guardrails,
  orchestration, audit trail, API, and dashboard code paths are fully
  implemented and exercised by an automated test suite (39 tests) and
  an end-to-end evaluation script on unseen synthetic data.
- The guardrail logic itself — confidence thresholds, retry caps,
  score-disagreement handling, amount caps, cooldowns, daily caps — is
  real, tested logic, not a stub. What's simulated is the *data* it's
  evaluated against, not the *mechanism*.
