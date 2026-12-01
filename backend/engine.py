"""
Core ML Inference Engine for the AI-Driven NGFW Backend (Phase 3D.1).

Supports explicit startup version selection ('v1' baseline or 'v2' release candidate)
via local application configuration (NGFW_MODEL_VERSION env var, default 'v2').
Never accepts model paths from API clients. Verifies SHA-256 checksums for v2
candidate bundles against candidate_artifact_manifest.json before loading.
"""

import hashlib
import json
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
import xgboost as xgb

from backend.schemas import UNSW_REQUIRED_FEATURES
from ml.preprocess_uci import engineer_behavioral_features


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"
V2_FINAL_DIR = PROJECT_ROOT / "ml" / "experiments" / "v2" / "final_evaluation"
V2_CANDIDATES_DIR = V2_FINAL_DIR / "candidate_models"
V2_MANIFEST_PATH = V2_FINAL_DIR / "candidate_artifact_manifest.json"

SUPPORTED_MODEL_VERSIONS = ("v1", "v2")

# LightGBM 4.7.0's C++ Booster.dump_model() can corrupt its internal string buffer
# when invoked repeatedly in the same process (e.g. across FastAPI TestClient
# lifespans). Cache the deterministic TreeExplainer per verified model identity.
_MAX_EXPLAINER_CACHE_ENTRIES = 4
_STAGE2_EXPLAINER_CACHE: OrderedDict[tuple[str, str, str], Any] = OrderedDict()
_STAGE2_EXPLAINER_LOCK = threading.Lock()


def _get_cached_stage2_explainer(
    model_version: str,
    artifact_path: Path,
    clf: Any,
    file_sha256: str | None = None,
) -> Any:
    """Return a thread-safe, SHA-256-keyed, bounded Stage 2 TreeExplainer."""
    digest = file_sha256 or _sha256_file(artifact_path)
    cache_key = (model_version, str(artifact_path.resolve()), digest)
    with _STAGE2_EXPLAINER_LOCK:
        if cache_key in _STAGE2_EXPLAINER_CACHE:
            _STAGE2_EXPLAINER_CACHE.move_to_end(cache_key)
            return _STAGE2_EXPLAINER_CACHE[cache_key]
        explainer = shap.TreeExplainer(clf)
        _STAGE2_EXPLAINER_CACHE[cache_key] = explainer
        while len(_STAGE2_EXPLAINER_CACHE) > _MAX_EXPLAINER_CACHE_ENTRIES:
            _STAGE2_EXPLAINER_CACHE.popitem(last=False)
        return explainer


def is_degraded_startup_allowed() -> bool:
    """Return True only when NGFW_ALLOW_DEGRADED_STARTUP=1 is explicitly configured."""
    return os.environ.get("NGFW_ALLOW_DEGRADED_STARTUP", "0").strip() == "1"


def score_to_tier(threat_score: int) -> str:
    """Map 0-100 Threat Score to SOC severity tier (Section 5.1)."""
    if threat_score >= 85:
        return "Critical"
    if threat_score >= 50:
        return "Medium"
    return "Low"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _check_not_lfs_pointer(path: Path) -> None:
    """Detect unresolved Git LFS pointer files before attempting deserialization."""
    with open(path, "rb") as f:
        head = f.read(128)
    if head.startswith(b"version https://git-lfs.github.com/spec/v1"):
        raise RuntimeError(
            f"Artifact '{path.name}' is a Git LFS pointer, not the binary model. Run 'git lfs pull'."
        )


