"""
Verify Python, ML, WebSocket, and model artifact readiness without CUDA or GPU drivers.
"""

import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = (
    PROJECT_ROOT / "ml" / "experiments" / "v2" / "final_evaluation" / "candidate_artifact_manifest.json"
)

REQUIRED_MODULES = (
    "fastapi",
    "uvicorn",
    "websockets",
    "pydantic",
    "multipart",
    "numpy",
    "scipy",
    "pandas",
    "sklearn",
    "xgboost",
    "lightgbm",
    "shap",
    "joblib",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    print(f"Python: {sys.version.split()[0]} ({sys.platform})")
    if sys.version_info[:2] != (3, 13):
        print(
            f"ERROR: Unsupported Python {sys.version_info.major}.{sys.version_info.minor}. "
            "This release is verified only on Python 3.13 (matching .python-version and requirements.txt)."
        )
        return 1

    missing = []
    for mod in REQUIRED_MODULES:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "installed")
            print(f"  [OK] {mod}: {ver}")
        except ImportError as exc:
            print(f"  [MISSING] {mod}: {exc}")
            missing.append(mod)

    if missing:
        print(f"ERROR: Missing required packages: {missing}")
        return 1

    try:
        importlib.import_module("uvicorn.protocols.websockets.auto")
        print("  [OK] uvicorn WebSocket transport available.")
    except ImportError as exc:
        print(f"ERROR: Uvicorn WebSocket transport unavailable: {exc}")
        return 1

    if not MANIFEST_PATH.exists():
        print(f"ERROR: Manifest missing at {MANIFEST_PATH}")
        return 1

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    portable_files = manifest.get("v2_stage1_full_15_portable", {}).get("files", {})
    portable_dir = (
        PROJECT_ROOT / "ml" / "experiments" / "v2" / "final_evaluation" / "candidate_models" / "v2_stage1_full_15_portable"
    )
    for fname, spec in portable_files.items():
        fpath = portable_dir / fname
        if not fpath.exists():
            print(f"ERROR: Missing portable Stage 1 file: {fpath}")
            return 1
        head = fpath.read_bytes()[:64]
        if head.startswith(b"version https://git-lfs.github.com/spec/v1"):
            print(f"ERROR: {fpath.name} is an unresolved Git LFS pointer. Run 'git lfs pull'.")
            return 1
        if sha256_file(fpath) != spec["sha256"]:
            print(f"ERROR: Checksum mismatch for {fpath}")
            return 1
    print("  [OK] Portable Stage 1 bundle checksums verified.")

    s2_spec = manifest.get("v2_stage2_B_tuned", {})
    s2_path = PROJECT_ROOT / s2_spec.get("path", "")
    if not s2_path.exists():
        print(f"ERROR: Missing Stage 2 bundle: {s2_path}")
        return 1
    if s2_path.read_bytes()[:64].startswith(b"version https://git-lfs.github.com/spec/v1"):
        print("ERROR: v2_stage2_B_tuned.joblib is a Git LFS pointer. Run 'git lfs pull'.")
        return 1
    if sha256_file(s2_path) != s2_spec.get("sha256"):
        print("ERROR: Checksum mismatch for v2_stage2_B_tuned.joblib")
        return 1
    print("  [OK] Stage 2 bundle checksum verified.")
    print("Environment check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
