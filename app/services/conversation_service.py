from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func

from app.models import Conversation, Message
from app.repositories import conversation_repository
from app.services.exceptions import ConversationNotFoundError


async def get_conversation(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
) -> Conversation:

    conversation = await conversation_repository.get_conversation_by_id(
        session,
        conversation_id,
        user_id,
    )

    if conversation is None:
        raise ConversationNotFoundError(
            "Conversa não encontrada"
        )

    return conversation


async def get_all_conversations(
    session: AsyncSession,
    user_id: int,
) -> list[Conversation]:

    return await conversation_repository.get_all_conversations(
        session,
        user_id,
    )



async def create_conversation(
    session: AsyncSession,
    user_id: int,
    title: str,
) -> Conversation:

    try:
        conversation = await conversation_repository.create_conversation(
            session,
            user_id,
            title,
        )

        await session.commit()
        await session.refresh(conversation)

        return conversation

    except Exception:
        await session.rollback()
        raise


async def add_message(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
    role: str,
    content: str,
) -> Message:

    conversation = await get_conversation(
        session,
        conversation_id,
        user_id,
    )

    try:
        message = await conversation_repository.add_message(
            session,
            conversation_id,
            role,
            content,
        )

        conversation.updated_at = func.now()

        await session.commit()
        await session.refresh(message)

        return message

    except Exception:
        await session.rollback()
        raise    


async def get_conversation_messages(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
) -> list[Message]:

    await get_conversation(
        session,
        conversation_id,
        user_id,
    )

    return await conversation_repository.get_conversation_messages(
        session,
        conversation_id,
        user_id,
    )


async def delete_conversation(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
) -> None:

    conversation = await get_conversation(
        session,
        conversation_id,
        user_id,
    )

    try:
        await conversation_repository.delete_conversation(
            session,
            conversation,
        )

        await session.commit()

    except Exception:
        await session.rollback()
        raise