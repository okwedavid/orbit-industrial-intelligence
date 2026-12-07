"""Download the evaluation datasets into ml/data/raw/.

Datasets are never committed (size + licence hygiene); this script is the
reproducible path to obtain them. All three are public and licence-checked in
docs/attribution.md.

Usage:  python ml/data/fetch_datasets.py [--only msdd|cmapss|ai4i]
"""
from __future__ import annotations

import argparse
import io
import sys
import zipfile
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"


def fetch_msdd() -> None:
    """Metal-surface defect dataset (CC BY 4.0) via Hugging Face."""
    dest = RAW / "msdd"
    if (dest / "images" / "test").exists() and any((dest / "images" / "test").iterdir()):
        print(f"  msdd: already present ({dest})")
        return
    from huggingface_hub import snapshot_download

    dest.mkdir(parents=True, exist_ok=True)
    print("  msdd: downloading rltjr/metal-surface-defect-v1 ...")
    snapshot_download(
        repo_id="rltjr/metal-surface-defect-v1",
        repo_type="dataset",
        local_dir=str(dest),
        allow_patterns=["images/*", "*.csv", "README.md"],
    )
    print(f"  msdd: done -> {dest}")


def fetch_cmapss() -> None:
    """NASA C-MAPSS FD001 turbofan degradation via a public mirror."""
    dest = RAW / "cmapss"
    target = dest / "train_FD001.txt"
    if target.exists():
        print(f"  cmapss: already present ({target})")
        return
    dest.mkdir(parents=True, exist_ok=True)
    from huggingface_hub import hf_hub_download

    print("  cmapss: downloading FD001 files ...")
    for name in ("train_FD001.txt", "test_FD001.txt", "RUL_FD001.txt"):
        hf_hub_download(
            repo_id="ZephyrNTempest/C-MAPSS",
            filename=name,
            repo_type="dataset",
            local_dir=str(dest),
        )
    print(f"  cmapss: done -> {dest}")


def fetch_ai4i() -> None:
    """UCI AI4I 2020 predictive maintenance dataset (CC BY 4.0)."""
    dest = RAW / "ai4i"
    target = dest / "ai4i2020.csv"
    if target.exists():
        print(f"  ai4i: already present ({target})")
        return
    dest.mkdir(parents=True, exist_ok=True)
    import urllib.request

    url = "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip"
    print("  ai4i: downloading from UCI ...")
    with urllib.request.urlopen(url, timeout=120) as resp:
        blob = resp.read()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        target.write_bytes(zf.read(name))
    print(f"  ai4i: done -> {target}")


FETCHERS = {"msdd": fetch_msdd, "cmapss": fetch_cmapss, "ai4i": fetch_ai4i}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", choices=sorted(FETCHERS), help="fetch a single dataset")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    names = [args.only] if args.only else list(FETCHERS)
    failed = []
    for name in names:
        try:
            FETCHERS[name]()
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            # Network failure, bad zip, missing CSV member, or HF error.
            failed.append(name)
            print(f"  {name}: FAILED — {type(exc).__name__}: {exc}", file=sys.stderr)
    if failed:
        print(f"failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
