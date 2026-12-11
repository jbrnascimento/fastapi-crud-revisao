import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.models import Document, DocumentChunk, User
from app.services.document_service import (
    create_document,
    create_document_chunks,
    search_similar_chunks,
    replace_document_chunks,
)

@pytest.mark.anyio
async def test_create_document():
    session = MagicMock()
    session.flush = AsyncMock()

    document = await create_document(
        session=session,
        user_id=1,
        filename="manual.pdf",
    )

    assert isinstance(document, Document)
    assert document.user_id == 1
    assert document.filename == "manual.pdf"
    assert document.id is None

    session.add.assert_called_once_with(document)
    session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_create_document_chunks():
    session = MagicMock()
    session.flush = AsyncMock()

    chunks = [
        {
            "page_number": 1,
            "chunk_index": 0,
            "content": "Primeiro trecho do documento.",
        },
        {
            "page_number": 1,
            "chunk_index": 1,
            "content": "Segundo trecho do documento.",
        },
    ]

    embedding = [0.1] * 768

    with patch(
        "app.services.document_service.generate_embedding",
        new_callable=AsyncMock,
        return_value=embedding,
    ) as mock_embedding:

        result = await create_document_chunks(
            session=session,
            document_id=10,
            chunks=chunks,
        )

    assert len(result) == 2

    assert all(
        isinstance(chunk, DocumentChunk)
        for chunk in result
    )

    assert result[0].document_id == 10
    assert result[0].chunk_index == 0
    assert result[0].page_number == 1
    assert result[0].content == "Primeiro trecho do documento."
    assert result[0].embedding == embedding

    assert result[1].chunk_index == 1
    assert result[1].content == "Segundo trecho do documento."

    assert mock_embedding.await_count == 2

    session.add_all.assert_called_once_with(result)
    session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_create_document_chunks_empty_list():
    session = MagicMock()
    session.flush = AsyncMock()

    with pytest.raises(
        ValueError,
        match="A lista de chunks não pode estar vazia",
    ):
        await create_document_chunks(
            session=session,
            document_id=10,
            chunks=[],
        )

    session.add_all.assert_not_called()
    session.flush.assert_not_awaited()    


@pytest.mark.anyio
async def test_search_similar_chunks(test_session):
    user1 = User(
        name="Usuario 1",
        email="usuario1_busca@example.com",
        password="senha_teste",
    )

    user2 = User(
        name="Usuario 2",
        email="usuario2_busca@example.com",
        password="senha_teste",
    )

    test_session.add_all([user1, user2])
    await test_session.flush()

    document1 = Document(
        user_id=user1.id,
        filename="documento1.pdf",
    )

    document2 = Document(
        user_id=user2.id,
        filename="documento2.pdf",
    )

    test_session.add_all([document1, document2])
    await test_session.flush()

    embedding_query = [1.0] + [0.0] * 767
    embedding_similar = [0.8, 0.6] + [0.0] * 766
    embedding_different = [0.0, 1.0] + [0.0] * 766

    chunks = [
        DocumentChunk(
            document_id=document1.id,
            chunk_index=0,
            page_number=1,
            content="Trecho menos semelhante.",
            embedding=embedding_different,
        ),
        DocumentChunk(
            document_id=document1.id,
            chunk_index=1,
            page_number=1,
            content="Trecho mais semelhante.",
            embedding=embedding_similar,
        ),
        DocumentChunk(
            document_id=document1.id,
            chunk_index=2,
            page_number=1,
            content="Trecho idêntico à pergunta.",
            embedding=embedding_query,
        ),
        DocumentChunk(
            document_id=document2.id,
            chunk_index=0,
            page_number=1,
            content="Trecho de outro usuário.",
            embedding=embedding_query,
        ),
    ]

    test_session.add_all(chunks)
    await test_session.flush()

    with patch(
        "app.services.document_service.generate_embedding",
        new_callable=AsyncMock,
        return_value=embedding_query,
    ) as mock_embedding:

        result = await search_similar_chunks(
            session=test_session,
            user_id=user1.id,
            query="Qual é a informação procurada?",
            limit=2,
        )

    assert len(result) == 2

    assert result[0].content == "Trecho idêntico à pergunta."
    assert result[1].content == "Trecho mais semelhante."

    assert all(
        chunk.document_id == document1.id
        for chunk in result
    )

    mock_embedding.assert_awaited_once_with(
        "Qual é a informação procurada?"
    )
    

@pytest.mark.anyio
async def test_search_similar_chunks_invalid_limit():
    session = MagicMock()

    with patch(
        "app.services.document_service.generate_embedding",
        new_callable=AsyncMock,
    ) as mock_embedding:

        with pytest.raises(
            ValueError,
            match="limit deve ser maior que zero",
        ):
            await search_similar_chunks(
                session=session,
                user_id=1,
                query="Pergunta de teste",
                limit=0,
            )

    mock_embedding.assert_not_awaited()
    session.execute.assert_not_called()    



