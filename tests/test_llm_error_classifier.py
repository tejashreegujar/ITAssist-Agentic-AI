import httpx
import openai
import pytest
from google.genai import errors as google_errors
from langchain_core import exceptions as lc_errors
from pydantic import BaseModel, ValidationError
from app.llm.error_classifier import (
    LLMErrorClassifier, LLMErrorCode as Code,
    LLMConfigurationError, LLMStructuredOutputError,
    LLMProviderConfigurationError, LLMCredentialConfigurationError,
)

@pytest.mark.parametrize('exc,code,retry', [
    (TimeoutError('test'), Code.TIMEOUT, True),
    (ConnectionError('test'), Code.CONNECTION, True),
    (lc_errors.OutputParserException('test'), Code.STRUCTURED_OUTPUT, False),
    (LLMStructuredOutputError('test'), Code.STRUCTURED_OUTPUT, False),
    (LLMConfigurationError('test'), Code.CONFIGURATION, False),
    (ValueError('test'), Code.UNEXPECTED, False),
    (RuntimeError('test'), Code.UNEXPECTED, False),
    (AttributeError('test'), Code.UNEXPECTED, False),
])
def test_basic(exc, code, retry):
    result = LLMErrorClassifier.classify(exc)
    assert result.code == code
    assert result.potentially_retryable is retry

@pytest.mark.parametrize('status,cls,code,retry', [
    (401, openai.AuthenticationError, Code.AUTHENTICATION, False),
    (403, openai.PermissionDeniedError, Code.PERMISSION, False),
    (429, openai.RateLimitError, Code.RATE_LIMIT, True),
    (400, openai.BadRequestError, Code.INVALID_REQUEST, False),
    (503, openai.InternalServerError, Code.PROVIDER_UNAVAILABLE, True),
])
def test_openai(status, cls, code, retry):
    response = httpx.Response(status, request=httpx.Request('POST', 'https://example.invalid'))
    result = LLMErrorClassifier.classify(cls('test', response=response, body=None))
    assert (result.code, result.status_code, result.potentially_retryable) == (code, status, retry)

@pytest.mark.parametrize('status,code,retry', [
    (400, Code.INVALID_REQUEST, False), (401, Code.AUTHENTICATION, False),
    (403, Code.PERMISSION, False), (404, Code.INVALID_REQUEST, False),
    (408, Code.TIMEOUT, True), (429, Code.RATE_LIMIT, True),
    (500, Code.PROVIDER_UNAVAILABLE, True), (503, Code.PROVIDER_UNAVAILABLE, True),
])
def test_google(status, code, retry):
    cls = google_errors.ServerError if status >= 500 else google_errors.ClientError
    result = LLMErrorClassifier.classify(cls(status, {'error': {'code': status, 'message': 'test'}}))
    assert (result.code, result.status_code, result.potentially_retryable) == (code, status, retry)

def test_validation():
    class Schema(BaseModel):
        employee_id: str
    with pytest.raises(ValidationError) as exc:
        Schema.model_validate({})
    assert LLMErrorClassifier.classify(exc.value).code == Code.STRUCTURED_OUTPUT

def test_secret():
    assert 'TEST_SECRET' not in repr(LLMErrorClassifier.classify(RuntimeError('TEST_SECRET')))

@pytest.mark.parametrize('status', ['SECRET', '429 SECRET', '999', -1, True, None])
def test_unsafe_status(status):
    exc = RuntimeError('test')
    exc.status_code = status
    assert LLMErrorClassifier.classify(exc).status_code is None

def test_unrelated_status():
    exc = RuntimeError('test')
    exc.status_code = 429
    assert LLMErrorClassifier.classify(exc).code == Code.UNEXPECTED

@pytest.mark.parametrize('cls,base', [(LLMProviderConfigurationError, ValueError), (LLMCredentialConfigurationError, RuntimeError)])
def test_configuration_compatibility(cls, base):
    exc = cls('test')
    assert isinstance(exc, base)
    assert LLMErrorClassifier.classify(exc).code == Code.CONFIGURATION
