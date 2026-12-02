import httpx
import pytest

from app.services.ollama_service import (
    generate_response,
    OllamaServiceError,
)


@pytest.mark.anyio
async def test_ollama_http_error(monkeypatch):

    class FakeResponse:

        def raise_for_status(self):
            request = httpx.Request("POST", "http://ollama:11434/api/chat")

            response = httpx.Response(
                status_code=500,
                request=request,
            )

            raise httpx.HTTPStatusError(
                "Erro interno do servidor",
                request=request,
                response=response,
            )

    class FakeClient:

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        def stream(self, *args, **kwargs):
            return FakeResponseContext()

    class FakeResponseContext:

        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(
        "app.services.ollama_service.httpx.AsyncClient",
        FakeClient,
    )

    with pytest.raises(OllamaServiceError) as exc_info:

        async for _ in generate_response(
            [{"role": "user", "content": "Olá"}]
        ):
            pass

    assert "erro HTTP 500" in str(exc_info.value)


@pytest.mark.anyio
async def test_ollama_connection_error(monkeypatch):

    class FakeClient:

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        def stream(self, *args, **kwargs):
            raise httpx.ConnectError(
                "Connection refused",
                request=httpx.Request(
                    "POST",
                    "http://ollama:11434/api/chat",
                ),
            )

    monkeypatch.setattr(
        "app.services.ollama_service.httpx.AsyncClient",
        FakeClient,
    )

    with pytest.raises(OllamaServiceError) as exc_info:

        async for _ in generate_response(
            [{"role": "user", "content": "Olá"}]
        ):
            pass

    assert "comunicação com o Ollama" in str(exc_info.value)    


@pytest.mark.anyio
async def test_ollama_invalid_json(monkeypatch):

    class FakeResponse:

        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield "isso não é um json válido"

    class FakeResponseContext:

        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            pass

    class FakeClient:

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        def stream(self, *args, **kwargs):
            return FakeResponseContext()

    monkeypatch.setattr(
        "app.services.ollama_service.httpx.AsyncClient",
        FakeClient,
    )

    with pytest.raises(OllamaServiceError) as exc_info:

        async for _ in generate_response(
            [{"role": "user", "content": "Olá"}]
        ):
            pass

    assert "JSON inválida" in str(exc_info.value)    