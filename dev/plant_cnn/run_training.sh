#!/usr/bin/env bash
set -euo pipefail

source /home/abdelilah/nlp/bin/activate
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python "$script_dir/train_cnn.py" "$@"
