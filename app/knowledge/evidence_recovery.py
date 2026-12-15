"""Conservative second-pass lexical evidence for enhanced hybrid retrieval.

No article IDs, no new answer text, no changes to the primary semantic policy.
"""
import math
import re

RECOVERY_FLOOR = .30


def recovery_query(query: str) -> str:
    # Preserve negation, unsupported actions and all other query terms.
    query = re.sub(r'\brunning\s+(?:very\s+)?slowly\b', 'slow', query, flags=re.I)
    query = re.sub(r'\bslowly\b', 'slow', query, flags=re.I)
    if re.search(r'\b(?:wifi|wi-fi|wireless)\b', query, flags=re.I):
        query = re.sub(r'\bconnect\b', 'connection', query, flags=re.I)
    return query


def recovery_reason(score, runner, margin, lexical_accepted):
    if not math.isfinite(score) or not math.isfinite(runner):
        return 'INVALID_SCORE'
    if not lexical_accepted:
        return 'RECOVERY_NO_LEXICAL_EVIDENCE'
    if score < RECOVERY_FLOOR:
        return 'RECOVERY_BELOW_FLOOR'
    if score <= runner or score - runner < margin:
        return 'RECOVERY_AMBIGUOUS'
    return 'LEXICAL_SEMANTIC_RECOVERY'
