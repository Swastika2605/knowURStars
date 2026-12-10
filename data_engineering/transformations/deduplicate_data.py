"""Duplicate detection within single catalogues and across batches."""

from typing import Dict, Tuple
import pandas as pd


def deduplicate_within_catalogue(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Remove exact duplicate primary_source_id records while counting duplicates found."""
    if df.empty:
        return df.copy(), {"exact_id_duplicates": 0, "remaining_rows": 0}

    before = len(df)
    deduped = df.drop_duplicates(subset=["primary_catalogue", "primary_source_id"], keep="first").copy()
    after = len(deduped)
    return deduped.reset_index(drop=True), {
        "exact_id_duplicates": int(before - after),
        "remaining_rows": int(after),
    }
