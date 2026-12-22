"""Shared CLI for scripts that save corrected CSVs and figures."""
import argparse
from pathlib import Path
from uuid import uuid4

HISTORICAL = Path(__file__).resolve().parent / "results"


def output_directory(destination, filenames):
    """Protect original results and preserve previous runs on filename collisions."""
    root = Path(destination).expanduser().resolve()
    if root in (HISTORICAL.resolve(), Path("results").resolve()):
        raise ValueError("Historical results directory is protected. Choose a subdirectory.")
    root.mkdir(parents=True, exist_ok=True)
    if any((root / name).exists() or (root / name).is_symlink() for name in filenames):
        # Inherit the selected directory's permissions, including on Windows.
        root = root / f"run_{uuid4().hex}"
        root.mkdir()
    return root


def configure_output(*filenames):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HISTORICAL / "corrected")
    parser.add_argument("--no-show", action="store_true", help="Save charts without windows")
    args = parser.parse_args()
    if args.no_show:
        import matplotlib
        matplotlib.use("Agg")
    try:
        return output_directory(args.output_dir, filenames), not args.no_show
    except ValueError as exc:
        parser.error(str(exc))