@pytest.mark.anyio
async def test_replace_document_chunks(test_session):
    user = User(
        name="Usuario substituicao",
        email="usuario_substituicao@example.com",
        password="senha_teste",
    )

    test_session.add(user)
    await test_session.flush()

    document = Document(
        user_id=user.id,
        filename="politica_rh.pdf",
    )

    test_session.add(document)
    await test_session.flush()

    old_chunk = DocumentChunk(
        document_id=document.id,
        chunk_index=0,
        page_number=1,
        content="Conteudo antigo.",
        embedding=[0.1] * 768,
    )

    test_session.add(old_chunk)
    await test_session.commit()

    new_chunks = [
        {
            "page_number": 2,
            "chunk_index": 0,
            "content": "Novo conteudo 1.",
        },
        {
            "page_number": 2,
            "chunk_index": 1,
            "content": "Novo conteudo 2.",
        },
    ]

    embedding = [0.2] * 768

    with patch(
        "app.services.document_service.generate_embedding",
        new_callable=AsyncMock,
        return_value=embedding,
    ):
        result = await replace_document_chunks(
            session=test_session,
            document_id=document.id,
            user_id=user.id,
            chunks=new_chunks,
        )

    await test_session.commit()

    assert len(result) == 2

    assert result[0].content == "Novo conteudo 1."
    assert result[1].content == "Novo conteudo 2."

    assert all(
        chunk.embedding == embedding
        for chunk in result
    )

    from sqlalchemy import select

    db_result = await test_session.execute(
        select(DocumentChunk).where(
            DocumentChunk.document_id == document.id
        )
    )

    saved_chunks = db_result.scalars().all()

    assert len(saved_chunks) == 2
    assert all(
        chunk.content != "Conteudo antigo."
        for chunk in saved_chunks
    )



@pytest.mark.anyio
async def test_replace_document_chunks_wrong_user(test_session):
    owner = User(
        name="Dono documento",
        email="dono_documento@example.com",
        password="senha_teste",
    )

    other_user = User(
        name="Outro usuario",
        email="outro_usuario@example.com",
        password="senha_teste",
    )

    test_session.add_all([owner, other_user])
    await test_session.flush()

    document = Document(
        user_id=owner.id,
        filename="documento_privado.pdf",
    )

    test_session.add(document)
    await test_session.flush()

    old_chunk = DocumentChunk(
        document_id=document.id,
        chunk_index=0,
        page_number=1,
        content="Conteudo original.",
        embedding=[0.1] * 768,
    )

    test_session.add(old_chunk)
    await test_session.commit()

    with pytest.raises(
        ValueError,
        match="Documento não encontrado",
    ):
        await replace_document_chunks(
            session=test_session,
            document_id=document.id,
            user_id=other_user.id,
            chunks=[
                {
                    "page_number": 1,
                    "chunk_index": 0,
                    "content": "Tentativa de substituicao.",
                }
            ],
        )

    from sqlalchemy import select

    result = await test_session.execute(
        select(DocumentChunk).where(
            DocumentChunk.document_id == document.id
        )
    )

    saved_chunks = result.scalars().all()

    assert len(saved_chunks) == 1
    assert saved_chunks[0].content == "Conteudo original."



@pytest.mark.anyio
async def test_replace_document_chunks_embedding_error(test_session):
    user = User(
        name="Usuario embedding",
        email="usuario_embedding@example.com",
        password="senha_teste",
    )

    test_session.add(user)
    await test_session.flush()

    document = Document(
        user_id=user.id,
        filename="documento_teste.pdf",
    )

    test_session.add(document)
    await test_session.flush()

    old_chunk = DocumentChunk(
        document_id=document.id,
        chunk_index=0,
        page_number=1,
        content="Conteudo original.",
        embedding=[0.1] * 768,
    )

    test_session.add(old_chunk)
    await test_session.commit()

    document_id = document.id

    with patch(
        "app.services.document_service.generate_embedding",
        new_callable=AsyncMock,
        side_effect=Exception("Erro simulado no Ollama"),
    ):
        with pytest.raises(
            Exception,
            match="Erro simulado no Ollama",
        ):
            await replace_document_chunks(
                session=test_session,
                document_id=document.id,
                user_id=user.id,
                chunks=[
                    {
                        "page_number": 2,
                        "chunk_index": 0,
                        "content": "Novo conteudo.",
                    }
                ],
            )

    await test_session.rollback()

    from sqlalchemy import select

    result = await test_session.execute(
        select(DocumentChunk).where(
            DocumentChunk.document_id == document_id
        )
    )

    saved_chunks = result.scalars().all()

    assert len(saved_chunks) == 1
    assert saved_chunks[0].content == "Conteudo original."
