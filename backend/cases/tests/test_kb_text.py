"""Tests for the shared knowledge-base text helpers."""

import pytest

from cases.kb_text import SNIPPET_MAX, snippet, text_match
from cases.models import Solution


class TestSnippet:
    def test_empty_or_none_gives_empty_string(self):
        assert snippet("") == ""
        assert snippet(None) == ""

    def test_short_text_is_stripped_and_returned_whole(self):
        assert snippet("  short text  ") == "short text"

    def test_text_of_exact_max_length_is_kept(self):
        text = "a" * SNIPPET_MAX

        assert snippet(text) == text

    def test_longer_text_is_cut_and_ends_with_ellipsis(self):
        text = "a" * SNIPPET_MAX + "tail"

        result = snippet(text)

        assert len(result) == SNIPPET_MAX
        assert result == "a" * (SNIPPET_MAX - 1) + "…"

    def test_trailing_spaces_are_removed_before_the_ellipsis(self):
        text = "a" * (SNIPPET_MAX - 2) + " " + "tail"

        result = snippet(text)

        assert result == "a" * (SNIPPET_MAX - 2) + "…"


class TestTextMatch:
    @pytest.fixture
    def articles(self, org_a):
        password_article = Solution.objects.create(
            org=org_a,
            title="Reset Password",
            description="Steps for account recovery.",
        )
        billing_article = Solution.objects.create(
            org=org_a,
            title="Billing",
            description="How invoices work.",
        )
        return password_article, billing_article

    def test_matches_term_in_title_case_insensitively(self, org_a, articles):
        password_article, _ = articles

        results = Solution.objects.filter(text_match("PASSWORD"), org=org_a)

        assert list(results) == [password_article]

    def test_matches_term_in_description_case_insensitively(self, org_a, articles):
        password_article, _ = articles

        results = Solution.objects.filter(text_match("RECOVERY"), org=org_a)

        assert list(results) == [password_article]

    def test_excludes_articles_without_the_term(self, org_a, articles):
        _, billing_article = articles

        results = Solution.objects.filter(text_match("invoices"), org=org_a)

        assert list(results) == [billing_article]

    def test_returns_no_articles_when_term_is_absent(self, org_a, articles):
        results = Solution.objects.filter(text_match("missing-term"), org=org_a)

        assert list(results) == []
