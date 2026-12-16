# API de Gerenciamento de Tarefas com Chat e RAG sobre Documentos

![Testes](https://github.com/jbrnascimento/fastapi-crud-revisao/actions/workflows/tests.yml/badge.svg)

API REST desenvolvida em Python com FastAPI, PostgreSQL e SQLAlchemy assíncrono. O projeto implementa gerenciamento de usuários e tarefas, autenticação JWT com Access Token e Refresh Token, processamento de tarefas em segundo plano com Celery e RabbitMQ, e um assistente de Inteligência Artificial local (Ollama) que responde perguntas com base em documentos PDF enviados pelo usuário (RAG).

O projeto utiliza uma arquitetura organizada em camadas, migrações de banco de dados com Alembic e conteinerização com Docker Compose. Inclui um frontend em Streamlit, um servidor MCP, um agente de IA que opera a API por tool calling e testes automatizados executados por integração contínua (GitHub Actions).

## Tecnologias utilizadas

- **Python 3.12**
- **FastAPI** – desenvolvimento da API REST.
- **Uvicorn** – servidor ASGI.
- **PostgreSQL 16 + pgvector** – banco de dados relacional e armazenamento de embeddings.
- **SQLAlchemy 2** – ORM utilizado com suporte a operações assíncronas.
- **asyncpg** – driver assíncrono para PostgreSQL.
- **Alembic** – controle de versões e migrações do banco.
- **Pydantic 2** – validação e serialização de dados.
- **PyJWT** – geração e validação de tokens JWT.
- **pwdlib + Argon2** – proteção de senhas.
- **Celery 5** – processamento de tarefas em segundo plano.
- **RabbitMQ 4** – broker de mensagens.
- **Ollama** – execução local de modelos de linguagem e de embeddings.
- **Llama 3.2 3B** (`llama3.2:3b`) – modelo utilizado no chat com IA.
- **nomic-embed-text** – modelo de embeddings (768 dimensões).
- **pypdf** – extração de texto de arquivos PDF.
- **Server-Sent Events (SSE)** – transmissão incremental das respostas da IA.
- **Docker e Docker Compose** – conteinerização e gerenciamento dos serviços.
- **Streamlit** – interface web (frontend).
- **MCP (Model Context Protocol)** – servidor com o SDK oficial em Python (`mcp`), que expõe a API como ferramentas para clientes compatíveis.
- **Agente de IA** – laço de tool calling com o Ollama (`llama3.2:3b`), que usa o servidor MCP como fonte de ferramentas.
- **pytest e GitHub Actions** – testes automatizados e integração contínua.

## Demonstração

> Para reproduzir, envie o PDF de exemplo `arquivos/manual_teste_rag.pdf` (documento fictício da "Biblioteca Aurora") na página **Documentos** e pergunte, por exemplo: "Por quantos dias um usuário fica suspenso se devolver um livro com três dias de atraso?" (resposta esperada: 6 dias). O arquivo traz outras perguntas de validação na seção 10.

### Chat com IA (RAG sobre os documentos do usuário)

![Chat com IA](docs/img/chat.png)

### Documentos

![Página de documentos](docs/img/documentos.png)

### Documentação da API (Swagger)

![Swagger](docs/img/swagger.png)

## Funcionalidades

### 1. Gerenciamento de usuários

- Cadastro de usuários (rota pública).
- Consulta dos dados do usuário autenticado (`GET /users/me`) e da própria conta.
- Atualização parcial dos dados da própria conta.
- Exclusão da própria conta.
- Validação de e-mail duplicado.

Com exceção do cadastro, as rotas exigem autenticação JWT. Cada usuário só acessa a própria conta, e qualquer outro identificador responde `404`.

### 2. Gerenciamento de tarefas

- Criação de tarefas.
- Listagem das tarefas do usuário autenticado.
- Consulta de tarefa por identificador.
- Atualização parcial de tarefas.
- Exclusão de tarefas.
- Associação das tarefas aos respectivos usuários.

As operações de tarefas exigem autenticação JWT e respeitam o usuário autenticado.

### 3. Autenticação e segurança

- Autenticação por e-mail e senha utilizando formulário OAuth2.
- Geração de Access Token e Refresh Token.
- Armazenamento dos Refresh Tokens como hash no banco de dados.
- Validação de assinatura e expiração dos tokens.
- Renovação dos tokens com rotação do Refresh Token.
- Revogação de tokens anteriores.
- Logout com revogação do Refresh Token.
- Senhas protegidas com Argon2.

As rotas de usuários (exceto o cadastro), tarefas, documentos e conversas exigem autenticação JWT e só atuam sobre os dados do próprio usuário.

### 4. Processamento em segundo plano

Integração entre FastAPI, Celery, RabbitMQ e PostgreSQL.

A aplicação permite enviar tarefas para processamento assíncrono e consultar posteriormente seu estado e resultado.

A função de demonstração implementada realiza uma operação de soma de dois números inteiros.

### 5. Banco de dados

- PostgreSQL com a extensão pgvector.
- SQLAlchemy com operações assíncronas.
- Separação lógica pelo schema `fastapi_crud`.
- Migrações gerenciadas pelo Alembic.
- Índice HNSW para a busca vetorial e índice GIN para a busca textual (Full Text Search em português).

### 6. Chat com Inteligência Artificial

Integração com Ollama para execução local de modelos de linguagem.

- Utilização do modelo `llama3.2:3b`.
- Comunicação assíncrona entre FastAPI e Ollama.
- Transmissão incremental das respostas utilizando Server-Sent Events (SSE).
- Criação e persistência de conversas no PostgreSQL.
- Armazenamento do histórico de mensagens.
- Consulta e exclusão de conversas.
- Tratamento de erros na comunicação com o serviço de IA.
- Respostas baseadas nos documentos do próprio usuário (veja a seção 7).

O histórico das conversas é armazenado nas tabelas `conversations` e `messages`, no PostgreSQL.
As respostas são transmitidas por eventos SSE, permitindo que o cliente receba os trechos gerados pela IA progressivamente.

### 7. Documentos e RAG (Retrieval-Augmented Generation)

O usuário envia documentos PDF e o assistente passa a responder perguntas com base no conteúdo deles.

**Ingestão do documento** (`POST /documents/upload`):

1. Validação do arquivo: extensão `.pdf`, assinatura de PDF e tamanho máximo de 10 MB.
2. Extração do texto página por página.
3. Divisão do texto em chunks, com identificação da seção e da página de origem.
4. Geração de um embedding de 768 dimensões para cada chunk, com o Ollama (`nomic-embed-text`).
5. Gravação do documento e dos chunks no PostgreSQL (tabelas `documents` e `document_chunks`), na mesma transação.

**Consulta** (`POST /ai/chat`):

1. Se a pergunta depende da conversa anterior (por exemplo, "E se eu quiser dividir esse período?"), o modelo identifica isso e o histórico recente é incorporado à consulta.
2. **Busca híbrida** nos documentos do usuário autenticado:
   - busca vetorial por distância de cosseno (pgvector);
   - busca textual com PostgreSQL Full Text Search (`websearch_to_tsquery` em português);
   - combinação dos dois rankings com Reciprocal Rank Fusion (RRF).
3. Os 5 melhores trechos são enviados ao modelo como contexto.
4. O prompt instrui o modelo a responder somente com o que consta nos documentos e a informar quando a informação não foi especificada.
5. A resposta é transmitida por SSE e salva na conversa.

A busca filtra sempre pelo usuário autenticado: um usuário nunca recebe trechos de documentos de outro.

## Arquitetura do projeto

```text
fastapi_crud_revisao/
├── app/
│   ├── core/
│   │   ├── auth.py
│   │   └── security.py
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── conversation_repository.py
│   │   ├── refresh_token_repository.py
│   │   ├── task_repository.py
│   │   └── user_repository.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── ai.py
│   │   ├── auth.py
│   │   ├── celery_tasks.py
│   │   ├── documents.py
│   │   ├── tasks.py
│   │   └── users.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ai_service.py
│   │   ├── chunk_service.py
│   │   ├── conversation_service.py
│   │   ├── document_service.py
│   │   ├── embedding_service.py
│   │   ├── exceptions.py
│   │   ├── ollama_service.py
│   │   ├── pdf_service.py
│   │   ├── task_service.py
│   │   └── user_service.py
│   ├── __init__.py
│   ├── celery_app.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   └── tasks.py
├── agent/
│   ├── __init__.py
│   ├── __main__.py
│   ├── core.py
│   ├── llm.py
│   └── tools.py
├── .github/
│   └── workflows/
│       └── tests.yml
├── .streamlit/
│   └── config.toml
├── arquivos/
│   └── manual_teste_rag.pdf
├── docs/
│   └── img/
│       ├── chat.png
│       ├── documentos.png
│       ├── mcp-ferramentas.png
│       ├── mcp-list-tasks.png
│       └── swagger.png
├── frontend/
│   ├── pages/
│   │   ├── 1_Tarefas.py
│   │   ├── 2_Chat_com_IA.py
│   │   └── 3_Documentos.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── api_client.py
│   │   ├── auth_service.py
│   │   ├── chat_service.py
│   │   ├── document_service.py
│   │   ├── history_service.py
│   │   ├── task_service.py
│   │   └── user_service.py
│   ├── Login.py
│   └── requirements.txt
├── mcp_server/
│   ├── __init__.py
│   └── server.py
├── migrations/
│   ├── versions/
│   │   ├── 26a4fb6118ce_create_tasks_table.py
│   │   ├── 6255ee0c51d1_create_conversations_and_messages.py
│   │   ├── 789ffe10d209_cascade_em_tasks_user_id.py
│   │   ├── 7f9a9fde3797_create_refresh_tokens_table.py
│   │   ├── c4754b85558e_adiciona_tabelas_para_rag.py
│   │   ├── dabc42b5555f_adiciona_indice_gin_para_busca_textual_.py
│   │   ├── eea25d8ed71a_add_password_to_users.py
│   │   └── fd5d6b810c5c_test_schema_detection.py
│   ├── env.py
│   ├── README
│   └── script.py.mako
├── tests/
│   ├── conftest.py
│   ├── test_agent.py
│   ├── test_ai_service.py
│   ├── test_app.py
│   ├── test_auth.py
│   ├── test_chunk_service.py
│   ├── test_conversations.py
│   ├── test_document_service.py
│   ├── test_document_isolation.py
│   ├── test_documents.py
│   ├── test_embedding_service.py
│   ├── test_mcp_server.py
│   ├── test_ollama_service.py
│   ├── test_pdf_service.py
│   ├── test_search_hybrid.py
│   ├── test_security.py
│   └── test_users_authorization.py
├── .dockerignore
├── .env.example
├── .gitattributes
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── LICENSE
├── README.md
├── requirements-dev.txt
├── requirements-mcp.txt
└── requirements.txt
```

### Organização em camadas

- **routers:** recebem as requisições HTTP e encaminham as operações.
- **services:** concentram as regras de negócio.
- **repositories:** executam as operações de acesso aos dados.
- **core:** contém funcionalidades relacionadas à autenticação e segurança.
- **models.py:** define os modelos do banco de dados.
- **schemas.py:** define os schemas de entrada e saída.
- **celery_app.py:** configura o processamento assíncrono.
- **tasks.py:** contém as tarefas executadas pelo Celery.
- **migrations:** contém as migrações do banco de dados.
- **ollama_service.py:** realiza a comunicação com o Ollama e transmite as respostas do modelo.
- **conversation_service.py:** concentra as regras de negócio relacionadas às conversas e mensagens.
- **conversation_repository.py:** realiza as operações de acesso aos dados das conversas e mensagens.
- **ai.py:** disponibiliza os endpoints de chat com Inteligência Artificial e gerenciamento de conversas.
- **documents.py:** disponibiliza os endpoints de upload, listagem e exclusão de documentos PDF.
- **pdf_service.py:** extrai o texto dos PDFs.
- **chunk_service.py:** divide o texto em chunks, identificando seções e páginas.
- **embedding_service.py:** gera os embeddings com o Ollama.
- **document_service.py:** grava documentos e chunks e executa a busca híbrida (vetorial, textual e RRF).
- **ai_service.py:** monta a consulta contextualizada, o contexto e as mensagens do RAG.
- **frontend:** interface em Streamlit que consome a API (login, tarefas, chat e documentos).
- **mcp_server:** servidor MCP que expõe tarefas e documentos como ferramentas. É uma camada separada, que só faz chamadas HTTP autenticadas à API e não importa nada de `app/`.
- **agent:** agente de IA que usa o servidor MCP como fonte de ferramentas. O laço do modelo, a validação dos argumentos e a confirmação de ações destrutivas ficam aqui, separados da API.

## Endpoints

### Usuários

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/users` | Cadastrar usuário (rota pública) |
| GET | `/users/me` | Consultar o usuário autenticado |
| GET | `/users/{user_id}` | Consultar a própria conta |
| PATCH | `/users/{user_id}` | Atualizar a própria conta |
| DELETE | `/users/{user_id}` | Excluir a própria conta |

Com exceção do cadastro, as rotas exigem autenticação JWT e só permitem agir sobre a própria conta. Qualquer outro `user_id` responde `404`.

### Tarefas

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/tasks` | Criar tarefa |
| GET | `/tasks` | Listar tarefas |
| GET | `/tasks/{task_id}` | Consultar tarefa |
| PATCH | `/tasks/{task_id}` | Atualizar tarefa |
| DELETE | `/tasks/{task_id}` | Excluir tarefa |

Todas as rotas de tarefas exigem autenticação JWT.

### Autenticação

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/auth/token` | Login e geração dos tokens |
| POST | `/auth/refresh` | Renovar os tokens |
| POST | `/auth/logout` | Revogar Refresh Token |

### Tarefas em segundo plano

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/background-tasks/somar` | Solicitar execução da soma |
| GET | `/background-tasks/{task_id}` | Consultar execução e resultado |

### Documentos

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/documents/upload` | Enviar um PDF (`multipart/form-data`, campo `file`) e indexá-lo para consulta |
| GET | `/documents` | Listar os documentos do usuário autenticado |
| DELETE | `/documents/{document_id}` | Excluir um documento do usuário e seus chunks (404 se não for dele) |

Todas as rotas exigem autenticação JWT e só enxergam os documentos do próprio usuário. O upload responde `201` com os dados do documento criado.

Erros possíveis:

| Código | Situação |
|---|---|
| 400 | Arquivo sem extensão `.pdf`, sem assinatura de PDF ou PDF ilegível |
| 413 | Arquivo acima de 10 MB |
| 422 | PDF sem texto extraível ou sem chunks gerados |
| 502 | Falha ao gerar os embeddings (Ollama indisponível ou sem o modelo) |

### Inteligência Artificial

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/ai/chat` | Enviar mensagem e receber resposta da IA por SSE |
| GET | `/ai/conversations` | Listar conversas do usuário autenticado |
| GET | `/ai/conversations/{conversation_id}` | Consultar uma conversa e seu histórico |
| GET | `/ai/conversations/{conversation_id}/messages` | Listar mensagens de uma conversa |
| DELETE | `/ai/conversations/{conversation_id}` | Excluir uma conversa |

O corpo de `/ai/chat` contém `message` e, opcionalmente, `conversation_id` para continuar uma conversa existente.

O endpoint `/ai/chat` utiliza Server-Sent Events (SSE) para transmitir a resposta progressivamente.

Os eventos utilizados são:

- `token`: contém um trecho da resposta gerada pela IA.
- `error`: informa uma falha durante a geração da resposta.
- `done`: indica a conclusão bem-sucedida da resposta.

### Outros

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/` | Mensagem de funcionamento |
| GET | `/health` | Verificação de saúde da API |

## Execução com Docker Compose

### Pré-requisitos

- Docker Desktop.
- Docker Compose.
- Git.

### 1. Clonar o repositório

```bash
git clone https://github.com/jbrnascimento/fastapi-crud-revisao.git
cd fastapi-crud-revisao
```

### 2. Configurar as variáveis de ambiente

Copie o modelo `.env.example` para `.env.docker`:

```bash
cp .env.example .env.docker
```

No PowerShell:

```powershell
Copy-Item .env.example .env.docker
```

Edite o `.env.docker` e troque todos os valores marcados como `troque`. O arquivo define:

- PostgreSQL (banco, usuário e senha) e a URL de conexão.
- Chave secreta JWT, algoritmo e tempos de expiração dos tokens.
- Credenciais do RabbitMQ, URL do broker e backend de resultados do Celery.
- Opcionalmente, a URL do Ollama e os nomes dos modelos (`OLLAMA_BASE_URL`, `OLLAMA_MODEL` e `OLLAMA_EMBEDDING_MODEL`). Os valores padrão são `http://ollama:11434`, `llama3.2:3b` e `nomic-embed-text`.

Gere uma chave secreta JWT com:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Utilize credenciais próprias e fortes. Não compartilhe o `.env.docker` nem o envie ao GitHub: ele está protegido pelo `.gitignore`.

### 3. Construir as imagens

```bash
docker compose --env-file .env.docker build
```

### 4. Iniciar os serviços

```bash
docker compose --env-file .env.docker up -d
```

O Docker Compose inicia os seguintes serviços:

- API FastAPI.
- PostgreSQL com pgvector.
- RabbitMQ.
- Worker Celery.
- Ollama (serviço de Inteligência Artificial).

A API executa as migrações do Alembic antes de iniciar o servidor.

### 5. Baixar os modelos de Inteligência Artificial

Após iniciar os containers, execute:

```bash
docker exec -it fastapi_crud_ollama ollama pull llama3.2:3b
docker exec -it fastapi_crud_ollama ollama pull nomic-embed-text
```

O primeiro modelo gera as respostas do chat e o segundo gera os embeddings usados no upload de documentos e na busca. Sem o `nomic-embed-text`, o upload de PDF retorna erro 502.

Os modelos ficam armazenados no volume persistente `ollama_data`, não sendo necessário baixá-los novamente quando o container for recriado. O primeiro download exige conexão com a internet.

O `docker-compose.yml` define `OLLAMA_KEEP_ALIVE=30m` para o Ollama manter os modelos carregados por 30 minutos. Sem isso, o modelo é descarregado depois de poucos minutos parado, e a pergunta seguinte demora mais de 1 minuto para começar a responder.

### 6. Verificar os serviços

```bash
docker compose --env-file .env.docker ps
```

Consultar os logs da API:

```bash
docker compose --env-file .env.docker logs -f api
```

Para consultar o worker:

```bash
docker compose --env-file .env.docker logs -f worker
```

Para verificar os modelos instalados no Ollama:

```bash
docker exec -it fastapi_crud_ollama ollama list
```

### 7. Acessar a documentação

Com os serviços em execução:

- API: http://localhost:8001
- Swagger UI: http://localhost:8001/docs
- ReDoc: http://localhost:8001/redoc
- Health check: http://localhost:8001/health
- Ollama (usado pelo agente): http://localhost:11435

## Como testar o RAG pelo Swagger

1. No Swagger UI, cadastre um usuário em `POST /users` (campos `name`, `email` e `password`).
2. Clique em **Authorize** e faça login com o e-mail e a senha.
3. Em `POST /documents/upload`, envie o arquivo de exemplo `arquivos/manual_teste_rag.pdf`.
4. Envie uma pergunta sobre o conteúdo do documento para `/ai/chat`. Como a resposta é transmitida por SSE, o Swagger UI não a exibe de forma incremental. Use o `curl` (no PowerShell, `curl.exe`):

```bash
curl -N -X POST http://localhost:8001/ai/chat \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"message": "Sua pergunta sobre o documento"}'
```

O `<ACCESS_TOKEN>` é o valor de `access_token` retornado por `POST /auth/token`.

## Frontend (Streamlit)

O frontend consome a API e oferece login, cadastro, gerenciamento de tarefas, chat com IA (streaming) e upload de documentos.

```bash
# 1. Suba a API e os serviços (PostgreSQL, Ollama, RabbitMQ e worker)
docker compose up -d --build

# 2. Com a .venv ativa, instale as dependências do frontend
pip install -r frontend/requirements.txt

# 3. Suba o frontend
python -m streamlit run frontend/Login.py
```

- API: `http://localhost:8001` (documentação em `http://localhost:8001/docs`)
- Frontend: `http://localhost:8501`

Por padrão o frontend chama `http://localhost:8001`. Para apontar para outro endereço, defina a variável de ambiente `API_URL` antes de iniciar:

```powershell
$env:API_URL = "http://localhost:8001"
python -m streamlit run frontend/Login.py
```

Após o login, as páginas ficam no menu lateral: **Tarefas**, **Chat com IA** e **Documentos**.

## Servidor MCP

O diretório `mcp_server/` contém um servidor [MCP](https://modelcontextprotocol.io) (Model Context Protocol) que expõe a API como ferramentas. Qualquer cliente MCP compatível pode, por meio dele, consultar e operar as tarefas, listar os documentos do usuário e fazer perguntas sobre eles (RAG).

O servidor é uma camada separada da API: ele faz login com JWT (`POST /auth/token`), guarda o token em memória e chama os mesmos endpoints REST que o frontend usa. Por isso as regras de autorização da API continuam valendo: cada usuário só enxerga os próprios dados.

### Ferramentas

| Ferramenta | Descrição |
|---|---|
| `list_tasks` | Lista as tarefas do usuário autenticado |
| `create_task` | Cria uma tarefa (título obrigatório, até 200 caracteres; descrição opcional) |
| `complete_task` | Marca uma tarefa como concluída |
| `delete_task` | Remove uma tarefa. Só executa com `confirm=True`, depois da confirmação explícita do usuário |
| `list_documents` | Lista os documentos PDF enviados pelo usuário |
| `ask_documents` | Responde a uma pergunta com base nos documentos do usuário (RAG). Chama `POST /ai/chat`, lê a resposta em streaming (SSE) e devolve o texto completo |

### Configuração

Tudo é definido por variáveis de ambiente, nunca no código:

| Variável | Descrição | Padrão |
|---|---|---|
| `API_EMAIL` | E-mail do usuário da API (obrigatória) | – |
| `API_PASSWORD` | Senha do usuário da API (obrigatória) | – |
| `API_URL` | Endereço da API | `http://localhost:8001` |
| `API_CHAT_TIMEOUT` | Tempo máximo de espera, em segundos, pela resposta do chat | `180` |

Use um usuário de teste, não a sua conta pessoal. As rotas e o nome do campo de conclusão também podem ser ajustados por variáveis (`API_LOGIN_PATH`, `API_TASKS_PATH`, `API_DOCUMENTS_PATH`, `API_CHAT_PATH` e `API_COMPLETED_FIELD`), mas os padrões já correspondem a esta API.

### Como executar e testar

Com a API no ar e a `.venv` ativa:

```powershell
pip install -r requirements-mcp.txt
npx @modelcontextprotocol/inspector -e API_EMAIL=usuario@exemplo.com -e API_PASSWORD=sua_senha python mcp_server/server.py
```

O MCP Inspector abre no navegador. Clique em **Connect**, vá na aba **Tools** e execute as ferramentas manualmente. O `npx` exige o Node.js instalado.

![Ferramentas do servidor MCP no Inspector](docs/img/mcp-ferramentas.png)

![Execução da ferramenta list_tasks](docs/img/mcp-list-tasks.png)

### Comportamento

- Se o token expirar (401), o servidor faz login de novo e repete a chamada uma vez, sem entrar em loop.
- Recursos de outro usuário respondem `404` na API, e o servidor devolve uma mensagem clara.
- As entradas são validadas antes de chamar a API (por exemplo, título vazio ou acima de 200 caracteres).
- A exclusão de tarefas exige confirmação explícita.
- Em `ask_documents`, os eventos `token` do SSE são reunidos numa resposta única. Um evento `error`, ou uma resposta que termina sem o evento `done`, vira erro para o cliente.
- Cada pergunta feita por `ask_documents` cria uma conversa nova no histórico do usuário, como qualquer mensagem enviada ao `/ai/chat`. Como o modelo roda localmente, a resposta pode demorar.

## Agente de IA

O pacote `agent/` é um agente de conversa no terminal que opera a API por meio das ferramentas do servidor MCP. O usuário escreve em linguagem natural ("conclua a tarefa Revisar o README") e o modelo decide quais ferramentas chamar.

O agente é um cliente do servidor MCP da seção anterior: ele inicia `mcp_server/server.py`, descobre as ferramentas na hora e as entrega ao modelo (`llama3.2:3b`, pelo Ollama). Assim nenhuma regra da API é duplicada, e as mesmas ferramentas servem a qualquer outro cliente MCP.

### Como funciona

1. A pergunta do usuário vai ao modelo junto com a lista de ferramentas, com os schemas simplificados, o que ajuda modelos pequenos.
2. Se o modelo pedir uma ferramenta, o agente valida os argumentos, executa a chamada pelo MCP e devolve o resultado ao modelo.
3. O laço se repete até o modelo responder em texto ou até o limite de passos.

Salvaguardas:

- **Validação dos argumentos.** Ferramentas inexistentes, argumentos desconhecidos, campos obrigatórios ausentes e tipos errados voltam ao modelo como erro, sem chamar a ferramenta. Conversões óbvias, como `"5"` no lugar de `5`, são feitas pelo agente.
- **Confirmação do usuário.** O modelo não enxerga o parâmetro `confirm` de `delete_task`. Antes de excluir, o terminal pergunta `[s/N]`, e só uma resposta afirmativa executa a ferramenta. Sem confirmação, a ação é recusada.
- **Limites.** No máximo 5 passos por pergunta (configurável), resultados longos são cortados e o histórico é aparado para caber no contexto do modelo.
- **Interface `LLMClient`.** O agente só conhece essa interface. Hoje existe uma implementação (Ollama), e outro provedor pode ser acrescentado sem mexer no laço.

### Como executar

Com a API e o Ollama no ar (`docker compose --env-file .env.docker up -d`), os modelos baixados e a `.venv` ativa:

```powershell
$env:API_EMAIL = "usuario@exemplo.com"
$env:API_PASSWORD = "sua_senha"
python -m agent
```

Digite `sair` para encerrar. O agente usa as variáveis abaixo:

| Variável | Descrição | Padrão |
|---|---|---|
| `API_EMAIL` / `API_PASSWORD` | Usuário da API (obrigatórias; repassadas ao servidor MCP) | – |
| `API_URL` | Endereço da API | `http://localhost:8001` |
| `OLLAMA_URL` | Endereço do Ollama | `http://localhost:11435` |
| `AGENT_MODEL` | Modelo usado pelo agente | `llama3.2:3b` |
| `AGENT_MAX_STEPS` | Limite de passos por pergunta | `5` |
| `AGENT_EXCLUDE_TOOLS` | Ferramentas a esconder do modelo, separadas por vírgula (por exemplo, `ask_documents`) | – |
| `AGENT_DEBUG` | Com `1`, mostra os logs do servidor MCP | – |

O `docker-compose.yml` publica o Ollama em `127.0.0.1:11435`, e não na porta padrão 11434, que costuma estar ocupada quando o Ollama também está instalado no Windows.

### Exemplo

```text
Você: Crie uma tarefa chamada Revisar o README
  [ferramenta] create_task({"title": "Revisar o README"})
  [resultado]  { "title": "Revisar o README", "description": null, "done": false, "id": 10, "user_id": 1 }

Assistente: Você criou uma nova tarefa chamada "Revisar o README".

Você: Exclua a tarefa Revisar o README
  Confirma executar delete_task com {"task_id": 10}? [s/N] s
  [ferramenta] delete_task({"task_id": 10, "confirm": true})
  [resultado]  { "deleted": true, "task_id": 10 }

Assistente: A tarefa "Revisar o README" foi excluída.

Você: Por quantos dias fica suspenso quem devolve um livro com três dias de atraso?
  [ferramenta] ask_documents({"question": "..."})
  [resultado]  { "answer": "Um usuário fica suspenso por 6 dias se devolver um livro com 3 dias de atraso." }

Assistente: Um usuário fica suspenso por 6 dias se devolver um livro com 3 dias de atraso.
```

A última pergunta usa o RAG (seção 7) pela ferramenta `ask_documents`, e por isso é a mais lenta: o modelo é chamado para decidir a ferramenta e, de novo, dentro da API, para responder com base no PDF.

## Testes

O projeto possui testes automatizados com pytest (atualmente 252 testes).

Eles abrangem as funcionalidades da API, autenticação, segurança, comunicação com o Ollama, transmissão SSE, upload e processamento de PDF, chunking, embeddings e a busca híbrida (ramo vetorial, ramo textual, combinação RRF e isolamento entre usuários) e as ferramentas do servidor MCP (autenticação, renovação do token, validação das entradas, confirmação antes de excluir e leitura da resposta em SSE) e o agente de IA (laço de ferramentas, validação dos argumentos do modelo, confirmação antes de excluir e falhas do Ollama).

Para executar os testes no ambiente Python local:

```bash
python -m pytest -v
```

Use `python -m pytest` em vez de `pytest`, para que o pacote `app` seja importado corretamente.

A cada push, os testes também rodam no GitHub Actions (`.github/workflows/tests.yml`). As dependências de teste ficam em `requirements-dev.txt`.

Os testes usam um PostgreSQL com a extensão pgvector e o banco `Treinamento_test`, no mesmo servidor indicado pela variável `DATABASE_URL`. As tabelas são criadas e removidas pela própria suíte. As chamadas ao Ollama são substituídas por mocks.

Os testes do servidor MCP (`tests/test_mcp_server.py`) simulam a API com `httpx.MockTransport` e não dependem de banco, Docker nem rede.

Os testes do agente (`tests/test_agent.py`) usam um modelo falso e não precisam do Ollama. Os que verificam a descoberta das ferramentas iniciam o servidor MCP real como subprocesso, sem acessar a API.

## Limitações conhecidas

- **Busca textual com poucos resultados.** A busca textual exige que todos os termos da pergunta estejam presentes no trecho. Em uma avaliação manual com 8 perguntas sobre um único documento de exemplo (66 chunks), ela retornou vazio em 6 delas. Nessa avaliação, o trecho esperado ficou em primeiro lugar no resultado final em todas as 8 perguntas, porque a busca vetorial o localizou. Não é um benchmark: foram poucas perguntas, de um único documento.
- **Perguntas complementares.** Nelas, o histórico é concatenado à consulta, o que torna a busca textual ainda mais restritiva. Quem sustenta a recuperação é a busca vetorial.
- **Contexto com ruído.** A busca sempre devolve os 5 trechos mais próximos, mesmo quando só alguns são relevantes. O prompt instrui o modelo a usar somente o que está nos documentos.
- **Modelo pequeno.** O `llama3.2:3b` roda localmente, mas é limitado em perguntas que exigem raciocínio sobre vários trechos.
- **Upload síncrono.** A extração, o chunking e os embeddings (gerados um chunk por vez) ocorrem dentro da própria requisição, sem fila. Arquivos grandes demoram mais, e o limite é de 10 MB.
- **Somente PDFs com texto.** PDFs escaneados (apenas imagem) não são suportados, pois não há OCR.
- **Documentos duplicados.** O upload não verifica se o mesmo arquivo já foi enviado.
- **Agente com modelo pequeno.** O `llama3.2:3b` roda sem GPU e comete erros que um modelo maior evitaria. Em um teste, ele reescreveu a pergunta do usuário com erros de grafia ao chamar `ask_documents` (a busca vetorial ainda encontrou o trecho certo) e, depois de criar ou concluir uma tarefa, mostrou a lista de tarefas a partir do histórico da conversa, sem consultar a API de novo. A validação dos argumentos e a confirmação antes de excluir existem porque não dá para confiar no modelo nesses pontos.
- **Modelo descarregado.** Com `OLLAMA_KEEP_ALIVE=30m`, o Ollama descarrega os modelos depois de 30 minutos sem uso, e a pergunta seguinte leva mais de 1 minuto. Com o modelo carregado, uma pergunta ao `/ai/chat` levou cerca de 16 s na máquina de desenvolvimento (16 GB de RAM, sem GPU).

## Considerações sobre segurança

- Credenciais e chaves secretas devem ser fornecidas por variáveis de ambiente. O `.env.example` contém apenas valores fictícios.
- Arquivos `.env` e `.env.*` estão protegidos pelo `.gitignore`, com exceção do `.env.example`.
- Senhas são armazenadas utilizando hash Argon2.
- Refresh Tokens são armazenados como hash.
- Operações sobre tarefas são vinculadas ao usuário autenticado.
- As rotas de usuários (exceto o cadastro) exigem autenticação, e cada usuário só acessa a própria conta.
- As conversas, mensagens e documentos são associados aos respectivos usuários, e a busca nos documentos filtra pelo usuário autenticado.
- O upload aceita apenas PDFs de até 10 MB.

## Próximos passos

- Melhorias na busca textual e na avaliação da qualidade da recuperação.
- Processamento assíncrono do upload de documentos (fila Celery).
- Detecção de documentos duplicados e OCR para PDFs escaneados.
- Segunda implementação do `LLMClient` (uma API paga) e comparação com o modelo local.
- Respostas do agente em streaming.

## Licença

Distribuído sob a licença MIT. Veja o arquivo [LICENSE](LICENSE).

## Objetivo do projeto

Projeto desenvolvido para consolidar e demonstrar conhecimentos em desenvolvimento de APIs REST com Python, arquitetura em camadas, programação assíncrona, persistência de dados, autenticação, processamento distribuído de tarefas e integração com Inteligência Artificial executada localmente, incluindo recuperação de informação em documentos (RAG) com busca híbrida, e um servidor MCP e um agente de IA que operam a API por tool calling.