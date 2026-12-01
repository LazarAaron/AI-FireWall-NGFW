"""
Curated Demonstration Sample Registry & Bounded Run Store (Phase 3D.3).

Loads the 18 frozen benchmark demonstration samples from
ml/experiments/v2/release_readiness/ using a fixed server-side allowlist.
Never accepts arbitrary file paths, never passes ground-truth labels into
model inference, and never executes firewall commands.
"""

from __future__ import annotations

import json
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any


RELEASE_READINESS_DIR = (
    Path(__file__).resolve().parent.parent
    / "ml"
    / "experiments"
    / "v2"
    / "release_readiness"
)

MANIFEST_PATH = RELEASE_READINESS_DIR / "demonstration_manifest.json"
STAGE1_SAMPLES_PATH = RELEASE_READINESS_DIR / "stage1_demo_samples.json"
STAGE2_SAMPLES_PATH = RELEASE_READINESS_DIR / "stage2_demo_samples.json"

MAX_RUN_RECORDS = 256
RUN_TTL_SECONDS = 3600.0

SAMPLE_METADATA: dict[str, dict[str, str]] = {
    "s1_allow_normal": {
        "title": "Normal Permitted Flow (DNS)",
        "category": "Baseline Policy",
    },
    "s1_deny_blocked": {
        "title": "Blocked Unsolicited Flow (Deny)",
        "category": "Blocked Policy",
    },
    "s1_drop_blocked": {
        "title": "Silent Probe Discard (SMB Drop)",
        "category": "Blocked Policy",
    },
    "s1_reset_both_correct": {
        "title": "Rare Session Reset (reset-both)",
        "category": "Rare Class",
    },
    "s1_allow_anomaly_review": {
        "title": "Permitted Flow Flagged for Anomaly Review",
        "category": "Anomaly Review",
    },
    "s1_misclassified_error": {
        "title": "Stage 1 Policy Misclassification Case",
        "category": "Error Case",
    },
    "s2_normal_correct": {
        "title": "Benign Baseline Traffic (Normal)",
        "category": "Normal Baseline",
    },
    "s2_dos_correct": {
        "title": "Denial-of-Service Attack (DoS)",
        "category": "Attack Detection",
    },
    "s2_exploits_correct": {
        "title": "Active Payload Exploitation (Exploits)",
        "category": "Attack Detection",
    },
    "s2_generic_correct": {
        "title": "Automated Signature Probing (Generic)",
        "category": "Attack Detection",
    },
    "s2_recon_correct": {
        "title": "Network Reconnaissance Sweep",
        "category": "Attack Detection",
    },
    "s2_wrong_family": {
        "title": "Attack Detected, Wrong Attack Family",
        "category": "Family Mismatch",
    },
    "s2_false_positive_normal": {
        "title": "Normal Flow False Positive",
        "category": "False Positive",
    },
    "s2_false_negative_attack": {
        "title": "Missed Attack False Negative",
        "category": "False Negative",
    },
    "s2_uncertain_review": {
        "title": "Borderline Threshold Uncertainty Case",
        "category": "Uncertain Review",
    },
    "s2_rare_worms": {
        "title": "Rare Attack Class: Worms",
        "category": "Rare Class",
    },
    "s2_rare_analysis": {
        "title": "Rare Attack Class: Analysis",
        "category": "Rare Class",
    },
    "s2_rare_backdoor": {
        "title": "Rare Attack Class: Backdoor",
        "category": "Rare Class",
    },
}


class DemoRegistry:
    """In-memory registry for the 18 curated demo samples and bounded run records."""

    def __init__(self) -> None:
        self._samples: dict[str, dict[str, Any]] = {}
        self._allowlist: tuple[str, ...] = ()
        self._runs: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.loaded = False

    def load(self) -> None:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        allowlist = list(manifest["stage1_sample_ids"]) + list(manifest["stage2_sample_ids"])

        s1_list = json.loads(STAGE1_SAMPLES_PATH.read_text(encoding="utf-8"))
        s2_list = json.loads(STAGE2_SAMPLES_PATH.read_text(encoding="utf-8"))

        samples_by_id: dict[str, dict[str, Any]] = {}
        for item in s1_list + s2_list:
            sid = str(item["sample_id"])
            if sid in allowlist:
                samples_by_id[sid] = item

        missing = [sid for sid in allowlist if sid not in samples_by_id]
        if missing:
            raise RuntimeError(f"Missing demo samples from release_readiness: {missing}")

        self._samples = samples_by_id
        self._allowlist = tuple(allowlist)
        self.loaded = True

    def list_scenarios(self) -> dict[str, Any]:
        if not self.loaded:
            self.load()

        stage1: list[dict[str, Any]] = []
        stage2: list[dict[str, Any]] = []

        for sid in self._allowlist:
            raw = self._samples[sid]
            stage = int(raw["stage"])
            meta = SAMPLE_METADATA.get(sid, {})
            provenance = (
                "UCI Internet Firewall (Holdout Benchmark)"
                if stage == 1
                else "UNSW-NB15 (Official Test Benchmark)"
            )
            entry = {
                "sample_id": sid,
                "stage": stage,
                "title": meta.get("title", sid),
                "description": str(raw.get("scenario_description", "")),
                "dataset_provenance": provenance,
                "category": meta.get("category", "Benchmark"),
            }
            if stage == 1:
                stage1.append(entry)
            else:
                stage2.append(entry)

        return {
            "total": len(stage1) + len(stage2),
            "stage1": stage1,
            "stage2": stage2,
        }

    def get_sample(self, sample_id: str) -> dict[str, Any] | None:
        if not self.loaded:
            self.load()
        if sample_id not in self._samples:
            return None
        return self._samples[sample_id]

    def extract_features(self, sample_id: str) -> dict[str, Any] | None:
        sample = self.get_sample(sample_id)
        if sample is None:
            return None
        return dict(sample["features"])

    def record_run(
        self,
        sample_id: str,
        stage: int,
        prediction: dict[str, Any],
    ) -> str:
        self._prune_expired()
        run_id = str(uuid.uuid4())
        self._runs[run_id] = {
            "run_id": run_id,
            "sample_id": sample_id,
            "stage": stage,
            "prediction": prediction,
            "created_at": time.monotonic(),
        }
        while len(self._runs) > MAX_RUN_RECORDS:
            self._runs.popitem(last=False)
        return run_id

    def get_run(self, run_id: str, sample_id: str) -> dict[str, Any] | None:
        self._prune_expired()
        record = self._runs.get(run_id)
        if record is None:
            return None
        if record["sample_id"] != sample_id:
            return None
        return record

    def _prune_expired(self) -> None:
        now = time.monotonic()
        expired_keys = [
            key
            for key, val in self._runs.items()
            if (now - float(val["created_at"])) > RUN_TTL_SECONDS
        ]
        for key in expired_keys:
            self._runs.pop(key, None)


