import os
from functools import lru_cache

from pydantic import BaseModel


class Settings(BaseModel):
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    postgres_url: str = "postgresql+psycopg://postgres:postgres@db:5432/pmark"
    vector_collection: str = "pmark_documents"
    chunk_size: int = 800
    chunk_overlap: int = 200
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            postgres_url=os.getenv(
                "POSTGRES_URL",
                "postgresql+psycopg://postgres:postgres@db:5432/pmark",
            ),
            vector_collection=os.getenv("VECTOR_COLLECTION", "pmark_documents"),
            chunk_size=int(os.getenv("CHUNK_SIZE", 800)),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", 200)),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
