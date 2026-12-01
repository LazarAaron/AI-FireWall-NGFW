#!/usr/bin/env bash
set -euo pipefail

NON_INTERACTIVE=0
RECREATE_VENV=0
FORCE_REINSTALL=0

for arg in "$@"; do
  case "$arg" in
    --non-interactive) NON_INTERACTIVE=1 ;;
    --recreate-venv) RECREATE_VENV=1 ;;
    --force-reinstall) FORCE_REINSTALL=1 ;;
    -h|--help)
      echo "Usage: bash scripts/setup_macos.sh [--non-interactive] [--recreate-venv] [--force-reinstall]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: bash scripts/setup_macos.sh [--non-interactive] [--recreate-venv] [--force-reinstall]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

MAC_VER="$(sw_vers -productVersion 2>/dev/null || echo 'unknown')"
ARCH="$(uname -m)"
ARCH_LABEL="$ARCH"
if [ "$ARCH" = "arm64" ]; then
  ARCH_LABEL="Apple Silicon (arm64)"
elif [ "$ARCH" = "x86_64" ]; then
  ARCH_LABEL="Intel (x86_64)"
fi

echo "=========================================================="
echo "  Aurora Command Setup - macOS $MAC_VER ($ARCH_LABEL)"
echo "  Project Root: $REPO_ROOT"
echo "=========================================================="

ask_approval() {
  local prompt="$1"
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    return 1
  fi
  read -r -p "$prompt [y/N]: " reply
  case "$reply" in
    [yY]|[yY][eE][sS]) return 0 ;;
    *) return 1 ;;
  esac
}

find_brew() {
  for cand in "brew" "/opt/homebrew/bin/brew" "/usr/local/bin/brew"; do
    if command -v "$cand" >/dev/null 2>&1; then
      command -v "$cand"
      return 0
    elif [ -x "$cand" ]; then
      echo "$cand"
      return 0
    fi
  done
  return 1
}

find_python313() {
  local candidates=()
  if [ -n "${PYTHON_BIN:-}" ]; then
    candidates+=("$PYTHON_BIN")
  fi
  candidates+=(
    "python3.13"
    "/opt/homebrew/bin/python3.13"
    "/usr/local/bin/python3.13"
    "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13"
    "$HOME/.pyenv/shims/python3.13"
    "python3"
  )
  for cand in "${candidates[@]}"; do
    if command -v "$cand" >/dev/null 2>&1; then
      local resolved
      resolved="$(command -v "$cand")"
      if "$resolved" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)" 2>/dev/null; then
        echo "$resolved"
        return 0
      fi
    elif [ -x "$cand" ]; then
      if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)" 2>/dev/null; then
        echo "$cand"
        return 0
      fi
    fi
  done
  return 1
}

find_node22() {
  local candidates=(
    "node"
    "/opt/homebrew/opt/node@22/bin/node"
    "/usr/local/opt/node@22/bin/node"
  )
  for d in "$HOME"/.nvm/versions/node/v22*/bin; do
    if [ -x "$d/node" ]; then
      candidates+=("$d/node")
    fi
  done
  for cand in "${candidates[@]}"; do
    if command -v "$cand" >/dev/null 2>&1; then
      local resolved
      resolved="$(command -v "$cand")"
      local ver
      ver="$("$resolved" -v 2>/dev/null || true)"
      if [[ "$ver" =~ ^v22\. ]]; then
        echo "$resolved"
        return 0
      fi
    elif [ -x "$cand" ]; then
      local ver
      ver="$("$cand" -v 2>/dev/null || true)"
      if [[ "$ver" =~ ^v22\. ]]; then
        echo "$cand"
        return 0
      fi
    fi
  done
  return 1
}

has_libomp() {
  for p in "/opt/homebrew/opt/libomp/lib/libomp.dylib" "/usr/local/opt/libomp/lib/libomp.dylib" "/opt/local/lib/libomp/libomp.dylib"; do
    if [ -f "$p" ]; then
      return 0
    fi
  done
  return 1
}

BREW_BIN="$(find_brew || true)"

# [1/7] Python 3.13 & OpenMP detection
echo "[1/7] Checking Python 3.13 and OpenMP runtime..."
PYTHON_EXE="$(find_python313 || true)"
if [ -z "$PYTHON_EXE" ]; then
  if command -v python3 >/dev/null 2>&1; then
    echo "[UNSUPPORTED] Found $(python3 --version 2>/dev/null), but Aurora Command requires Python 3.13." >&2
  else
    echo "[MISSING] Python 3.13 was not found." >&2
  fi

  if [ -n "$BREW_BIN" ] && [ "$NON_INTERACTIVE" -eq 0 ]; then
    if ask_approval "Install Python 3.13 via Homebrew ($BREW_BIN install python@3.13)?"; then
      "$BREW_BIN" install python@3.13
      PYTHON_EXE="$(find_python313 || true)"
    fi
  fi

  if [ -z "$PYTHON_EXE" ]; then
    echo "[ACTION REQUIRED] Install Python 3.13:" >&2
    if [ -n "$BREW_BIN" ]; then
      echo "  brew install python@3.13" >&2
    else
      echo "  1. Official macOS installer: https://www.python.org/downloads/macos/" >&2
      echo "  2. Or install Homebrew (https://brew.sh) and run: brew install python@3.13" >&2
    fi
    exit 1
  fi
fi
echo "[PASS] $($PYTHON_EXE --version) found ($PYTHON_EXE)"

