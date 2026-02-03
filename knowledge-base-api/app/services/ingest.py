import logging
from typing import List

from fastapi import UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import get_settings
from app.core.vector_store import VectorStoreProvider
from app.services.document_loader import DocumentLoader

logger = logging.getLogger(__name__)


class IngestService:
    def __init__(
        self,
        loader: DocumentLoader | None = None,
        store_provider: VectorStoreProvider | None = None,
    ) -> None:
        self.loader = loader or DocumentLoader()
        self.store_provider = store_provider or VectorStoreProvider()
        self.settings = get_settings()

    def ingest(self, files: List[UploadFile]) -> int:
        docs = self.loader.load_from_uploads(files)
        if not docs:
            return 0

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.settings.chunk_size, chunk_overlap=self.settings.chunk_overlap
        )
        chunks = splitter.split_documents(docs)

        store = self.store_provider.get_store()
        store.add_documents(chunks)
        logger.info(
            "Ingested %s chunks from files: %s",
            len(chunks),
            [upload.filename for upload in files],
        )
        return len(chunks)
