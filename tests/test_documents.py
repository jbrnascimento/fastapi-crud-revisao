
from io import BytesIO
from unittest.mock import AsyncMock

import pytest
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.models import Document, DocumentChunk

from app.services.embedding_service import EmbeddingServiceError


def create_empty_pdf():
    buffer = BytesIO()

    pdf = canvas.Canvas(buffer)
    pdf.save()

    return buffer.getvalue()


def create_pdf_with_text():
    buffer = BytesIO()

    pdf = canvas.Canvas(buffer)
    pdf.drawString(100, 750, "Documento de teste para RAG.")
    pdf.save()

    return buffer.getvalue()


@pytest.mark.anyio
async def test_upload_document_invalid_extension(authenticated_client):
    response = await authenticated_client.post(
        "/documents/upload",
        files={
            "file": (
                "documento.txt",
                b"Conteudo de teste",
                "text/plain",
            )
        },
    )

    assert response.status_code == 400

    assert response.json() == {
        "detail": "Somente arquivos PDF são permitidos."
    }


@pytest.mark.anyio
async def test_upload_document_file_too_large(authenticated_client):
    content = b"A" * (10 * 1024 * 1024 + 1)

    response = await authenticated_client.post(
        "/documents/upload",
        files={
            "file": (
                "documento.pdf",
                content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 413

    assert response.json() == {
        "detail": "O arquivo não pode ultrapassar 10 MB."
    }


@pytest.mark.anyio
async def test_upload_document_invalid_pdf_signature(authenticated_client):
    response = await authenticated_client.post(
        "/documents/upload",
        files={
            "file": (
                "documento.pdf",
                b"Este arquivo nao e um PDF.",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 400

    assert response.json() == {
        "detail": "O arquivo enviado não é um PDF válido."
    }


@pytest.mark.anyio
async def test_upload_document_without_extractable_text(
    authenticated_client,
):
    content = create_empty_pdf()

    response = await authenticated_client.post(
        "/documents/upload",
        files={
            "file": (
                "documento.pdf",
                content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 422

    assert response.json() == {
        "detail": "O PDF não possui texto extraível."
    }


@pytest.mark.anyio
async def test_upload_document_success(
    authenticated_client,
    test_session,
    monkeypatch,
):
    embedding = [0.1] * 768

    mock_embedding = AsyncMock(return_value=embedding)

    monkeypatch.setattr(
        "app.services.document_service.generate_embedding",
        mock_embedding,
    )

    content = create_pdf_with_text()

    response = await authenticated_client.post(
        "/documents/upload",
        files={
            "file": (
                "manual.pdf",
                content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] > 0
    assert data["filename"] == "manual.pdf"
    assert "created_at" in data

    mock_embedding.assert_awaited_once()

    result = await test_session.execute(
        select(DocumentChunk).where(
            DocumentChunk.document_id == data["id"]
        )
    )

    saved_chunks = result.scalars().all()

    assert len(saved_chunks) == 1
    assert saved_chunks[0].content == "Documento de teste para RAG."
    assert saved_chunks[0].embedding == embedding




@pytest.mark.anyio
async def test_upload_document_embedding_error(
    authenticated_client,
    test_session,
    monkeypatch,
):
    async def mock_generate_embedding(text):
        raise EmbeddingServiceError("Erro simulado no embedding.")

    monkeypatch.setattr(
        "app.services.document_service.generate_embedding",
        mock_generate_embedding,
    )

    content = create_pdf_with_text()

    response = await authenticated_client.post(
        "/documents/upload",
        files={
            "file": (
                "manual.pdf",
                content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 502

    assert response.json() == {
        "detail": "Não foi possível gerar os embeddings do documento."
    }

    result = await test_session.execute(
        select(Document).where(
            Document.filename == "manual.pdf"
        )
    )

    saved_document = result.scalar_one_or_none()

    assert saved_document is None
