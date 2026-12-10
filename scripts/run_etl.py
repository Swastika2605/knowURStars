"""CLI utility to execute Bronze -> Silver -> Gold ETL (full or incremental)."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_engineering.pipelines.full_etl import run_full_etl
from data_engineering.pipelines.incremental_etl import run_incremental_etl


def main():
    parser = argparse.ArgumentParser(description="Run knowUR.STARS Medallion ETL pipeline.")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--force", action="store_true", help="Force re-download and full rebuild")
    parser.add_argument(
        "--catalogues",
        nargs="+",
        default=["hipparcos", "gaia_dr3", "simbad"],
        choices=["hipparcos", "gaia_dr3", "simbad"],
    )
    args = parser.parse_args()

    if args.mode == "full":
        out = run_full_etl(catalogues=args.catalogues, force_download=args.force)
    else:
        out = run_incremental_etl(catalogues=args.catalogues, force_download=args.force)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
