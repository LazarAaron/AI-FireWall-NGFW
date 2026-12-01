"""Portability, CPU-only inference, LFS/checksum, and startup readiness tests (Phase 4A)."""

import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
from fastapi.testclient import TestClient

from backend.engine import (
    V2_CANDIDATES_DIR,
    V2_MANIFEST_PATH,
    FirewallEngine,
    _check_not_lfs_pointer,
)
from backend.main import app


class PortabilityTests(unittest.TestCase):
    def test_01_manifest_uses_relative_posix_paths_only(self) -> None:
        manifest = json.loads(V2_MANIFEST_PATH.read_text(encoding="utf-8"))
        for key, entry in manifest.items():
            if isinstance(entry, dict) and "path" in entry:
                self.assertNotIn(":\\", entry["path"], f"Drive letter in manifest for {key}")
                self.assertNotIn("\\", entry["path"], f"Backslash in manifest for {key}")

    def test_02_websocket_dependency_installed(self) -> None:
        ws_mod = importlib.import_module("websockets")
        self.assertTrue(hasattr(ws_mod, "__version__"))

    def test_03_git_lfs_pointer_detected(self) -> None:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 123\n")
            tmp_path = Path(tmp.name)
        try:
            with self.assertRaises(RuntimeError) as ctx:
                _check_not_lfs_pointer(tmp_path)
            self.assertIn("Git LFS pointer", str(ctx.exception))
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_04_portable_stage1_matches_original_joblib_predictions(self) -> None:
        samples = json.loads(
            (
                Path(__file__).resolve().parent.parent
                / "ml"
                / "experiments"
                / "v2"
                / "release_readiness"
                / "stage1_demo_samples.json"
            ).read_text(encoding="utf-8")
        )
        engine_portable = FirewallEngine("v2")
        engine_portable.load()

        orig_bundle = joblib.load(V2_CANDIDATES_DIR / "v2_stage1_full_15.joblib")
        for s in samples:
            res_p = engine_portable.predict_stage1(s["features"])
            # Compare against direct original bundle
            from ml.preprocess_uci import engineer_behavioral_features
            import pandas as pd

            X = engineer_behavioral_features(pd.DataFrame([s["features"]]))[orig_bundle["feature_names"]]
            orig_probs = orig_bundle["classifier"].predict_proba(X)[0]
            orig_action = str(orig_bundle["class_names"][int(np.argmax(orig_probs))])
            orig_if = float(orig_bundle["iforest"].score_samples(X)[0])

            self.assertEqual(res_p["predicted_action"], orig_action)
            self.assertAlmostEqual(res_p["anomaly_score"], round(orig_if, 4), places=4)

    def test_05_fail_fast_vs_explicit_degraded_startup(self) -> None:
        with (
            patch.dict(os.environ, {"NGFW_ALLOW_DEGRADED_STARTUP": "0"}, clear=False),
            patch.object(FirewallEngine, "load", side_effect=RuntimeError("Simulated missing artifact")),
        ):
            with self.assertRaises(RuntimeError):
                with TestClient(app):
                    pass

        with (
            patch.dict(os.environ, {"NGFW_ALLOW_DEGRADED_STARTUP": "1"}, clear=False),
            patch.object(FirewallEngine, "load", side_effect=RuntimeError("Simulated missing artifact")),
        ):
            with TestClient(app) as client:
                h = client.get("/health")
                self.assertEqual(h.status_code, 503)
                body = h.json()
                self.assertEqual(body["status"], "degraded")
                self.assertEqual(body["liveness"], "ok")
                self.assertFalse(body["ml_engine_ready"])
                self.assertTrue(body["simulator_ready"])
                self.assertFalse(body["metrics_ready"])

    def test_06_stage2_shap_cache_identity_concurrency_and_bounds(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        from backend.engine import (
            ARTIFACTS_DIR,
            _MAX_EXPLAINER_CACHE_ENTRIES,
            _STAGE2_EXPLAINER_CACHE,
            _get_cached_stage2_explainer,
        )

        e_v1 = FirewallEngine(model_version="v1")
        e_v1.load()
        e_v2 = FirewallEngine(model_version="v2")
        e_v2.load()
        self.assertIsNot(e_v1.stage2_explainer, e_v2.stage2_explainer)

        # Concurrency check across threads
        def _load_v2(_: int) -> FirewallEngine:
            eng = FirewallEngine(model_version="v2")
            eng.load()
            return eng

        with ThreadPoolExecutor(max_workers=4) as pool:
            engines = list(pool.map(_load_v2, range(4)))
        for eng in engines:
            self.assertIs(eng.stage2_explainer, e_v2.stage2_explainer)

        # Changing SHA-256 identity never reuses an outdated explainer, and cache stays bounded
        clf_v1 = e_v1.stage2_multiclass.named_steps["clf"]
        v1_path = ARTIFACTS_DIR / "stage2_multiclass_model.joblib"
        with patch("backend.engine.shap.TreeExplainer", side_effect=lambda c: object()):
            for idx in range(_MAX_EXPLAINER_CACHE_ENTRIES + 2):
                _get_cached_stage2_explainer("v1", v1_path, clf_v1, file_sha256=f"fake_{idx}")
        self.assertLessEqual(len(_STAGE2_EXPLAINER_CACHE), _MAX_EXPLAINER_CACHE_ENTRIES)
        # Clean synthetic entries so subsequent tests keep real explainers
        for k in list(_STAGE2_EXPLAINER_CACHE.keys()):
            if str(k[2]).startswith("fake_"):
                _STAGE2_EXPLAINER_CACHE.pop(k, None)


if __name__ == "__main__":
    unittest.main()
