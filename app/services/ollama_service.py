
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



async def classify_conversation_context(
    previous_question: str,
    previous_answer: str,
    current_question: str,
) -> bool:
    """
    Classifica se a pergunta atual depende do contexto anterior.

    Retorna:
        True: pergunta complementar.
        False: mudança de assunto.
    """

    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"

    messages = [
        {
            "role": "system",
            "content": (
                "Você é um classificador de contexto de conversas.\n"
                "Analise se a pergunta atual depende da pergunta "
                "e da resposta anteriores.\n\n"
                "Responda exclusivamente com uma destas opções:\n"
                "CONTINUA\n"
                "NOVO_ASSUNTO\n\n"
                "CONTINUA significa que a pergunta atual depende "
                "das informações anteriores, mesmo que não utilize "
                "pronomes ou palavras de referência.\n"
                "NOVO_ASSUNTO significa que a pergunta atual trata "
                "de um tema independente."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Pergunta anterior: {previous_question}\n"
                f"Resposta anterior: {previous_answer}\n"
                f"Pergunta atual: {current_question}"
            ),
        },
    ]

    payload = {
        "model": settings.ollama_model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0,
            "num_predict": 20,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                json=payload,
            )

            response.raise_for_status()

            data = response.json()

            content = (
                data.get("message", {})
                .get("content", "")
                .strip()
                .upper()
            )

            if content == "CONTINUA":
                return True

            if content == "NOVO_ASSUNTO":
                return False

            return False

    except httpx.HTTPStatusError as exc:
        raise OllamaServiceError(
            f"O Ollama retornou erro HTTP {exc.response.status_code}."
        ) from exc

    except httpx.RequestError as exc:
        raise OllamaServiceError(
            "Não foi possível estabelecer comunicação com o Ollama."
        ) from exc

    except (json.JSONDecodeError, ValueError) as exc:
        raise OllamaServiceError(
            "O Ollama retornou uma resposta JSON inválida."
        ) from exc
    