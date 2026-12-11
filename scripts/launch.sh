#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mode="${MACPULSE_MODE:-native}"
port="${MACPULSE_PORT:-8765}"
install=1
while (( $# )); do
  case "$1" in
    --demo) mode=demo; shift ;;
    --port) port="${2:?Укажите порт}"; shift 2 ;;
    --no-install) install=0; shift ;;
    -h|--help)
      printf 'Использование: %s [--demo] [--port PORT] [--no-install]\n' "$0"
      exit 0 ;;
    *) printf 'Неизвестный параметр: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if [[ "$mode" != native && "$mode" != demo ]]; then
  printf 'MACPULSE_MODE должен быть native или demo.\n' >&2
  exit 2
fi
if [[ ! "$port" =~ ^[0-9]{1,5}$ ]] || (( 10#$port < 1 || 10#$port > 65535 )); then
  printf 'Порт должен быть между 1 и 65535.\n' >&2
  exit 2
fi
if (( install )); then
  if ! command -v uv >/dev/null; then
    printf 'Установите uv и Python 3.12.\n' >&2
    exit 1
  fi
  uv sync --locked --no-dev --python 3.12
  if [[ ! -f frontend/dist/index.html ]]; then
    node -e 'if (process.versions.node.split(".")[0] !== "24") process.exit(1)' || {
      printf 'Для сборки интерфейса установите Node.js 24.\n' >&2
      exit 1
    }
    npm --prefix frontend ci
    npm --prefix frontend run build
  fi
fi
if [[ ! -x .venv/bin/python || ! -f frontend/dist/index.html ]]; then
  printf 'Нет окружения Python или сборки интерфейса. Запустите без --no-install.\n' >&2
  exit 1
fi

export MACPULSE_MODE="$mode" MACPULSE_PORT="$((10#$port))" PYTHONPATH=backend
printf 'MacPulse (%s): http://127.0.0.1:%s\n' "$mode" "$MACPULSE_PORT"
exec .venv/bin/python -m macpulse
