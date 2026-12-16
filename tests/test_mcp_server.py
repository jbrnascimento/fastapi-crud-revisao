"""Testes do servidor MCP (mcp_server/server.py).

A API é simulada com httpx.MockTransport: não precisam de banco, Docker nem rede.
"""
import json
from urllib.parse import parse_qs

import httpx
import pytest

from mcp_server import server

REAL_CLIENT = httpx.Client


@pytest.fixture(autouse=True)
def credenciais(monkeypatch):
    monkeypatch.setattr(server, "API_EMAIL", "mcp@teste.com")
    monkeypatch.setattr(server, "API_PASSWORD", "senha12345")
    monkeypatch.setattr(server, "_token", None)


@pytest.fixture
def api(monkeypatch):
    """API falsa: responde o login sozinha e delega o resto a `responder`."""

    class FakeAPI:
        def __init__(self):
            self.calls = []
            self.responder = lambda request: httpx.Response(200, json=[])

        @property
        def logins(self):
            return [c for c in self.calls if c.url.path == server.LOGIN_PATH]

        @property
        def resource_calls(self):
            return [c for c in self.calls if c.url.path != server.LOGIN_PATH]

        def handler(self, request):
            self.calls.append(request)
            if request.url.path == server.LOGIN_PATH:
                return httpx.Response(
                    200,
                    json={
                        "access_token": f"token-{len(self.logins)}",
                        "token_type": "bearer",
                    },
                )
            return self.responder(request)

    fake = FakeAPI()

    def client_factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(fake.handler)
        return REAL_CLIENT(*args, **kwargs)

    monkeypatch.setattr(server.httpx, "Client", client_factory)
    return fake


# ---------- autenticação ----------

def test_login_usa_formulario_oauth2(api):
    server.list_tasks()

    login = api.logins[0]
    assert login.headers["content-type"].startswith(
        "application/x-www-form-urlencoded"
    )
    corpo = parse_qs(login.content.decode())
    assert corpo["username"] == ["mcp@teste.com"]
    assert corpo["password"] == ["senha12345"]


def test_envia_o_token_no_cabecalho_authorization(api):
    server.list_tasks()

    assert api.resource_calls[0].headers["authorization"] == "Bearer token-1"


def test_reaproveita_o_token_entre_chamadas(api):
    server.list_tasks()
    server.list_tasks()

    assert len(api.logins) == 1
    assert len(api.resource_calls) == 2


def test_token_expirado_refaz_login_e_repete_uma_vez(api):
    respostas = iter([httpx.Response(401), httpx.Response(200, json=[{"id": 1}])])
    api.responder = lambda request: next(respostas)

    assert server.list_tasks() == [{"id": 1}]

    assert len(api.logins) == 2
    assert api.resource_calls[0].headers["authorization"] == "Bearer token-1"
    assert api.resource_calls[1].headers["authorization"] == "Bearer token-2"


def test_401_persistente_nao_entra_em_loop(api):
    api.responder = lambda request: httpx.Response(401)

    with pytest.raises(httpx.HTTPStatusError):
        server.list_tasks()

    assert len(api.logins) == 2
    assert len(api.resource_calls) == 2


def test_sem_credenciais_levanta_erro_claro(api, monkeypatch):
    monkeypatch.setattr(server, "API_EMAIL", "")

    with pytest.raises(RuntimeError, match="API_EMAIL"):
        server.list_tasks()

    assert api.calls == []


# ---------- erros da API ----------

def test_404_vira_mensagem_clara(api):
    api.responder = lambda request: httpx.Response(404)

    with pytest.raises(ValueError, match="não encontrado"):
        server.complete_task(999)


# ---------- ferramentas de tarefas ----------

def test_list_tasks_devolve_o_json_da_api(api):
    tarefas = [{"id": 1, "title": "Estudar MCP", "done": False}]
    api.responder = lambda request: httpx.Response(200, json=tarefas)

    assert server.list_tasks() == tarefas
    assert api.resource_calls[0].method == "GET"
    assert api.resource_calls[0].url.path == "/tasks"


def test_create_task_limpa_o_titulo_e_envia_json(api):
    api.responder = lambda request: httpx.Response(201, json={"id": 1})

    server.create_task("  Estudar MCP  ")

    chamada = api.resource_calls[0]
    assert chamada.method == "POST"
    assert chamada.url.path == "/tasks"
    assert json.loads(chamada.content) == {
        "title": "Estudar MCP",
        "description": None,
    }


@pytest.mark.parametrize("titulo", ["", "   ", "x" * 201])
def test_create_task_rejeita_titulo_invalido_sem_chamar_a_api(api, titulo):
    with pytest.raises(ValueError):
        server.create_task(titulo)

    assert api.calls == []


