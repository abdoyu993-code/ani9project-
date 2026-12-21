#!/usr/bin/env bash
# Démarre la plateforme AURA avec le modèle CNN PlantCNN (archive/plant_cnn/runs/main).
set -euo pipefail
cd -- "$(dirname -- "$0")"

PYTHON="${AGRIAI_PYTHON:-/home/abdelilah/nlp/bin/python}"
export PLANT_CNN_DIR="${PLANT_CNN_DIR:-$PWD/archive/plant_cnn}"
MODEL="$PLANT_CNN_DIR/runs/main/best_model.pt"

if [[ ! -f "$MODEL" ]]; then
  echo "Erreur : modèle CNN introuvable : $MODEL" >&2
  echo "Entraînez-le avec : $PYTHON archive/plant_cnn/train_cnn.py" >&2
  exit 1
fi

# Vérifie que le checkpoint est bien le CNN PlantCNN avant de lancer le serveur.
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

echo "Démarrage de la plateforme AURA (CPU)…"
exec "$PYTHON" server.py "$@"
