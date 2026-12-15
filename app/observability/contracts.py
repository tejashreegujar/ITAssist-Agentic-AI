"""Closed event vocabulary; extend explicitly as instrumentation grows."""
from enum import StrEnum

class Event(StrEnum):
    STARTUP = 'application.startup'
    LOGGING_DEGRADED = 'logging.degraded'
    LEGACY = 'legacy.log'
    HTTP = 'http.request.finished'
    TURN = 'conversation.turn.finished'
    NODE = 'graph.node.finished'
    LLM = 'llm.call.finished'
    AGENT = 'agent.routing.finished'
    RAG = 'rag.retrieval.finished'
    SECURITY = 'security.policy.blocked'

class Component(StrEnum):
    API = 'api'
    CLI = 'cli'
    LOGGING = 'logging'
