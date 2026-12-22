"""Small I/O helpers for formal evidence. Missing numeric observations stay missing."""
import csv
import hashlib
import json
from math import isfinite
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(x):
    if x in ("NA", None):
        return None
    v = float(x)
    require(isfinite(v), f"Invalid numeric observation {x}")
    return v


def sha(path):
    with Path(path).open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, allow_nan=False)


def records(path):
    with Path(path).open(newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def table(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "NA" if v is None else v for k, v in row.items()})


def campaign(path, mode, label):
    manifest = read_json(path / "manifest.json")
    require((manifest["mode"], manifest["comparison"]) == (mode, label),
            f"Wrong campaign type in {path}")
    require(manifest["campaign_id"] == path.name, "Wrong campaign directory")
    for name, digest in manifest["artifacts_sha256"].items():
        require(sha(path / name) == digest, f"Artifact changed: {name}")
    cfg = read_json(path / "config.json")
    require(cfg == read_json(Path("configs") / f"{mode}_config.json"), "Configuration mismatch")
    return manifest
