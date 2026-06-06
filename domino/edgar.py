"""SEC EDGAR fetcher + Risk Factors parser for 10-K and 20-F filings.

Phase 4A goal is *not* a polished parser. We want to surface what breaks on
real SEC text — chunk size, entity aliasing, prompt fragility — so 4B can
target the right problems.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup
from sec_edgar_downloader import Downloader

from domino.models import Article


@dataclass(frozen=True)
class FilingSpec:
    ticker: str
    name: str
    form: str  # "10-K" or "20-F"


SEMI_CLUSTER: list[FilingSpec] = [
    # Equipment
    FilingSpec("ASML", "ASML Holding",         "20-F"),
    FilingSpec("AMAT", "Applied Materials",    "10-K"),
    FilingSpec("LRCX", "Lam Research",         "10-K"),
    FilingSpec("KLAC", "KLA Corporation",      "10-K"),
    # Foundries / IDMs
    FilingSpec("TSM",  "Taiwan Semiconductor", "20-F"),
    FilingSpec("INTC", "Intel",                "10-K"),
    FilingSpec("MU",   "Micron Technology",    "10-K"),
    FilingSpec("GFS",  "GlobalFoundries",      "10-K"),
    # Fabless
    FilingSpec("NVDA", "NVIDIA",               "10-K"),
    FilingSpec("AMD",  "AMD",                  "10-K"),
    FilingSpec("QCOM", "Qualcomm",             "10-K"),
    FilingSpec("AVGO", "Broadcom",             "10-K"),
]


def _parse_user_agent(user_agent: str) -> tuple[str, str]:
    """SEC wants 'Company name user@email'. Split on the last space before the email."""
    if "@" not in user_agent:
        raise ValueError(
            "SEC_USER_AGENT must contain an email. "
            "Format: 'Company Name your.email@example.com'"
        )
    parts = user_agent.rsplit(" ", 1)
    if len(parts) != 2:
        return ("Domino AI", user_agent.strip())
    return (parts[0].strip(), parts[1].strip())


def fetch_filings(
    out_dir: Path,
    user_agent: str,
    cluster: list[FilingSpec] = SEMI_CLUSTER,
    fiscal_year: int = 2022,
) -> dict[str, Path]:
    """Download one filing per company for the given fiscal year.

    FY2022 10-Ks are typically filed Feb–Mar 2023; 20-Fs Mar–May 2023.
    Returns {ticker: path_to_primary_document}.
    """
    company, email = _parse_user_agent(user_agent)
    out_dir.mkdir(parents=True, exist_ok=True)
    dl = Downloader(company, email, str(out_dir))

    after = f"{fiscal_year + 1}-01-01"
    before = f"{fiscal_year + 1}-12-31"

    paths: dict[str, Path] = {}
    for spec in cluster:
        try:
            dl.get(spec.form, spec.ticker, after=after, before=before, limit=1)
        except Exception as exc:
            print(f"  ERROR {spec.ticker}: {exc}")
            continue
        ticker_dir = out_dir / "sec-edgar-filings" / spec.ticker / spec.form
        if not ticker_dir.exists():
            print(f"  SKIP {spec.ticker}: no {spec.form} in {fiscal_year + 1}")
            continue
        accession_dirs = sorted(d for d in ticker_dir.iterdir() if d.is_dir())
        if not accession_dirs:
            continue
        primary = accession_dirs[-1] / "primary-document.html"
        fallback = accession_dirs[-1] / "full-submission.txt"
        if primary.exists():
            paths[spec.ticker] = primary
        elif fallback.exists():
            paths[spec.ticker] = fallback
    return paths


# 10-K: "Item 1A. Risk Factors" → next section "Item 1B."
_RISK_10K_START = re.compile(r"item\s*1a\.?\s*risk\s*factors", re.I)
_RISK_10K_END   = re.compile(r"item\s*1b\.?\s*unresolved", re.I)
# 20-F: "Item 3.D. Risk Factors" → "Item 4." (Information on the Company)
_RISK_20F_START = re.compile(r"item\s*3\.?\s*d\.?\s*risk\s*factors", re.I)
_RISK_20F_END   = re.compile(r"item\s*4\.?\s*[a-z\.\s]*information\s*on\s*the\s*company", re.I)


def html_to_text(html_path: Path) -> str:
    raw = html_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


def extract_risk_factors(html_path: Path, form: str) -> str:
    """Slice the Risk Factors section out of the full filing text.

    The first occurrence of the start pattern is usually the table of contents;
    we take the *last* one before the end marker to skip TOCs.
    """
    text = html_to_text(html_path)
    if form == "10-K":
        start_pat, end_pat = _RISK_10K_START, _RISK_10K_END
    elif form == "20-F":
        start_pat, end_pat = _RISK_20F_START, _RISK_20F_END
    else:
        raise ValueError(f"unsupported form: {form}")

    end_match = end_pat.search(text)
    end = end_match.start() if end_match else len(text)

    starts = [m.start() for m in start_pat.finditer(text) if m.start() < end]
    if not starts:
        return ""
    # Last start before the end marker = the real section, not the TOC line.
    return text[starts[-1]:end]


def chunk_words(text: str, words_per_chunk: int = 1000, overlap: int = 100) -> list[str]:
    """Sliding-window word chunks. Cheap, dumb, reproducible."""
    words = text.split()
    if not words:
        return []
    step = max(1, words_per_chunk - overlap)
    chunks: list[str] = []
    for i in range(0, len(words), step):
        chunk = words[i : i + words_per_chunk]
        if len(chunk) < 100:
            break
        chunks.append(" ".join(chunk))
        if i + words_per_chunk >= len(words):
            break
    return chunks


def filings_to_articles(
    filings: dict[str, Path],
    cluster: list[FilingSpec] = SEMI_CLUSTER,
    fiscal_year: int = 2022,
) -> list[Article]:
    """End-to-end: HTML -> Risk Factors -> chunked -> Article list."""
    by_ticker = {s.ticker: s for s in cluster}
    articles: list[Article] = []
    for ticker, path in filings.items():
        spec = by_ticker[ticker]
        section = extract_risk_factors(path, spec.form)
        if not section:
            print(f"  SKIP {ticker}: could not locate risk factors section")
            continue
        for i, chunk in enumerate(chunk_words(section)):
            articles.append(
                Article(id=f"{ticker.lower()}_{fiscal_year}_rf_{i:02d}", text=chunk)
            )
    return articles
