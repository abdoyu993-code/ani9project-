#!/usr/bin/env python3
"""Entraîne le CNN PlantCNN (à partir de zéro) sur les manifestes créés par prepare_dataset.py."""

import argparse
import csv
import json
import random
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageOps
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset


BASE_DIR = Path(__file__).resolve().parent


class PlantDataset(Dataset):
    def __init__(self, root, rows, size, augment=False):
        self.root, self.rows, self.size, self.augment = root, rows, size, augment

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        with Image.open(self.root / row["path"]) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            if self.augment and random.random() < 0.7:
                scale = random.uniform(0.75, 1.0)
                w, h = image.size
                cw, ch = int(w * scale), int(h * scale)
                left, top = random.randint(0, w - cw), random.randint(0, h - ch)
                image = image.crop((left, top, left + cw, top + ch))
            image = image.resize((self.size, self.size), Image.Resampling.BILINEAR)
            if self.augment:
                if random.random() < 0.5:
                    image = ImageOps.mirror(image)
                if random.random() < 0.5:
                    image = ImageOps.flip(image)
                image = image.rotate(random.uniform(-15, 15),
                                     resample=Image.Resampling.BILINEAR,
                                     fillcolor=(110, 110, 110))
                image = ImageEnhance.Brightness(image).enhance(random.uniform(0.85, 1.15))
                image = ImageEnhance.Contrast(image).enhance(random.uniform(0.9, 1.1))
                image = ImageEnhance.Color(image).enhance(random.uniform(0.85, 1.15))
            array = np.asarray(image, dtype=np.float32).copy()
        tensor = torch.from_numpy(array).permute(2, 0, 1) / 127.5 - 1.0
        return tensor, int(row["label"]), index


class BasicBlock(nn.Module):
    """Bloc ResNet ; noms de paramètres compatibles avec torchvision."""

    def __init__(self, in_channels, out_channels, stride=1):
        super().__init__()
        self.conv1 = nn.Conv2d(in_channels, out_channels, 3, stride, 1, bias=False)
        self.bn1 = nn.BatchNorm2d(out_channels)
        self.relu = nn.ReLU(inplace=True)
        self.conv2 = nn.Conv2d(out_channels, out_channels, 3, 1, 1, bias=False)
        self.bn2 = nn.BatchNorm2d(out_channels)
        self.downsample = None
        if stride != 1 or in_channels != out_channels:
            self.downsample = nn.Sequential(nn.Conv2d(in_channels, out_channels, 1, stride, bias=False),
                                            nn.BatchNorm2d(out_channels))

    def forward(self, x):
        identity = x if self.downsample is None else self.downsample(x)
        out = self.relu(self.bn1(self.conv1(x)))
        return self.relu(self.bn2(self.conv2(out)) + identity)


class ResNet18(nn.Module):
    """ResNet-18 sans dépendance à torchvision (entrée normalisée dans [-1, 1])."""

    def __init__(self, num_classes):
        super().__init__()
        # Convertit l'entrée [-1, 1] vers la normalisation ImageNet.
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1), persistent=False)
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1), persistent=False)
        self.conv1 = nn.Conv2d(3, 64, 7, 2, 3, bias=False)
        self.bn1 = nn.BatchNorm2d(64)
        self.relu = nn.ReLU(inplace=True)
        self.maxpool = nn.MaxPool2d(3, 2, 1)
        channels = 64
        for i, out_channels in enumerate((64, 128, 256, 512), start=1):
            stride = 1 if i == 1 else 2
            setattr(self, f"layer{i}", nn.Sequential(BasicBlock(channels, out_channels, stride),
                                                     BasicBlock(out_channels, out_channels)))
            channels = out_channels
        self.avgpool = nn.AdaptiveAvgPool2d(1)
        self.dropout = nn.Dropout(0.2)
        self.fc = nn.Linear(512, num_classes)

    def forward(self, x):
        x = ((x + 1.0) / 2.0 - self.mean) / self.std
        x = self.maxpool(self.relu(self.bn1(self.conv1(x))))
        x = self.layer4(self.layer3(self.layer2(self.layer1(x))))
        return self.fc(self.dropout(torch.flatten(self.avgpool(x), 1)))


