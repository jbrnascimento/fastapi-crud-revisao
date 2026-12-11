import httpx

from app.database import settings


class EmbeddingServiceError(Exception):
    """Erro durante a geração de embeddings pelo Ollama."""


async def generate_embedding(text: str) -> list[float]:
    """
    Envia um texto ao Ollama e retorna seu embedding.
    """
    url = f"{settings.ollama_base_url.rstrip('/')}/api/embed"

    payload = {
        "model": settings.ollama_embedding_model,
        "input": text,
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                json=payload,
            )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise EmbeddingServiceError(
                    "O Ollama retornou uma estrutura JSON inválida."
                )

            embeddings = data.get("embeddings")

            if not embeddings or not isinstance(embeddings, list):
                raise EmbeddingServiceError(
                    "O Ollama não retornou embeddings válidos."
                )

            embedding = embeddings[0]

            if (
                not isinstance(embedding, list)
                or len(embedding) != 768
                or not all(
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    for value in embedding
                )
            ):
                raise EmbeddingServiceError(
                    "O embedding retornado possui formato ou dimensão inválida."
                )

            return [float(value) for value in embedding]
    except httpx.HTTPStatusError as exc:
        raise EmbeddingServiceError(
            f"O Ollama retornou erro HTTP {exc.response.status_code}."
        ) from exc

    except httpx.RequestError as exc:
        raise EmbeddingServiceError(
            "Não foi possível estabelecer comunicação com o Ollama."
        ) from exc

    except ValueError as exc:
        raise EmbeddingServiceError(
            "O Ollama retornou uma resposta JSON inválida."
        ) from exc