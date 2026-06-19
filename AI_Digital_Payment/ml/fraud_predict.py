from pathlib import Path

import joblib
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "fraud_model.pkl"


def _rule_based_fallback(features):
    amount = float(features.get("transaction_amount", 0))
    frequency = int(features.get("transaction_frequency", 0))
    hour = int(features.get("transaction_hour", 12))
    failed_attempts = int(features.get("failed_attempts", 0))
    pattern_score = float(features.get("previous_pattern_score", 0.7))
    location = str(features.get("location", "Unknown")).lower()

    score = 0
    score += 2 if amount >= 10000 else 1 if amount >= 3000 else 0
    score += 2 if frequency >= 18 else 1 if frequency >= 8 else 0
    score += 1 if hour < 5 or hour > 22 else 0
    score += 2 if failed_attempts >= 4 else 1 if failed_attempts >= 2 else 0
    score += 2 if pattern_score < 0.3 else 1 if pattern_score < 0.6 else 0
    score += 1 if location in {"foreign", "unknown"} else 0

    if score >= 6:
        return "High Fraud Risk"
    if score >= 3:
        return "Suspicious Transaction"
    return "Safe Transaction"


def predict_fraud(features):
    expected = {
        "transaction_amount": float(features.get("transaction_amount", 0)),
        "transaction_frequency": int(features.get("transaction_frequency", 0)),
        "transaction_hour": int(features.get("transaction_hour", 12)),
        "device_type": features.get("device_type", "Web"),
        "location": features.get("location", "Unknown"),
        "previous_pattern_score": float(features.get("previous_pattern_score", 0.7)),
        "failed_attempts": int(features.get("failed_attempts", 0)),
    }

    if not MODEL_PATH.exists():
        return _rule_based_fallback(expected)

    model = joblib.load(MODEL_PATH)
    payload = pd.DataFrame([expected])
    return str(model.predict(payload)[0])


if __name__ == "__main__":
    sample = {
        "transaction_amount": 2500,
        "transaction_frequency": 7,
        "transaction_hour": 20,
        "device_type": "Mobile",
        "location": "Travel",
        "previous_pattern_score": 0.55,
        "failed_attempts": 1,
    }
    print(predict_fraud(sample))
