import logging
import httpx
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from routers.auth import get_current_user
from core.config import config

router = APIRouter(prefix="/api", tags=["multimodal"])
logger = logging.getLogger("multimodal-router")
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


async def read_upload(file: UploadFile) -> bytes:
    """Read an upload within the same 25 MiB limit used by the web client."""
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="单个文件不能超过 25 MB")
    return content

@router.post("/transcribe")
async def transcribe_audio_api(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """Transcribe audio using local SenseVoice API."""
    try:
        content = await read_upload(file)
        async with httpx.AsyncClient() as client:
            files = {"file": (file.filename, content, file.content_type)}
            resp = await client.post(
                config.SENSEVOICE_STT_URL, files=files, timeout=30.0
            )
            if resp.status_code == 200:
                result = resp.json()
                return {"text": result.get("results", "")}
            else:
                raise HTTPException(status_code=resp.status_code, detail="Transcription failed")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error transcribing audio: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/parse-file")
async def parse_file_api(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """Extract text from uploaded files (PDF, TXT, etc.)."""
    try:
        content = await read_upload(file)
        text = ""
        filename = (file.filename or "").lower()
        if not filename:
            raise HTTPException(status_code=400, detail="文件名不能为空")
        
        if filename.endswith(".pdf"):
            import io
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(content))
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"
        elif filename.endswith(".docx"):
            import io
            import docx
            doc = docx.Document(io.BytesIO(content))
            text = "\n".join([p.text for p in doc.paragraphs])
        else:
            text = content.decode('utf-8', errors='ignore')
            
        return {"text": text.strip()}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error parsing file: {e}")
        raise HTTPException(status_code=400, detail=f"文件解析失败：{e}") from e