def load_imagenet_weights(model):
    from torchvision.models import ResNet18_Weights, resnet18
    state = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1).state_dict()
    state = {k: v for k, v in state.items() if not k.startswith("fc.")}
    missing, unexpected = model.load_state_dict(state, strict=False)
    if unexpected or set(missing) != {"fc.weight", "fc.bias"}:
        raise RuntimeError(f"Poids ImageNet incompatibles: {missing} {unexpected}")


class PlantCNN(nn.Module):
    """CNN conçu pour le projet, entraîné à partir de zéro (aucun poids pré-entraîné).

    5 blocs convolutifs (2 convolutions 3x3 + BatchNorm + ReLU, puis MaxPool),
    32 -> 64 -> 128 -> 256 -> 512 filtres, global average pooling et classifieur dense.
    """

    def __init__(self, num_classes):
        super().__init__()
        blocks, in_channels = [], 3
        for out_channels in (32, 64, 128, 256, 512):
            blocks.append(nn.Sequential(
                nn.Conv2d(in_channels, out_channels, 3, padding=1, bias=False),
                nn.BatchNorm2d(out_channels), nn.ReLU(inplace=True),
                nn.Conv2d(out_channels, out_channels, 3, padding=1, bias=False),
                nn.BatchNorm2d(out_channels), nn.ReLU(inplace=True),
                nn.MaxPool2d(2)))
            in_channels = out_channels
        self.features = nn.Sequential(*blocks)
        self.classifier = nn.Sequential(
            nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(0.4),
            nn.Linear(512, 256), nn.ReLU(inplace=True), nn.Dropout(0.3),
            nn.Linear(256, num_classes))

    def forward(self, x):
        return self.classifier(self.features(x))


def build_model(num_classes, arch="plantcnn"):
    if arch == "resnet18":
        return ResNet18(num_classes)
    if arch == "plantcnn":
        return PlantCNN(num_classes)
    raise ValueError(f"Architecture inconnue : {arch}")


def load_rows(path, classes):
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        if row["class_name"] not in classes or int(row["label"]) != classes[row["class_name"]]:
            raise ValueError(f"Étiquette incohérente dans {path}: {row}")
    return rows


def evaluate(model, loader, device, num_classes, criterion):
    model.eval()
    matrix = [[0] * num_classes for _ in range(num_classes)]
    predictions = []
    total_loss = 0.0
    with torch.inference_mode():
        for images, labels, indices in loader:
            images, labels = images.to(device), labels.to(device)
            logits = model(images)
            total_loss += criterion(logits, labels).item() * len(labels)
            probabilities = logits.softmax(dim=1)
            confidence, predicted = probabilities.max(dim=1)
            for true, pred, conf, idx in zip(labels.tolist(), predicted.tolist(),
                                             confidence.tolist(), indices.tolist()):
                matrix[true][pred] += 1
                predictions.append((idx, true, pred, conf))
    support = [sum(row) for row in matrix]
    total = sum(support)
    per_class = []
    for i in range(num_classes):
        tp = matrix[i][i]
        predicted_count = sum(matrix[j][i] for j in range(num_classes))
        precision = tp / predicted_count if predicted_count else 0.0
        recall = tp / support[i] if support[i] else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class.append({"precision": precision, "recall": recall,
                          "f1": f1, "support": support[i]})
    metrics = {"loss": total_loss / total, "accuracy": sum(matrix[i][i] for i in range(num_classes)) / total,
               "macro_f1": sum(row["f1"] for row in per_class) / num_classes,
               "per_class": per_class, "confusion_matrix": matrix}
    return metrics, predictions


def train_epoch(model, loader, device, criterion, optimizer, scheduler=None):
    model.train()
    total_loss = 0.0
    use_amp = device.type == "cuda"
    for images, labels, _ in loader:
        images, labels = images.to(device, non_blocking=True), labels.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast(device_type=device.type, dtype=torch.bfloat16, enabled=use_amp):
            logits = model(images)
            loss = criterion(logits.float(), labels)
        loss.backward()
        optimizer.step()
        if scheduler is not None:
            scheduler.step()
        total_loss += loss.item() * len(labels)
    return total_loss / len(loader.dataset)


def worker_seed(worker_id):
    seed = torch.initial_seed() % (2 ** 32)
    random.seed(seed)
    np.random.seed(seed)


