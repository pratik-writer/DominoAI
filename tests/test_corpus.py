"""Tests for domino.corpus.load_articles."""

from pathlib import Path

import pytest

from domino.corpus import load_articles


def test_loads_all_txt_files(tmp_corpus_dir: Path):
    articles = load_articles(tmp_corpus_dir)
    assert len(articles) == 2
    assert {a.id for a in articles} == {"a", "b"}


def test_results_are_sorted(tmp_corpus_dir: Path):
    articles = load_articles(tmp_corpus_dir)
    ids = [a.id for a in articles]
    assert ids == sorted(ids)


def test_missing_directory_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_articles(tmp_path / "does_not_exist")


def test_empty_directory_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="No articles"):
        load_articles(tmp_path)


def test_empty_files_are_skipped(tmp_path: Path):
    (tmp_path / "empty.txt").write_text("", encoding="utf-8")
    (tmp_path / "real.txt").write_text("content", encoding="utf-8")
    articles = load_articles(tmp_path)
    assert len(articles) == 1
    assert articles[0].id == "real"
