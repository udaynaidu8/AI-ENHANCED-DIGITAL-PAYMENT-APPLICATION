from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "fraud_dataset.csv"
MODEL_PATH = BASE_DIR / "fraud_model.pkl"


def train_model():
    df = pd.read_csv(DATASET_PATH)
    x = df.drop(columns=["fraud_status"])
    y = df["fraud_status"]

    categorical_features = ["device_type", "location"]
    numeric_features = [
        "transaction_amount",
        "transaction_frequency",
        "transaction_hour",
        "previous_pattern_score",
        "failed_attempts",
    ]

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), numeric_features),
            ("cat", OneHotEncoder(handle_unknown="ignore"), categorical_features),
        ]
    )

    model = RandomForestClassifier(n_estimators=120, random_state=42, class_weight="balanced")
    pipeline = Pipeline(steps=[("preprocessor", preprocessor), ("model", model)])

    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.25, random_state=42, stratify=y
    )
    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)

    print(f"Accuracy: {accuracy_score(y_test, predictions):.4f}")
    print(f"Precision: {precision_score(y_test, predictions, average='weighted', zero_division=0):.4f}")
    print(f"Recall: {recall_score(y_test, predictions, average='weighted', zero_division=0):.4f}")
    print(f"F1 Score: {f1_score(y_test, predictions, average='weighted', zero_division=0):.4f}")
    print("Confusion Matrix:")
    print(confusion_matrix(y_test, predictions))

    joblib.dump(pipeline, MODEL_PATH)
    print(f"Model saved to {MODEL_PATH}")


if __name__ == "__main__":
    train_model()
