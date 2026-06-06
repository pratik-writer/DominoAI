"""Probe: fetch FY2022 10-K/20-F filings for the semiconductor cluster
and turn them into Article-shaped chunks ready for the extraction pipeline.

    python scripts/fetch_filings.py

Requires SEC_USER_AGENT in .env (format: 'Company your.email@example.com').
"""

from __future__ import annotations

from collections import Counter

from domino.config import get_settings
from domino.edgar import SEMI_CLUSTER, fetch_filings, filings_to_articles


def main() -> int:
    settings = get_settings()
    if not settings.sec_user_agent or "@" not in settings.sec_user_agent:
        print("ERROR: set SEC_USER_AGENT in .env (e.g. 'Domino AI you@example.com').")
        return 1

    raw_dir = settings.raw_filings_dir
    print(f"Fetching {len(SEMI_CLUSTER)} filings to {raw_dir}/ ...")
    filings = fetch_filings(raw_dir, settings.sec_user_agent)
    print(f"  got {len(filings)}/{len(SEMI_CLUSTER)} filings\n")

    print("Extracting Risk Factors and chunking ...")
    articles = filings_to_articles(filings)
    print(f"  produced {len(articles)} chunks\n")

    by_ticker = Counter(a.id.split("_")[0] for a in articles)
    print("Chunks per ticker:")
    for ticker in sorted(by_ticker):
        print(f"  {ticker:8s} {by_ticker[ticker]:>3} chunks")

    if articles:
        first = articles[0]
        word_count = len(first.text.split())
        print(f"\nSample ({first.id}, {word_count} words):")
        print(first.text[:500] + " ...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
