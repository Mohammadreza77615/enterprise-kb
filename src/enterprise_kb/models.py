from typing import Literal

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class Citation(BaseModel):
    id: str
    title: str
    source: str
    version: str = ""


class GeneratedAnswer(BaseModel):
    status: Literal["answered", "refused"]
    answer: str = Field(max_length=10000)
    citation_ids: list[str] = Field(default_factory=list, max_length=3)
    refusal_reason: str | None = Field(default=None, max_length=2000)


class QueryResponse(BaseModel):
    request_id: str
    route: Literal["document", "ticket", "unsupported"]
    status: Literal["answered", "refused", "not_found"]
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refusal_reason: str | None = None
    trace: list[dict] = Field(default_factory=list)
    token_usage: dict[str, int] = Field(default_factory=dict)