def write_json(path, value):
    with path.open("w", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=BASE_DIR / "prepared")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--lr", type=float, default=0.003)
    parser.add_argument("--patience", type=int, default=60)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--arch", choices=("plantcnn", "resnet18"), default="plantcnn")
    parser.add_argument("--pretrained", action="store_true", help="Initialiser resnet18 avec les poids ImageNet (torchvision requis)")
    parser.add_argument("--scheduler", choices=("none", "cosine"), default="cosine")
    parser.add_argument("--label-smoothing", type=float, default=0.05)
    parser.add_argument("--source", type=Path, help="Dossier des images (remplace source_root de dataset.json)")
    parser.add_argument("--smoke-test", action="store_true", help="Petit essai technique, sans valeur de benchmark")
    parser.add_argument("--resume-from", type=Path, help="Checkpoint à reprendre (best_model.pt ou last_checkpoint.pt)")
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1 or args.image_size < 32 or args.patience < 1 or args.num_workers < 0:
        parser.error("Paramètres numériques invalides.")
    data = args.data.resolve()
    output = (args.output or BASE_DIR / "runs" / ("smoke" if args.smoke_test else "main")).resolve()
    with (data / "classes.json").open(encoding="utf-8") as file:
        classes = json.load(file)
    with (data / "dataset.json").open(encoding="utf-8") as file:
        metadata = json.load(file)
    names = [name for name, _ in sorted(classes.items(), key=lambda pair: pair[1])]
    source = (args.source or Path(metadata["source_root"])).resolve()
    rows = {split: load_rows(data / f"{split}.csv", classes) for split in ("train", "val", "test")}
    if any(not split_rows for split_rows in rows.values()):
        raise ValueError("Un sous-ensemble est vide.")
    if args.smoke_test:
        for split, split_rows in rows.items():
            per_class = Counter()
            reduced = []
            limit = 4 if split == "train" else 2
            for row in split_rows:
                if per_class[row["label"]] < limit:
                    reduced.append(row)
                    per_class[row["label"]] += 1
            rows[split] = reduced
        args.epochs = 1
        args.image_size = 64
        args.batch_size = 8

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    else:
        torch.set_num_threads(min(4, torch.get_num_threads()))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    generator = torch.Generator().manual_seed(args.seed)
    loaders = {}
    for split, split_rows in rows.items():
        loaders[split] = DataLoader(
            PlantDataset(source, split_rows, args.image_size, augment=(split == "train")),
            batch_size=args.batch_size, shuffle=(split == "train"),
            num_workers=args.num_workers, worker_init_fn=worker_seed,
            generator=generator, pin_memory=(device.type == "cuda"),
        )

    model = build_model(len(names), args.arch)
    if args.pretrained:
        if args.arch != "resnet18":
            parser.error("--pretrained nécessite --arch resnet18")
        load_imagenet_weights(model)
    model = model.to(device)
    counts = Counter(int(row["label"]) for row in rows["train"])
    weights = torch.tensor([1 / np.sqrt(counts[i]) for i in range(len(names))],
                           dtype=torch.float32, device=device)
    weights /= weights.mean()
    train_criterion = nn.CrossEntropyLoss(weight=weights, label_smoothing=args.label_smoothing)
    eval_criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = None
    if args.scheduler == "cosine":
        scheduler = torch.optim.lr_scheduler.OneCycleLR(
            optimizer, max_lr=args.lr, total_steps=args.epochs * len(loaders["train"]), pct_start=0.15)
    output.mkdir(parents=True, exist_ok=True)
    print(f"Device={device}; classes={len(names)}; " +
          ", ".join(f"{split}={len(split_rows)}" for split, split_rows in rows.items()), flush=True)
    history_path = output / "history.csv"
    if history_path.exists():
        with history_path.open(newline="", encoding="utf-8") as file:
            history = list(csv.DictReader(file))
    else:
        history = []
    best_score = -1.0
    best_epoch = 0
    stale_epochs = 0
    start_epoch = 1
    if args.resume_from:
        resume_path = args.resume_from.resolve()
        checkpoint = torch.load(resume_path, map_location=device, weights_only=True)
        if (checkpoint["classes"] != classes or checkpoint["image_size"] != args.image_size
                or checkpoint.get("arch") != args.arch):
            raise ValueError("Classes ou taille d'image incompatibles avec le checkpoint.")
        model.load_state_dict(checkpoint["model_state"])
        if "optimizer_state" in checkpoint:
            optimizer.load_state_dict(checkpoint["optimizer_state"])
            for group in optimizer.param_groups:
                group["lr"] = args.lr
        best_score = checkpoint.get("best_val_macro_f1", checkpoint.get("val_macro_f1", -1.0))
        best_epoch = checkpoint.get("best_epoch", checkpoint["epoch"])
        stale_epochs = checkpoint.get("stale_epochs", 0)
        start_epoch = checkpoint["epoch"] + 1
        best_path = output / "best_model.pt"
        if not best_path.exists():
            if "optimizer_state" in checkpoint:
                raise ValueError("best_model.pt introuvable dans le dossier de sortie.")
            shutil.copy2(resume_path, best_path)
        print(f"Reprise après l'époque {checkpoint['epoch']} ; meilleure macro-F1={best_score:.4f}", flush=True)
    for epoch in range(start_epoch, args.epochs + 1):
        train_loss = train_epoch(model, loaders["train"], device, train_criterion, optimizer, scheduler)
        val_metrics, _ = evaluate(model, loaders["val"], device, len(names), eval_criterion)
        record = {"epoch": epoch, "train_loss": train_loss, "val_loss": val_metrics["loss"],
                  "val_accuracy": val_metrics["accuracy"], "val_macro_f1": val_metrics["macro_f1"]}
        history.append(record)
        with history_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(record))
            writer.writeheader()
            writer.writerows(history)
        print(f"Époque {epoch}/{args.epochs}: loss={train_loss:.4f}, "
              f"val_accuracy={val_metrics['accuracy']:.4f}, "
              f"val_macro_f1={val_metrics['macro_f1']:.4f}", flush=True)
        if val_metrics["macro_f1"] > best_score:
            best_score, best_epoch, stale_epochs = val_metrics["macro_f1"], epoch, 0
            torch.save({"model_state": model.state_dict(), "classes": classes, "arch": args.arch,
                        "image_size": args.image_size, "epoch": epoch,
                        "val_macro_f1": best_score}, output / "best_model.pt")
        else:
            stale_epochs += 1
        torch.save({"model_state": model.state_dict(), "optimizer_state": optimizer.state_dict(),
                    "classes": classes, "arch": args.arch, "image_size": args.image_size, "epoch": epoch,
                    "best_epoch": best_epoch, "best_val_macro_f1": best_score,
                    "stale_epochs": stale_epochs}, output / "last_checkpoint.pt")
        if stale_epochs >= args.patience:
            print("Arrêt anticipé.", flush=True)
            break
    checkpoint = torch.load(output / "best_model.pt", map_location=device, weights_only=True)
    model.load_state_dict(checkpoint["model_state"])
    test_metrics, predictions = evaluate(model, loaders["test"], device, len(names), eval_criterion)
    for i, row in enumerate(test_metrics["per_class"]):
        row["class_name"] = names[i]
    write_json(output / "metrics.json", {
        "mode": "smoke_test" if args.smoke_test else "full_training",
        "device": str(device), "arch": args.arch, "pretrained": args.pretrained,
        "image_size": args.image_size, "epochs": args.epochs, "lr": args.lr, "best_epoch": best_epoch,
        "resumed_from": str(args.resume_from.resolve()) if args.resume_from else None,
        "best_val_macro_f1": best_score, "test": test_metrics,
        "counts": {split: dict(Counter(row["class_name"] for row in split_rows))
                   for split, split_rows in rows.items()},
    })
    with (output / "confusion_matrix.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["true/pred"] + names)
        for name, matrix_row in zip(names, test_metrics["confusion_matrix"]):
            writer.writerow([name] + matrix_row)
    with (output / "test_predictions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["path", "true_class", "predicted_class", "confidence", "correct"])
        for index, true, predicted, confidence in predictions:
            writer.writerow([rows["test"][index]["path"], names[true], names[predicted],
                             f"{confidence:.6f}", int(true == predicted)])
    print(f"Test accuracy={test_metrics['accuracy']:.4f}, macro-F1={test_metrics['macro_f1']:.4f}")
    print(f"Résultats : {output}")


if __name__ == "__main__":
    main()