class FirewallEngine:
    """Singleton-style inference engine loaded once during FastAPI lifespan."""

    def __init__(self, model_version: str | None = None) -> None:
        selected = (model_version or os.environ.get("NGFW_MODEL_VERSION", "v2")).strip().lower()
        if selected not in SUPPORTED_MODEL_VERSIONS:
            raise ValueError(
                f"Unsupported NGFW_MODEL_VERSION={selected!r}. Must be one of {SUPPORTED_MODEL_VERSIONS}."
            )
        self.model_version: str = selected

        # v1 artifacts
        self.stage1_bundle: dict[str, Any] = {}
        self.stage1_guard: dict[str, Any] = {}
        self.stage1_explainer: Any = None
        self.stage2_binary: Any = None
        self.stage2_multiclass: Any = None
        self.stage2_explainer: Any = None

        # v2 candidate bundles
        self.v2_stage1_bundle: dict[str, Any] = {}
        self.v2_stage2_bundle: dict[str, Any] = {}
        self.loaded: bool = False

    def _verify_v2_checksum(self, candidate_key: str, artifact_path: Path) -> str:
        if not artifact_path.exists():
            raise FileNotFoundError(f"v2 candidate artifact missing: {artifact_path.name}")
        _check_not_lfs_pointer(artifact_path)
        if not V2_MANIFEST_PATH.exists():
            raise FileNotFoundError("v2 candidate_artifact_manifest.json missing.")
        manifest = json.loads(V2_MANIFEST_PATH.read_text(encoding="utf-8"))
        expected = manifest.get(candidate_key, {}).get("sha256")
        if not expected:
            raise RuntimeError(f"No SHA-256 entry for {candidate_key} in manifest.")
        actual = _sha256_file(artifact_path)
        if actual != expected:
            raise RuntimeError(
                f"SHA-256 checksum mismatch for {candidate_key}: artifact may be corrupt."
            )
        return actual

    def _load_v2_stage1_portable(self, portable_dir: Path) -> dict[str, Any]:
        """Load CPU-only XGBoost JSON + IsolationForest portable bundle with SHA-256 checks."""
        if not V2_MANIFEST_PATH.exists():
            raise FileNotFoundError("v2 candidate_artifact_manifest.json missing.")
        manifest = json.loads(V2_MANIFEST_PATH.read_text(encoding="utf-8"))
        files_spec = manifest.get("v2_stage1_full_15_portable", {}).get("files", {})
        if not files_spec:
            raise RuntimeError("No 'v2_stage1_full_15_portable.files' entry in manifest.")

        for filename, spec in files_spec.items():
            fpath = portable_dir / filename
            if not fpath.exists():
                raise FileNotFoundError(f"Portable Stage 1 file missing: {filename}")
            _check_not_lfs_pointer(fpath)
            actual = _sha256_file(fpath)
            if actual != spec.get("sha256"):
                raise RuntimeError(
                    f"SHA-256 checksum mismatch for portable file '{filename}'."
                )

        meta = json.loads((portable_dir / "metadata.json").read_text(encoding="utf-8"))
        clf = xgb.XGBClassifier(device="cpu")
        clf.load_model(str(portable_dir / "xgb_classifier.json"))
        iforest = joblib.load(portable_dir / "iforest.joblib")

        return {
            "classifier": clf,
            "iforest": iforest,
            "feature_names": list(meta["feature_names"]),
            "class_names": list(meta["class_names"]),
            "if_thresholds": {float(k): float(v) for k, v in meta["if_thresholds"].items()},
            "recommended_if_tail": float(meta["recommended_if_tail"]),
        }

    def load(self) -> None:
        """Load serialized models and explainers once at startup (CPU-only default)."""
        if self.model_version == "v1":
            v1_files = (
                "stage1_policy_model.joblib",
                "stage1_anomaly_guard.joblib",
                "stage1_shap_explainer.joblib",
                "stage2_binary_model.joblib",
                "stage2_multiclass_model.joblib",
            )
            for fname in v1_files:
                fpath = ARTIFACTS_DIR / fname
                if not fpath.exists():
                    raise FileNotFoundError(f"v1 artifact missing: {fname}")
                _check_not_lfs_pointer(fpath)

            self.stage1_bundle = joblib.load(ARTIFACTS_DIR / "stage1_policy_model.joblib")
            self.stage1_guard = joblib.load(ARTIFACTS_DIR / "stage1_anomaly_guard.joblib")
            self.stage1_explainer = joblib.load(ARTIFACTS_DIR / "stage1_shap_explainer.joblib")
            self.stage2_binary = joblib.load(ARTIFACTS_DIR / "stage2_binary_model.joblib")
            s2_v1_path = ARTIFACTS_DIR / "stage2_multiclass_model.joblib"
            self.stage2_multiclass = joblib.load(s2_v1_path)
            self.stage2_explainer = _get_cached_stage2_explainer(
                "v1",
                s2_v1_path,
                self.stage2_multiclass.named_steps["clf"],
            )
        else:
            portable_s1_dir = V2_CANDIDATES_DIR / "v2_stage1_full_15_portable"
            s1_path = V2_CANDIDATES_DIR / "v2_stage1_full_15.joblib"
            s2_path = V2_CANDIDATES_DIR / "v2_stage2_B_tuned.joblib"

            if portable_s1_dir.exists():
                self.v2_stage1_bundle = self._load_v2_stage1_portable(portable_s1_dir)
            else:
                self._verify_v2_checksum("v2_stage1_full_15", s1_path)
                self.v2_stage1_bundle = joblib.load(s1_path)

            s2_sha256 = self._verify_v2_checksum("v2_stage2_B_tuned", s2_path)
            self.v2_stage2_bundle = joblib.load(s2_path)
            self.stage1_explainer = shap.TreeExplainer(self.v2_stage1_bundle["classifier"])
            self.stage2_explainer = _get_cached_stage2_explainer(
                "v2",
                s2_path,
                self.v2_stage2_bundle["pipeline"].named_steps["clf"],
                file_sha256=s2_sha256,
            )

        self.loaded = True

    def _extract_top3_shap(
        self,
        explainer: Any,
        X_transformed: Any,
        feature_names: list[str],
        class_idx: int,
    ) -> list[dict[str, float | str]]:
        """Extract top 3 SHAP feature drivers for the predicted class."""
        shap_vals = explainer.shap_values(X_transformed)

        if isinstance(shap_vals, list):
            row_shap = np.asarray(shap_vals[class_idx])[0]
        elif isinstance(shap_vals, np.ndarray) and shap_vals.ndim == 3:
            row_shap = shap_vals[0, :, class_idx]
        else:
            row_shap = np.asarray(shap_vals)[0]

        top_indices = np.argsort(np.abs(row_shap))[::-1][:3]
        return [
            {
                "feature": str(feature_names[idx]),
                "impact": round(float(row_shap[idx]), 4),
            }
            for idx in top_indices
        ]

    def predict_stage1(self, raw_flow: dict[str, Any]) -> dict[str, Any]:
        """
        Run Stage 1 Policy Classifier + IsolationForest Anomaly Review Guard.

        - Reuses engineer_behavioral_features() from ml/preprocess_uci.py.
        - In v2, uses the training-calibrated 0.5% allow-tail quantile threshold
          (score_samples <= tau_if) rather than the 2.0% v1 contamination offset.
        - If supervised classifier predicts 'allow' and IsolationForest flags an outlier,
          sets is_zero_day_anomaly=True and floors Threat Score at 55 (Medium review tier)
          without claiming a confirmed exploit.
        """
        if not self.loaded:
            raise RuntimeError("FirewallEngine artifacts not loaded. Call engine.load() first.")

        df = pd.DataFrame([raw_flow])
        df = engineer_behavioral_features(df)

        if self.model_version == "v1":
            feature_names = self.stage1_bundle["feature_names"]
            X = df[feature_names]
            pipeline = self.stage1_bundle["pipeline"]
            le = self.stage1_bundle["label_encoder"]
            class_names = list(le.classes_)

            probas = pipeline.predict_proba(X)[0]
            pred_idx = int(np.argmax(probas))
            predicted_action = str(class_names[pred_idx])
            prob_dict = {str(c): round(float(p), 4) for c, p in zip(class_names, probas)}

            iso_model = self.stage1_guard["model"]
            raw_anomaly_score = float(iso_model.decision_function(X)[0])
            is_outlier = bool(iso_model.predict(X)[0] == -1)
            is_zero_day_anomaly = bool(predicted_action == "allow" and is_outlier)

            s_min = self.stage1_guard["score_min"]
            s_max = self.stage1_guard["score_max"]
            anomaly_penalty = float(
                np.clip((s_max - raw_anomaly_score) / (s_max - s_min + 1e-9), 0.0, 1.0)
            )
            p_threat = 1.0 - prob_dict.get("allow", 0.0)
            raw_threat = 100.0 * (0.75 * p_threat + 0.25 * anomaly_penalty)
            if is_zero_day_anomaly:
                raw_threat = max(raw_threat, 55.0)
            threat_score = int(np.clip(round(raw_threat), 0, 100))
            feature_profile = "v1_post_firewall_15"
        else:
            feature_names = self.v2_stage1_bundle["feature_names"]
            X = df[feature_names]
            clf = self.v2_stage1_bundle["classifier"]
            class_names = list(self.v2_stage1_bundle["class_names"])

            probas = clf.predict_proba(X)[0]
            pred_idx = int(np.argmax(probas))
            predicted_action = str(class_names[pred_idx])
            prob_dict = {str(c): round(float(p), 4) for c, p in zip(class_names, probas)}

            iso_model = self.v2_stage1_bundle["iforest"]
            tau_if = float(self.v2_stage1_bundle["if_thresholds"][0.005])
            raw_anomaly_score = float(iso_model.score_samples(X)[0])
            is_outlier = bool(raw_anomaly_score <= tau_if)
            is_zero_day_anomaly = bool(predicted_action == "allow" and is_outlier)

            # Only add anomaly penalty when score falls below calibrated 0.5% threshold
            anomaly_penalty = (
                float(np.clip((tau_if - raw_anomaly_score) / (abs(tau_if) + 1e-6), 0.0, 1.0))
                if is_outlier
                else 0.0
            )
            p_threat = 1.0 - prob_dict.get("allow", 0.0)
            raw_threat = 100.0 * (0.85 * p_threat + 0.15 * anomaly_penalty)
            if is_zero_day_anomaly:
                raw_threat = max(raw_threat, 55.0)
            threat_score = int(np.clip(round(raw_threat), 0, 100))
            feature_profile = "v2_post_firewall_audit_15"

        shap_top3 = self._extract_top3_shap(
            self.stage1_explainer, X, feature_names, pred_idx
        )

        return {
            "predicted_action": predicted_action,
            "probabilities": prob_dict,
            "is_zero_day_anomaly": is_zero_day_anomaly,
            "anomaly_score": round(raw_anomaly_score, 4),
            "threat_score": threat_score,
            "tier": score_to_tier(threat_score),
            "shap_top3": shap_top3,
            "model_version": self.model_version,
            "feature_profile": feature_profile,
        }

    def predict_stage2(self, features: dict[str, Any]) -> dict[str, Any]:
        """
        Run Stage 2 Attack Detection & Classification.

        - Accepts full 42-feature UNSW-NB15 schema for backward compatibility.
        - In v2 (v2_stage2_B_tuned), selects the 40 model features (excluding stcpb/dtcpb),
          computes P_raw = 1 - P(Normal), applies serialized isotonic calibration,
          and applies frozen threshold tau = 0.70 with zero binary/multiclass disagreement.
        """
        if not self.loaded:
            raise RuntimeError("FirewallEngine artifacts not loaded. Call engine.load() first.")

        missing = UNSW_REQUIRED_FEATURES - set(features.keys())
        if missing:
            raise ValueError(f"Missing required Stage 2 features: {sorted(missing)}")

        cleaned = dict(features)
        for col in ("proto", "service", "state"):
            if col in cleaned:
                cleaned[col] = str(cleaned[col]).strip().lower()
        if cleaned.get("service") == "-":
            cleaned["service"] = "unknown"

        df = pd.DataFrame([cleaned])

        if self.model_version == "v1":
            bin_proba = self.stage2_binary.predict_proba(df)[0]
            attack_prob = float(bin_proba[1])
            is_attack = bool(attack_prob >= 0.5)

            mc_probas = self.stage2_multiclass.predict_proba(df)[0]
            mc_classes = list(self.stage2_multiclass.named_steps["clf"].classes_)
            mc_idx = int(np.argmax(mc_probas))
            attack_family = str(mc_classes[mc_idx])
            confidence = float(mc_probas[mc_idx])

            if is_attack:
                raw_threat = 100.0 * (0.60 * attack_prob + 0.40 * confidence)
            else:
                raw_threat = 100.0 * attack_prob
            threat_score = int(np.clip(round(raw_threat), 0, 100))

            preprocessor = self.stage2_multiclass.named_steps["preprocessor"]
            X_transformed = preprocessor.transform(df)
            try:
                ohe_names = list(preprocessor.get_feature_names_out())
            except Exception:
                ohe_names = [f"f_{i}" for i in range(X_transformed.shape[1])]

            shap_top3 = self._extract_top3_shap(
                self.stage2_explainer, X_transformed, ohe_names, mc_idx
            )
            return {
                "is_attack": is_attack,
                "attack_family": attack_family,
                "confidence": round(confidence, 4),
                "threat_score": threat_score,
                "tier": score_to_tier(threat_score),
                "shap_top3": shap_top3,
                "model_version": "v1",
                "feature_profile": "v1_full_42",
                "calibrated_attack_probability": None,
                "decision_threshold": 0.5,
            }

        # v2 Unified Multiclass + Isotonic Calibration + Frozen tau*
        v2_feats = self.v2_stage2_bundle["feature_names"]
        df_40 = df[v2_feats]
        pipe = self.v2_stage2_bundle["pipeline"]
        calibrator = self.v2_stage2_bundle["calibrator"]
        tau = float(self.v2_stage2_bundle["threshold"])
        mc_classes = list(self.v2_stage2_bundle["class_names"])
        normal_idx = mc_classes.index("Normal")

        raw_mc_proba = pipe.predict_proba(df_40)[0]
        p_uni_raw = float(1.0 - raw_mc_proba[normal_idx])
        p_clipped = float(np.clip(p_uni_raw, 1e-6, 1.0 - 1e-6))
        cal_attack_prob = float(np.clip(calibrator.predict([p_clipped])[0], 0.0, 1.0))

        is_attack = bool(cal_attack_prob >= tau)
        attack_indices = [i for i in range(len(mc_classes)) if i != normal_idx]

        if is_attack:
            attack_sub = raw_mc_proba[attack_indices]
            sub_sum = float(np.clip(attack_sub.sum(), 1e-12, None))
            cond_probs = attack_sub / sub_sum
            best_local = int(np.argmax(cond_probs))
            mc_idx = attack_indices[best_local]
            attack_family = str(mc_classes[mc_idx])
            # Conditional raw family share (explicitly not an end-to-end calibrated probability)
            confidence = float(cond_probs[best_local])
        else:
            mc_idx = normal_idx
            attack_family = "Normal"
            confidence = float(1.0 - cal_attack_prob)

        # Single calibrated probability mapped directly to 0-100 without double-counting
        threat_score = int(np.clip(round(100.0 * cal_attack_prob), 0, 100))

        preprocessor = pipe.named_steps["preprocessor"]
        X_transformed = preprocessor.transform(df_40)
        try:
            ohe_names = list(preprocessor.get_feature_names_out())
        except Exception:
            ohe_names = [f"f_{i}" for i in range(X_transformed.shape[1])]

        shap_top3 = self._extract_top3_shap(
            self.stage2_explainer, X_transformed, ohe_names, mc_idx
        )

        return {
            "is_attack": is_attack,
            "attack_family": attack_family,
            "confidence": round(confidence, 4),
            "threat_score": threat_score,
            "tier": score_to_tier(threat_score),
            "shap_top3": shap_top3,
            "model_version": "v2",
            "feature_profile": "v2_no_tcp_seq_40",
            "calibrated_attack_probability": round(cal_attack_prob, 4),
            "decision_threshold": tau,
        }


# Shared engine instance initialized at FastAPI startup
engine = FirewallEngine()
