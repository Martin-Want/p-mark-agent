from fastapi import HTTPException
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGVector

from app.core.config import Settings, get_settings


class VectorStoreProvider:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _get_embeddings(self) -> OpenAIEmbeddings:
        if not self.settings.openai_api_key:
            raise HTTPException(
                status_code=500, detail="OPENAI_API_KEY 未配置，无法创建向量库。"
            )
        return OpenAIEmbeddings(api_key=self.settings.openai_api_key)

    def get_store(self) -> PGVector:
        embeddings = self._get_embeddings()
        store = PGVector(
            embeddings=embeddings,
            collection_name=self.settings.vector_collection,
            connection=self.settings.postgres_url,
            use_jsonb=True,
        )
        return store
