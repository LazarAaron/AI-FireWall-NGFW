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
      echo "Usage: bash scripts/setup_linux.sh [--non-interactive] [--recreate-venv] [--force-reinstall]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: bash scripts/setup_linux.sh [--non-interactive] [--recreate-venv] [--force-reinstall]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

OS_NAME="Linux"
DISTRO_ID="unknown"
DISTRO_LIKE=""
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  OS_NAME="${PRETTY_NAME:-Linux}"
  DISTRO_ID="${ID:-unknown}"
  DISTRO_LIKE="${ID_LIKE:-}"
fi
ARCH="$(uname -m)"

echo "=========================================================="
echo "  Aurora Command Setup - $OS_NAME ($ARCH)"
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

find_python313() {
  local candidates=()
  if [ -n "${PYTHON_BIN:-}" ]; then
    candidates+=("$PYTHON_BIN")
  fi
  candidates+=("python3.13" "python3" "$HOME/.pyenv/shims/python3.13" "/usr/local/bin/python3.13")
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
  local candidates=("node")
  for d in "$HOME"/.nvm/versions/node/v22*/bin; do
    if [ -x "$d/node" ]; then
      candidates+=("$d/node")
    fi
  done
  candidates+=("/usr/local/bin/node" "/usr/bin/node")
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

has_libgomp() {
  if command -v ldconfig >/dev/null 2>&1 && ldconfig -p 2>/dev/null | grep -q "libgomp.so.1"; then
    return 0
  fi
  if ls /usr/lib*/libgomp.so.1 /lib*/libgomp.so.1 /usr/lib/*/libgomp.so.1 >/dev/null 2>&1; then
    return 0
  fi
  return 1
}

is_debian_like() {
  [[ "$DISTRO_ID" == "ubuntu" || "$DISTRO_ID" == "debian" || "$DISTRO_LIKE" == *"debian"* || "$DISTRO_LIKE" == *"ubuntu"* ]]
}

# [1/7] Python 3.13 detection & venv/OpenMP check
echo "[1/7] Checking Python 3.13, venv support, and OpenMP runtime..."
PYTHON_EXE="$(find_python313 || true)"
if [ -z "$PYTHON_EXE" ]; then
  if command -v python3 >/dev/null 2>&1; then
    echo "[UNSUPPORTED] Found $(python3 --version 2>/dev/null), but Aurora Command requires Python 3.13." >&2
  else
    echo "[MISSING] Python 3.13 was not found." >&2
  fi

  if [ "$NON_INTERACTIVE" -eq 0 ] && is_debian_like && command -v apt-get >/dev/null 2>&1; then
    if apt-cache show python3.13 >/dev/null 2>&1; then
      if ask_approval "Install python3.13, python3.13-venv, and libgomp1 via sudo apt-get?"; then
        sudo apt-get update && sudo apt-get install -y python3.13 python3.13-venv libgomp1
        PYTHON_EXE="$(find_python313 || true)"
      fi
    else
      echo "[ACTION REQUIRED] python3.13 is not in your default apt repositories." >&2
      echo "  Install Python 3.13 via pyenv, your distro's Python 3.13 package, or https://www.python.org/downloads/ and re-run:" >&2
      echo "  PYTHON_BIN=/path/to/python3.13 bash scripts/setup_linux.sh" >&2
      exit 1
    fi
  fi

  if [ -z "$PYTHON_EXE" ]; then
    echo "[ACTION REQUIRED] Install Python 3.13 (plus venv & libgomp1) and re-run: bash scripts/setup_linux.sh" >&2
    if command -v dnf >/dev/null 2>&1; then
      echo "  Fedora/RHEL hint: sudo dnf install -y python3.13 libgomp" >&2
    elif command -v pacman >/dev/null 2>&1; then
      echo "  Arch hint: ensure Python 3.13 and gcc-libs (libgomp) are installed." >&2
    fi
    exit 1
  fi
fi
echo "[PASS] $($PYTHON_EXE --version) found ($PYTHON_EXE)"

# Verify venv + ensurepip support
if ! "$PYTHON_EXE" -m venv --help >/dev/null 2>&1 || ! "$PYTHON_EXE" -c "import ensurepip" >/dev/null 2>&1; then
  echo "[MISSING] Python venv/ensurepip module is missing for $PYTHON_EXE." >&2
  if [ "$NON_INTERACTIVE" -eq 0 ] && is_debian_like && command -v apt-get >/dev/null 2>&1; then
    if ask_approval "Install python3.13-venv via sudo apt-get?"; then
      sudo apt-get update && sudo apt-get install -y python3.13-venv
    fi
  fi
  if ! "$PYTHON_EXE" -c "import ensurepip" >/dev/null 2>&1; then
    echo "[ACTION REQUIRED] Install Python 3.13 venv support (e.g., sudo apt-get install -y python3.13-venv) and re-run." >&2
    exit 1
  fi
fi

# Verify OpenMP (libgomp1) needed by LightGBM/XGBoost wheels on Linux
if ! has_libgomp; then
  echo "[MISSING] OpenMP shared library (libgomp.so.1) not detected (required by LightGBM/XGBoost)." >&2
  if [ "$NON_INTERACTIVE" -eq 0 ] && is_debian_like && command -v apt-get >/dev/null 2>&1; then
    if ask_approval "Install libgomp1 via sudo apt-get?"; then
      sudo apt-get update && sudo apt-get install -y libgomp1
    fi
  fi
  if ! has_libgomp; then
    echo "[ACTION REQUIRED] Install OpenMP runtime (Ubuntu/Debian: sudo apt-get install -y libgomp1; Fedora: sudo dnf install -y libgomp)." >&2
    exit 1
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
  echo "[ACTION REQUIRED] Install Node.js 22 LTS from https://nodejs.org/ (or via nvm: nvm install 22 && nvm use 22) and re-run: bash scripts/setup_linux.sh" >&2
  exit 1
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
  echo "HINT: If LightGBM/XGBoost fails to load shared libraries on Linux, ensure libgomp1 is installed." >&2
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
echo "  bash scripts/run_linux.sh"
echo "  (Optional: pass --no-browser to skip opening your browser automatically)"
