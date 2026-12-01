"""
Export a portable, CPU-only XGBoost JSON + metadata bundle for v2_stage1_full_15
without modifying or overwriting the original .joblib artifact.
"""

import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import joblib
import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost as xgb

FINAL_DIR = PROJECT_ROOT / "ml" / "experiments" / "v2" / "final_evaluation"
CANDIDATES_DIR = FINAL_DIR / "candidate_models"
MANIFEST_PATH = FINAL_DIR / "candidate_artifact_manifest.json"
ORIG_JOBLIB = CANDIDATES_DIR / "v2_stage1_full_15.joblib"
PORTABLE_DIR = CANDIDATES_DIR / "v2_stage1_full_15_portable"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if not ORIG_JOBLIB.exists():
        raise FileNotFoundError(f"Original artifact not found: {ORIG_JOBLIB}")

    orig_bundle = joblib.load(ORIG_JOBLIB)
    orig_clf = orig_bundle["classifier"]
    booster = orig_clf.get_booster()
    booster.set_param({"device": "cpu"})

    PORTABLE_DIR.mkdir(parents=True, exist_ok=True)
    xgb_json_path = PORTABLE_DIR / "xgb_classifier.json"
    iforest_path = PORTABLE_DIR / "iforest.joblib"
    metadata_path = PORTABLE_DIR / "metadata.json"

    # Save using XGBoost native cross-platform JSON format
    orig_clf.save_model(str(xgb_json_path))
    joblib.dump(orig_bundle["iforest"], iforest_path)

    metadata = {
        "format": "xgboost_json_portable_v1",
        "source_artifact": "ml/experiments/v2/final_evaluation/candidate_models/v2_stage1_full_15.joblib",
        "source_sha256": sha256_file(ORIG_JOBLIB),
        "feature_names": list(orig_bundle["feature_names"]),
        "class_names": list(orig_bundle["class_names"]),
        "if_thresholds": {str(k): float(v) for k, v in orig_bundle["if_thresholds"].items()},
        "recommended_if_tail": float(orig_bundle["recommended_if_tail"]),
        "n_classes": len(orig_bundle["class_names"]),
        "versions": {
            "xgboost": xgb.__version__,
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Reload portable bundle and verify strict prediction + SHAP parity on Stage 1 demo flows
    reloaded_clf = xgb.XGBClassifier(device="cpu")
    reloaded_clf.load_model(str(xgb_json_path))
    reloaded_iforest = joblib.load(iforest_path)

    flows_path = PROJECT_ROOT / "data" / "sample_demo_flows.json"
    from ml.preprocess_uci import engineer_behavioral_features

    s1_records = [r["features"] for r in json.loads(flows_path.read_text(encoding="utf-8")) if r["stage"] == 1]
    df = engineer_behavioral_features(pd.DataFrame(s1_records))[metadata["feature_names"]]

    orig_proba = orig_clf.predict_proba(df)
    new_proba = reloaded_clf.predict_proba(df)
    max_proba_diff = float(np.max(np.abs(orig_proba - new_proba)))

    orig_if = orig_bundle["iforest"].score_samples(df)
    new_if = reloaded_iforest.score_samples(df)
    max_if_diff = float(np.max(np.abs(orig_if - new_if)))

    orig_exp = shap.TreeExplainer(orig_clf)
    new_exp = shap.TreeExplainer(reloaded_clf)
    orig_shap = np.asarray(orig_exp.shap_values(df.iloc[:5]))
    new_shap = np.asarray(new_exp.shap_values(df.iloc[:5]))
    max_shap_diff = float(np.max(np.abs(orig_shap - new_shap)))

    assert np.array_equal(np.argmax(orig_proba, axis=1), np.argmax(new_proba, axis=1)), "Class mismatch!"
    assert max_proba_diff < 1e-6, f"Proba diff too large: {max_proba_diff}"
    assert max_if_diff == 0.0, f"IF diff nonzero: {max_if_diff}"
    assert max_shap_diff < 1e-5, f"SHAP diff too large: {max_shap_diff}"

    # Update candidate_artifact_manifest.json with portable POSIX paths (no Windows drive letters)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for key, entry in manifest.items():
        if isinstance(entry, dict) and "path" in entry:
            entry["path"] = f"ml/experiments/v2/final_evaluation/candidate_models/{key}.joblib"

    manifest["v2_stage1_full_15_portable"] = {
        "path": "ml/experiments/v2/final_evaluation/candidate_models/v2_stage1_full_15_portable",
        "format": "xgboost_json_portable_v1",
        "files": {
            "xgb_classifier.json": {
                "size_bytes": xgb_json_path.stat().st_size,
                "sha256": sha256_file(xgb_json_path),
            },
            "iforest.joblib": {
                "size_bytes": iforest_path.stat().st_size,
                "sha256": sha256_file(iforest_path),
            },
            "metadata.json": {
                "size_bytes": metadata_path.stat().st_size,
                "sha256": sha256_file(metadata_path),
            },
        },
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(
        f"Exported portable bundle ({len(s1_records)} Stage 1 flows verified): "
        f"max_proba_diff={max_proba_diff:.2e}, max_if_diff={max_if_diff:.2e}, max_shap_diff={max_shap_diff:.2e}"
    )


if __name__ == "__main__":
    main()
