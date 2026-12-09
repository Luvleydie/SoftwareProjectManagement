#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! dpkg -s libmagic1 fonts-dejavu-core >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y --no-install-recommends libmagic1 fonts-dejavu-core
fi
python -m venv backend/.venv
backend/.venv/bin/python -m pip install --disable-pip-version-check -r backend/requirements.txt
npm --prefix frontend ci --no-audit --no-fund
VITE_DATA_MODE=api npm --prefix frontend run build
