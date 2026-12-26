"""Maps LLM provider failures to clear HTTP errors for API handlers."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException, status
from openai import APIStatusError, OpenAIError

from app.llm.client import LLMConfigurationError


@contextmanager
def llm_errors_as_http() -> Iterator[None]:
    """Turn missing LLM configuration into 503 and provider errors into 502."""
    try:
        yield
    except LLMConfigurationError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except OpenAIError as error:
        detail = "LLM provider request failed. Check LLM_MODEL, LLM_BASE_URL, and the API key."
        if isinstance(error, APIStatusError) and error.status_code == 404:
            detail = (
                "The LLM provider could not find this model. Check that LLM_MODEL "
                "matches a model available at LLM_BASE_URL."
            )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail) from error
