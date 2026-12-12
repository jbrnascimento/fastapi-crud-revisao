
import streamlit as st

from frontend.services.api_client import (
    APIClient,
    APIClientError,
)
from frontend.services.chat_service import ChatService


st.set_page_config(
    page_title="Chat com IA",
    page_icon="🤖",
    layout="wide",
)


# Verifica autenticação
if not st.session_state.get("authenticated", False):
    st.warning("Faça login para acessar o Chat com IA.")
    st.stop()


# Inicializa o serviço
api_client = APIClient()
chat_service = ChatService(api_client)

access_token = st.session_state.access_token


# Inicializa o histórico da conversa
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None


st.title("🤖 Chat com IA")
st.write("Converse com a inteligência artificial do sistema.")


# Botão para iniciar uma nova conversa
if st.button("Nova conversa"):
    st.session_state.chat_messages = []
    st.session_state.conversation_id = None
    st.rerun()


st.divider()


# Exibe mensagens anteriores
for message in st.session_state.chat_messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# Campo para enviar uma mensagem
prompt = st.chat_input("Digite sua mensagem...")


if prompt:

    # Exibe e armazena a mensagem do usuário
    st.session_state.chat_messages.append({
        "role": "user",
        "content": prompt,
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    # Prepara a resposta da IA
    with st.chat_message("assistant"):

        response_placeholder = st.empty()
        response_text = ""

        try:

            for event in chat_service.stream_chat(
                access_token=access_token,
                message=prompt,
                conversation_id=st.session_state.conversation_id,
            ):

                event_type = event["event"]

                # Identifica a conversa
                if event_type == "start":
                    conversation_id = event.get("conversation_id")

                    if conversation_id is not None:
                        st.session_state.conversation_id = (
                            conversation_id
                        )

                # Recebe cada parte da resposta
                elif event_type == "token":

                    response_text += event["data"]

                    response_placeholder.markdown(
                        response_text
                    )

                # Trata erros enviados pelo backend
                elif event_type == "error":

                    st.error(
                        f"Erro na IA: {event['data']}"
                    )

                # Finaliza a resposta
                elif event_type == "done":

                    conversation_id = event.get("conversation_id")

                    if conversation_id is not None:
                        st.session_state.conversation_id = (
                            conversation_id
                        )

            if response_text:

                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": response_text,
                })

        except APIClientError as exc:

            st.error(
                f"Erro ao comunicar com a IA: {exc}"
            )
