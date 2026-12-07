"""MSDD (metal surface defect) adapter.

Dataset: rltjr/metal-surface-defect-v1 (HuggingFace), CC-BY-4.0 per dataset card.
Upstream: "MSDD-Prompt-Learning" public dataset, cleaned and re-split by part.

Structure:
  images/{train,val,test}/*.jpg
  labels/{train,val,test}/*.txt   # YOLO polygon: class x1 y1 x2 y2 ... (normalised 0-1); empty file = normal
  meta.csv                        # image, split, part, capture, verdict(OK/NG), n_defects

Leakage control: the split is by *part*, so the 5 captures of one physical part
stay in the same split. We VERIFY this rather than trusting the card.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

CLASSES = ["Dark Spot", "Fold", "Oxidation", "Porosity", "Scratch", "Stain"]


@dataclass
class Sample:
    image_path: Path
    label_path: Path
    split: str
    part: str
    verdict: str
    polygons: list[tuple[int, list[tuple[float, float]]]] = field(default_factory=list)

    @property
    def is_defective(self) -> bool:
        return len(self.polygons) > 0


def parse_label(path: Path) -> list[tuple[int, list[tuple[float, float]]]]:
    out: list[tuple[int, list[tuple[float, float]]]] = []
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) < 7:  # class + at least 3 points
            continue
        cls = int(float(parts[0]))
        coords = [float(x) for x in parts[1:]]
        pts = [(coords[i], coords[i + 1]) for i in range(0, len(coords) - 1, 2)]
        out.append((cls, pts))
    return out


def load_split(root: Path, split: str) -> list[Sample]:
    img_dir = root / "images" / split
    lbl_dir = root / "labels" / split
    meta = {}
    meta_path = root / "meta.csv"
    if meta_path.exists():
        with meta_path.open() as fh:
            for row in csv.DictReader(fh):
                meta[row["image"]] = row
    samples: list[Sample] = []
    for img in sorted(img_dir.glob("*.jpg")):
        lbl = lbl_dir / (img.stem + ".txt")
        m = meta.get(img.name, {})
        samples.append(Sample(
            image_path=img, label_path=lbl, split=split,
            part=m.get("part", img.name.split("_")[0]),
            verdict=m.get("verdict", ""),
            polygons=parse_label(lbl),
        ))
    return samples


def audit(root: Path) -> dict:
    """Data audit: counts, class balance, leakage check, annotation sanity."""
    report: dict = {"splits": {}, "classes": CLASSES, "issues": []}
    parts_by_split: dict[str, set[str]] = defaultdict(set)
    for split in ("train", "val", "test"):
        samples = load_split(root, split)
        instance_counts = Counter()
        empty = 0
        bad_poly = 0
        for s in samples:
            parts_by_split[split].add(s.part)
            if not s.is_defective:
                empty += 1
            for cls, pts in s.polygons:
                instance_counts[CLASSES[cls] if cls < len(CLASSES) else f"class_{cls}"] += 1
                if len(pts) < 3 or any(not (0.0 <= v <= 1.0) for p in pts for v in p):
                    bad_poly += 1
        report["splits"][split] = {
            "images": len(samples),
            "defective_images": len(samples) - empty,
            "normal_images": empty,
            "parts": len(parts_by_split[split]),
            "instances_by_class": dict(instance_counts),
            "instances_total": sum(instance_counts.values()),
            "malformed_polygons": bad_poly,
        }
    # Leakage: a part appearing in >1 split would leak same-physical-object views across splits.
    train_parts, val_parts, test_parts = parts_by_split["train"], parts_by_split["val"], parts_by_split["test"]
    leaks = (train_parts & val_parts) | (train_parts & test_parts) | (val_parts & test_parts)
    report["leakage"] = {"overlapping_parts": sorted(leaks), "leak_count": len(leaks)}
    if leaks:
        report["issues"].append(f"{len(leaks)} parts appear in multiple splits")
    return report


def polygon_to_mask(polys: list[tuple[int, list[tuple[float, float]]]], size: int) -> np.ndarray:
    """Rasterise YOLO polygons to a binary mask (H,W) uint8."""
    import cv2

    mask = np.zeros((size, size), dtype=np.uint8)
    for _cls, pts in polys:
        arr = np.array([[x * size, y * size] for x, y in pts], dtype=np.int32)
        cv2.fillPoly(mask, [arr], 1)
    return mask


def crc32_tile(path: Path, tile: int = 64) -> str:
    """Detect duplicate source images via a tiny perceptual-ish hash (downscaled crop hashes)."""
    import cv2

    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return ""
    h, w = img.shape
    ch = cv2.resize(img[h // 4: 3 * h // 4, w // 4: 3 * w // 4], (8, 8), interpolation=cv2.INTER_AREA)
    return "".join("1" if v > ch.mean() else "0" for v in ch.flatten())


if __name__ == "__main__":
    import json
    import sys

    root = Path(sys.argv[1] if len(sys.argv) > 1 else "ml/data/raw/msdd")
    rep = audit(root)
    print(json.dumps(rep, indent=2))