def test_complete_task_envia_done_true_por_patch(api):
    api.responder = lambda request: httpx.Response(200, json={"id": 5, "done": True})

    server.complete_task(5)

    chamada = api.resource_calls[0]
    assert chamada.method == "PATCH"
    assert chamada.url.path == "/tasks/5"
    assert json.loads(chamada.content) == {"done": True}


def test_delete_task_sem_confirmacao_nao_chama_a_api(api):
    resultado = server.delete_task(7)

    assert resultado["deleted"] is False
    assert api.calls == []


def test_delete_task_com_confirmacao_exclui(api):
    api.responder = lambda request: httpx.Response(204)

    resultado = server.delete_task(7, confirm=True)

    assert resultado == {"deleted": True, "task_id": 7}
    assert api.resource_calls[0].method == "DELETE"
    assert api.resource_calls[0].url.path == "/tasks/7"


# ---------- documentos ----------

def test_list_documents(api):
    documentos = [{"id": 1, "filename": "manual.pdf"}]
    api.responder = lambda request: httpx.Response(200, json=documentos)

    assert server.list_documents() == documentos
    assert api.resource_calls[0].url.path == "/documents"


# ---------- ask_documents (RAG via SSE) ----------

def sse(*eventos):
    """Monta um corpo SSE a partir de pares (evento, dados)."""
    corpo = "".join(f"event: {nome}\ndata: {dados}\n\n" for nome, dados in eventos)
    return httpx.Response(
        200, content=corpo.encode(), headers={"content-type": "text/event-stream"}
    )


def test_ask_documents_junta_os_tokens_em_uma_resposta(api):
    api.responder = lambda request: sse(
        ("token", "O usuário "), ("token", "fica suspenso "), ("token", "por 6 dias."), ("done", "")
    )

    resultado = server.ask_documents("Por quantos dias fica suspenso?")

    assert resultado == {"answer": "O usuário fica suspenso por 6 dias."}


def test_ask_documents_le_o_formato_real_da_api(api):
    # A API envia cada dado como string JSON (json.dumps com ensure_ascii=False).
    api.responder = lambda request: sse(
        ("token", json.dumps("Ele fica ", ensure_ascii=False)),
        ("token", json.dumps('suspenso "6 dias"\nsem erro: ação.', ensure_ascii=False)),
        ("done", json.dumps("12")),
    )

    resultado = server.ask_documents("Quantos dias?")

    assert resultado == {"answer": 'Ele fica suspenso "6 dias"\nsem erro: ação.'}


def test_ask_documents_envia_a_pergunta_autenticada_para_o_chat(api):
    api.responder = lambda request: sse(("token", "ok"), ("done", ""))

    server.ask_documents("  Qual é a regra?  ")

    chamada = api.resource_calls[0]
    assert chamada.method == "POST"
    assert chamada.url.path == "/ai/chat"
    assert chamada.headers["authorization"] == "Bearer token-1"
    assert json.loads(chamada.content) == {"message": "Qual é a regra?"}


def test_ask_documents_evento_de_erro_vira_excecao(api):
    api.responder = lambda request: sse(("token", "parcial"), ("error", "Ollama indisponível"))

    with pytest.raises(RuntimeError, match="Ollama indisponível"):
        server.ask_documents("Qualquer pergunta")


def test_ask_documents_sem_evento_done_e_resposta_incompleta(api):
    api.responder = lambda request: sse(("token", "texto cortado"))

    with pytest.raises(RuntimeError, match="done"):
        server.ask_documents("Qualquer pergunta")


def test_ask_documents_resposta_vazia_levanta_erro(api):
    api.responder = lambda request: sse(("done", ""))

    with pytest.raises(RuntimeError, match="nenhuma resposta"):
        server.ask_documents("Qualquer pergunta")


@pytest.mark.parametrize("pergunta", ["", "   ", "x" * 4001])
def test_ask_documents_rejeita_pergunta_invalida_sem_chamar_a_api(api, pergunta):
    with pytest.raises(ValueError):
        server.ask_documents(pergunta)

    assert api.calls == []


def test_ask_documents_token_expirado_refaz_login(api):
    respostas = iter([httpx.Response(401), sse(("token", "ok"), ("done", ""))])
    api.responder = lambda request: next(respostas)

    assert server.ask_documents("Pergunta") == {"answer": "ok"}

    assert len(api.logins) == 2
    assert api.resource_calls[1].headers["authorization"] == "Bearer token-2"


def test_ask_documents_erro_http_da_api_e_propagado(api):
    api.responder = lambda request: httpx.Response(502)

    with pytest.raises(httpx.HTTPStatusError):
        server.ask_documents("Pergunta")