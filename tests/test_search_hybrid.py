import pytest
from unittest.mock import AsyncMock, patch

from app.models import Document, DocumentChunk, User
from app.services.document_service import search_similar_chunks

EMB_QUERY = [1.0] + [0.0] * 767
EMB_NEAR = [0.8, 0.6] + [0.0] * 766
EMB_MID = [0.6, 0.8] + [0.0] * 766
EMB_FAR = [0.0, 1.0] + [0.0] * 766

QUERY_FERIAS = "Tenho direito a férias?"

TEXT_FERIAS = (
    "Férias anuais: o colaborador tem direito a 30 dias "
    "corridos de férias após 12 meses de trabalho."
)


async def create_user(session, email: str) -> User:
    user = User(
        name="Usuario busca hibrida",
        email=email,
        password="senha_teste",
    )
    session.add(user)
    await session.flush()
    return user


async def create_document(
    session,
    user: User,
    filename: str,
    chunks: list[tuple[str, list[float]]],
) -> Document:
    document = Document(user_id=user.id, filename=filename)
    session.add(document)
    await session.flush()

    session.add_all(
        [
            DocumentChunk(
                document_id=document.id,
                chunk_index=index,
                page_number=1,
                content=content,
                embedding=embedding,
            )
            for index, (content, embedding) in enumerate(chunks)
        ]
    )
    await session.flush()
    return document


async def search(
    session,
    user_id: int,
    query: str,
    query_embedding: list[float],
    limit: int = 5,
) -> list[DocumentChunk]:
    with patch(
        "app.services.document_service.generate_embedding",
        new_callable=AsyncMock,
        return_value=query_embedding,
    ):
        return await search_similar_chunks(
            session=session,
            user_id=user_id,
            query=query,
            limit=limit,
        )


@pytest.mark.anyio
async def test_text_branch_promotes_matching_chunk(test_session):
    user = await create_user(test_session, "hibrida_texto@example.com")

    # O chunk que casa no FTS é o PIOR no ranking vetorial.
    await create_document(
        test_session,
        user,
        "politica.pdf",
        [
            ("Regras de uso do estacionamento.", EMB_QUERY),
            ("Política de reembolso de despesas.", EMB_NEAR),
            ("Horário padrão da jornada de trabalho.", EMB_MID),
            (TEXT_FERIAS, EMB_FAR),
        ],
    )

    result = await search(
        test_session, user.id, QUERY_FERIAS, EMB_QUERY, limit=3
    )

    assert result[0].content == TEXT_FERIAS


@pytest.mark.anyio
async def test_rrf_combines_both_rankings(test_session):
    user = await create_user(test_session, "hibrida_rrf@example.com")

    await create_document(
        test_session,
        user,
        "politica.pdf",
        [
            # Só vetorial, 1º lugar no vetor.
            ("Política de reembolso de despesas de viagem.", EMB_QUERY),
            # Vetor em 2º lugar + 1º lugar no texto.
            (TEXT_FERIAS, EMB_NEAR),
            # Só vetorial, 3º lugar no vetor.
            ("Regras de uso do estacionamento da empresa.", EMB_FAR),
        ],
    )

    result = await search(
        test_session, user.id, QUERY_FERIAS, EMB_QUERY
    )

    # Só vetorial seria: reembolso, férias, estacionamento.
    assert [chunk.content for chunk in result] == [
        TEXT_FERIAS,
        "Política de reembolso de despesas de viagem.",
        "Regras de uso do estacionamento da empresa.",
    ]


@pytest.mark.anyio
async def test_text_branch_isolated_between_users(test_session):
    user1 = await create_user(test_session, "hibrida_user1@example.com")
    user2 = await create_user(test_session, "hibrida_user2@example.com")

    # O chunk do usuário 2 casa no FTS e é o mais próximo no vetor.
    doc1 = await create_document(
        test_session,
        user1,
        "doc_usuario1.pdf",
        [("Regras de uso do estacionamento.", EMB_FAR)],
    )
    doc2 = await create_document(
        test_session,
        user2,
        "doc_usuario2.pdf",
        [(TEXT_FERIAS, EMB_QUERY)],
    )

    result1 = await search(
        test_session, user1.id, QUERY_FERIAS, EMB_QUERY
    )
    result2 = await search(
        test_session, user2.id, QUERY_FERIAS, EMB_QUERY
    )

    assert [chunk.content for chunk in result1] == [
        "Regras de uso do estacionamento."
    ]
    assert all(chunk.document_id == doc1.id for chunk in result1)

    assert [chunk.content for chunk in result2] == [TEXT_FERIAS]
    assert all(chunk.document_id == doc2.id for chunk in result2)


@pytest.mark.anyio
async def test_empty_text_branch_keeps_vector_order(test_session):
    user = await create_user(test_session, "hibrida_vazio@example.com")

    await create_document(
        test_session,
        user,
        "politica.pdf",
        [
            ("Trecho distante.", EMB_FAR),
            ("Trecho idêntico à pergunta.", EMB_QUERY),
            ("Trecho semelhante.", EMB_NEAR),
        ],
    )

    # Termo inexistente: o FTS não encontra nada.
    result = await search(
        test_session, user.id, "xyzabc", EMB_QUERY
    )

    assert [chunk.content for chunk in result] == [
        "Trecho idêntico à pergunta.",
        "Trecho semelhante.",
        "Trecho distante.",
    ]


@pytest.mark.anyio
async def test_user_without_documents_gets_empty_list(test_session):
    user = await create_user(test_session, "hibrida_sem_docs@example.com")

    result = await search(
        test_session, user.id, QUERY_FERIAS, EMB_QUERY
    )

    assert result == []
