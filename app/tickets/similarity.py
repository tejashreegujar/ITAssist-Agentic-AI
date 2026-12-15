import re
import unicodedata

from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class SimilarityResult:

    score: float
    lexical_score: float
    sequence_score: float
    exact_match: bool
    duplicate_candidate: bool
    reason: str


class TicketSimilarityEngine:

    VERSION = "1.1.0"

    STOP_WORDS = frozenset({
        "i", "my", "me", "the", "a", "an",
        "is", "am", "are", "was", "were",
        "to", "of", "for", "with",
        "please", "having", "experiencing",
        "have", "has", "it"
    })

    PHRASE_RULES = (
        (
            r"\b(?:unable to connect|cannot connect|"
            r"can't connect|can not connect|"
            r"not connecting|connection failed|"
            r"connection failure|connection issue|"
            r"connection failing|"
            r"connection is failing|"
            r"connection has failed|"
            r"connection keeps failing|"
            r"connection is not working|"
            r"connection not working)\b",
            "connectionfailure"
        ),
        (
            r"\b(?:not working|does not work|"
            r"doesn't work|stopped working|"
            r"not functioning)\b",
            "malfunction"
        ),
        (
            r"\b(?:wi-fi|wi fi)\b",
            "wifi"
        ),
        (
            r"\b(?:not receiving|cannot receive|"
            r"unable to receive)\b",
            "receivefailure"
        ),
        (
            r"\b(?:not sending|cannot send|"
            r"unable to send)\b",
            "sendfailure"
        ),
        (
            r"\b(?:forgot password|reset password|"
            r"password reset)\b",
            "passwordreset"
        )
    )

    PROBLEM_TERMS = frozenset({
        "connectionfailure",
        "malfunction",
        "receivefailure",
        "sendfailure",
        "passwordreset",
        "broken",
        "crash",
        "locked",
        "slow",
        "failure",
        "error",
        "unavailable"
    })

    def __init__(
        self,
        threshold: float = 0.85
    ):

        if not 0 < threshold <= 1:
            raise ValueError(
                "Similarity threshold must be "
                "greater than 0 and at most 1."
            )

        self.threshold = threshold

    @staticmethod
    def normalize(value: str) -> str:

        if not isinstance(value, str):
            raise ValueError(
                "Issue must be a string."
            )

        value = unicodedata.normalize(
            "NFKC",
            value
        )

        value = value.casefold()

        return " ".join(value.split())

    def canonicalize(self, issue: str) -> str:

        text = self.normalize(issue)

        for pattern, replacement in self.PHRASE_RULES:

            text = re.sub(
                pattern,
                replacement,
                text
            )

        tokens = re.findall(
            r"\b\w+\b",
            text
        )

        tokens = [
            token
            for token in tokens
            if token not in self.STOP_WORDS
        ]

        return " ".join(
            sorted(set(tokens))
        )

    @staticmethod
    def jaccard_similarity(
        first: set[str],
        second: set[str]
    ) -> float:

        union = first | second

        if not union:
            return 0.0

        return len(first & second) / len(union)

    def compare(
        self,
        first_issue: str,
        second_issue: str
    ) -> SimilarityResult:

        first = self.normalize(first_issue)
        second = self.normalize(second_issue)

        if not first or not second:

            return SimilarityResult(
                score=0.0,
                lexical_score=0.0,
                sequence_score=0.0,
                exact_match=False,
                duplicate_candidate=False,
                reason="EMPTY_ISSUE"
            )

        if first == second:

            return SimilarityResult(
                score=1.0,
                lexical_score=1.0,
                sequence_score=1.0,
                exact_match=True,
                duplicate_candidate=True,
                reason="EXACT_MATCH"
            )

        first_canonical = self.canonicalize(first)
        second_canonical = self.canonicalize(second)

        first_tokens = set(
            first_canonical.split()
        )

        second_tokens = set(
            second_canonical.split()
        )

        if not first_tokens or not second_tokens:

            return SimilarityResult(
                score=0.0,
                lexical_score=0.0,
                sequence_score=0.0,
                exact_match=False,
                duplicate_candidate=False,
                reason="INSUFFICIENT_TERMS"
            )

        lexical_score = self.jaccard_similarity(
            first_tokens,
            second_tokens
        )

        sequence_score = SequenceMatcher(
            None,
            first_canonical,
            second_canonical,
            autojunk=False
        ).ratio()

        score = (
            0.75 * lexical_score
            + 0.25 * sequence_score
        )

        first_problems = (
            first_tokens & self.PROBLEM_TERMS
        )

        second_problems = (
            second_tokens & self.PROBLEM_TERMS
        )

        shared_problem = (
            first_problems & second_problems
        )

        shared_context = (
            (first_tokens & second_tokens)
            - self.PROBLEM_TERMS
        )

        if (
            first_problems
            and second_problems
            and first_problems != second_problems
        ):

            reason = "DIFFERENT_PROBLEM_TYPES"
            duplicate_candidate = False

        elif not shared_problem:

            reason = "NO_SHARED_PROBLEM"
            duplicate_candidate = False

        elif not shared_context:

            reason = "NO_SHARED_CONTEXT"
            duplicate_candidate = False

        elif score >= self.threshold:

            reason = "SIMILARITY_THRESHOLD_MET"
            duplicate_candidate = True

        else:

            reason = "BELOW_THRESHOLD"
            duplicate_candidate = False

        return SimilarityResult(
            score=round(score, 6),
            lexical_score=round(lexical_score, 6),
            sequence_score=round(sequence_score, 6),
            exact_match=False,
            duplicate_candidate=duplicate_candidate,
            reason=reason
        )