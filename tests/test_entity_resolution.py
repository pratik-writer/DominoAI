"""Tests for domino.entity_resolution."""

from domino.entity_resolution import build_canonical_map


def test_legal_suffixes_merge_automatically():
    names = ["Intel", "Intel Corporation", "Intel", "Intel Corporation", "Intel Corporation"]
    canonical = build_canonical_map(names)
    assert len({canonical[n] for n in names}) == 1


def test_ticker_acronym_merges_via_alias_seed():
    names = [
        "TSMC", "TSMC", "TSMC",
        "Taiwan Semiconductor Manufacturing Company",
        "Taiwan Semiconductor Manufacturing Company Limited",
    ]
    canonical = build_canonical_map(names)
    assert len({canonical[n] for n in names}) == 1


def test_most_mentioned_variant_wins():
    names = ["Intel"] + ["Intel Corporation"] * 5
    canonical = build_canonical_map(names)
    assert canonical["Intel"] == "Intel Corporation"
    assert canonical["Intel Corporation"] == "Intel Corporation"


def test_distinct_companies_stay_separate():
    names = ["Applied Materials, Inc.", "Lam Research Corporation"]
    canonical = build_canonical_map(names)
    assert canonical["Applied Materials, Inc."] != canonical["Lam Research Corporation"]


def test_subsidiary_not_forced_into_parent():
    """Samsung Semiconductor, Inc. is a distinct US subsidiary of Samsung
    Electronics -- string-matching alone shouldn't merge them."""
    names = ["Samsung", "Samsung Electronics Co., Ltd.", "Samsung Semiconductor, Inc."]
    canonical = build_canonical_map(names)
    assert canonical["Samsung"] == canonical["Samsung Electronics Co., Ltd."]
    assert canonical["Samsung Semiconductor, Inc."] != canonical["Samsung"]


def test_punctuation_variants_of_same_suffix_merge():
    names = ["Samsung Electronics Co., Ltd.", "Samsung Electronics Co. Ltd", "Samsung Electronics Company, Ltd."]
    canonical = build_canonical_map(names)
    assert len({canonical[n] for n in names}) == 1
