
import json
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.models import User
from app.services.ollama_service import (
    generate_response,
    OllamaServiceError,
)
from app.services.embedding_service import EmbeddingServiceError
from app.core.auth import get_current_user
from app.database import SessionLocal
from app.services import conversation_service
from app.schemas import (
    AIChatRequest,
    ConversationPublic,
    ConversationDetail,
    MessagePublic,
)

from app.services.document_service import search_similar_chunks
from app.services.ai_service import (
    build_context,
    build_contextual_query,
    build_rag_messages,
)


router = APIRouter(
    prefix="/ai",
    tags=["Inteligência Artificial"],
)


def format_sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_chat(conversation_id: int, user_id: int):

    # 1. Busca o histórico e prepara o contexto RAG
    try:
        async with SessionLocal() as session:

            conversation_messages = (
                await conversation_service.get_conversation_messages(
                    session=session,
                    conversation_id=conversation_id,
                    user_id=user_id,
                )
            )

            messages = [
                {
                    "role": message.role,
                    "content": message.content,
                }
                for message in conversation_messages
            ]

            # Constrói uma pergunta contextualizada usando o histórico
            query = await build_contextual_query(messages)

            # Busca os trechos relevantes nos documentos do usuário
            chunks = (
                await search_similar_chunks(
                    session=session,
                    user_id=user_id,
                    query=query,
                )
                if query
                else []
            )

            # Organiza os trechos em um contexto textual
            context = build_context(chunks)

            # Prepara as mensagens que serão enviadas ao Ollama
            rag_messages = build_rag_messages(
                messages=messages,
                context=context,
            )

    except OllamaServiceError:
        yield format_sse(
            event="error",
            data="Não foi possível classificar o contexto da conversa.",
        )
        return

    except EmbeddingServiceError:
        yield format_sse(
            event="error",
            data="Não foi possível pesquisar os documentos.",
        )
        return

    # 2. Gera a resposta do Ollama sem sessão aberta
    full_response = ""

    try:
        async for chunk in generate_response(rag_messages):
            full_response += chunk

            yield format_sse(
                event="token",
                data=chunk,
            )

    except OllamaServiceError:
        yield format_sse(
            event="error",
            data="Não foi possível obter uma resposta da IA.",
        )
        return

    # 3. Salva a resposta da IA
    if full_response:
        async with SessionLocal() as session:
            await conversation_service.add_message(
                session=session,
                conversation_id=conversation_id,
                user_id=user_id,
                role="assistant",
                content=full_response,
            )

    # 4. Finaliza o streaming
    yield format_sse(
        event="done",
        data=str(conversation_id),
    )


@router.post("/chat")
async def chat(
    chat_data: AIChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
):
    async with SessionLocal() as session:

        if chat_data.conversation_id is None:
            conversation = await conversation_service.create_conversation(
                session=session,
                user_id=current_user.id,
                title=chat_data.message[:200],
            )
        else:
            conversation = await conversation_service.get_conversation(
                session=session,
                conversation_id=chat_data.conversation_id,
                user_id=current_user.id,
            )

        await conversation_service.add_message(
            session=session,
            conversation_id=conversation.id,
            user_id=current_user.id,
            role="user",
            content=chat_data.message,
        )

        # Preserva os identificadores antes de fechar a sessão
        conversation_id = conversation.id
        user_id = current_user.id

    return StreamingResponse(
        stream_chat(
            conversation_id=conversation_id,
            user_id=user_id,
        ),
        media_type="text/event-stream",
        headers={
            "X-Conversation-ID": str(conversation_id),
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/conversations",
    response_model=list[ConversationPublic],
)
async def list_conversations(
    current_user: Annotated[User, Depends(get_current_user)],
):
    async with SessionLocal() as session:

        conversations = await conversation_service.get_all_conversations(
            session=session,
            user_id=current_user.id,
        )

        return conversations


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetail,
)
async def get_conversation_detail(
    conversation_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
):
    async with SessionLocal() as session:

        conversation = await conversation_service.get_conversation(
            session=session,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        messages = await conversation_service.get_conversation_messages(
            session=session,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        return {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at,
            "messages": messages,
        }


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessagePublic],
)
async def list_conversation_messages(
    conversation_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
):
    async with SessionLocal() as session:

        messages = await conversation_service.get_conversation_messages(
            session=session,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        return messages


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
):
    async with SessionLocal() as session:

        await conversation_service.delete_conversation(
            session=session,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

    return {
        "message": "Conversa excluída com sucesso"
    }
