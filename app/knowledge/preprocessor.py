
import re
import unicodedata

from dataclasses import dataclass


STOP_WORDS = frozenset({

    "a", "an", "the",

    "i", "me", "my", "mine",

    "you", "your", "yours",

    "he", "she", "it", "we", "they",

    "our", "their",

    "is", "am", "are", "was", "were",

    "be", "been", "being",

    "do", "does", "did",

    "can", "could", "would", "should",

    "how", "what", "when", "where",

    "which", "who", "why",

    "to", "of", "for", "from",

    "in", "on", "at", "by",

    "with", "and", "or",

    "please", "help", "need",

    "some", "any", "this", "that"

})


@dataclass(frozen=True, slots=True)
class ProcessedQuery:

    original_query: str

    normalized_query: str

    tokens: tuple[str, ...]

    removed_stop_words: tuple[str, ...]

    @property
    def token_count(self) -> int:

        return len(self.tokens)

    @property
    def is_empty(self) -> bool:

        return not self.tokens


def normalize_text(text: str) -> str:

    if not isinstance(text, str):

        raise ValueError(
            "Expected a text value."
        )

    normalized = unicodedata.normalize(
        "NFKC",
        text
    ).casefold()

    # Preserve common negative contractions.

    normalized = normalized.replace(
        "’",
        "'"
    )

    normalized = normalized.replace(
        "can't",
        "cannot"
    )

    normalized = normalized.replace(
        "won't",
        "will not"
    )

    normalized = normalized.replace(
        "n't",
        " not"
    )

    return " ".join(normalized.split())


def tokenize(text: str) -> set[str]:

    normalized = normalize_text(text)

    return set(
        re.findall(
            r"[^\W_]+",
            normalized,
            flags=re.UNICODE
        )
    )


def preprocess_query(query: str) -> ProcessedQuery:

    normalized = normalize_text(query)

    all_tokens = tokenize(normalized)

    meaningful_tokens = (
        all_tokens - STOP_WORDS
    )

    removed_tokens = (
        all_tokens & STOP_WORDS
    )

    return ProcessedQuery(

        original_query=query,

        normalized_query=normalized,

        tokens=tuple(
            sorted(meaningful_tokens)
        ),

        removed_stop_words=tuple(
            sorted(removed_tokens)
        )
    )
