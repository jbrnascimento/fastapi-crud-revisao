"""Cliente do modelo de linguagem usado pelo agente.

O agente só conhece a interface LLMClient. Hoje a única implementação é a do
Ollama (modelo local), mas outra (uma API paga, por exemplo) pode ser
acrescentada sem mexer no laço do agente.
"""
import json
from dataclasses import dataclass, field
from typing import Protocol

import httpx


class LLMError(RuntimeError):
    """Falha ao falar com o modelo (conexão, resposta inválida etc.)."""


@dataclass(frozen=True)
class ToolSpec:
    """Descrição de uma ferramenta, independente do provedor do modelo."""

    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class ToolCall:
    """Pedido do modelo para executar uma ferramenta."""

    name: str
    arguments: dict


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMClient(Protocol):
    async def chat(self, messages: list[dict], tools: list[ToolSpec]) -> LLMResponse:
        """Envia a conversa (e as ferramentas disponíveis) e devolve a resposta."""
        ...


def _to_ollama_message(message: dict) -> dict:
    """Converte uma mensagem do formato interno para o formato do Ollama."""
    role = message["role"]
    if role == "assistant" and message.get("tool_calls"):
        return {
            "role": "assistant",
            "content": message.get("content", ""),
            "tool_calls": [
                {"function": {"name": call["name"], "arguments": call["arguments"]}}
                for call in message["tool_calls"]
            ],
        }
    if role == "tool":
        return {
            "role": "tool",
            "tool_name": message["tool_name"],
            "content": message["content"],
        }
    return {"role": role, "content": message["content"]}


def _parse_arguments(raw) -> dict:
    """Alguns modelos devolvem os argumentos como texto JSON em vez de objeto."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


class OllamaClient:
    def __init__(
        self,
        host: str = "http://localhost:11434",
        model: str = "llama3.2:3b",
        timeout: float = 300.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._transport = transport  # usado nos testes

    async def chat(self, messages: list[dict], tools: list[ToolSpec]) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [_to_ollama_message(m) for m in messages],
            "stream": False,
            "options": {"temperature": 0},
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in tools
            ]

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout, transport=self._transport
            ) as client:
                response = await client.post(f"{self.host}/api/chat", json=payload)
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Não foi possível conectar ao Ollama em {self.host}. "
                "Ele está no ar e com a porta publicada no docker-compose.yml?"
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError("O Ollama demorou demais para responder.") from exc

        if response.status_code != 200:
            try:
                detail = response.json().get("error", response.text)
            except ValueError:
                detail = response.text
            raise LLMError(f"O Ollama respondeu {response.status_code}: {detail[:300]}")

        try:
            message = response.json()["message"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError("Resposta do Ollama em formato inesperado.") from exc

        tool_calls = []
        for raw_call in message.get("tool_calls") or []:
            function = raw_call.get("function") or {}
            name = function.get("name")
            if name:
                tool_calls.append(
                    ToolCall(name=name, arguments=_parse_arguments(function.get("arguments")))
                )

        return LLMResponse(
            content=(message.get("content") or "").strip(),
            tool_calls=tool_calls,
        )
