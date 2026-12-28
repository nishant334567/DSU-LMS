import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


class LLMConfigurationError(RuntimeError):
    """Raised when the configured LLM provider has no API key."""


LLM_TIMEOUT_SECONDS = 150  # so a stalled provider can't block a background fill


@lru_cache
def get_chat_model() -> BaseChatModel:
    """Return the configured chat model.

    Switch providers (e.g. to DSU-LLM via an OpenAI-compatible endpoint) by
    changing LLM_PROVIDER, LLM_MODEL, LLM_API_KEY and LLM_BASE_URL only.
    """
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
