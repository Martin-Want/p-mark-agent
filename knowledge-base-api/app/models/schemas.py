from typing import List

from pydantic import BaseModel


class ChatRequest(BaseModel):
    query: str


class ChatResponse(BaseModel):
    answer: str
    sources: List[str]


class UploadResponse(BaseModel):
    status: str
    chunks: int


class HealthResponse(BaseModel):
    status: str
