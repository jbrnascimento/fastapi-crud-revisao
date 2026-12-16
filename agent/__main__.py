"""Chat no terminal com o agente.

Uso (na raiz do projeto, com a API e o Ollama no ar):
    python -m agent

Variáveis de ambiente:
    API_EMAIL, API_PASSWORD   usuário da API (obrigatórias; repassadas ao servidor MCP)
    API_URL                   endereço da API (padrão http://localhost:8001)
    OLLAMA_URL                endereço do Ollama (padrão http://localhost:11435, a porta
                              publicada pelo docker-compose.yml)
    AGENT_MODEL               modelo (padrão llama3.2:3b)
    AGENT_MAX_STEPS           limite de passos por pergunta (padrão 5)
    AGENT_EXCLUDE_TOOLS       ferramentas a esconder do modelo, separadas por vírgula
    AGENT_DEBUG               "1" mostra os logs do servidor MCP
"""
import asyncio
import json
import os

from .core import Agent
from .llm import LLMError, OllamaClient
from .tools import MCPToolbox


def _show_event(kind: str, detail: str):
    if kind == "tool_call":
        print(f"  [ferramenta] {detail}")
    elif kind == "tool_result":
        resumo = " ".join(detail.split())
        print(f"  [resultado]  {resumo[:200]}{'...' if len(resumo) > 200 else ''}")
    elif kind == "cancelled":
        print(f"  [cancelado]  {detail}")


async def _ask_user(name: str, arguments: dict) -> bool:
    pergunta = (
        f"  Confirma executar {name} com {json.dumps(arguments, ensure_ascii=False)}? [s/N] "
    )
    resposta = await asyncio.to_thread(input, pergunta)
    return resposta.strip().lower() in {"s", "sim", "y", "yes"}


async def main():
    llm = OllamaClient(
        host=os.getenv("OLLAMA_URL", "http://localhost:11435"),
        model=os.getenv("AGENT_MODEL", "llama3.2:3b"),
    )
    exclude = {
        name.strip()
        for name in os.getenv("AGENT_EXCLUDE_TOOLS", "").split(",")
        if name.strip()
    }

    async with MCPToolbox.stdio(
        show_server_logs=os.getenv("AGENT_DEBUG") == "1"
    ) as toolbox:
        agent = Agent(
            llm,
            toolbox,
            max_steps=int(os.getenv("AGENT_MAX_STEPS", "5")),
            confirm=_ask_user,
            on_event=_show_event,
            exclude_tools=exclude,
        )
        print(f"Agente pronto (modelo {llm.model}). Digite 'sair' para encerrar.\n")

        while True:
            try:
                texto = await asyncio.to_thread(input, "Você: ")
            except (EOFError, KeyboardInterrupt):
                break
            texto = texto.strip()
            if texto.lower() in {"sair", "exit", "quit"}:
                break
            if not texto:
                continue
            try:
                resposta = await agent.run(texto)
            except LLMError as exc:
                print(f"\nErro: {exc}\n")
                continue
            print(f"\nAssistente: {resposta}\n")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
