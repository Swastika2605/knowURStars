"""Shared Astronomical TAP (Table Access Protocol) HTTP client with retry and rate limiting."""

import io
import time
from typing import Optional
import httpx
import pandas as pd


class TapQueryError(RuntimeError):
    """Raised when an external TAP service fails after retries."""


class TapClient:
    """Rate-limited, retry-capable synchronous TAP ADQL client."""

    def __init__(
        self,
        tap_url: str,
        max_retries: int = 3,
        backoff_seconds: float = 2.0,
        min_interval_seconds: float = 2.0,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.tap_url = tap_url
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.min_interval_seconds = min_interval_seconds
        self.timeout_seconds = timeout_seconds
        self._last_request_ts: float = 0.0

    def _respect_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_interval_seconds:
            time.sleep(self.min_interval_seconds - elapsed)

    def query_adql_csv(self, adql: str, user_agent: str = "knowUR.STARS/1.0") -> pd.DataFrame:
        """Execute an ADQL query against a TAP sync endpoint and return a DataFrame."""
        last_err: Optional[Exception] = None
        headers = {"User-Agent": user_agent, "Accept": "text/csv"}
        payload = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "csv",
            "QUERY": adql,
        }

        for attempt in range(1, self.max_retries + 1):
            self._respect_rate_limit()
            try:
                self._last_request_ts = time.monotonic()
                with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True) as client:
                    resp = client.post(self.tap_url, data=payload, headers=headers)

                if resp.status_code in (429, 502, 503, 504):
                    raise TapQueryError(
                        f"TAP HTTP {resp.status_code} from {self.tap_url}: {resp.text[:300]}"
                    )
                resp.raise_for_status()

                text = resp.text.strip()
                if not text:
                    return pd.DataFrame()
                if text.startswith("<?xml") or text.startswith("ERROR"):
                    raise TapQueryError(f"TAP returned error payload: {text[:400]}")

                return pd.read_csv(io.StringIO(text))
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2 ** (attempt - 1)))

        raise TapQueryError(
            f"Failed TAP query to {self.tap_url} after {self.max_retries} attempts: {last_err}"
        )
