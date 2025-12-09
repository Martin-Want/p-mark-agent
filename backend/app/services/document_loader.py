import tempfile
from pathlib import Path
from typing import Iterable, List

import pandas as pd
from PyPDF2 import PdfReader
from docx import Document as DocxDocument
from fastapi import UploadFile
from langchain.docstore.document import Document


class DocumentLoader:
    def __init__(self) -> None:
        self.supported_ext = {".txt", ".md", ".pdf", ".docx", ".doc", ".xlsx", ".xls"}

    def load_from_uploads(self, uploaded_files: Iterable[UploadFile]) -> List[Document]:
        docs: List[Document] = []
        for upload in uploaded_files:
            docs.extend(self._load_single(upload))
        return docs

    def _load_single(self, upload: UploadFile) -> List[Document]:
        suffix = Path(upload.filename).suffix.lower()
        metadata = {"source": upload.filename}

        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(upload.file.read())
            tmp_path = Path(tmp.name)

        try:
            if suffix in {".txt", ".md"}:
                text = tmp_path.read_text(encoding="utf-8", errors="ignore")
                return [Document(page_content=text, metadata=metadata)]

            if suffix == ".pdf":
                reader = PdfReader(str(tmp_path))
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
                return [Document(page_content=text, metadata=metadata)]

            if suffix in {".docx", ".doc"}:
                doc = DocxDocument(str(tmp_path))
                text = "\n".join(p.text for p in doc.paragraphs)
                return [Document(page_content=text, metadata=metadata)]

            if suffix in {".xlsx", ".xls"}:
                df = pd.read_excel(str(tmp_path), sheet_name=None)
                sheets = []
                for sheet_name, sheet_df in df.items():
                    sheets.append(f"# Sheet: {sheet_name}\n{sheet_df.to_csv(index=False)}")
                return [Document(page_content="\n\n".join(sheets), metadata=metadata)]

            # fallback text
            text = tmp_path.read_text(encoding="utf-8", errors="ignore")
            return [Document(page_content=text, metadata=metadata)]
        finally:
            tmp_path.unlink(missing_ok=True)