def build_reveal_comparison(
    sample: dict[str, Any],
    prediction: dict[str, Any],
) -> dict[str, Any]:
    """Compare stored prediction against actual dataset label without modifying model state."""
    stage = int(sample["stage"])
    actual_label = str(sample["ground_truth"])

    if stage == 1:
        pred_action = str(prediction.get("predicted_action", ""))
        is_anomaly = bool(prediction.get("is_zero_day_anomaly", False))
        matches = pred_action == actual_label

        if matches and not is_anomaly:
            explanation = (
                f"Exact match: Stage 1 predicted '{pred_action}', which matches the "
                f"dataset action '{actual_label}'."
            )
        elif matches and is_anomaly:
            explanation = (
                f"Policy action matched '{actual_label}', while the Isolation Forest guard "
                f"additionally flagged this flow as a behavioral outlier for administrator review "
                f"(note: an anomaly flag is not proof of a zero-day exploit)."
            )
        else:
            explanation = (
                f"Mismatch: Stage 1 predicted '{pred_action}', whereas the recorded UCI "
                f"firewall action was '{actual_label}'. Full-feature Stage 1 is a post-firewall "
                f"log audit model and can still misclassify borderline flows."
            )

        return {
            "actual_label": actual_label,
            "actual_is_attack": None,
            "matches_ground_truth": matches,
            "binary_matches_ground_truth": None,
            "family_matches_ground_truth": None,
            "comparison_explanation": explanation,
        }

    # Stage 2: explicitly separate binary attack detection from attack-family classification
    actual_is_attack = bool(sample.get("ground_truth_is_attack", actual_label != "Normal"))
    pred_is_attack = bool(prediction.get("is_attack", False))
    pred_family = str(prediction.get("attack_family", "Normal"))

    binary_match = pred_is_attack == actual_is_attack
    family_match = pred_family == actual_label
    exact_match = binary_match and family_match

    if exact_match:
        if actual_is_attack:
            explanation = (
                f"Exact match: Stage 2 detected an attack above threshold tau and correctly "
                f"classified the attack family as '{actual_label}'."
            )
        else:
            explanation = (
                "Exact match: Stage 2 classified this flow as 'Normal' below the attack "
                "threshold, matching the benign dataset label."
            )
    elif binary_match and not family_match:
        explanation = (
            f"Binary detection was CORRECT (Attack), but the attack family was INCORRECT: "
            f"Stage 2 predicted '{pred_family}' whereas the actual UNSW-NB15 category is "
            f"'{actual_label}'."
        )
    elif not pred_is_attack and actual_is_attack:
        explanation = (
            f"False Negative: Stage 2 predicted 'Normal' (below decision threshold), missing "
            f"an actual '{actual_label}' attack flow."
        )
    else:
        explanation = (
            f"False Positive: Stage 2 flagged this flow as '{pred_family}', whereas the actual "
            f"dataset label is '{actual_label}'. Remember that Stage 2 has a 16.05% Normal FPR "
            f"on the official UNSW-NB15 test partition."
        )

    return {
        "actual_label": actual_label,
        "actual_is_attack": actual_is_attack,
        "matches_ground_truth": exact_match,
        "binary_matches_ground_truth": binary_match,
        "family_matches_ground_truth": family_match,
        "comparison_explanation": explanation,
    }


def extract_feature_values_for_shap(
    shap_top3: list[dict[str, Any]],
    features: dict[str, Any],
) -> list[dict[str, Any]]:
    """Attach raw input feature values to SHAP drivers when the feature name maps cleanly."""
    enriched: list[dict[str, Any]] = []
    for item in shap_top3:
        feat_name = str(item.get("feature", "unknown"))
        impact = float(item.get("impact", 0.0))
        value: Any = None
        if feat_name in features:
            value = features[feat_name]
        elif feat_name.startswith("num__"):
            base = feat_name[len("num__") :]
            if base in features:
                value = features[base]
        elif feat_name.startswith("cat__"):
            rest = feat_name[len("cat__") :]
            for col in ("proto", "service", "state"):
                if rest.startswith(f"{col}_") and col in features:
                    value = features[col]
                    break
        enriched.append({"feature": feat_name, "impact": impact, "value": value})
    return enriched


demo_registry = DemoRegistry()
