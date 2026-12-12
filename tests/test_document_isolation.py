import pytest
from sqlalchemy import select

from app.models import Document
from app.routers import documents as documents_router
from app.services import conversation_service
from app.services import document_service
from app.services.document_service import (
    create_document,
    create_document_chunks,
    replace_document_chunks,
    search_similar_chunks,
)

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def fake_embedding(monkeypatch):
    # Mesmo vetor para qualquer texto: sem o filtro por usuário, a busca
    # vetorial devolveria os chunks de todo mundo. Também evita chamar o Ollama.
    async def _fake(text: str):
        return [1.0] + [0.0] * 767

    monkeypatch.setattr(document_service, "generate_embedding", _fake)


@pytest.fixture
async def two_users(client):
    ids = []
    for name in ("a", "b"):
        response = await client.post(
            "/users",
            json={
                "name": f"Usuário {name}",
                "email": f"{name}@example.com",
                "password": "SenhaTeste123",
            },
        )
        assert response.status_code == 201
        ids.append(response.json()["id"])
    return ids


def _chunk(text: str) -> dict:
    return {"chunk_index": 0, "page_number": 1, "content": text}


async def test_vector_search_only_returns_own_chunks(test_session, two_users):
    user_a, user_b = two_users
    doc_a = await create_document(test_session, user_a, "a.pdf")
    doc_b = await create_document(test_session, user_b, "b.pdf")
    await create_document_chunks(test_session, doc_a.id, [_chunk("contrato de aluguel A")])
    await create_document_chunks(test_session, doc_b.id, [_chunk("contrato de aluguel B")])

    res_a = await search_similar_chunks(test_session, user_a, "contrato de aluguel")
    res_b = await search_similar_chunks(test_session, user_b, "contrato de aluguel")

    assert {c.document_id for c in res_a} == {doc_a.id}
    assert {c.document_id for c in res_b} == {doc_b.id}


async def test_text_search_does_not_leak_other_users_chunks(test_session, two_users):
    user_a, user_b = two_users
    doc_a = await create_document(test_session, user_a, "a.pdf")
    doc_b = await create_document(test_session, user_b, "b.pdf")
    await create_document_chunks(test_session, doc_a.id, [_chunk("texto comum sobre aluguel")])
    # A palavra "zebra" só existe no documento do usuário B.
    await create_document_chunks(test_session, doc_b.id, [_chunk("zebra listrada na savana")])

    res_a = await search_similar_chunks(test_session, user_a, "zebra")

    assert doc_b.id not in {c.document_id for c in res_a}


async def test_user_without_documents_gets_nothing(test_session, two_users):
    user_a, user_b = two_users
    doc_a = await create_document(test_session, user_a, "a.pdf")
    await create_document_chunks(test_session, doc_a.id, [_chunk("contrato de aluguel A")])

    assert await search_similar_chunks(test_session, user_b, "contrato de aluguel") == []


async def test_cannot_replace_chunks_of_other_user(test_session, two_users):
    user_a, user_b = two_users
    doc_a = await create_document(test_session, user_a, "a.pdf")
    await create_document_chunks(test_session, doc_a.id, [_chunk("original")])

    with pytest.raises(ValueError):
        await replace_document_chunks(test_session, doc_a.id, user_b, [_chunk("invasor")])

    res_a = await search_similar_chunks(test_session, user_a, "original")
    assert [c.content for c in res_a] == ["original"]


async def test_search_with_many_chunks_stays_isolated(test_session, two_users):
    user_a, user_b = two_users
    doc_a = await create_document(test_session, user_a, "a.pdf")
    doc_b = await create_document(test_session, user_b, "b.pdf")

    await create_document_chunks(
        test_session,
        doc_a.id,
        [
            {"chunk_index": i, "page_number": 1, "content": f"relatório anual parte {i}"}
            for i in range(5)
        ],
    )
    await create_document_chunks(
        test_session,
        doc_b.id,
        [
            {"chunk_index": i, "page_number": 1, "content": f"relatório anual segredo {i}"}
            for i in range(5)
        ],
    )

    res_a = await search_similar_chunks(test_session, user_a, "relatório anual", limit=10)

    assert len(res_a) == 5
    assert {c.document_id for c in res_a} == {doc_a.id}    


    from sqlalchemy import select


async def test_upload_assigns_document_to_authenticated_user(
    authenticated_client, user, test_session, monkeypatch
):
    monkeypatch.setattr(
        documents_router,
        "extract_text_from_pdf",
        lambda path: [{"page_number": 1, "text": "conteúdo do documento"}],
    )
    monkeypatch.setattr(
        documents_router,
        "split_into_chunks",
        lambda pages: [
            {"chunk_index": 0, "page_number": 1, "content": "conteúdo do documento"}
        ],
    )

    response = await authenticated_client.post(
        "/documents/upload",
        files={"file": ("meu.pdf", b"%PDF-1.4 conteudo falso", "application/pdf")},
    )

    assert response.status_code == 201

    result = await test_session.execute(
        select(Document).where(Document.filename == "meu.pdf")
    )
    document = result.scalar_one()
    assert document.user_id == user["id"]


async def test_upload_requires_authentication(client):
    response = await client.post(
        "/documents/upload",
        files={"file": ("meu.pdf", b"%PDF-1.4 conteudo falso", "application/pdf")},
    )

    assert response.status_code == 401

async def test_user_cannot_access_other_users_conversation(
    ai_client, client, test_session
):
    # O usuário autenticado em ai_client é o "B". O "A" é criado à parte.
    response = await client.post(
        "/users",
        json={
            "name": "Dono da conversa",
            "email": "dono@example.com",
            "password": "SenhaTeste123",
        },
    )
    assert response.status_code == 201
    owner_id = response.json()["id"]

    conversation = await conversation_service.create_conversation(
        test_session, owner_id, "conversa privada"
    )

    detail = await ai_client.get(f"/ai/conversations/{conversation.id}")
    messages = await ai_client.get(f"/ai/conversations/{conversation.id}/messages")
    deleted = await ai_client.delete(f"/ai/conversations/{conversation.id}")

    assert detail.status_code == 404
    assert messages.status_code == 404
    assert deleted.status_code == 404

    listing = await ai_client.get("/ai/conversations")
    assert listing.status_code == 200
    assert conversation.id not in [c["id"] for c in listing.json()]



async def test_list_documents_returns_only_own(client, test_session, two_users):
    user_a, user_b = two_users
    await create_document(test_session, user_a, "a.pdf")
    await create_document(test_session, user_b, "b.pdf")

    login = await client.post(
        "/auth/token",
        data={"username": "a@example.com", "password": "SenhaTeste123"},
    )
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})

    response = await client.get("/documents")

    assert response.status_code == 200
    assert [d["filename"] for d in response.json()] == ["a.pdf"]


async def test_cannot_delete_other_users_document(client, test_session, two_users):
    user_a, user_b = two_users
    doc_b = await create_document(test_session, user_b, "b.pdf")

    login = await client.post(
        "/auth/token",
        data={"username": "a@example.com", "password": "SenhaTeste123"},
    )
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})

    response = await client.delete(f"/documents/{doc_b.id}")

    assert response.status_code == 404