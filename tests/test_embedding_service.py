import pytest
import httpx
import json
from unittest.mock import patch
from app.services.embedding_service import (
    EmbeddingServiceError,
    generate_embedding,
)


@pytest.mark.anyio
async def test_generate_embedding():
    embedding = [0.1] * 768

    def mock_handler(request):
        assert request.url.path == "/api/embed"

        payload = request.read()
        data = json.loads(payload)

        assert data["model"] == "nomic-embed-text"
        assert data["input"] == "Texto para teste."

        return httpx.Response(
            200,
            json={
                "embeddings": [embedding],
            },
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        result = await generate_embedding("Texto para teste.")

    assert len(result) == 768
    assert all(isinstance(value, float) for value in result)

    
@pytest.mark.anyio
async def test_generate_embedding_invalid_dimension():
    embedding = [0.1] * 100

    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "embeddings": [embedding],
            },
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(EmbeddingServiceError):
            await generate_embedding("Texto para teste.")    


@pytest.mark.anyio
async def test_generate_embedding_missing_embeddings():
    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "model": "nomic-embed-text",
            },
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(EmbeddingServiceError):
            await generate_embedding("Texto para teste.") 


@pytest.mark.anyio
async def test_generate_embedding_http_error():
    def mock_handler(request):
        return httpx.Response(
            500,
            json={"detail": "Erro interno do servidor."},
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="erro HTTP 500",
        ):
            await generate_embedding("Texto para teste.") 



@pytest.mark.anyio
async def test_generate_embedding_connection_error():
    def mock_handler(request):
        raise httpx.ConnectError("Falha de conexão.")

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="Não foi possível estabelecer comunicação",
        ):
            await generate_embedding("Texto para teste.")  



@pytest.mark.anyio
async def test_generate_embedding_invalid_json():
    def mock_handler(request):
        return httpx.Response(
            200,
            content=b"Resposta invalida",
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="resposta JSON inválida",
        ):
            await generate_embedding("Texto para teste.")    


@pytest.mark.anyio
async def test_generate_embedding_invalid_json_structure():
    def mock_handler(request):
        return httpx.Response(
            200,
            json=["resposta", "incorreta"],
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="estrutura JSON inválida",
        ):
            await generate_embedding("Texto para teste.")     


@pytest.mark.anyio
async def test_generate_embedding_non_numeric_values():
    embedding = ["texto"] * 768

    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "embeddings": [embedding],
            },
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="formato ou dimensão inválida",
        ):
            await generate_embedding("Texto para teste.") 


@pytest.mark.anyio
async def test_generate_embedding_boolean_values():
    embedding = [True] * 768

    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "embeddings": [embedding],
            },
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="formato ou dimensão inválida",
        ):
            await generate_embedding("Texto para teste.")                                                                      


@pytest.mark.anyio
async def test_generate_embedding_empty_embeddings():
    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "embeddings": [],
            },
        )

    transport = httpx.MockTransport(mock_handler)

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    with patch(
        "app.services.embedding_service.httpx.AsyncClient",
        side_effect=mock_client,
    ):
        with pytest.raises(
            EmbeddingServiceError,
            match="embeddings válidos",
        ):
            await generate_embedding("Texto para teste.")            