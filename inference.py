"""CNN inference shared by the REST service; no training or web dependencies."""
import io
import os
import sys
import threading
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
import torch
CNN = Path(os.environ.get('PLANT_CNN_DIR', Path(__file__).resolve().parent / 'archive/plant_cnn'))
sys.path.insert(0, str(CNN))
from train_cnn import build_model

LIMIT = 10 * 1024 * 1024
lock = threading.Lock()
torch.set_num_threads(2)
checkpoint = torch.load(CNN / 'runs/main/best_model.pt', map_location='cpu', weights_only=True)
classes = sorted(checkpoint['classes'], key=checkpoint['classes'].get)
size = checkpoint['image_size']
model = build_model(len(classes), checkpoint['arch'])
model.load_state_dict(checkpoint['model_state'])
model.eval()


def predict(data):
    with Image.open(io.BytesIO(data)) as image:
        if image.format not in ('JPEG', 'PNG', 'WEBP'):
            raise ValueError('Formats acceptés : JPG, PNG, WebP.')
        if image.width * image.height > 25_000_000:
            raise ValueError('Image trop grande : maximum 25 millions de pixels.')
        image = ImageOps.exif_transpose(image).convert('RGB')
        image = image.resize((size, size), Image.Resampling.BILINEAR)
        array = np.asarray(image, dtype=np.float32).copy()
    tensor = torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0) / 127.5 - 1.0
    with lock, torch.inference_mode():
        scores, indices = model(tensor).softmax(dim=1)[0].topk(3)
    top = [{'class_name': classes[i], 'confidence': score} for i, score in zip(indices.tolist(), scores.tolist())]
    return {**top[0], 'top_k': top, 'model': 'plant_cnn', 'image_size': size}

