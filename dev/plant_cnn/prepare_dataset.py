#!/usr/bin/env python3
"""Audit images, remove exact duplicates, and create reproducible split manifests."""

import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps


DEFAULT_SOURCE = Path("/home/abdelilah/AgriAI_AURA/archive/maladie")
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "prepared"


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_image(path):
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            image.convert("RGB").load()
            return {"width": image.width, "height": image.height, "format": image.format}
    except (OSError, ValueError, SyntaxError) as exc:
        return {"error": str(exc)}


def write_json(path, value):
    with path.open("w", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-ratio", type=float, default=0.70)
    parser.add_argument("--val-ratio", type=float, default=0.15)
    args = parser.parse_args()

    source = args.source.resolve()
    output = args.output.resolve()
    if not source.is_dir():
        parser.error(f"Dossier source introuvable : {source}")
    if output == source or source in output.parents:
        parser.error("Le dossier de sortie doit être hors du dossier des images source.")
    if not (0 < args.train_ratio < 1 and 0 < args.val_ratio < 1 and
            args.train_ratio + args.val_ratio < 1):
        parser.error("Les ratios doivent être positifs et laisser une part au test.")

    classes = sorted(path.name for path in source.iterdir() if path.is_dir())
    if len(classes) < 2:
        parser.error("Il faut au moins deux dossiers de classes.")
    class_to_idx = {name: idx for idx, name in enumerate(classes)}
    accepted = []
    invalid = []
    duplicates = []
    digest_owner = {}
    formats = Counter()
    dimensions = Counter()
    total_files = 0

    for class_name in classes:
        for path in sorted((source / class_name).rglob("*")):
            if not path.is_file():
                continue
            total_files += 1
            relative = path.relative_to(source).as_posix()
            info = validate_image(path)
            if "error" in info:
                invalid.append({"path": relative, "reason": info["error"]})
                continue
            digest = sha256_file(path)
            if digest in digest_owner:
                original = digest_owner[digest]
                if original["class_name"] != class_name:
                    raise RuntimeError(f"Image identique avec deux classes : {original['path']} / {relative}")
                duplicates.append({"path": relative, "kept": original["path"], "sha256": digest})
                continue
            row = {"path": relative, "class_name": class_name,
                   "label": class_to_idx[class_name], "sha256": digest}
            digest_owner[digest] = row
            accepted.append(row)
            formats[info["format"]] += 1
            dimensions[f"{info['width']}x{info['height']}"] += 1

    grouped = defaultdict(lambda: defaultdict(list))
    for row in accepted:
        filename = Path(row["path"]).name
        # The text after ___ is the original image identifier in this collection.
        # Keep files with the same identifier together if they are not byte-identical.
        identifier = filename.split("___", 1)[-1].casefold()
        grouped[row["class_name"]][identifier].append(row)

    rng = random.Random(args.seed)
    splits = {"train": [], "val": [], "test": []}
    for class_name in classes:
        groups = list(grouped[class_name].values())
        if len(groups) < 3:
            raise RuntimeError(f"Classe trop petite pour trois sous-ensembles : {class_name}")
        rng.shuffle(groups)
        n_val = max(1, round(len(groups) * args.val_ratio))
        n_test = max(1, round(len(groups) * (1 - args.train_ratio - args.val_ratio)))
        if n_val + n_test >= len(groups):
            raise RuntimeError(f"Ratios incompatibles avec la classe : {class_name}")
        n_train = len(groups) - n_val - n_test
        for split, subset in (("train", groups[:n_train]),
                              ("val", groups[n_train:n_train + n_val]),
                              ("test", groups[n_train + n_val:])):
            for group in subset:
                splits[split].extend(group)

    output.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        rows.sort(key=lambda row: (row["class_name"], row["path"]))
        with (output / f"{split}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["path", "class_name", "label", "sha256"])
            writer.writeheader()
            writer.writerows(rows)
    write_json(output / "classes.json", class_to_idx)
    write_json(output / "dataset.json", {
        "source_root": str(source), "seed": args.seed,
        "ratios": {"train": args.train_ratio, "val": args.val_ratio,
                   "test": 1 - args.train_ratio - args.val_ratio},
        "split_strategy": "stratified by class and filename identifier after ___",
    })
    report = {
        "total_files": total_files, "valid_unique_images": len(accepted),
        "invalid": invalid, "exact_duplicates": duplicates,
        "formats": dict(formats), "dimensions": dict(dimensions),
        "counts": {split: dict(Counter(row["class_name"] for row in rows))
                   for split, rows in splits.items()},
    }
    write_json(output / "audit.json", report)
    print(f"Préparation terminée : {len(accepted)} images uniques, "
          f"{len(invalid)} fichier(s) invalide(s), {len(duplicates)} doublon(s).")
    print("Découpage : " + ", ".join(f"{key}={len(value)}" for key, value in splits.items()))
    print(f"Fichiers : {output}")


if __name__ == "__main__":
    main()
