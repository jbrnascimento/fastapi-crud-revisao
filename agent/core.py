"""Laço do agente: modelo -> ferramentas -> modelo, com limite de passos."""
import json

from .llm import LLMClient, LLMError, ToolCall, ToolSpec
from .tools import simplify_schema, validate_arguments

# Ferramentas destrutivas e o nome do parâmetro de confirmação de cada uma.
# O modelo não enxerga esse parâmetro: quem confirma é o usuário, por meio
# do callback `confirm`, e o agente injeta o valor depois da aprovação.
DESTRUCTIVE_TOOLS = {"delete_task": "confirm"}


class Agent:
    def __init__(
        self,
        llm: LLMClient,
        toolbox,
        *,
        max_steps: int = 5,
        confirm=None,
        on_event=None,
        exclude_tools=(),
        max_tool_chars: int = 2000,
        max_history_messages: int = 30,
    ):
        """
        confirm: função assíncrona (nome, argumentos) -> bool. Sem ela, toda
                 ação destrutiva é recusada.
        on_event: função (tipo, detalhe) para acompanhar o que o agente faz.
        """
        self.llm = llm
        self.toolbox = toolbox
        self.max_steps = max_steps
        self.confirm = confirm
        self.on_event = on_event
        self.max_tool_chars = max_tool_chars
        self.max_history_messages = max_history_messages

        excluded = set(exclude_tools)
        self._exposed = {
            tool.name: self._expose(tool)
            for tool in toolbox.tools
            if tool.name not in excluded
        }
        self.messages = [{"role": "system", "content": self._build_prompt()}]

    # ---------- preparação ----------

    @staticmethod
    def _expose(tool: ToolSpec) -> ToolSpec:
        """Versão da ferramenta que o modelo vê: schema simplificado e, nas
        ferramentas destrutivas, sem o parâmetro de confirmação."""
        parameters = simplify_schema(tool.parameters)
        description = tool.description
        confirm_arg = DESTRUCTIVE_TOOLS.get(tool.name)
        if confirm_arg:
            parameters.get("properties", {}).pop(confirm_arg, None)
            if "required" in parameters:
                parameters["required"] = [
                    name for name in parameters["required"] if name != confirm_arg
                ]
            description = (
                description.split(".")[0].strip()
                + ". O sistema pede a confirmação do usuário antes de executar."
            )
        return ToolSpec(name=tool.name, description=description, parameters=parameters)

    def _build_prompt(self) -> str:
        prompt = (
            "Você é um assistente que gerencia as tarefas do usuário usando as "
            "ferramentas disponíveis. Responda sempre em português, de forma curta. "
            "Use as ferramentas para consultar ou alterar dados e nunca invente "
            "tarefas, ids ou informações. Para concluir ou excluir uma tarefa pelo "
            "nome, liste as tarefas antes para descobrir o id. "
            "Não peça confirmação para excluir: o sistema pergunta ao usuário."
        )
        if "ask_documents" in self._exposed:
            prompt += (
                " Perguntas sobre o conteúdo dos documentos do usuário devem ser "
                "respondidas com a ferramenta ask_documents, enviando a pergunta "
                "exatamente como o usuário escreveu."
            )
        return prompt

    # ---------- execução ----------

    def _emit(self, kind: str, detail: str = ""):
        if self.on_event:
            self.on_event(kind, detail)

    def _trim_history(self):
        """Mantém só as últimas mensagens, cortando sempre no início de um turno
        (uma mensagem do usuário), para não separar uma chamada de ferramenta
        do seu resultado."""
        body = self.messages[1:]
        if len(body) <= self.max_history_messages:
            return
        for index in range(len(body) - self.max_history_messages, len(body)):
            if body[index]["role"] == "user":
                self.messages = [self.messages[0]] + body[index:]
                return

    async def _approved(self, name: str, arguments: dict) -> bool:
        if self.confirm is None:
            return False
        return bool(await self.confirm(name, arguments))

    async def _execute(self, call: ToolCall) -> str:
        spec = self._exposed.get(call.name)
        if spec is None:
            return (
                f"Erro: a ferramenta '{call.name}' não existe. "
                f"Ferramentas disponíveis: {', '.join(self._exposed)}."
            )

        arguments = dict(call.arguments)
        confirm_arg = DESTRUCTIVE_TOOLS.get(call.name)
        if confirm_arg:
            arguments.pop(confirm_arg, None)  # o modelo não decide a confirmação

        arguments, error = validate_arguments(spec.parameters, arguments)
        if error:
            return f"Erro: {error}"

        if confirm_arg:
            if not await self._approved(call.name, arguments):
                self._emit("cancelled", call.name)
                return "Cancelado: o usuário não autorizou esta ação."
            arguments = {**arguments, confirm_arg: True}

        self._emit("tool_call", f"{call.name}({json.dumps(arguments, ensure_ascii=False)})")
        try:
            result = await self.toolbox.call(call.name, arguments)
        except Exception as exc:  # falha de comunicação com o servidor MCP
            text = f"Erro: falha ao executar a ferramenta ({exc})."
        else:
            text = f"Erro: {result.text}" if result.is_error else result.text

        if len(text) > self.max_tool_chars:
            text = text[: self.max_tool_chars] + "\n[... resultado truncado]"
        self._emit("tool_result", text)
        return text

    async def run(self, user_message: str) -> str:
        """Processa uma mensagem do usuário e devolve a resposta final."""
        self._trim_history()
        checkpoint = len(self.messages)
        self.messages.append({"role": "user", "content": user_message})

        try:
            for _ in range(self.max_steps):
                response = await self.llm.chat(self.messages, list(self._exposed.values()))

                if not response.tool_calls:
                    answer = response.content or "O modelo não devolveu resposta."
                    self.messages.append({"role": "assistant", "content": answer})
                    return answer

                self.messages.append({
                    "role": "assistant",
                    "content": response.content,
                    "tool_calls": [
                        {"name": call.name, "arguments": call.arguments}
                        for call in response.tool_calls
                    ],
                })
                for call in response.tool_calls:
                    text = await self._execute(call)
                    self.messages.append(
                        {"role": "tool", "tool_name": call.name, "content": text}
                    )
        except LLMError:
            # Se nada foi feito ainda, tira a pergunta do histórico para poder repeti-la.
            if len(self.messages) == checkpoint + 1:
                del self.messages[checkpoint:]
            raise

        answer = (
            f"Não consegui concluir em {self.max_steps} passos. "
            "Tente reformular o pedido."
        )
        self.messages.append({"role": "assistant", "content": answer})
        return answer
