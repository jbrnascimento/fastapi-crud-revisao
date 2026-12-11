
from app.models import DocumentChunk
from app.services.ollama_service import classify_conversation_context


def build_context(
    chunks: list[DocumentChunk],
) -> str:
    """
    Organiza os chunks recuperados em um contexto textual.
    """

    if not chunks:
        return "Nenhum trecho relevante foi encontrado."

    context_parts = []

    for chunk in chunks:
        context_parts.append(
            f"[Página {chunk.page_number}]\n"
            f"{chunk.content}"
        )

    return "\n\n".join(context_parts)


async def build_contextual_query(
    messages: list[dict[str, str]],
) -> str | None:
    """
    Constrói uma pergunta contextualizada quando
    a pergunta atual depende do histórico da conversa.
    """

    user_messages = [
        message
        for message in messages
        if message["role"] == "user"
    ]

    if not user_messages:
        return None

    current_question = user_messages[-1]["content"]

    if len(user_messages) == 1:
        return current_question

    previous_question = user_messages[-2]["content"]

    previous_answer = next(
        (
            message["content"]
            for message in reversed(messages[:-1])
            if message["role"] == "assistant"
        ),
        "",
    )

    is_follow_up = await classify_conversation_context(
        previous_question=previous_question,
        previous_answer=previous_answer,
        current_question=current_question,
    )

    if not is_follow_up:
        return current_question

    return (
        f"Pergunta anterior: {previous_question}\n"
        f"Resposta anterior: {previous_answer}\n"
        f"Pergunta atual: {current_question}"
    )


def build_rag_messages(
    messages: list[dict[str, str]],
    context: str,
) -> list[dict[str, str]]:
    """
    Prepara as mensagens para uma consulta RAG.
    """

    system_message = {
        "role": "system",
        "content": (
            "Responda à pergunta utilizando as informações "
            "dos documentos apresentados abaixo.\n\n"

            "INSTRUÇÕES:\n"
            "- Leia todo o contexto antes de responder.\n"
            "- Responda somente com informações expressamente "
            "presentes nos documentos.\n"
            "- Inclua condições, consequências e exceções descritas.\n"
            "- Não deduza regras, não faça suposições e não especule.\n"
            "- Não invente exemplos, números, datas ou cálculos.\n"
            "- Não sugira políticas ou procedimentos que não estejam "
            "descritos nos documentos.\n"
            "- Se a pergunta solicitar um detalhe que não consta "
            "nos documentos, diga claramente que essa informação "
            "não foi especificada.\n"
            "- O histórico da conversa não substitui os documentos "
            "como fonte de informação.\n\n"

            "Responda em português, de forma clara e objetiva.\n\n"

            "DOCUMENTOS:\n"
            f"{context}"
        ),
    }

    return [system_message, *messages]
