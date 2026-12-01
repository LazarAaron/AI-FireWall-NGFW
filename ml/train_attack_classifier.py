"""
Stage 2 Multi-Class Attack Classifier Training Script (Kaggle UNSW-NB15).

Implements Sections 2.3 and 2.4 of SPEC.md:
1. Load UNSW_NB15_training-set.csv and UNSW_NB15_testing-set.csv with the
   automated filename-swap guard.
2. Drop 'id', replace service == '-' with 'unknown', and strip/lowercase
   categorical strings (proto, service, state).
3. Enforce strict target isolation:
   - Binary model (label): drop 'attack_cat'.
   - Multi-class model (attack_cat): drop 'label'.
4. Build a ColumnTransformer with OneHotEncoder(handle_unknown='ignore') for
   categorical columns and passthrough for numeric columns (fit on train only).
5. Train class-weighted LightGBM binary and multi-class pipelines.
6. Report per-class precision, recall, F1, and Macro-F1 on the test set.
7. Save stage2_binary_model.joblib and stage2_multiclass_model.joblib into
   ml/artifacts/ and update ml/artifacts/metrics.json.
"""

import json
from pathlib import Path

import joblib
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.metrics import classification_report, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"
METRICS_PATH = ARTIFACTS_DIR / "metrics.json"

CATEGORICAL_COLS = ["proto", "service", "state"]


