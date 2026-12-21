# Classification des maladies des plantes : PlantCNN

Les images sources sont dans `archive/maladie` (PlantVillage, 15 classes : poivron, pomme de terre, tomate). Les scripts ne modifient pas les images originales. Les CSV de préparation référencent ces images par chemin relatif.

## Modèle

`PlantCNN` est un réseau convolutif conçu pour le projet et **entraîné à partir de zéro**, sans poids pré-entraînés.

| Étape | Couches | Sortie (entrée 224 × 224) |
|---|---|---|
| Bloc 1 | 2 × [Conv 3×3, 32 filtres → BatchNorm → ReLU] → MaxPool 2×2 | 112 × 112 × 32 |
| Bloc 2 | 2 × [Conv 3×3, 64 filtres → BatchNorm → ReLU] → MaxPool 2×2 | 56 × 56 × 64 |
| Bloc 3 | 2 × [Conv 3×3, 128 filtres → BatchNorm → ReLU] → MaxPool 2×2 | 28 × 28 × 128 |
| Bloc 4 | 2 × [Conv 3×3, 256 filtres → BatchNorm → ReLU] → MaxPool 2×2 | 14 × 14 × 256 |
| Bloc 5 | 2 × [Conv 3×3, 512 filtres → BatchNorm → ReLU] → MaxPool 2×2 | 7 × 7 × 512 |
| Classifieur | Global Average Pooling → Dropout 0,4 → Dense 256 + ReLU → Dropout 0,3 → Dense 15 | 15 classes |

4,85 M de paramètres. Le code est dans `train_cnn.py` (classe `PlantCNN`).

## 1. Préparer les données

```bash
source /home/abdelilah/nlp/bin/activate
python archive/plant_cnn/prepare_dataset.py
```

Le script vérifie la lecture des images, exclut les fichiers invalides, retire les doublons exacts, puis crée un découpage stratifié par classe dans `prepared/` (`train.csv`, `val.csv`, `test.csv`, `classes.json`, `dataset.json`, `audit.json`). Graine 42, proportions 70/15/15 (14 434 / 3 095 / 3 095 images). Les images qui portent le même identifiant après `___` restent dans le même sous-ensemble.

## 2. Entraîner

Un GPU est recommandé (environ 10 minutes sur une NVIDIA L40S ; plusieurs heures sur CPU). Les valeurs par défaut sont celles du modèle livré :

```bash
python archive/plant_cnn/train_cnn.py --num-workers 8
```

Soit : images 224 × 224, batch 64, 60 époques, AdamW (weight decay 1e-4), OneCycle cosine avec lr max 0,003, label smoothing 0,05, perte pondérée pour les classes rares, précision mixte bf16 sur GPU. Augmentations : recadrage aléatoire, miroirs horizontal et vertical, rotation ±15°, luminosité, contraste, saturation. Le meilleur modèle est choisi sur la macro-F1 de validation ; le test est évalué une seule fois à la fin. `--smoke-test` fait un essai technique rapide (sans valeur de benchmark).

Les résultats sont enregistrés dans `runs/main/` : `best_model.pt`, `history.csv`, `metrics.json`, `confusion_matrix.csv`, `test_predictions.csv`, `train_plantcnn.log`.

## Résultats du modèle livré

Entraîné le 17/12/2026 sur GPU NVIDIA L40S ; meilleure époque de validation : 58/60.

- Test : **3 086 / 3 095 bonnes prédictions, 99,71 % d'accuracy, macro-F1 0,9973**. Résultat identique en revérifiant sur CPU avec `inference.py`.
- Les 9 erreurs concernent surtout des maladies de la tomate proches visuellement (Early blight / Late blight, Late blight / healthy, Target Spot / spider mites).
- L'ancien petit CNN (4 blocs, 128 × 128, entraîné sur CPU) obtenait 94,51 % ; il a été remplacé.

Comparaison : un ResNet-18 pré-entraîné sur ImageNet (`--arch resnet18 --pretrained`, nécessite torchvision) obtient 99,90 % sur le même test. Il est conservé dans `runs/resnet18/` à titre de comparaison et n'est pas utilisé par la plateforme.

Ces scores portent sur PlantVillage (photos de laboratoire, fond uniforme). Pour un usage sur des photos de terrain, il faut aussi tester le modèle sur des photos de terrain étiquetées indépendamment.
