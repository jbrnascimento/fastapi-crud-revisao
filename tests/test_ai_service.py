
import pytest

from app.models import DocumentChunk
from app.services.ai_service import (
    build_context,
    build_contextual_query,
)


def test_build_context():
    chunks = [
        DocumentChunk(
            page_number=1,
            content="Primeiro trecho.",
        ),
        DocumentChunk(
            page_number=2,
            content="Segundo trecho.",
        ),
    ]

    result = build_context(chunks)

    expected = (
        "[Página 1]\n"
        "Primeiro trecho.\n\n"
        "[Página 2]\n"
        "Segundo trecho."
    )

    assert result == expected


def test_build_context_empty_list():
    result = build_context([])

    assert result == "Nenhum trecho relevante foi encontrado."


def build_rag_messages(
    messages: list[dict[str, str]],
    context: str,
) -> list[dict[str, str]]:

    system_message = {
        "role": "system",
        "content": (
            "Você é um assistente que responde perguntas "
            "utilizando os documentos fornecidos como fonte.\n\n"
            "Regras:\n"
            "1. Utilize o contexto dos documentos para responder.\n"
            "2. Não invente informações que não estejam no contexto.\n"
            "3. Se não encontrar a resposta nos documentos, "
            "informe claramente que não encontrou a informação.\n"
            "4. Responda em português.\n\n"
            f"Contexto dos documentos:\n{context}"
        ),
    }

    return [system_message, *messages]


@pytest.mark.anyio
async def test_build_contextual_query_first_question():
    messages = [
        {
            "role": "user",
            "content": "Quantos livros posso emprestar?",
        },
    ]

    result = await build_contextual_query(messages)

    assert result == "Quantos livros posso emprestar?"


@pytest.mark.anyio
async def test_build_contextual_query_follow_up(monkeypatch):
    async def fake_classifier(**kwargs):
        return True

    monkeypatch.setattr(
        "app.services.ai_service.classify_conversation_context",
        fake_classifier,
    )

    messages = [
        {
            "role": "user",
            "content": "Quantos livros posso emprestar?",
        },
        {
            "role": "assistant",
            "content": "O limite é de três livros.",
        },
        {
            "role": "user",
            "content": "Posso renovar esses livros?",
        },
    ]

    result = await build_contextual_query(messages)

    assert "Pergunta anterior:" in result
    assert "Quantos livros posso emprestar?" in result
    assert "Resposta anterior:" in result
    assert "O limite é de três livros." in result
    assert "Pergunta atual: Posso renovar esses livros?" in result


@pytest.mark.anyio
async def test_build_contextual_query_without_user_messages():
    result = await build_contextual_query([])

    assert result is None


@pytest.mark.anyio
async def test_build_contextual_query_new_subject(monkeypatch):
    async def fake_classifier(**kwargs):
        return False

    monkeypatch.setattr(
        "app.services.ai_service.classify_conversation_context",
        fake_classifier,
    )

    messages = [
        {
            "role": "user",
            "content": "Quantos livros posso emprestar?",
        },
        {
            "role": "assistant",
            "content": "O limite é de três livros.",
        },
        {
            "role": "user",
            "content": (
                "Quais recursos estão disponíveis "
                "no laboratório de informática?"
            ),
        },
    ]

    result = await build_contextual_query(messages)

    assert result == (
        "Quais recursos estão disponíveis "
        "no laboratório de informática?"
    )


@pytest.mark.anyio
async def test_build_contextual_query_follow_up_without_pronoun(monkeypatch):
    async def fake_classifier(**kwargs):
        return True

    monkeypatch.setattr(
        "app.services.ai_service.classify_conversation_context",
        fake_classifier,
    )

    messages = [
        {
            "role": "user",
            "content": "Quantos livros posso emprestar?",
        },
        {
            "role": "assistant",
            "content": "O limite é de três livros.",
        },
        {
            "role": "user",
            "content": "E qual é o prazo?",
        },
    ]

    result = await build_contextual_query(messages)

    assert "Pergunta anterior:" in result
    assert "O limite é de três livros." in result
    assert "Pergunta atual: E qual é o prazo?" in result


@pytest.mark.anyio
async def test_build_contextual_query_new_subject_starting_with_e(monkeypatch):
    async def fake_classifier(**kwargs):
        return False

    monkeypatch.setattr(
        "app.services.ai_service.classify_conversation_context",
        fake_classifier,
    )

    messages = [
        {
            "role": "user",
            "content": "Quantos livros posso emprestar?",
        },
        {
            "role": "assistant",
            "content": "O limite é de três livros.",
        },
        {
            "role": "user",
            "content": (
                "E quais recursos existem "
                "no laboratório de informática?"
            ),
        },
    ]

    result = await build_contextual_query(messages)

    assert result == (
        "E quais recursos existem "
        "no laboratório de informática?"
    )
