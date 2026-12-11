
import os
import tempfile
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
)
from pypdf.errors import PdfReadError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.database import get_session
from app.models import User
from app.schemas import DocumentPublic
from app.services.chunk_service import split_into_chunks
from app.services.document_service import (
    create_document,
    create_document_chunks,
)
from app.services.embedding_service import EmbeddingServiceError
from app.services.pdf_service import extract_text_from_pdf


router = APIRouter(
    prefix="/documents",
    tags=["Documentos"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024


@router.post(
    "/upload",
    response_model=DocumentPublic,
    status_code=201,
)
async def upload_document(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    file: Annotated[UploadFile, File()],
):

    temp_path = None

    try:
        # 1. Verifica a extensão do arquivo
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Somente arquivos PDF são permitidos.",
            )

        # 2. Lê o arquivo e verifica o tamanho
        content = await file.read(MAX_FILE_SIZE + 1)

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="O arquivo não pode ultrapassar 10 MB.",
            )

        # 3. Verifica a assinatura do PDF
        if b"%PDF-" not in content[:1024]:
            raise HTTPException(
                status_code=400,
                detail="O arquivo enviado não é um PDF válido.",
            )

        # 4. Cria um arquivo temporário para o processamento
        with tempfile.NamedTemporaryFile(
            suffix=".pdf",
            delete=False,
        ) as temp_file:
            temp_file.write(content)
            temp_path = temp_file.name

        # 5. Extrai o texto do PDF
        pages = extract_text_from_pdf(temp_path)

        if not pages:
            raise HTTPException(
                status_code=422,
                detail="O PDF não possui texto extraível.",
            )

        # 6. Divide o texto em chunks
        chunks = split_into_chunks(pages)

        if not chunks:
            raise HTTPException(
                status_code=422,
                detail="Não foi possível gerar chunks do PDF.",
            )

        # 7. Cria o documento e seus chunks
        try:
            document = await create_document(
                session=session,
                user_id=current_user.id,
                filename=file.filename,
            )

            await create_document_chunks(
                session=session,
                document_id=document.id,
                chunks=chunks,
            )

            await session.refresh(document)

            await session.commit()

            return document

        except Exception:
            await session.rollback()
            raise

    except PdfReadError:
        raise HTTPException(
            status_code=400,
            detail="Não foi possível ler o arquivo PDF.",
        )

    except EmbeddingServiceError:
        raise HTTPException(
            status_code=502,
            detail="Não foi possível gerar os embeddings do documento.",
        )

    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)

        await file.close()
