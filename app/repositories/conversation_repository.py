from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Message


async def get_conversation_by_id(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
) -> Conversation | None:

    result = await session.scalars(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )

    return result.first()


async def get_all_conversations(
    session: AsyncSession,
    user_id: int,
) -> list[Conversation]:

    result = await session.scalars(
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
    )

    return result.all()


async def create_conversation(
    session: AsyncSession,
    user_id: int,
    title: str,
) -> Conversation:

    conversation = Conversation(
        user_id=user_id,
        title=title,
    )

    session.add(conversation)
    await session.flush()

    return conversation


async def add_message(
    session: AsyncSession,
    conversation_id: int,
    role: str,
    content: str,
) -> Message:

    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
    )

    session.add(message)
    await session.flush()

    return message


async def get_conversation_messages(
    session: AsyncSession,
    conversation_id: int,
    user_id: int,
) -> list[Message]:

    result = await session.scalars(
        select(Message)
        .join(Conversation)
        .where(
            Message.conversation_id == conversation_id,
            Conversation.user_id == user_id,
        )
        .order_by(Message.id)
    )

    return result.all()


async def delete_conversation(
    session: AsyncSession,
    conversation: Conversation,
) -> None:

    await session.delete(conversation)
    await session.flush()