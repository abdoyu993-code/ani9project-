#!/usr/bin/env bash
# Démarre la plateforme AURA (dev) : API + dashboard HTML avec le CNN PlantCNN,
# et le chatbot AURA dans Streamlit. Ctrl+C arrête les deux.
set -euo pipefail
cd -- "$(dirname -- "$0")"

PYTHON="${AGRIAI_PYTHON:-/home/abdelilah/nlp/bin/python}"
API_PORT="${AURA_API_PORT:-8100}"
CHAT_PORT="${AURA_CHAT_PORT:-8601}"
export PLANT_CNN_DIR="${PLANT_CNN_DIR:-$PWD/plant_cnn}"
export AURA_CHAT_PORT="$CHAT_PORT"
export AURA_API_URL="http://127.0.0.1:$API_PORT"
MODEL="$PLANT_CNN_DIR/runs/main/best_model.pt"

if [[ ! -f "$MODEL" ]]; then
  echo "Erreur : modèle CNN introuvable : $MODEL" >&2
  echo "Entraînez-le avec : $PYTHON plant_cnn/train_cnn.py" >&2
  exit 1
fi

# Vérifie que le checkpoint est bien le CNN PlantCNN avant de lancer quoi que ce soit.
"$PYTHON" - "$MODEL" <<'EOF'
import json, sys
from pathlib import Path
import torch
path = Path(sys.argv[1])
checkpoint = torch.load(path, map_location="cpu", weights_only=True)
if checkpoint.get("arch") != "plantcnn":
    sys.exit(f"Erreur : {path} n'est pas le modèle PlantCNN (arch={checkpoint.get('arch')!r}).")
line = (f"Modèle CNN : PlantCNN, {len(checkpoint['classes'])} classes, "
        f"{checkpoint['image_size']}x{checkpoint['image_size']}, époque {checkpoint['epoch']}")
metrics = path.with_name("metrics.json")
if metrics.exists():
    test = json.loads(metrics.read_text(encoding="utf-8"))["test"]
    line += f", test accuracy {test['accuracy']:.2%}"
print(line, flush=True)
EOF

"$PYTHON" server.py --port "$API_PORT" "$@" &
API_PID=$!
"$PYTHON" -m streamlit run streamlit_app.py --server.port "$CHAT_PORT" &
CHAT_PID=$!
trap 'kill "$API_PID" "$CHAT_PID" 2>/dev/null || true' EXIT INT TERM

echo "Dashboard AURA : http://127.0.0.1:$API_PORT/"
echo "Chatbot AURA (Streamlit) : http://127.0.0.1:$CHAT_PORT/"
wait -n "$API_PID" "$CHAT_PID"
