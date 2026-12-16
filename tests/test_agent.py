"""Testes do agente (pacote agent/).

Usam um modelo falso e um servidor de ferramentas falso: não precisam de
Ollama, banco nem rede. Os testes de MCPToolbox iniciam o servidor MCP real
como subprocesso, mas só chamam ferramentas que não acessam a API.
"""
import asyncio
import json

import httpx
import pytest

from agent.core import Agent
from agent.llm import LLMError, LLMResponse, OllamaClient, ToolCall, ToolSpec
from agent.tools import MCPToolbox, ToolResult, simplify_schema, validate_arguments


# ---------- dublês ----------

LIST_TASKS = ToolSpec("list_tasks", "Lista as tarefas.", {
    "properties": {}, "title": "list_tasksArguments", "type": "object",
})
CREATE_TASK = ToolSpec("create_task", "Cria uma tarefa nova.", {
    "properties": {
        "title": {"title": "Title", "type": "string"},
        "description": {
            "anyOf": [{"type": "string"}, {"type": "null"}],
            "default": None,
            "title": "Description",
        },
    },
    "required": ["title"],
    "title": "create_taskArguments",
    "type": "object",
})
COMPLETE_TASK = ToolSpec("complete_task", "Marca a tarefa como concluída.", {
    "properties": {"task_id": {"title": "Task Id", "type": "integer"}},
    "required": ["task_id"],
    "title": "complete_taskArguments",
    "type": "object",
})
DELETE_TASK = ToolSpec(
    "delete_task",
    "Remove uma tarefa. Ação destrutiva: só executa com confirm=True,\ndepois que o usuário confirmar.",
    {
        "properties": {
            "task_id": {"title": "Task Id", "type": "integer"},
            "confirm": {"default": False, "title": "Confirm", "type": "boolean"},
        },
        "required": ["task_id"],
        "title": "delete_taskArguments",
        "type": "object",
    },
)
ASK_DOCUMENTS = ToolSpec("ask_documents", "Responde com base nos documentos.", {
    "properties": {"question": {"title": "Question", "type": "string"}},
    "required": ["question"],
    "type": "object",
})
ALL_TOOLS = [LIST_TASKS, CREATE_TASK, COMPLETE_TASK, DELETE_TASK, ASK_DOCUMENTS]