# Check OpenMP (libomp) used by LightGBM/XGBoost on macOS
if ! has_libomp; then
  echo "[WARN] Homebrew libomp (OpenMP) not found in standard paths; LightGBM may require it on macOS."
  if [ -n "$BREW_BIN" ] && [ "$NON_INTERACTIVE" -eq 0 ]; then
    if ask_approval "Install OpenMP runtime via Homebrew ($BREW_BIN install libomp)?"; then
      "$BREW_BIN" install libomp
    fi
  elif [ -z "$BREW_BIN" ]; then
    echo "  If LightGBM fails to import later, install Homebrew (https://brew.sh) and run: brew install libomp"
  fi
fi

# [2/7] Node.js 22 and npm detection
echo "[2/7] Checking Node.js 22 and npm..."
NODE_EXE="$(find_node22 || true)"
if [ -z "$NODE_EXE" ]; then
  if command -v node >/dev/null 2>&1; then
    echo "[UNSUPPORTED] Found Node.js $(node -v), but Node.js 22 LTS is required (.nvmrc)." >&2
  else
    echo "[MISSING] Node.js 22 LTS was not found." >&2
  fi

  if [ -n "$BREW_BIN" ] && [ "$NON_INTERACTIVE" -eq 0 ]; then
    if ask_approval "Install Node.js 22 via Homebrew ($BREW_BIN install node@22)?"; then
      "$BREW_BIN" install node@22
      NODE_EXE="$(find_node22 || true)"
    fi
  fi

  if [ -z "$NODE_EXE" ]; then
    echo "[ACTION REQUIRED] Install Node.js 22 LTS:" >&2
    if [ -n "$BREW_BIN" ]; then
      echo "  brew install node@22" >&2
    else
      echo "  Official macOS installer: https://nodejs.org/ (Node 22 LTS)" >&2
    fi
    exit 1
  fi
fi
NODE_DIR="$(dirname "$NODE_EXE")"
export PATH="$NODE_DIR:$PATH"
if ! command -v npm >/dev/null 2>&1; then
  echo "[MISSING] npm was not found alongside $NODE_EXE." >&2
  exit 1
fi
echo "[PASS] Node.js $("$NODE_EXE" -v) found"
echo "[PASS] npm $(npm --version) available"

# [3/7] Virtual environment creation / recovery
echo "[3/7] Preparing project-local .venv..."
VENV_DIR="$REPO_ROOT/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"

NEED_VENV=0
if [ "$RECREATE_VENV" -eq 1 ] && [ -d "$VENV_DIR" ]; then
  rm -rf "$VENV_DIR"
  NEED_VENV=1
elif [ ! -x "$VENV_PYTHON" ]; then
  NEED_VENV=1
else
  if ! "$VENV_PYTHON" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)" 2>/dev/null || ! "$VENV_PYTHON" -m pip --version >/dev/null 2>&1; then
    echo "[WARN] Existing .venv is corrupted or uses a different Python version."
    if [ "$NON_INTERACTIVE" -eq 1 ] || ask_approval "Recreate .venv cleanly without touching project data?"; then
      rm -rf "$VENV_DIR"
      NEED_VENV=1
    else
      echo "Cannot continue with corrupted .venv. Re-run with --recreate-venv." >&2
      exit 1
    fi
  fi
fi

if [ "$NEED_VENV" -eq 1 ]; then
  "$PYTHON_EXE" -m venv "$VENV_DIR"
fi
echo "[PASS] Project-local .venv ready"

# [4/7] Backend dependency installation
echo "[4/7] Checking/installing Python runtime dependencies from requirements.txt..."
ENV_VALID=0
if [ "$FORCE_REINSTALL" -eq 0 ] && "$VENV_PYTHON" "$REPO_ROOT/scripts/check_environment.py" >/dev/null 2>&1; then
  ENV_VALID=1
fi
if [ "$ENV_VALID" -eq 0 ]; then
  "$VENV_PYTHON" -m pip install --upgrade pip
  "$VENV_PYTHON" -m pip install -r "$REPO_ROOT/requirements.txt"
fi
echo "[PASS] Python dependencies installed"

# [5/7] Frontend dependency installation
echo "[5/7] Installing frontend dependencies via npm ci..."
SKIP_NPM=0
if [ "$FORCE_REINSTALL" -eq 0 ] && [ -f "$REPO_ROOT/frontend/node_modules/.package-lock.json" ]; then
  if (cd "$REPO_ROOT/frontend" && npm ls --depth=0 >/dev/null 2>&1); then
    SKIP_NPM=1
  fi
fi
if [ "$SKIP_NPM" -eq 0 ]; then
  (cd "$REPO_ROOT/frontend" && npm ci)
fi
echo "[PASS] Frontend dependencies installed"

# [6/7] Environment & artifact integrity verification
echo "[6/7] Verifying environment, WebSockets, and model SHA-256 checksums..."
if ! "$VENV_PYTHON" "$REPO_ROOT/scripts/check_environment.py"; then
  echo "HINT: On macOS, if LightGBM fails to load libomp, install OpenMP with: brew install libomp" >&2
  exit 1
fi
echo "[PASS] Stage 1 model verified"
echo "[PASS] Stage 2 model verified"

# [7/7] CPU inference smoke test
echo "[7/7] Running CPU-only inference verification..."
"$VENV_PYTHON" "$REPO_ROOT/scripts/verify_portability.py"
echo "[PASS] CPU inference passed"

echo ""
echo "[READY] Installation complete"
echo "Launch Aurora Command with one command:"
echo "  bash scripts/run_macos.sh"
echo "  (Optional: pass --no-browser to skip opening your browser automatically)"
