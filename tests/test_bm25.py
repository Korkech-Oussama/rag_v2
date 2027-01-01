import math
import pytest

from src.bm25 import Bm25


def _assert_invariants(bm25: Bm25) -> None:
    """Verify all four internal structures stay in sync."""
    assert sum(bm25.doc_lengths.values()) == bm25.total_tokens
    assert set(bm25.doc_lengths.keys()) == set(bm25.doc_terms.keys())

    for term, postings in bm25.inverted_index.items():
        assert len(postings) > 0
        for doc_id, tf in postings.items():
            assert tf > 0
            assert doc_id in bm25.doc_lengths
            assert term in bm25.doc_terms[doc_id]

    for doc_id, terms in bm25.doc_terms.items():
        for term in terms:
            assert term in bm25.inverted_index
            assert doc_id in bm25.inverted_index[term]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("", [], id="empty"),
        pytest.param("   \n\t  ", [], id="whitespace"),
        pytest.param("!@# $%^", [], id="punctuation_only"),
        pytest.param("a b _ __", [], id="single_char_and_underscores"),
        pytest.param(
            "__max_model_len__",
            ["max_model_len", "max", "model", "len"],
            id="snake_case_trimmed",
        ),
        pytest.param(
            "AsyncLLMEngine",
            ["asyncllmengine", "async", "llm", "engine"],
            id="pascal_and_acronym",
        ),
        pytest.param(
            "--enable-lora server",
            ["enable", "lora", "server"],
            id="cli_flags",
        ),
        pytest.param(
            "KV cache v1",
            ["kv", "cache", "v1"],
            id="mixed_short_tokens",
        ),
        pytest.param(
            "hello_v2Test",
            ["hello_v2test", "hello", "test"],
            id="mixed_snake_and_camel",
        ),
    ],
)
def test_tokenise(text: str, expected: list[str]) -> None:
    assert Bm25.tokenise(text) == expected


def test_add_document_populates_all_state() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "lora adapter lora vllm")

    assert bm25.doc_lengths == {0: 4}
    assert bm25.total_tokens == 4
    assert bm25.doc_terms == {0: {"lora", "adapter", "vllm"}}
    assert bm25.inverted_index == {
        "lora": {0: 2},
        "adapter": {0: 1},
        "vllm": {0: 1},
    }
    _assert_invariants(bm25)


def test_add_document_overwrite_is_idempotent() -> None:
    bm25 = Bm25()
    bm25.add_document(5, "cat dog")
    bm25.add_document(5, "bird")

    assert bm25.doc_lengths == {5: 1}
    assert bm25.total_tokens == 1
    assert bm25.doc_terms == {5: {"bird"}}
    assert bm25.inverted_index == {"bird": {5: 1}}
    assert bm25.score("cat", 5) == []
    assert bm25.score("bird", 5)[0][0] == 5
    _assert_invariants(bm25)


def test_empty_document_add_and_remove() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "!!! _ a")

    assert bm25.doc_lengths == {0: 0}
    assert bm25.total_tokens == 0
    assert bm25.doc_terms == {0: set()}
    assert bm25.inverted_index == {}
    # Must not raise ZeroDivisionError when doc_lengths is non-empty
    # but total_tokens == 0
    assert bm25.score("anything", 5) == []
    _assert_invariants(bm25)

    bm25.remove_document(0)
    assert bm25.doc_lengths == {}
    assert bm25.doc_terms == {}
    assert bm25.total_tokens == 0
    _assert_invariants(bm25)


def test_remove_document_cleans_unique_and_keeps_shared() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "lora adapter lora vllm")
    bm25.add_document(1, "openai server vllm")

    bm25.remove_document(0)

    assert bm25.doc_lengths == {1: 3}
    assert bm25.total_tokens == 3
    assert bm25.doc_terms == {1: {"openai", "server", "vllm"}}
    assert bm25.inverted_index == {
        "vllm": {1: 1},
        "openai": {1: 1},
        "server": {1: 1},
    }
    assert bm25.score("lora", 5) == []
    assert bm25.score("adapter", 5) == []
    assert [doc_id for doc_id, _ in bm25.score("vllm", 5)] == [1]
    _assert_invariants(bm25)


def test_remove_missing_and_double_remove_are_safe() -> None:
    bm25 = Bm25()
    bm25.remove_document(99)
    _assert_invariants(bm25)

    bm25.add_document(0, "alpha beta")
    bm25.remove_document(0)
    bm25.remove_document(0)

    assert bm25.doc_lengths == {}
    assert bm25.doc_terms == {}
    assert bm25.inverted_index == {}
    assert bm25.total_tokens == 0
    _assert_invariants(bm25)


