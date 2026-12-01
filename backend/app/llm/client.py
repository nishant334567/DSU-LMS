import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


@lru_cache
def get_chat_model() -> BaseChatModel:
    """Return the configured chat model.

    Switch providers (e.g. to DSU-LLM via an OpenAI-compatible endpoint) by
    changing LLM_PROVIDER, LLM_MODEL, LLM_API_KEY and LLM_BASE_URL only.
    """
    api_key = os.getenv("LLM_API_KEY") or os.environ["NVIDIA_API_KEY"]
    kwargs = {"api_key": api_key}
    if base_url := os.getenv("LLM_BASE_URL"):
        kwargs["base_url"] = base_url
    return init_chat_model(
        os.environ["LLM_MODEL"],
        model_provider=os.environ["LLM_PROVIDER"],
        temperature=0,
        **kwargs,
    )
