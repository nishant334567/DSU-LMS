"""Shared base models and field types."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


Identifier = Annotated[str, StringConstraints(min_length=1)]


class StrictModel(BaseModel):
    """A strict model that rejects unknown fields."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class IdentifiedDocument(StrictModel):
    """A MongoDB document whose `_id` is a string."""

    id: Identifier = Field(alias="_id")
