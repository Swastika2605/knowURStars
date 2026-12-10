"""CLI utility to download raw astronomical catalogues into Bronze storage."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_engineering.pipelines.bronze_pipeline import run_bronze_pipeline


def main():
    parser = argparse.ArgumentParser(description="Download real astronomical catalogues into Bronze storage.")
    parser.add_argument(
        "--catalogues",
        nargs="+",
        default=["hipparcos", "gaia_dr3", "simbad"],
        choices=["hipparcos", "gaia_dr3", "simbad"],
        help="Catalogues to ingest",
    )
    parser.add_argument("--force", action="store_true", help="Re-download even if version already exists")
    args = parser.parse_args()

    res = run_bronze_pipeline(catalogues=args.catalogues, force=args.force)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
