"""
Baseline Artifact Preservation & Leakage-Resistant Validation Manifest (Phase 3C.1).

1. Records SHA-256 hashes of all v1 artifacts in ml/artifacts/ and installed library versions.
2. Loads ONLY the UNSW-NB15 official training partition (with filename-swap guard).
3. Computes deterministic feature-vector group hashes to prevent duplicate-row leakage
   across CV folds using StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42).
4. Documents duplicate feature vectors and conflicting labels without deleting rows silently.
"""

import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
V2_DIR = Path(__file__).resolve().parent

CATEGORICAL_COLS = ["proto", "service", "state"]
TRACKED_LIBRARIES = [
    "numpy",
    "pandas",
    "scikit-learn",
    "imbalanced-learn",
    "xgboost",
    "lightgbm",
    "shap",
    "joblib",
]


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file in 64 KB chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def get_library_versions() -> dict[str, str]:
    """Collect installed versions of Python and core ML libraries."""
    versions = {"python": platform.python_version()}
    for pkg in TRACKED_LIBRARIES:
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = "not_installed"
    return versions


def record_baseline_manifest(out_path: Path | None = None) -> dict[str, Any]:
    """Record SHA-256 hashes of v1 artifacts and current library versions."""
    target = out_path or (V2_DIR / "baseline_manifest.json")
    target.parent.mkdir(parents=True, exist_ok=True)

    artifact_hashes = {}
    for p in sorted(ARTIFACTS_DIR.glob("*")):
        if p.is_file() and p.name != ".gitkeep":
            artifact_hashes[p.name] = {
                "size_bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            }

    metrics_path = ARTIFACTS_DIR / "metrics.json"
    historical_metrics = {}
    if metrics_path.exists():
        with open(metrics_path, "r", encoding="utf-8") as f:
            historical_metrics = json.load(f)

    manifest = {
        "purpose": "Immutable v1 baseline preservation manifest",
        "library_versions": get_library_versions(),
        "v1_artifacts": artifact_hashes,
        "historical_v1_metrics_note": (
            "Reported on official test sets; NOT directly comparable to v2 training-only CV scores."
        ),
        "historical_v1_metrics": historical_metrics,
    }
    with open(target, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return manifest


def load_unsw_train_only() -> tuple[pd.DataFrame, list[str]]:
    """
    Load ONLY the official UNSW-NB15 training partition (175,341 rows) using
    the filename-swap guard. Never reads the official test partition.
    """
    p1 = RAW_DIR / "UNSW_NB15_training-set.csv"
    p2 = RAW_DIR / "UNSW_NB15_testing-set.csv"
    if not p1.exists() or not p2.exists():
        raise FileNotFoundError(f"UNSW-NB15 CSVs not found in {RAW_DIR}")

    # Check row count via fast line count so we never load the test partition into memory
    def _line_count(path: Path) -> int:
        with open(path, "rb") as f:
            return sum(1 for _ in f)

    train_path = p2 if _line_count(p1) < _line_count(p2) else p1
    df = pd.read_csv(train_path)
    df.columns = df.columns.str.strip()
    if "id" in df.columns:
        df = df.drop(columns=["id"])

    for col in CATEGORICAL_COLS:
        df[col] = df[col].astype(str).str.strip().str.lower()
    df["service"] = df["service"].replace("-", "unknown")
    df["attack_cat"] = df["attack_cat"].astype(str).str.strip()
    df["label"] = df["label"].astype(int)

    feature_cols = [c for c in df.columns if c not in ("label", "attack_cat")]
    return df, feature_cols


def build_group_cv_splits(
    df: pd.DataFrame,
    feature_cols: list[str],
    n_splits: int = 5,
    random_state: int = 42,
) -> tuple[np.ndarray, list[tuple[np.ndarray, np.ndarray]], dict[str, Any]]:
    """
    Assign deterministic feature-vector group IDs and build StratifiedGroupKFold splits.
    Returns (group_ids, splits, manifest_summary).
    """
    group_ids = pd.util.hash_pandas_object(df[feature_cols], index=False).to_numpy()
    y = df["attack_cat"].to_numpy()

    unique_groups = int(np.unique(group_ids).shape[0])
    duplicate_rows = int(len(df) - unique_groups)

    # Count groups with conflicting attack_cat labels (without deleting them)
    tmp = pd.DataFrame({"group_id": group_ids, "attack_cat": y})
    conflicting_groups = int((tmp.groupby("group_id")["attack_cat"].nunique() > 1).sum())

    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    splits = list(sgkf.split(df[feature_cols], y, groups=group_ids))

    fold_summaries = []
    for fold_idx, (tr_idx, va_idx) in enumerate(splits):
        tr_groups = set(group_ids[tr_idx].tolist())
        va_groups = set(group_ids[va_idx].tolist())
        overlap = len(tr_groups & va_groups)
        val_counts = pd.Series(y[va_idx]).value_counts().to_dict()
        fold_summaries.append(
            {
                "fold": fold_idx,
                "train_rows": int(len(tr_idx)),
                "val_rows": int(len(va_idx)),
                "group_overlap": int(overlap),
                "val_class_counts": {str(k): int(v) for k, v in sorted(val_counts.items())},
            }
        )

    manifest = {
        "dataset": "UNSW-NB15 official training partition only",
        "total_rows": int(len(df)),
        "unique_feature_groups": unique_groups,
        "exact_duplicate_feature_rows": duplicate_rows,
        "conflicting_label_groups_retained": conflicting_groups,
        "splitter": f"StratifiedGroupKFold(n_splits={n_splits}, shuffle=True, random_state={random_state})",
        "stratification_note": (
            "Strict grouping by exact feature vector may cause minor fold-size/minority-count "
            "variance when duplicate minority rows share a group."
        ),
        "folds": fold_summaries,
    }
    return group_ids, splits, manifest