def test_remove_all_and_reindex() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "first doc")
    bm25.add_document(1, "second doc")
    bm25.remove_document(0)
    bm25.remove_document(1)

    assert bm25.score("first", 5) == []
    _assert_invariants(bm25)

    bm25.add_document(10, "fresh token")
    results = bm25.score("fresh", 5)
    assert len(results) == 1
    assert results[0][0] == 10
    _assert_invariants(bm25)


def test_score_matches_exact_bm25_formula() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "lora adapter lora vllm")
    bm25.add_document(1, "lora vllm openai api server batch")
    bm25.add_document(2, "openai vllm")

    k1 = bm25.k1
    b = bm25.b
    avgdl = 4.0
    idf_lora = math.log(1 + (3 - 2 + 0.5) / (2 + 0.5))
    idf_vllm = math.log(1 + (3 - 3 + 0.5) / (3 + 0.5))

    expected_doc0 = (
        idf_lora * (2 * (k1 + 1)) / (2 + k1 * (1 - b + b * (4 / avgdl)))
        + idf_vllm * (1 * (k1 + 1)) / (1 + k1 * (1 - b + b * (4 / avgdl)))
    )
    expected_doc1 = (
        idf_lora * (1 * (k1 + 1)) / (1 + k1 * (1 - b + b * (6 / avgdl)))
        + idf_vllm * (1 * (k1 + 1)) / (1 + k1 * (1 - b + b * (6 / avgdl)))
    )

    results = bm25.score("lora vllm missing", k=2)

    assert len(results) == 2
    assert results[0][0] == 0
    assert results[0][1] == pytest.approx(expected_doc0)
    assert results[1][0] == 1
    assert results[1][1] == pytest.approx(expected_doc1)


def test_score_length_normalization() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "alpha beta gamma")
    bm25.add_document(1, "alpha beta gamma delta epsilon zeta")

    results = bm25.score("alpha", k=2)

    assert [doc_id for doc_id, _ in results] == [0, 1]
    assert results[0][1] > results[1][1] > 0.0


def test_score_idf_favors_rarer_terms() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "common rare")
    bm25.add_document(1, "common unique")
    bm25.add_document(2, "common extra")

    rare_score = bm25.score("rare", k=1)[0][1]
    common_score = bm25.score("common", k=1)[0][1]

    assert rare_score > common_score
    assert bm25.score("common rare", k=3)[0][0] == 0


def test_score_tf_saturation() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "lora filler one")
    bm25.add_document(1, "lora lora filler")
    bm25.add_document(2, "other stuff here")

    scores = dict(bm25.score("lora", k=3))

    assert 2 not in scores
    assert scores[1] > scores[0]
    assert scores[1] < 2 * scores[0]


def test_score_matches_identifier_subparts() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "class AsyncLLMEngine: pass")
    bm25.add_document(1, "def helper(): pass")

    assert [doc_id for doc_id, _ in bm25.score("llm engine", k=5)] == [0]
    assert [doc_id for doc_id, _ in bm25.score("AsyncLLMEngine", k=5)] == [0]


@pytest.mark.parametrize(
    ("query", "k"),
    [
        pytest.param("", 5, id="empty_query"),
        pytest.param("   \t\n", 5, id="blank_query"),
        pytest.param("!!! ???", 5, id="punctuation_query"),
        pytest.param("a b", 5, id="too_short_tokens"),
        pytest.param("lora", 0, id="zero_k"),
        pytest.param("lora", -3, id="negative_k"),
    ],
)
def test_score_invalid_inputs_return_empty(query: str, k: int) -> None:
    bm25 = Bm25()
    bm25.add_document(0, "lora adapter")

    assert bm25.score(query, k) == []


def test_score_empty_index_unknown_term_and_large_k() -> None:
    bm25 = Bm25()
    assert bm25.score("lora", 5) == []

    bm25.add_document(0, "lora vllm")
    bm25.add_document(1, "openai vllm")

    assert bm25.score("missing", 5) == []
    assert len(bm25.score("vllm", 100)) == 2


def test_score_does_not_mutate_index() -> None:
    bm25 = Bm25()
    bm25.add_document(0, "lora vllm")

    before_index = {t: dict(p) for t, p in bm25.inverted_index.items()}
    before_lengths = dict(bm25.doc_lengths)
    before_terms = {d: set(ts) for d, ts in bm25.doc_terms.items()}
    before_total = bm25.total_tokens

    bm25.score("lora missing_word", k=5)

    assert bm25.inverted_index == before_index
    assert bm25.doc_lengths == before_lengths
    assert bm25.doc_terms == before_terms
    assert bm25.total_tokens == before_total


def test_instances_are_isolated() -> None:
    bm25_a = Bm25()
    bm25_b = Bm25()
    bm25_a.add_document(0, "lora vllm")

    assert bm25_b.total_tokens == 0
    assert bm25_b.doc_lengths == {}
    assert bm25_b.doc_terms == {}
    assert bm25_b.inverted_index == {}
    assert bm25_b.score("lora", 5) == []