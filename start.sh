#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-${APP_PORT:-8000}}"

# API (پنل) در پس‌زمینه
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "$PORT" &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Worker (ربات + userbot) در پیش‌زمینه
python -m bot.main