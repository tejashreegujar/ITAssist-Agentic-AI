import os
from pathlib import Path

from app.llm.error_classifier import (
    LLMProviderConfigurationError,
    LLMCredentialConfigurationError,
)

from app.observability.llm_callback import LLMCallback
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI


# Resolve the project root directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Load environment configuration
load_dotenv(
    dotenv_path=BASE_DIR / ".env",
    override=True
)


def get_active_provider() -> str:
    provider = os.getenv(
        "LLM_PROVIDER", "openai"
    ).strip().lower()

    if provider == "gemini":
        provider = "google"

    if provider not in ("openai", "google"):
        raise LLMProviderConfigurationError(
            "Unsupported LLM provider. "
            "Choose openai or google."
        )

    return provider


def get_chat_model(provider: str | None = None):

    selected = (
        provider or get_active_provider()
    ).strip().lower()

    if selected == "openai":

        api_key = os.getenv(
            "OPENAI_API_KEY", ""
        ).strip()

        if not api_key:
            raise LLMCredentialConfigurationError(
                "OPENAI_API_KEY is not configured."
            )

        return ChatOpenAI(
            model=os.getenv(
                "OPENAI_MODEL", "gpt-4o-mini"
            ),
            api_key=api_key,
            temperature=0,
            timeout=30,
            max_retries=2,
            callbacks=[LLMCallback("openai")] 
        )

    elif selected in ("google", "gemini"):

        api_key = (
            os.getenv("GOOGLE_API_KEY")
            or os.getenv("GEMINI_API_KEY")
            or ""
        ).strip()

        if not api_key:
            raise LLMCredentialConfigurationError(
                "GOOGLE_API_KEY is not configured."
            )

        return ChatGoogleGenerativeAI(
            model=os.getenv(
                "GOOGLE_MODEL", "gemini-3.5-flash-lite"
            ),
            google_api_key=api_key,
            timeout=30,
            max_retries=2,
            callbacks=[LLMCallback("google")]
        )

    raise LLMProviderConfigurationError(
        "Unsupported LLM provider. Choose openai or google."
    )


def get_structured_model(
    schema,
    provider: str | None = None
):
    model = get_chat_model(provider)

    return model.with_structured_output(schema)
