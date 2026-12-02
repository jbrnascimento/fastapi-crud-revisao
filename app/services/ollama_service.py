
import json
from collections.abc import AsyncGenerator

import httpx

from app.database import settings


class OllamaServiceError(Exception):
    """Erro durante a comunicação com o serviço Ollama."""


async def generate_response(
    messages: list[dict[str, str]],
) -> AsyncGenerator[str, None]:
    """
    Envia mensagens ao Ollama e transmite a resposta gradualmente.
    """

    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"

    payload = {
        "model": settings.ollama_model,
        "messages": messages,
        "stream": True,
        "options": {
            "num_predict": 300,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                url,
                json=payload,
            ) as response:

                response.raise_for_status()

                async for line in response.aiter_lines():

                    if not line:
                        continue

                    data = json.loads(line)

                    content = data.get("message", {}).get("content", "")

                    if content:
                        yield content

                    if data.get("done"):
                        break

    except httpx.HTTPStatusError as exc:
        raise OllamaServiceError(
            f"O Ollama retornou erro HTTP {exc.response.status_code}."
        ) from exc

    except httpx.RequestError as exc:
        raise OllamaServiceError(
            "Não foi possível estabelecer comunicação com o Ollama."
        ) from exc

    except json.JSONDecodeError as exc:
        raise OllamaServiceError(
            "O Ollama retornou uma resposta JSON inválida."
        ) from exc