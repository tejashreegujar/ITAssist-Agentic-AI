from dataclasses import dataclass
from enum import StrEnum

import openai
from google.genai import errors as google_errors
from langchain_core import exceptions as lc_errors
from pydantic import ValidationError


class LLMErrorCode(StrEnum):
    AUTHENTICATION = 'LLM_AUTHENTICATION_ERROR'
    PERMISSION = 'LLM_PERMISSION_ERROR'
    RATE_LIMIT = 'LLM_RATE_LIMIT_ERROR'
    TIMEOUT = 'LLM_TIMEOUT_ERROR'
    CONNECTION = 'LLM_CONNECTION_ERROR'
    PROVIDER_UNAVAILABLE = 'LLM_PROVIDER_UNAVAILABLE'
    INVALID_REQUEST = 'LLM_INVALID_REQUEST'
    STRUCTURED_OUTPUT = 'LLM_STRUCTURED_OUTPUT_ERROR'
    CONFIGURATION = 'LLM_CONFIGURATION_ERROR'
    UNEXPECTED = 'LLM_UNEXPECTED_ERROR'


@dataclass(frozen=True, slots=True)
class LLMFailure:
    code: LLMErrorCode
    potentially_retryable: bool
    exception_type: str
    status_code: int | None


class LLMConfigurationError(Exception):
    """Invalid LLM configuration."""


class LLMProviderConfigurationError(LLMConfigurationError, ValueError):
    """Unsupported provider."""


class LLMCredentialConfigurationError(LLMConfigurationError, RuntimeError):
    """Missing provider credentials."""


class LLMStructuredOutputError(RuntimeError):
    """Invalid structured model response."""


class LLMErrorClassifier:
    VERSION = '1.0.0'

    @staticmethod
    def _safe_status_code(exc: Exception) -> int | None:
        for attribute in ('status_code', 'code'):
            value = getattr(exc, attribute, None)
            if isinstance(value, str) and len(value) == 3 and value.isascii() and value.isdigit():
                value = int(value)
            if type(value) is int and 100 <= value <= 599:
                return value
        return None

    @classmethod
    def classify(cls, exc: Exception) -> LLMFailure:
        status = cls._safe_status_code(exc)
        code = LLMErrorCode.UNEXPECTED
        retryable = False
        if isinstance(exc, LLMConfigurationError):
            code = LLMErrorCode.CONFIGURATION
        elif isinstance(exc, (LLMStructuredOutputError, ValidationError, lc_errors.OutputParserException, openai.APIResponseValidationError)):
            code = LLMErrorCode.STRUCTURED_OUTPUT
        elif isinstance(exc, (openai.AuthenticationError, lc_errors.ModelAuthenticationError)):
            code = LLMErrorCode.AUTHENTICATION
        elif isinstance(exc, (openai.PermissionDeniedError, lc_errors.ModelPermissionDeniedError)):
            code = LLMErrorCode.PERMISSION
        elif isinstance(exc, (openai.RateLimitError, lc_errors.ModelRateLimitError)):
            code, retryable = LLMErrorCode.RATE_LIMIT, True
        elif isinstance(exc, (TimeoutError, openai.APITimeoutError, lc_errors.ModelTimeoutError)):
            code, retryable = LLMErrorCode.TIMEOUT, True
        elif isinstance(exc, (ConnectionError, openai.APIConnectionError, lc_errors.ModelConnectionError)):
            code, retryable = LLMErrorCode.CONNECTION, True
        elif isinstance(exc, (openai.BadRequestError, openai.NotFoundError, openai.UnprocessableEntityError, lc_errors.ModelInvalidRequestError, lc_errors.ModelNotFoundError, lc_errors.ContextOverflowError)):
            code = LLMErrorCode.INVALID_REQUEST
        elif isinstance(exc, (openai.InternalServerError, google_errors.ServerError)):
            code = LLMErrorCode.PROVIDER_UNAVAILABLE
            retryable = status in (500, 502, 503, 504)
        elif isinstance(exc, (openai.APIError, google_errors.APIError, lc_errors.ModelAPIError)):
            if status == 401:
                code = LLMErrorCode.AUTHENTICATION
            elif status == 403:
                code = LLMErrorCode.PERMISSION
            elif status == 429:
                code, retryable = LLMErrorCode.RATE_LIMIT, True
            elif status in (408, 504):
                code, retryable = LLMErrorCode.TIMEOUT, True
            elif status in (400, 404, 422):
                code = LLMErrorCode.INVALID_REQUEST
            elif status is not None and 500 <= status <= 599:
                code = LLMErrorCode.PROVIDER_UNAVAILABLE
                retryable = status in (500, 502, 503, 504)
        return LLMFailure(code, retryable, type(exc).__name__, status)
