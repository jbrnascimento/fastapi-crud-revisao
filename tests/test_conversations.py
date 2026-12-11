from app.services import conversation_service
import pytest
from app.services.ollama_service import OllamaServiceError


@pytest.mark.anyio
async def test_list_conversations_empty(ai_client):
    response = await ai_client.get("/ai/conversations")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_create_conversation(test_session, user):
    conversation = await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Minha primeira conversa",
    )

    assert conversation.id is not None
    assert conversation.user_id == user["id"]
    assert conversation.title == "Minha primeira conversa"



@pytest.mark.anyio
async def test_list_conversations(ai_client, test_session, user):
    await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Conversa 1",
    )

    await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Conversa 2",
    )

    response = await ai_client.get("/ai/conversations")

    assert response.status_code == 200

    conversations = response.json()

    assert len(conversations) == 2
    assert conversations[0]["title"] in [
        "Conversa 1",
        "Conversa 2",
    ]
    assert conversations[1]["title"] in [
        "Conversa 1",
        "Conversa 2",
    ]



@pytest.mark.anyio
async def test_get_conversation_detail(
    ai_client,
    test_session,
    user,
):
    conversation = await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Conversa para consulta",
    )

    response = await ai_client.get(
        f"/ai/conversations/{conversation.id}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == conversation.id
    assert data["title"] == "Conversa para consulta"
    assert data["messages"] == []



@pytest.mark.anyio
async def test_list_conversation_messages(
    ai_client,
    test_session,
    user,
):
    conversation = await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Conversa com histórico",
    )

    await conversation_service.add_message(
        session=test_session,
        conversation_id=conversation.id,
        user_id=user["id"],
        role="user",
        content="Olá, tudo bem?",
    )

    await conversation_service.add_message(
        session=test_session,
        conversation_id=conversation.id,
        user_id=user["id"],
        role="assistant",
        content="Tudo bem! Como posso ajudar?",
    )

    response = await ai_client.get(
        f"/ai/conversations/{conversation.id}/messages"
    )

    assert response.status_code == 200

    messages = response.json()

    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Olá, tudo bem?"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "Tudo bem! Como posso ajudar?"



@pytest.mark.anyio
async def test_delete_conversation(
    ai_client,
    test_session,
    user,
):
    conversation = await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Conversa para exclusão",
    )

    response = await ai_client.delete(
        f"/ai/conversations/{conversation.id}"
    )

    assert response.status_code == 200

    assert response.json() == {
        "message": "Conversa excluída com sucesso"
    }

    detail_response = await ai_client.get(
        f"/ai/conversations/{conversation.id}"
    )

    assert detail_response.status_code == 404



@pytest.mark.anyio
async def test_user_cannot_access_another_users_conversation(
    ai_client,
    test_session,
):
    # Cria um segundo usuário
    second_user_response = await ai_client.post(
        "/users",
        json={
            "name": "Segundo usuário",
            "email": "segundo.teste@example.com",
            "password": "SenhaTeste123",
        },
    )

    assert second_user_response.status_code == 201

    second_user = second_user_response.json()

    # Cria uma conversa pertencente ao segundo usuário
    conversation = await conversation_service.create_conversation(
        session=test_session,
        user_id=second_user["id"],
        title="Conversa privada",
    )

    # O primeiro usuário tenta consultar a conversa
    get_response = await ai_client.get(
        f"/ai/conversations/{conversation.id}"
    )

    assert get_response.status_code == 404

    # O primeiro usuário tenta excluir a conversa
    delete_response = await ai_client.delete(
        f"/ai/conversations/{conversation.id}"
    )

    assert delete_response.status_code == 404

    # Confirma que a conversa continua existindo
    # para seu verdadeiro proprietário
    existing_conversation = await conversation_service.get_conversation(
        session=test_session,
        conversation_id=conversation.id,
        user_id=second_user["id"],
    )

    assert existing_conversation.title == "Conversa privada"



@pytest.mark.anyio
async def test_get_nonexistent_conversation(ai_client):
    response = await ai_client.get("/ai/conversations/999999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversa não encontrada"



@pytest.mark.anyio
async def test_delete_nonexistent_conversation(ai_client):
    response = await ai_client.delete(
        "/ai/conversations/999999"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversa não encontrada"



from app.routers import ai as ai_router


@pytest.mark.anyio
async def test_chat_creates_conversation(
    ai_client,
    monkeypatch,
    mock_rag_search,
):
    async def fake_generate_response(messages):
        yield "Olá! "
        yield "Como posso ajudar?"

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={
            "message": "Olá, tudo bem?"
        },
    )

    assert response.status_code == 200

    conversation_id = response.headers.get("X-Conversation-ID")

    assert conversation_id is not None
    assert conversation_id.isdigit()

    assert 'event: token\ndata: "Olá! "\n\n' in response.text

    assert (
        'event: token\ndata: "Como posso ajudar?"\n\n'
        in response.text
    )

    assert (
        f'event: done\ndata: "{conversation_id}"\n\n'
        in response.text
    )


@pytest.mark.anyio
async def test_chat_saves_user_and_assistant_messages(ai_client, monkeypatch, mock_rag_search):
    from app.routers import ai as ai_router

    async def fake_generate_response(messages):
        yield "Resposta "
        yield "da IA."

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={"message": "Qual é a capital do Brasil?"},
    )

    assert response.status_code == 200

    conversation_id = response.headers["X-Conversation-ID"]

    messages_response = await ai_client.get(
        f"/ai/conversations/{conversation_id}/messages"
    )

    assert messages_response.status_code == 200

    messages = messages_response.json()

    assert len(messages) == 2

    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Qual é a capital do Brasil?"

    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "Resposta da IA."


