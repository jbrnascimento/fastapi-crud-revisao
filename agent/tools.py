"""Ferramentas do agente.

- MCPToolbox: inicia o servidor MCP do projeto (stdio), descobre as ferramentas
  e executa as chamadas.
- simplify_schema: deixa os schemas menores, o que ajuda modelos pequenos.
- validate_arguments: valida (e corrige tipos simples) os argumentos que o
  modelo devolve, antes de chamar qualquer ferramenta.
"""
import os
import sys
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .llm import ToolSpec

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_SCRIPT = PROJECT_ROOT / "mcp_server" / "server.py"


@dataclass(frozen=True)
class ToolResult:
    text: str
    is_error: bool = False


# ---------- schemas ----------

def simplify_schema(schema):
    """Remove títulos e transforma `X | None` em `X`, para economizar tokens
    e facilitar a vida de modelos pequenos."""
    if isinstance(schema, list):
        return [simplify_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema

    any_of = schema.get("anyOf")
    if isinstance(any_of, list):
        options = [
            option for option in any_of
            if not (isinstance(option, dict) and option.get("type") == "null")
        ]
        if len(options) == 1 and isinstance(options[0], dict):
            schema = {**{k: v for k, v in schema.items() if k != "anyOf"}, **options[0]}

    simplified = {}
    for key, value in schema.items():
        if key == "properties" and isinstance(value, dict):
            # Aqui as chaves são nomes de parâmetros (pode haver um chamado "title").
            simplified[key] = {name: simplify_schema(sub) for name, sub in value.items()}
        elif key == "title" and isinstance(value, str):
            continue
        else:
            simplified[key] = simplify_schema(value)
    return simplified


# ---------- validação de argumentos ----------

_TYPE_NAMES = {
    "integer": "número inteiro",
    "number": "número",
    "string": "texto",
    "boolean": "verdadeiro ou falso",
}


def _coerce(prop_schema: dict, value):
    """Devolve (ok, valor_convertido). Aceita conversões óbvias que modelos
    pequenos costumam precisar, como "5" no lugar de 5."""
    expected = prop_schema.get("type")

    if expected == "integer":
        if isinstance(value, bool):
            return False, value
        if isinstance(value, int):
            return True, value
        if isinstance(value, float) and value.is_integer():
            return True, int(value)
        if isinstance(value, str):
            try:
                return True, int(value.strip())
            except ValueError:
                return False, value
        return False, value

    if expected == "number":
        if isinstance(value, bool):
            return False, value
        if isinstance(value, (int, float)):
            return True, value
        if isinstance(value, str):
            try:
                return True, float(value.strip())
            except ValueError:
                return False, value
        return False, value

    if expected == "string":
        if isinstance(value, str):
            return True, value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return True, str(value)
        return False, value

    if expected == "boolean":
        if isinstance(value, bool):
            return True, value
        if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
            return True, value.strip().lower() == "true"
        return False, value

    return True, value  # sem tipo conhecido: aceita como veio


def validate_arguments(schema: dict, arguments) -> tuple[dict, str | None]:
    """Valida os argumentos contra o schema da ferramenta.

    Devolve (argumentos_limpos, None) ou ({}, mensagem_de_erro)."""
    if not isinstance(arguments, dict):
        return {}, "Os argumentos devem ser um objeto."

    properties = schema.get("properties", {})
    required = schema.get("required", [])

    unknown = sorted(set(arguments) - set(properties))
    if unknown:
        accepted = ", ".join(properties) or "nenhum"
        return {}, f"Argumentos desconhecidos: {', '.join(unknown)}. Aceitos: {accepted}."

    # Opcionais enviados como null são tratados como ausentes.
    arguments = {
        name: value for name, value in arguments.items()
        if not (value is None and name not in required)
    }

    missing = [name for name in required if name not in arguments]
    if missing:
        return {}, f"Argumentos obrigatórios ausentes: {', '.join(missing)}."

    clean = {}
    for name, value in arguments.items():
        ok, converted = _coerce(properties[name], value)
        if not ok:
            expected = properties[name].get("type", "valor válido")
            return {}, f"O argumento '{name}' deve ser {_TYPE_NAMES.get(expected, expected)}."
        clean[name] = converted
    return clean, None


# ---------- servidor MCP ----------

class MCPToolbox:
    """Conexão com o servidor MCP do projeto, por stdio."""

    def __init__(self, params: StdioServerParameters, show_server_logs: bool = False):
        self._params = params
        self._show_server_logs = show_server_logs
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self.tools: list[ToolSpec] = []

    @classmethod
    def stdio(cls, env: dict[str, str] | None = None, show_server_logs: bool = False):
        """Inicia mcp_server/server.py com o mesmo Python que está rodando o agente.
        As variáveis de ambiente (API_EMAIL, API_PASSWORD, API_URL...) são repassadas."""
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER_SCRIPT)],
            env={**os.environ, **(env or {})},
            cwd=str(PROJECT_ROOT),
        )
        return cls(params, show_server_logs)

    async def __aenter__(self):
        self._stack = AsyncExitStack()
        try:
            if self._show_server_logs:
                errlog = sys.stderr
            else:
                errlog = self._stack.enter_context(open(os.devnull, "w"))
            read, write = await self._stack.enter_async_context(
                stdio_client(self._params, errlog=errlog)
            )
            self._session = await self._stack.enter_async_context(
                ClientSession(read, write)
            )
            await self._session.initialize()
            listed = await self._session.list_tools()
        except BaseException:
            await self._stack.aclose()
            raise

        self.tools = [
            ToolSpec(name=tool.name, description=tool.description or "",
                     parameters=tool.inputSchema)
            for tool in listed.tools
        ]
        return self

    async def __aexit__(self, *exc_info):
        await self._stack.aclose()

    async def call(self, name: str, arguments: dict) -> ToolResult:
        result = await self._session.call_tool(name, arguments)
        text = "\n".join(
            block.text for block in result.content
            if getattr(block, "text", None) is not None
        )
        return ToolResult(text=text or "(sem conteúdo)", is_error=bool(result.isError))