class FakeToolbox:
    def __init__(self, tools=None, result=None):
        self.tools = tools if tools is not None else ALL_TOOLS
        self.result = result or ToolResult("[]")
        self.calls = []

    async def call(self, name, arguments):
        self.calls.append((name, arguments))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class ScriptedLLM:
    """Devolve as respostas na ordem e guarda o que recebeu em cada chamada."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.received = []

    async def chat(self, messages, tools):
        self.received.append({"messages": json.loads(json.dumps(messages)), "tools": tools})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def call(name, **arguments):
    return LLMResponse(tool_calls=[ToolCall(name, arguments)])


def say(text):
    return LLMResponse(content=text)


def run(agent, text):
    return asyncio.run(agent.run(text))


def make_agent(llm, toolbox=None, **kwargs):
    return Agent(llm, toolbox or FakeToolbox(), **kwargs)


def tool_messages(agent):
    return [m for m in agent.messages if m["role"] == "tool"]


# ---------- laço do agente ----------

def test_resposta_direta_sem_ferramentas():
    llm = ScriptedLLM(say("Olá! Como posso ajudar?"))
    agent = make_agent(llm)

    assert run(agent, "Oi") == "Olá! Como posso ajudar?"
    assert agent.toolbox.calls == []


def test_chama_a_ferramenta_e_devolve_o_resultado_ao_modelo():
    toolbox = FakeToolbox(result=ToolResult('[{"id": 1, "title": "Estudar MCP"}]'))
    llm = ScriptedLLM(call("list_tasks"), say("Você tem 1 tarefa: Estudar MCP."))
    agent = make_agent(llm, toolbox)

    answer = run(agent, "Quais são as minhas tarefas?")

    assert answer == "Você tem 1 tarefa: Estudar MCP."
    assert toolbox.calls == [("list_tasks", {})]
    segunda = llm.received[1]["messages"]
    assert segunda[-1] == {
        "role": "tool", "tool_name": "list_tasks",
        "content": '[{"id": 1, "title": "Estudar MCP"}]',
    }
    assert segunda[-2]["tool_calls"] == [{"name": "list_tasks", "arguments": {}}]


def test_o_modelo_ve_schemas_simplificados():
    llm = ScriptedLLM(say("ok"))
    agent = make_agent(llm)

    run(agent, "Oi")

    tools = {t.name: t for t in llm.received[0]["tools"]}
    criar = tools["create_task"].parameters
    assert "title" in criar["properties"]            # o parâmetro "title" continua lá
    assert "title" not in criar["properties"]["title"]  # mas o rótulo do schema saiu
    assert criar["properties"]["description"] == {"type": "string", "default": None}
    assert "title" not in criar


def test_confirm_fica_escondido_do_modelo():
    llm = ScriptedLLM(say("ok"))
    agent = make_agent(llm)

    run(agent, "Oi")

    delete = {t.name: t for t in llm.received[0]["tools"]}["delete_task"]
    assert "confirm" not in delete.parameters["properties"]
    assert delete.parameters["required"] == ["task_id"]
    assert "confirm=True" not in delete.description


def test_prompt_cita_ask_documents_so_se_a_ferramenta_existe():
    com = make_agent(ScriptedLLM())
    sem = make_agent(ScriptedLLM(), exclude_tools=["ask_documents"])

    assert "ask_documents" in com.messages[0]["content"]
    assert "ask_documents" not in sem.messages[0]["content"]


def test_ferramenta_excluida_nao_e_exposta_nem_executada():
    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("ask_documents", question="Qualquer"), say("ok"))
    agent = make_agent(llm, toolbox, exclude_tools=["ask_documents"])

    run(agent, "Pergunta")

    assert "ask_documents" not in {t.name for t in llm.received[0]["tools"]}
    assert toolbox.calls == []
    assert "não existe" in tool_messages(agent)[0]["content"]


# ---------- validação dos argumentos do modelo ----------

def test_ferramenta_inexistente_devolve_erro_ao_modelo():
    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("apagar_tudo"), say("Não consegui."))
    agent = make_agent(llm, toolbox)

    run(agent, "Apague tudo")

    assert toolbox.calls == []
    texto = tool_messages(agent)[0]["content"]
    assert "'apagar_tudo' não existe" in texto and "list_tasks" in texto


def test_argumento_obrigatorio_ausente_nao_chama_a_ferramenta():
    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("complete_task"), say("Preciso do id."))
    agent = make_agent(llm, toolbox)

    run(agent, "Conclua a tarefa")

    assert toolbox.calls == []
    assert "obrigatórios ausentes: task_id" in tool_messages(agent)[0]["content"]


def test_argumento_desconhecido_nao_chama_a_ferramenta():
    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("complete_task", task_id=1, urgente=True), say("ok"))
    agent = make_agent(llm, toolbox)

    run(agent, "Conclua a 1")

    assert toolbox.calls == []
    assert "desconhecidos: urgente" in tool_messages(agent)[0]["content"]


def test_id_como_texto_e_convertido_para_inteiro():
    toolbox = FakeToolbox(result=ToolResult('{"id": 5, "done": true}'))
    llm = ScriptedLLM(call("complete_task", task_id="5"), say("Concluída."))
    agent = make_agent(llm, toolbox)

    run(agent, "Conclua a tarefa 5")

    assert toolbox.calls == [("complete_task", {"task_id": 5})]


def test_tipo_invalido_nao_chama_a_ferramenta():
    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("complete_task", task_id="cinco"), say("ok"))
    agent = make_agent(llm, toolbox)

    run(agent, "Conclua a tarefa cinco")

    assert toolbox.calls == []
    assert "'task_id' deve ser número inteiro" in tool_messages(agent)[0]["content"]


def test_opcional_enviado_como_null_e_descartado():
    toolbox = FakeToolbox(result=ToolResult('{"id": 1}'))
    llm = ScriptedLLM(call("create_task", title="Estudar", description=None), say("Criada."))
    agent = make_agent(llm, toolbox)

    run(agent, "Crie a tarefa Estudar")

    assert toolbox.calls == [("create_task", {"title": "Estudar"})]


# ---------- confirmação de ações destrutivas ----------

def test_exclusao_aprovada_executa_com_confirm_true():
    perguntas = []

    async def aprovar(name, arguments):
        perguntas.append((name, arguments))
        return True

    toolbox = FakeToolbox(result=ToolResult('{"deleted": true, "task_id": 7}'))
    llm = ScriptedLLM(call("delete_task", task_id=7), say("Tarefa 7 excluída."))
    agent = make_agent(llm, toolbox, confirm=aprovar)

    run(agent, "Exclua a tarefa 7")

    assert perguntas == [("delete_task", {"task_id": 7})]
    assert toolbox.calls == [("delete_task", {"task_id": 7, "confirm": True})]


def test_exclusao_negada_nao_chama_a_ferramenta():
    async def negar(name, arguments):
        return False

    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("delete_task", task_id=7), say("Ok, não excluí."))
    agent = make_agent(llm, toolbox, confirm=negar)

    run(agent, "Exclua a tarefa 7")

    assert toolbox.calls == []
    assert "não autorizou" in tool_messages(agent)[0]["content"]


def test_sem_callback_de_confirmacao_a_exclusao_e_recusada():
    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("delete_task", task_id=7), say("Não excluí."))
    agent = make_agent(llm, toolbox)

    run(agent, "Exclua a tarefa 7")

    assert toolbox.calls == []


def test_modelo_nao_consegue_pular_a_confirmacao_enviando_confirm_true():
    async def negar(name, arguments):
        return False

    toolbox = FakeToolbox()
    llm = ScriptedLLM(call("delete_task", task_id=7, confirm=True), say("ok"))
    agent = make_agent(llm, toolbox, confirm=negar)

    run(agent, "Exclua a tarefa 7")

    assert toolbox.calls == []


# ---------- limites e erros ----------

def test_limite_de_passos_interrompe_o_laco():
    llm = ScriptedLLM(*[call("list_tasks") for _ in range(10)])
    agent = make_agent(llm, max_steps=3)

    answer = run(agent, "Liste")

    assert "3 passos" in answer
    assert len(llm.received) == 3
    assert agent.messages[-1] == {"role": "assistant", "content": answer}


def test_erro_da_ferramenta_vai_para_o_modelo():
    toolbox = FakeToolbox(result=ToolResult("Recurso não encontrado.", is_error=True))
    llm = ScriptedLLM(call("complete_task", task_id=99), say("Essa tarefa não existe."))
    agent = make_agent(llm, toolbox)

    run(agent, "Conclua a 99")

    assert tool_messages(agent)[0]["content"] == "Erro: Recurso não encontrado."


def test_falha_de_comunicacao_com_o_servidor_nao_derruba_o_agente():
    toolbox = FakeToolbox(result=RuntimeError("conexão perdida"))
    llm = ScriptedLLM(call("list_tasks"), say("Não consegui listar."))
    agent = make_agent(llm, toolbox)

    assert run(agent, "Liste") == "Não consegui listar."
    assert "conexão perdida" in tool_messages(agent)[0]["content"]


def test_resultado_muito_grande_e_truncado():
    toolbox = FakeToolbox(result=ToolResult("x" * 5000))
    llm = ScriptedLLM(call("list_tasks"), say("ok"))
    agent = make_agent(llm, toolbox, max_tool_chars=100)

    run(agent, "Liste")

    texto = tool_messages(agent)[0]["content"]
    assert texto.startswith("x" * 100) and "truncado" in texto and len(texto) < 150


def test_erro_do_modelo_na_primeira_chamada_limpa_a_pergunta():
    llm = ScriptedLLM(LLMError("Ollama fora do ar"), say("Agora foi."))
    agent = make_agent(llm)

    with pytest.raises(LLMError):
        run(agent, "Primeira tentativa")
    assert [m["role"] for m in agent.messages] == ["system"]

    assert run(agent, "Segunda tentativa") == "Agora foi."


def test_erro_do_modelo_depois_de_executar_ferramenta_mantem_o_historico():
    toolbox = FakeToolbox(result=ToolResult("[]"))
    llm = ScriptedLLM(call("list_tasks"), LLMError("caiu"))
    agent = make_agent(llm, toolbox)

    with pytest.raises(LLMError):
        run(agent, "Liste")

    assert [m["role"] for m in agent.messages] == ["system", "user", "assistant", "tool"]


def test_historico_e_cortado_no_inicio_de_um_turno():
    llm = ScriptedLLM(*[say(f"resposta {i}") for i in range(6)])
    agent = make_agent(llm, max_history_messages=4)

    for i in range(6):
        run(agent, f"pergunta {i}")

    corpo = agent.messages[1:]
    assert agent.messages[0]["role"] == "system"
    assert corpo[0]["role"] == "user"
    assert len(corpo) <= 4 + 2  # o corte acontece antes de cada nova pergunta
    assert corpo[-1] == {"role": "assistant", "content": "resposta 5"}


def test_eventos_sao_reportados():
    eventos = []
    toolbox = FakeToolbox(result=ToolResult("[]"))
    llm = ScriptedLLM(call("list_tasks"), say("Nenhuma tarefa."))
    agent = make_agent(llm, toolbox, on_event=lambda kind, detail: eventos.append(kind))

    run(agent, "Liste")

    assert eventos == ["tool_call", "tool_result"]


# ---------- validate_arguments / simplify_schema ----------

@pytest.mark.parametrize("valor,esperado", [(5, 5), ("5", 5), (5.0, 5), (" 7 ", 7)])
def test_inteiros_aceitos(valor, esperado):
    args, erro = validate_arguments(COMPLETE_TASK.parameters, {"task_id": valor})
    assert erro is None and args == {"task_id": esperado}


@pytest.mark.parametrize("valor", [True, "abc", 5.5, None, [1]])
def test_inteiros_rejeitados(valor):
    _, erro = validate_arguments(COMPLETE_TASK.parameters, {"task_id": valor})
    assert erro is not None


def test_texto_aceita_numero_mas_nao_booleano():
    schema = {"properties": {"q": {"type": "string"}}, "required": ["q"]}
    assert validate_arguments(schema, {"q": 2024}) == ({"q": "2024"}, None)
    assert validate_arguments(schema, {"q": True})[1] is not None


def test_booleano_aceita_texto_true_false():
    schema = {"properties": {"f": {"type": "boolean"}}}
    assert validate_arguments(schema, {"f": "TRUE"}) == ({"f": True}, None)
    assert validate_arguments(schema, {"f": "talvez"})[1] is not None


def test_argumentos_que_nao_sao_objeto():
    assert validate_arguments(COMPLETE_TASK.parameters, "5")[1] is not None


def test_simplify_schema_nao_altera_o_original():
    original = json.loads(json.dumps(CREATE_TASK.parameters))
    simplify_schema(CREATE_TASK.parameters)
    assert CREATE_TASK.parameters == original


# ---------- OllamaClient ----------

def ollama_client(handler):
    return OllamaClient(host="http://ollama.test", model="modelo-x",
                        transport=httpx.MockTransport(handler))


def test_ollama_envia_modelo_mensagens_e_ferramentas():
    pedidos = []

    def handler(request):
        pedidos.append(request)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "oi"}})

    client = ollama_client(handler)
    mensagens = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "liste"},
        {"role": "assistant", "content": "",
         "tool_calls": [{"name": "list_tasks", "arguments": {}}]},
        {"role": "tool", "tool_name": "list_tasks", "content": "[]"},
    ]

    resposta = asyncio.run(client.chat(mensagens, [LIST_TASKS]))

    assert resposta.content == "oi" and resposta.tool_calls == []
    corpo = json.loads(pedidos[0].content)
    assert pedidos[0].url.path == "/api/chat"
    assert corpo["model"] == "modelo-x"
    assert corpo["stream"] is False
    assert corpo["tools"][0] == {"type": "function", "function": {
        "name": "list_tasks", "description": "Lista as tarefas.",
        "parameters": LIST_TASKS.parameters}}
    assert corpo["messages"][2] == {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "list_tasks", "arguments": {}}}]}
    assert corpo["messages"][3] == {"role": "tool", "tool_name": "list_tasks", "content": "[]"}


def test_ollama_sem_ferramentas_nao_envia_o_campo_tools():
    def handler(request):
        assert "tools" not in json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "ok"}})

    asyncio.run(ollama_client(handler).chat([{"role": "user", "content": "oi"}], []))


def test_ollama_le_chamadas_de_ferramenta():
    def handler(request):
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "complete_task", "arguments": {"task_id": 3}}},
            {"function": {"name": "create_task", "arguments": '{"title": "x"}'}},
            {"function": {"name": "list_tasks", "arguments": "isto não é json"}},
            {"function": {"arguments": {}}},
        ]}})

    resposta = asyncio.run(ollama_client(handler).chat([{"role": "user", "content": "x"}], []))

    assert resposta.tool_calls == [
        ToolCall("complete_task", {"task_id": 3}),
        ToolCall("create_task", {"title": "x"}),
        ToolCall("list_tasks", {}),
    ]


def test_ollama_fora_do_ar_gera_erro_claro():
    def handler(request):
        raise httpx.ConnectError("recusada")

    with pytest.raises(LLMError, match="ollama.test"):
        asyncio.run(ollama_client(handler).chat([{"role": "user", "content": "x"}], []))


def test_ollama_timeout_gera_erro_claro():
    def handler(request):
        raise httpx.ReadTimeout("lento")

    with pytest.raises(LLMError, match="demorou"):
        asyncio.run(ollama_client(handler).chat([{"role": "user", "content": "x"}], []))


def test_ollama_erro_http_traz_a_mensagem_do_servidor():
    def handler(request):
        return httpx.Response(400, json={"error": "modelo não suporta ferramentas"})

    with pytest.raises(LLMError, match="não suporta ferramentas"):
        asyncio.run(ollama_client(handler).chat([{"role": "user", "content": "x"}], []))


@pytest.mark.parametrize("corpo", [b"nao e json", b'{"sem_message": 1}'])
def test_ollama_resposta_invalida(corpo):
    def handler(request):
        return httpx.Response(200, content=corpo)

    with pytest.raises(LLMError, match="formato inesperado"):
        asyncio.run(ollama_client(handler).chat([{"role": "user", "content": "x"}], []))


# ---------- MCPToolbox com o servidor MCP real ----------

# Nunca chegam à API: as variáveis abaixo apontam para uma porta fechada e
# só chamamos ferramentas que falham ou respondem antes de qualquer HTTP.
ENV_ISOLADO = {"API_URL": "http://127.0.0.1:9", "API_EMAIL": "", "API_PASSWORD": ""}


def test_toolbox_descobre_as_ferramentas_do_servidor_real():
    async def descobrir():
        async with MCPToolbox.stdio(env=ENV_ISOLADO) as toolbox:
            return {t.name: t for t in toolbox.tools}

    tools = asyncio.run(descobrir())

    assert set(tools) == {"list_tasks", "create_task", "complete_task",
                          "delete_task", "list_documents", "ask_documents"}
    assert tools["complete_task"].parameters["required"] == ["task_id"]


def test_toolbox_delete_sem_confirmacao_nao_exclui():
    async def chamar():
        async with MCPToolbox.stdio(env=ENV_ISOLADO) as toolbox:
            return await toolbox.call("delete_task", {"task_id": 1})

    resultado = asyncio.run(chamar())

    assert resultado.is_error is False
    assert json.loads(resultado.text)["deleted"] is False


def test_toolbox_erro_da_ferramenta_chega_como_erro():
    async def chamar():
        async with MCPToolbox.stdio(env=ENV_ISOLADO) as toolbox:
            return await toolbox.call("create_task", {"title": "   "})

    resultado = asyncio.run(chamar())

    assert resultado.is_error is True
    assert "título não pode ser vazio" in resultado.text


def test_agente_com_servidor_real_recebe_o_erro_da_ferramenta():
    """Agente -> MCP real -> servidor: a validação do servidor chega ao modelo."""
    async def cenario():
        llm = ScriptedLLM(call("create_task", title="   "), say("O título não pode ser vazio."))
        async with MCPToolbox.stdio(env=ENV_ISOLADO) as toolbox:
            agent = Agent(llm, toolbox)
            resposta = await agent.run("Crie uma tarefa sem título")
        return agent, resposta

    agent, resposta = asyncio.run(cenario())

    assert resposta == "O título não pode ser vazio."
    assert "título não pode ser vazio" in tool_messages(agent)[0]["content"]
    assert tool_messages(agent)[0]["content"].startswith("Erro:")