@pytest.mark.anyio
async def test_chat_continues_existing_conversation(
    ai_client,
    test_session,
    user,
    monkeypatch,
    mock_rag_search,
):
    from app.routers import ai as ai_router

    conversation = await conversation_service.create_conversation(
        session=test_session,
        user_id=user["id"],
        title="Conversa existente",
    )

    async def fake_generate_response(messages):
        yield "Continuação da conversa."

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={
            "message": "Continue nossa conversa",
            "conversation_id": conversation.id,
        },
    )

    assert response.status_code == 200
    assert response.headers["X-Conversation-ID"] == str(conversation.id)
    assert (
        'event: token\ndata: "Continuação da conversa."\n\n'
        in response.text
    )

    assert (
        f'event: done\ndata: "{conversation.id}"\n\n'
        in response.text
    )  


@pytest.mark.anyio
async def test_user_cannot_chat_in_another_users_conversation(
    ai_client,
    user,
    monkeypatch,
):
    from app.routers import ai as ai_router

    response_user = await ai_client.post(
        "/users",
        json={
            "name": "Segundo usuário",
            "email": "segundo.usuario@example.com",
            "password": "SenhaTeste123",
        },
    )

    assert response_user.status_code == 201
    second_user = response_user.json()

    async with ai_router.SessionLocal() as session:
        conversation = await conversation_service.create_conversation(
            session=session,
            user_id=second_user["id"],
            title="Conversa privada",
        )

    async def fake_generate_response(messages):
        yield "Esta resposta não deveria ser gerada."

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={
            "message": "Quero acessar esta conversa",
            "conversation_id": conversation.id,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversa não encontrada"   


@pytest.mark.anyio
async def test_chat_rejects_empty_message(ai_client):
    response = await ai_client.post(
        "/ai/chat",
        json={"message": ""},
    )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_chat_rejects_message_with_only_spaces(ai_client):
    response = await ai_client.post(
        "/ai/chat",
        json={"message": "     "},
    )

    assert response.status_code == 422      


@pytest.mark.anyio
async def test_chat_rejects_conversation_id_zero(ai_client):
    response = await ai_client.post(
        "/ai/chat",
        json={
            "message": "Olá",
            "conversation_id": 0,
        },
    )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_chat_rejects_negative_conversation_id(ai_client):
    response = await ai_client.post(
        "/ai/chat",
        json={
            "message": "Olá",
            "conversation_id": -1,
        },
    )

    assert response.status_code == 422    


@pytest.mark.anyio
async def test_chat_accepts_message_with_4000_characters(ai_client, monkeypatch, mock_rag_search):
    from app.routers import ai as ai_router

    async def fake_generate_response(messages):
        yield "Mensagem recebida."

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={"message": "A" * 4000},
    )

    assert response.status_code == 200


@pytest.mark.anyio
async def test_chat_rejects_message_with_4001_characters(ai_client):
    response = await ai_client.post(
        "/ai/chat",
        json={"message": "A" * 4001},
    )

    assert response.status_code == 422  


@pytest.mark.anyio
async def test_chat_handles_ollama_error(ai_client, monkeypatch, mock_rag_search):
    from app.routers import ai as ai_router

    async def fake_generate_response(messages):
        raise OllamaServiceError("Falha simulada no Ollama")
        yield "Nunca será executado"

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={"message": "Olá, tudo bem?"},
    )

    assert response.status_code == 200

    assert (
        'event: error\ndata: "Não foi possível obter uma resposta da IA."\n\n'
        in response.text
    )

    conversation_id = response.headers["X-Conversation-ID"]

    messages_response = await ai_client.get(
        f"/ai/conversations/{conversation_id}/messages"
    )

    messages = messages_response.json()

    assert len(messages) == 1
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Olá, tudo bem?"      


@pytest.mark.anyio
async def test_chat_handles_ollama_error_after_partial_response(
    ai_client,
    monkeypatch,
    mock_rag_search,
):
    from app.routers import ai as ai_router

    async def fake_generate_response(messages):
        yield "Esta é uma resposta parcial."
        raise OllamaServiceError("Falha durante a geração")

    monkeypatch.setattr(
        ai_router,
        "generate_response",
        fake_generate_response,
    )

    response = await ai_client.post(
        "/ai/chat",
        json={"message": "Explique Python"},
    )

    assert response.status_code == 200

    assert "Esta é uma resposta parcial." in response.text

    assert (
        'event: error\ndata: "Não foi possível obter uma resposta da IA."\n\n'
        in response.text
    )

    conversation_id = response.headers["X-Conversation-ID"]

    messages_response = await ai_client.get(
        f"/ai/conversations/{conversation_id}/messages"
    )

    messages = messages_response.json()

    assert len(messages) == 1
    assert messages[0]["role"] == "user"    