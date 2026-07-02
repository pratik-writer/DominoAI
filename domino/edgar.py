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
    FilingSpec("GFS",  "GlobalFoundries",      "20-F"),  # Cayman-incorporated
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

    # Window covers Dec-YE companies (file Feb–Mar of next year), Oct-YE
    # companies like AMAT/AVGO (file Dec of fiscal year), and Jan-YE NVDA
    # (file Feb–Mar). Cap before Sep so Oct-YE companies don't pull the
    # *next* fiscal year by mistake.
    after = f"{fiscal_year}-10-01"
    before = f"{fiscal_year + 1}-09-30"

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


# The actual Risk Factors section has many internal cross-references
# (continuation headers like "Risk factors (continued)" and body phrases
# like "see Risk Factors above"). TOC entries and back-of-doc indexes
# are isolated. We find the densest cluster of "Risk Factors" mentions
# and slice from its first to its last position, plus a buffer for
# trailing content past the last in-section header.
_RISK_PATTERN = re.compile(r"\brisk\s+factors\b", re.I)


def _extract_primary_doc(raw: str, form: str) -> str:
    """From a SEC SGML submission, return the inner text of the first
    <DOCUMENT> block whose <TYPE> matches the form (e.g. "10-K", "20-F").

    A full-submission.txt contains the 10-K body *and* every exhibit
    inline (executive comp, contracts, certifications, XBRL). Without
    this slice, our Risk Factors parser will run past the end of the
    section into exhibits and balloon by 10×.
    """
    docs = re.split(r"<DOCUMENT>", raw)
    for doc in docs[1:]:
        type_match = re.search(r"<TYPE>([^\s<]+)", doc, re.I)
        if not type_match or type_match.group(1).strip().upper() != form.upper():
            continue
        text_match = re.search(r"<TEXT>(.*?)</TEXT>", doc, re.I | re.DOTALL)
        if text_match:
            return text_match.group(1)
    return raw  # fallback: parse whole submission, lossy but better than nothing


def filing_to_text(path: Path, form: str) -> str:
    """Read either a primary-document.html or a full-submission.txt and
    return the plain text of just the 10-K/20-F body (exhibits stripped)."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.name == "full-submission.txt" or raw.lstrip().startswith("<SEC-DOCUMENT>"):
        raw = _extract_primary_doc(raw, form)
    soup = BeautifulSoup(raw, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    text = text.replace("\xa0", " ").replace("\u2009", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip()


def extract_risk_factors(
    html_path: Path,
    form: str,
    window: int = 100_000,
    buffer: int = 3_000,
) -> str:
    """Slice the Risk Factors section using mention-density.

    For each "Risk Factors" position p, count mentions within `window`
    chars after it. The actual section has many internal cross-references
    (typically 5-12); TOC and back-of-doc index entries are isolated
    (1-3). Section spans from the densest p to its last in-window
    mention, plus `buffer` chars for trailing content past the last
    in-section header.

    Why density instead of `Item 1A`/`Item 4` markers: header style
    varies. Intel's 10-K body header is just "Risk Factors" (no
    "Item 1A" prefix); ASML's "Information on the Company" appears
    only in a back-of-doc index, ~800K chars after the real section.
    "Risk Factors" mentions, by contrast, cluster reliably.
    """
    text = filing_to_text(html_path, form)
    positions = [m.start() for m in _RISK_PATTERN.finditer(text)]
    if not positions:
        return ""

    best_count = 0
    best_first = best_last = positions[0]
    for i, p in enumerate(positions):
        last = p
        count = 0
        for q in positions[i:]:
            if q - p > window:
                break
            last = q
            count += 1
        if count > best_count:
            best_count = count
            best_first = p
            best_last = last

    return text[best_first:min(best_last + buffer, len(text))]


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
    max_chunks_per_ticker: int | None = None,
) -> list[Article]:
    """End-to-end: HTML -> Risk Factors -> chunked -> Article list.

    `max_chunks_per_ticker` caps the number of chunks emitted per filing.
    Chunks are sliding-window from the section start, so a small cap
    (e.g. 3) keeps the most material risks — companies disclose their
    biggest risks first.
    """
    by_ticker = {s.ticker: s for s in cluster}
    articles: list[Article] = []
    for ticker, path in filings.items():
        spec = by_ticker[ticker]
        section = extract_risk_factors(path, spec.form)
        if not section:
            print(f"  SKIP {ticker}: could not locate risk factors section")
            continue
        section_words = len(section.split())
        chunks = chunk_words(section)
        if not chunks:
            print(f"  SKIP {ticker}: section too short ({section_words} words) — likely TOC slice")
            continue
        if max_chunks_per_ticker is not None:
            chunks = chunks[:max_chunks_per_ticker]
        print(f"  OK   {ticker}: {section_words} words -> {len(chunks)} chunks")
        for i, chunk in enumerate(chunks):
            articles.append(
                Article(id=f"{ticker.lower()}_{fiscal_year}_rf_{i:02d}", text=chunk)
            )
    return articles
