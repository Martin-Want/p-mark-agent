import logging
from typing import List

from fastapi import HTTPException
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.core.config import Settings, get_settings
from app.core.vector_store import VectorStoreProvider
from app.models.schemas import ChatResponse

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(
        self,
        store_provider: VectorStoreProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.store_provider = store_provider or VectorStoreProvider(self.settings)
        if not self.settings.openai_api_key:
            raise HTTPException(status_code=500, detail="OPENAI_API_KEY 未配置，无法完成对话。")

    def _build_chain(self):
        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a helpful assistant for PMark and compliance questions. "
                    "Use the provided context to answer. If unsure, say you do not know. "
                    "Cite sources by filename.",
                ),
                ("human", "Question: {question}\n\nContext:\n{context}"),
            ]
        )
        llm = ChatOpenAI(model=self.settings.openai_model, api_key=self.settings.openai_api_key)
        return prompt | llm | StrOutputParser()

    def answer(self, query: str) -> ChatResponse:
        store = self.store_provider.get_store()
        retriever = store.as_retriever(search_kwargs={"k": 4})
        docs = retriever.get_relevant_documents(query)

        if not docs:
            return ChatResponse(answer="知识库暂无匹配内容，请先上传资料。", sources=[])

        context = "\n\n".join(
            f"Source: {doc.metadata.get('source', 'unknown')}\n{doc.page_content}"
            for doc in docs
        )
        sources = list({doc.metadata.get("source", "unknown") for doc in docs})

        chain = self._build_chain()
        answer = chain.invoke({"question": query, "context": context})
        logger.info(
            "Chat answered with %s docs, sources=%s, query_len=%s",
            len(docs),
            sources,
            len(query),
        )
        return ChatResponse(answer=answer, sources=sources)
