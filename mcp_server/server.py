"""Servidor MCP que expõe a API fastapi_crud_revisao como ferramentas.

Camada separada da API: só faz chamadas HTTP autenticadas (JWT).
Rodar (transporte stdio):  python mcp_server/server.py
Testar de forma interativa: mcp dev mcp_server/server.py
"""
import json
import os

import httpx
from mcp.server.fastmcp import FastMCP

API_URL = os.getenv("API_URL", "http://localhost:8001").rstrip("/")
API_EMAIL = os.getenv("API_EMAIL", "")
API_PASSWORD = os.getenv("API_PASSWORD", "")

# Ajuste estes valores conforme as rotas reais da sua API.
LOGIN_PATH = os.getenv("API_LOGIN_PATH", "/auth/token")
LOGIN_AS_FORM = os.getenv("API_LOGIN_AS_FORM", "true").lower() == "true"
TASKS_PATH = os.getenv("API_TASKS_PATH", "/tasks")
DOCUMENTS_PATH = os.getenv("API_DOCUMENTS_PATH", "/documents")
CHAT_PATH = os.getenv("API_CHAT_PATH", "/ai/chat")
COMPLETED_FIELD = os.getenv("API_COMPLETED_FIELD", "done")

# O modelo roda localmente (CPU), então a resposta do chat pode demorar.
CHAT_TIMEOUT = float(os.getenv("API_CHAT_TIMEOUT", "180"))
MAX_QUESTION_LENGTH = 4000  # mesmo limite do AIChatRequest da API

mcp = FastMCP("tarefas")

_token: str | None = None


def _login(client: httpx.Client) -> str:
    """Autentica com e-mail/senha do .env e guarda o token em memória."""
    global _token
    if not API_EMAIL or not API_PASSWORD:
        raise RuntimeError("Defina API_EMAIL e API_PASSWORD nas variáveis de ambiente.")
    if LOGIN_AS_FORM:  # padrão OAuth2PasswordRequestForm: campo 'username'
        resp = client.post(f"{API_URL}{LOGIN_PATH}",
                           data={"username": API_EMAIL, "password": API_PASSWORD})
    else:
        resp = client.post(f"{API_URL}{LOGIN_PATH}",
                           json={"email": API_EMAIL, "password": API_PASSWORD})
    resp.raise_for_status()
    _token = resp.json()["access_token"]
    return _token


def _request(method: str, path: str, **kwargs):
    """Chamada autenticada; se o token expirar (401), faz login de novo uma vez."""
    with httpx.Client(timeout=15) as client:
        token = _token or _login(client)
        for attempt in range(2):
            resp = client.request(method, f"{API_URL}{path}",
                                  headers={"Authorization": f"Bearer {token}"}, **kwargs)
            if resp.status_code == 401 and attempt == 0:
                token = _login(client)
                continue
            break
        if resp.status_code == 404:
            raise ValueError("Recurso não encontrado (ou não pertence ao usuário).")
        resp.raise_for_status()
        return resp.json() if resp.content else {"ok": True}


# ---------- SSE (usado pela ferramenta ask_documents) ----------

def _iter_sse(lines):
    """Converte linhas de um stream SSE em tuplas (evento, dados)."""
    event, data = "message", []
    for line in lines:
        if line == "":  # linha em branco fecha o evento
            if data:
                yield event, "\n".join(data)
            event, data = "message", []
        elif line.startswith(":"):  # comentário
            continue
        elif line.startswith("event:"):
            event = line[len("event:"):].strip()
        elif line.startswith("data:"):
            value = line[len("data:"):]
            data.append(value[1:] if value.startswith(" ") else value)
    if data:
        yield event, "\n".join(data)


def _event_text(data: str) -> str:
    """Decodifica o dado de um evento. A API envia cada dado como string JSON
    (json.dumps); se não for JSON, devolve o texto como veio."""
    try:
        parsed = json.loads(data)
    except ValueError:
        return data
    return parsed if isinstance(parsed, str) else data


def _collect_answer(lines) -> str:
    """Junta os eventos 'token' numa resposta só, até o evento 'done'."""
    parts, finished = [], False
    for event, data in _iter_sse(lines):
        if event == "token":
            parts.append(_event_text(data))
        elif event == "error":
            raise RuntimeError(
                f"A API informou um erro ao gerar a resposta: {_event_text(data)}"
            )
        elif event == "done":
            finished = True
            break
    if not finished:
        raise RuntimeError("A resposta da API terminou antes do esperado (sem o evento 'done').")
    answer = "".join(parts).strip()
    if not answer:
        raise RuntimeError("A API não devolveu nenhuma resposta.")
    return answer


def _chat(payload: dict) -> str:
    """POST autenticado em /ai/chat, lendo a resposta em streaming (SSE)."""
    timeout = httpx.Timeout(CHAT_TIMEOUT, connect=10)
    with httpx.Client(timeout=timeout) as client:
        token = _token or _login(client)
        for attempt in range(2):
            with client.stream("POST", f"{API_URL}{CHAT_PATH}", json=payload,
                               headers={"Authorization": f"Bearer {token}"}) as resp:
                if resp.status_code == 401 and attempt == 0:
                    token = _login(client)
                    continue
                resp.raise_for_status()
                return _collect_answer(resp.iter_lines())
    raise RuntimeError("Não foi possível autenticar na API.")  # inalcançável na prática


# ---------- ferramentas ----------

@mcp.tool()
def list_tasks() -> list:
    """Lista as tarefas do usuário autenticado."""
    return _request("GET", TASKS_PATH)


@mcp.tool()
def create_task(title: str, description: str | None = None) -> dict:
    """Cria uma tarefa nova. 'title' é obrigatório (até 200 caracteres)."""
    title = title.strip()
    if not title:
        raise ValueError("O título não pode ser vazio.")
    if len(title) > 200:
        raise ValueError("O título deve ter no máximo 200 caracteres.")
    return _request("POST", TASKS_PATH, json={"title": title, "description": description})


@mcp.tool()
def complete_task(task_id: int) -> dict:
    """Marca a tarefa como concluída."""
    return _request("PATCH", f"{TASKS_PATH}/{task_id}", json={COMPLETED_FIELD: True})


@mcp.tool()
def delete_task(task_id: int, confirm: bool = False) -> dict:
    """Remove uma tarefa. Ação destrutiva: só executa com confirm=True,
    depois que o usuário confirmar explicitamente."""
    if not confirm:
        return {"deleted": False,
                "message": "Peça confirmação ao usuário e chame de novo com confirm=True."}
    _request("DELETE", f"{TASKS_PATH}/{task_id}")
    return {"deleted": True, "task_id": task_id}


@mcp.tool()
def list_documents() -> list:
    """Lista os documentos enviados pelo usuário (base do RAG)."""
    return _request("GET", DOCUMENTS_PATH)


@mcp.tool()
def ask_documents(question: str) -> dict:
    """Responde a uma pergunta com base nos documentos PDF do usuário (RAG).
    Envie a pergunta exatamente como o usuário escreveu, sem reformular nem
    corrigir. Pode demorar, porque o modelo roda localmente. Cada pergunta
    cria uma conversa nova no histórico do usuário."""
    question = question.strip()
    if not question:
        raise ValueError("A pergunta não pode ser vazia.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise ValueError(f"A pergunta deve ter no máximo {MAX_QUESTION_LENGTH} caracteres.")
    return {"answer": _chat({"message": question})}


if __name__ == "__main__":
    mcp.run()  # stdio
