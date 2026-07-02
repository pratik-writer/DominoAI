"""Collapse entity name variants (legal suffixes, acronyms) into one canonical node.

Two normalization passes:
1. Mechanical: strip punctuation, then strip trailing legal-entity suffixes
   ("Inc.", "Corporation", "Co., Ltd.", ...). This alone merges most variants
   -- "Intel" / "Intel Corporation" / "INTEL CORP" all reduce to "intel".
2. Alias seed: a small manual table for acronyms that share no substring with
   their full name ("TSMC" -> "Taiwan Semiconductor Manufacturing Company"),
   which no mechanical rule can derive. Scoped to names that actually collide
   in the semiconductor cluster corpus -- extend it if new aliasing gaps show
   up for other tickers.

What this deliberately does NOT do: merge parent/subsidiary pairs that happen
to share a brand name ("Samsung Semiconductor, Inc." stays separate from
"Samsung Electronics"), or unify pre-rename historical entities ("KLA-Tencor"
stays separate from "KLA Corporation"). Those require real entity knowledge,
not string matching -- forcing them together risks silently merging distinct
legal entities into one graph node.
"""

from __future__ import annotations

import re
from collections import Counter

_LEGAL_SUFFIXES = [
    "incorporated", "corporation", "corp", "inc",
    "company ltd", "co ltd", "pte ltd", "pty ltd",
    "limited", "ltd", "llc", "plc", "nv", "sa", "gmbh", "ag", "kk",
    "holdings", "holding", "group",
]
_SUFFIXES_BY_LENGTH = sorted(_LEGAL_SUFFIXES, key=len, reverse=True)

# Acronyms/short forms that don't share a substring with their canonical
# name, keyed and valued by their *cleaned* (punctuation-stripped, lowercase)
# form -- see _clean().
_ALIAS_SEED = {
    "tsmc": "taiwan semiconductor manufacturing company",
    "micron": "micron technology",
    "asml": "asml holding",
    "amd": "advanced micro devices",
    "samsung": "samsung electronics",
}


def _clean(name: str) -> str:
    s = re.sub(r"[.,]", "", name)
    return re.sub(r"\s+", " ", s).strip().lower()


def _strip_suffixes(cleaned: str) -> str:
    changed = True
    while changed:
        changed = False
        for suf in _SUFFIXES_BY_LENGTH:
            if cleaned != suf and cleaned.endswith(" " + suf):
                cleaned = cleaned[: -(len(suf) + 1)].strip()
                changed = True
                break
    return cleaned


def _normalize(name: str) -> str:
    key = _strip_suffixes(_clean(name))
    return _ALIAS_SEED.get(key, key)


def build_canonical_map(names: list[str]) -> dict[str, str]:
    """Map every raw entity name to a canonical display name.

    Names that normalize to the same key are merged; the most frequently
    occurring raw variant becomes the canonical display name (ties broken
    by shorter length).
    """
    counts = Counter(names)
    groups: dict[str, list[str]] = {}
    for name in counts:
        groups.setdefault(_normalize(name), []).append(name)

    canonical: dict[str, str] = {}
    for variants in groups.values():
        best = max(variants, key=lambda v: (counts[v], -len(v)))
        for v in variants:
            canonical[v] = best
    return canonical
