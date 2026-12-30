"""The chat model shared by question generation and the tutor, configured from .env."""

import os
from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

import app.config  # noqa: F401  (loads .env)

LLM_TIMEOUT_SECONDS = 150


class LLMConfigurationError(RuntimeError):
    """Raised when the configured LLM provider has no API key."""


@lru_cache
def get_chat_model() -> BaseChatModel:
    """Return the chat model chosen by LLM_PROVIDER, LLM_MODEL, LLM_API_KEY and LLM_BASE_URL."""
    api_key = os.getenv("LLM_API_KEY") or os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise LLMConfigurationError(
            "LLM credentials are not configured. Set LLM_API_KEY or NVIDIA_API_KEY "
            "in the project .env file, then restart the backend."
        )
    kwargs = {"api_key": api_key}
    if base_url := os.getenv("LLM_BASE_URL"):
        kwargs["base_url"] = base_url
    return init_chat_model(
        os.environ["LLM_MODEL"],
        model_provider=os.environ["LLM_PROVIDER"],
        temperature=0,
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=1,
        **kwargs,
    )
