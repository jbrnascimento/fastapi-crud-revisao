
from sqlalchemy import delete, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentChunk
from app.services.chunk_service import TextChunk
from app.services.embedding_service import generate_embedding


async def create_document(
    session: AsyncSession,
    user_id: int,
    filename: str,
) -> Document:

    document = Document(
        user_id=user_id,
        filename=filename,
    )

    session.add(document)

    await session.flush()

    return document


async def create_document_chunks(
    session: AsyncSession,
    document_id: int,
    chunks: list[TextChunk],
) -> list[DocumentChunk]:

    if not chunks:
        raise ValueError("A lista de chunks não pode estar vazia.")

    document_chunks = []

    for chunk in chunks:
        embedding = await generate_embedding(
            chunk["content"]
        )

        document_chunk = DocumentChunk(
            document_id=document_id,
            chunk_index=chunk["chunk_index"],
            page_number=chunk["page_number"],
            content=chunk["content"],
            embedding=embedding,
        )

        document_chunks.append(document_chunk)

    session.add_all(document_chunks)

    await session.flush()

    return document_chunks


async def replace_document_chunks(
    session: AsyncSession,
    document_id: int,
    user_id: int,
    chunks: list[TextChunk],
) -> list[DocumentChunk]:

    if not chunks:
        raise ValueError("A lista de chunks não pode estar vazia.")

    statement = select(Document).where(
        Document.id == document_id,
        Document.user_id == user_id,
    )

    result = await session.execute(statement)
    document = result.scalar_one_or_none()

    if document is None:
        raise ValueError("Documento não encontrado.")

    await session.execute(
        delete(DocumentChunk).where(
            DocumentChunk.document_id == document_id
        )
    )

    await session.flush()

    return await create_document_chunks(
        session=session,
        document_id=document_id,
        chunks=chunks,
    )


async def search_similar_chunks(
    session: AsyncSession,
    user_id: int,
    query: str,
    limit: int = 5,
) -> list[DocumentChunk]:

    if limit <= 0:
        raise ValueError("limit deve ser maior que zero.")

    embedding = await generate_embedding(query)

    candidate_limit = max(limit * 4, 20)

    # --------------------------------------------------
    # 1. Busca vetorial
    # --------------------------------------------------

    similarity = DocumentChunk.embedding.cosine_distance(
        embedding
    )

    vector_rank = func.row_number().over(
        order_by=similarity
    ).label("position")

    vector_candidates = (
        select(
            DocumentChunk.id.label("chunk_id"),
            vector_rank,
        )
        .join(Document)
        .where(Document.user_id == user_id)
        .order_by(similarity)
        .limit(candidate_limit)
        .cte("vector_candidates")
    )

    # --------------------------------------------------
    # 2. Busca textual (PostgreSQL Full Text Search)
    # --------------------------------------------------

    text_vector = func.to_tsvector(
        "portuguese",
        DocumentChunk.content,
    )

    text_query = func.websearch_to_tsquery(
        "portuguese",
        query,
    )

    text_rank = func.row_number().over(
        order_by=func.ts_rank_cd(
            text_vector,
            text_query,
        ).desc()
    ).label("position")

    text_candidates = (
        select(
            DocumentChunk.id.label("chunk_id"),
            text_rank,
        )
        .join(Document)
        .where(
            Document.user_id == user_id,
            text_vector.op("@@")(text_query),
        )
        .order_by(
            func.ts_rank_cd(
                text_vector,
                text_query,
            ).desc()
        )
        .limit(candidate_limit)
        .cte("text_candidates")
    )

    # --------------------------------------------------
    # 3. Reciprocal Rank Fusion (RRF)
    # --------------------------------------------------

    vector_scores = select(
        vector_candidates.c.chunk_id,
        (
            literal(1.0)
            / (60 + vector_candidates.c.position)
        ).label("score"),
    )

    text_scores = select(
        text_candidates.c.chunk_id,
        (
            literal(1.0)
            / (60 + text_candidates.c.position)
        ).label("score"),
    )

    combined_scores = union_all(
        vector_scores,
        text_scores,
    ).cte("combined_scores")

    final_scores = (
        select(
            combined_scores.c.chunk_id,
            func.sum(
                combined_scores.c.score
            ).label("rrf_score"),
        )
        .group_by(combined_scores.c.chunk_id)
        .subquery("final_scores")
    )

    # --------------------------------------------------
    # 4. Recupera os chunks na ordem combinada
    # --------------------------------------------------

    statement = (
        select(DocumentChunk)
        .join(
            final_scores,
            DocumentChunk.id == final_scores.c.chunk_id,
        )
        .order_by(final_scores.c.rrf_score.desc())
        .limit(limit)
    )

    result = await session.execute(statement)

    return result.scalars().all()


async def get_user_documents(
    session: AsyncSession,
    user_id: int,
) -> list[Document]:

    result = await session.scalars(
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc())
    )

    return result.all()


async def delete_document(
    session: AsyncSession,
    document_id: int,
    user_id: int,
) -> bool:

    result = await session.scalars(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )
    document = result.first()

    if document is None:
        return False

    await session.delete(document)
    await session.flush()

    return True