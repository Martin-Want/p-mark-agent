from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.schemas import ChatRequest, ChatResponse, HealthResponse, UploadResponse
from app.services.chat import ChatService
from app.services.ingest import IngestService

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.post("/upload", response_model=UploadResponse)
async def upload_files(files: list[UploadFile] = File(...)) -> UploadResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")
    service = IngestService()
    chunk_count = service.ingest(files)
    return UploadResponse(status="ingested", chunks=chunk_count)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    service = ChatService()
    return service.answer(request.query)
