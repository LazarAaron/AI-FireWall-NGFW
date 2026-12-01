"""
Verify CPU-only FirewallEngine loading, Stage 1 & Stage 2 inference, and SHAP outputs.
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.engine import FirewallEngine


def main() -> int:
    engine = FirewallEngine(model_version="v2")
    engine.load()

    s1_samples = json.loads(
        (
            PROJECT_ROOT
            / "ml"
            / "experiments"
            / "v2"
            / "release_readiness"
            / "stage1_demo_samples.json"
        ).read_text(encoding="utf-8")
    )
    s2_samples = json.loads(
        (
            PROJECT_ROOT
            / "ml"
            / "experiments"
            / "v2"
            / "release_readiness"
            / "stage2_demo_samples.json"
        ).read_text(encoding="utf-8")
    )

    s1_res = engine.predict_stage1(s1_samples[0]["features"])
    assert s1_res["predicted_action"] in ("allow", "deny", "drop", "reset-both")
    assert len(s1_res["shap_top3"]) == 3

    s2_res = engine.predict_stage2(s2_samples[1]["features"])
    assert isinstance(s2_res["is_attack"], bool)
    assert len(s2_res["shap_top3"]) == 3

    print(
        f"CPU portability check OK: Stage1={s1_res['predicted_action']} "
        f"Stage2={s2_res['attack_family']} (p_atk={s2_res['calibrated_attack_probability']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
