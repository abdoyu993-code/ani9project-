#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
exec "${AGRIAI_PYTHON:-/home/abdelilah/nlp/bin/python}" -m streamlit run streamlit_app.py "$@"
