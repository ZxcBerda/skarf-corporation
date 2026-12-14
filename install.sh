#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

say() { printf '\n[SKARFNET] %s\n' "$*"; }
fail() { say "ERROR: $*" >&2; exit 1; }

if [[ -z "${PREFIX:-}" || ! -x "${PREFIX}/bin/bash" ]]; then
  fail 'This installer is for Termux on Android. No root access is required.'
fi
arch="$(uname -m)"
case "$arch" in aarch64|arm64) ;; *) fail "This build targets Android ARM64; detected ${arch}." ;; esac

if ! command -v pkg >/dev/null 2>&1; then fail 'Termux pkg manager was not found.'; fi
if ! command -v python >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1; then
  say 'Installing the missing Termux Python/Git packages…'
  pkg install -y python git
fi
command -v python >/dev/null 2>&1 || fail 'Python is unavailable after pkg install.'
command -v git >/dev/null 2>&1 || fail 'Git is unavailable after pkg install.'
python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)' || fail 'Python 3.12 or newer is required. Update Termux packages and retry.'

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
[[ -f "$ROOT/requirements-termux.txt" && -f "$ROOT/skarfnet/__main__.py" ]] || fail 'Project files were not found. Run this script from the cloned SkarfNet repository.'
VENV="$ROOT/.venv"
if [[ -e "$VENV" && ! -d "$VENV" ]]; then fail '.venv exists as a non-directory; it was left untouched.'; fi
if [[ -d "$VENV" && ! -x "$VENV/bin/python" ]]; then fail '.venv exists but is incomplete; it was left untouched. Rename it manually before retrying.'; fi
if [[ ! -x "$VENV/bin/python" ]]; then
  say 'Creating the project virtual environment…'
  python -m venv "$VENV"
fi

say 'Installing lightweight terminal dependencies…'
export DISABLE_SQLALCHEMY_CEXT=1
export PIP_DISABLE_PIP_VERSION_CHECK=1
"$VENV/bin/python" -m pip install -r "$ROOT/requirements-termux.txt"

DATA_DIR="$HOME/.local/share/skarfnet"
mkdir -p "$DATA_DIR"
export SKARFNET_DATA_DIR="$DATA_DIR"
(
  cd "$ROOT"
  "$VENV/bin/python" -c 'import httpx, rich, textual, typer, sqlalchemy; from backend.database import init_db; init_db(); print("SkarfNet core check passed")'
)
"$VENV/bin/python" -m skarfnet --version >/dev/null

launcher="$PREFIX/bin/skarfnet"
if [[ -e "$launcher" ]] && ! grep -q '^# managed-by-skarfnet$' "$launcher" 2>/dev/null; then
  fail "$launcher already exists and is not managed by SkarfNet; it was left untouched. Choose another install location or remove that file yourself."
fi
quote_sh() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }
root_q="$(quote_sh "$ROOT")"
data_q="$(quote_sh "$DATA_DIR")"
tmp="$(mktemp "${PREFIX}/bin/.skarfnet.XXXXXX")"
trap 'rm -f -- "${tmp:-}"' EXIT
cat > "$tmp" <<EOF
#!/data/data/com.termux/files/usr/bin/sh
# managed-by-skarfnet
SKARFNET_DATA_DIR=$data_q
export SKARFNET_DATA_DIR
cd $root_q
exec $root_q/.venv/bin/python -m skarfnet "\$@"
EOF
chmod 700 "$tmp"
mv -f -- "$tmp" "$launcher"
trap - EXIT

say 'Install complete. Launch the interactive terminal with: skarfnet'
say "Local data: $DATA_DIR"
say 'Reports stay in Termux private storage. Use termux-open-url for system browser links.'
