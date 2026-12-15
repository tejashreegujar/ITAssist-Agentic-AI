"""Conservative coordinated-request guard, not a general intent classifier."""
import re

# Domain vocabulary is independent of article IDs and retrieval scores.
_DOMAINS = {
    'vpn': r'\bvpn\b',
    'network': r'\b(?:wi[ -]?fi|wireless|network adapter)\b',
    'email': r'\b(?:e-?mail|mailbox|outlook|mail application)\b',
    'computer': r'\b(?:laptop|notebook|desktop|computer)\b',
    'printer': r'\bprinter\b',
}
_ACTION = re.compile(r'\b(?:connect|reconnect|reset|change|recover|restart|repair|fix|configure|install|check|access|open|troubleshoot|update|replace|verify|enable|disable|unlock|log\s*in|sign\s*in)\b', re.I)
_SYMPTOM = re.compile(r'\b(?:not working|cannot|can.t|unable|slow|slowly|broken|disconnected|fails?|failing|forgot|locked|incorrect)\b', re.I)
_SPLIT = re.compile(r'\s+(?:and(?:\s+then)?|also|then|as well as|or)\s+|[;\n]+|[.!?]\s+', re.I)
CLARIFICATION = ('Your message appears to contain separate IT issues. '
                 'Please describe one issue you want to resolve first.')


def requires_clarification(query: str) -> bool:
    if not isinstance(query, str):
        return False
    scopes = []
    for clause in _SPLIT.split(query):
        domains = {name for name, pattern in _DOMAINS.items()
                   if re.search(pattern, clause, re.I)}
        if domains and (_ACTION.search(clause) or _SYMPTOM.search(clause)):
            scopes.append(domains)
    return any(a.isdisjoint(b) for i, a in enumerate(scopes)
               for b in scopes[i + 1:])