def load_and_clean_unsw() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load UNSW-NB15 CSVs, apply filename-swap guard, and clean categoricals."""
    train_path = RAW_DIR / "UNSW_NB15_training-set.csv"
    test_path = RAW_DIR / "UNSW_NB15_testing-set.csv"

    if not train_path.exists() or not test_path.exists():
        raise FileNotFoundError(
            f"UNSW-NB15 CSVs not found in {RAW_DIR}. "
            "Expected UNSW_NB15_training-set.csv and UNSW_NB15_testing-set.csv."
        )

    train_df = pd.read_csv(train_path)
    test_df = pd.read_csv(test_path)

    # Filename-swap guard: Kaggle mirrors sometimes swap training and testing filenames
    if len(train_df) < len(test_df):
        print(
            f"[Swap Guard] Detected swapped UNSW-NB15 filenames "
            f"({len(train_df):,} < {len(test_df):,}). Swapping train_df and test_df."
        )
        train_df, test_df = test_df, train_df

    for df in (train_df, test_df):
        df.columns = df.columns.str.strip()
        if "id" in df.columns:
            df.drop(columns=["id"], inplace=True)

        # Normalize categorical strings and replace sentinel '-' in service
        for col in CATEGORICAL_COLS:
            df[col] = df[col].astype(str).str.strip().str.lower()
        df["service"] = df["service"].replace("-", "unknown")

        if "attack_cat" in df.columns:
            df["attack_cat"] = df["attack_cat"].astype(str).str.strip()

    print(
        f"Loaded UNSW-NB15: train={len(train_df):,} rows, test={len(test_df):,} rows, "
        f"columns={train_df.shape[1]}"
    )
    return train_df, test_df


def build_preprocessor(numeric_cols: list[str]) -> ColumnTransformer:
    """Create ColumnTransformer with OHE(handle_unknown='ignore') + numeric passthrough."""
    return ColumnTransformer(
        transformers=[
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL_COLS,
            ),
            ("num", "passthrough", numeric_cols),
        ],
        remainder="drop",
    )


def main() -> None:
    train_df, test_df = load_and_clean_unsw()
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    # Feature columns exclude both targets ('label' and 'attack_cat')
    feature_cols = [c for c in train_df.columns if c not in ("label", "attack_cat")]
    numeric_cols = [c for c in feature_cols if c not in CATEGORICAL_COLS]

    # ------------------------------------------------------------------
    # 1. Binary Threat Gate (Normal=0 vs Attack=1) — drop 'attack_cat'
    # ------------------------------------------------------------------
    print("\n=== Training Stage 2 Binary LightGBM (Normal vs. Attack) ===", flush=True)
    X_train_bin = train_df.drop(columns=["label", "attack_cat"])
    y_train_bin = train_df["label"].astype(int)
    X_test_bin = test_df.drop(columns=["label", "attack_cat"])
    y_test_bin = test_df["label"].astype(int)

    binary_pipeline = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor(numeric_cols)),
            (
                "clf",
                LGBMClassifier(
                    n_estimators=200,
                    learning_rate=0.1,
                    class_weight="balanced",
                    random_state=42,
                    n_jobs=-1,
                    verbose=-1,
                ),
            ),
        ]
    )
    binary_pipeline.fit(X_train_bin, y_train_bin)

    bin_preds = binary_pipeline.predict(X_test_bin)
    bin_macro_f1 = float(f1_score(y_test_bin, bin_preds, average="macro"))
    bin_report_dict = classification_report(
        y_test_bin,
        bin_preds,
        target_names=["Normal", "Attack"],
        output_dict=True,
        digits=4,
    )
    print(
        classification_report(
            y_test_bin, bin_preds, target_names=["Normal", "Attack"], digits=4
        )
    )
    print(f"Binary Test Macro-F1: {bin_macro_f1:.4f}")

    binary_path = ARTIFACTS_DIR / "stage2_binary_model.joblib"
    joblib.dump(binary_pipeline, binary_path)
    print(f"Saved binary pipeline -> {binary_path}")

    # ------------------------------------------------------------------
    # 2. Multi-Class Attack Classifier ('attack_cat') — drop 'label'
    # ------------------------------------------------------------------
    print("\n=== Training Stage 2 Multi-Class LightGBM (attack_cat) ===", flush=True)
    X_train_mc = train_df.drop(columns=["label", "attack_cat"])
    y_train_mc = train_df["attack_cat"]
    X_test_mc = test_df.drop(columns=["label", "attack_cat"])
    y_test_mc = test_df["attack_cat"]

    multiclass_pipeline = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor(numeric_cols)),
            (
                "clf",
                LGBMClassifier(
                    n_estimators=250,
                    learning_rate=0.08,
                    class_weight="balanced",
                    random_state=42,
                    n_jobs=-1,
                    verbose=-1,
                ),
            ),
        ]
    )
    multiclass_pipeline.fit(X_train_mc, y_train_mc)

    mc_preds = multiclass_pipeline.predict(X_test_mc)
    mc_macro_f1 = float(f1_score(y_test_mc, mc_preds, average="macro"))
    mc_report_dict = classification_report(
        y_test_mc, mc_preds, output_dict=True, digits=4
    )
    print(classification_report(y_test_mc, mc_preds, digits=4))
    print(f"Multi-Class Test Macro-F1: {mc_macro_f1:.4f}")

    multiclass_path = ARTIFACTS_DIR / "stage2_multiclass_model.joblib"
    joblib.dump(multiclass_pipeline, multiclass_path)
    print(f"Saved multi-class pipeline -> {multiclass_path}")

    # ------------------------------------------------------------------
    # 3. Persist Stage 2 metrics into ml/artifacts/metrics.json
    # ------------------------------------------------------------------
    existing_metrics = {}
    if METRICS_PATH.exists():
        with open(METRICS_PATH, "r", encoding="utf-8") as f:
            existing_metrics = json.load(f)

    existing_metrics["stage2"] = {
        "binary": {
            "macro_f1": round(bin_macro_f1, 4),
            "classification_report": bin_report_dict,
        },
        "multiclass": {
            "macro_f1": round(mc_macro_f1, 4),
            "classes": list(multiclass_pipeline.named_steps["clf"].classes_),
            "classification_report": mc_report_dict,
        },
    }

    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(existing_metrics, f, indent=2)
    print(f"Updated metrics -> {METRICS_PATH}")


if __name__ == "__main__":
    main()
