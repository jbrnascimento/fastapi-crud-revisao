
import streamlit as st

from frontend.services.api_client import (
    APIClient,
    APIClientError,
)
from frontend.services.document_service import DocumentService


st.set_page_config(
    page_title="Documentos",
    page_icon="📄",
    layout="wide",
)


# Verifica autenticação
if not st.session_state.get("authenticated", False):
    st.warning("Faça login para acessar os documentos.")
    st.stop()


# Inicializa o serviço
api_client = APIClient()
document_service = DocumentService(api_client)

access_token = st.session_state.access_token


st.title("📄 Documentos")
st.write(
    "Envie documentos PDF para utilização nas conversas com a IA."
)


st.divider()


# Seleção do arquivo
st.subheader("Enviar documento PDF")

uploaded_file = st.file_uploader(
    "Selecione um arquivo PDF",
    type=["pdf"],
    help="Tamanho máximo permitido pelo backend: 10 MB.",
)


if uploaded_file is not None:

    st.write(f"**Arquivo selecionado:** {uploaded_file.name}")

    st.write(
        f"**Tamanho:** {uploaded_file.size / 1024:.2f} KB"
    )

    if st.button(
        "Enviar documento",
        use_container_width=True,
    ):

        if uploaded_file.size == 0:
            st.warning("O arquivo está vazio.")

        elif uploaded_file.size > 10 * 1024 * 1024:
            st.error("O arquivo ultrapassa o limite de 10 MB.")

        else:

            try:

                with st.spinner(
                    "Enviando e processando documento..."
                ):

                    result = document_service.upload_document(
                        access_token=access_token,
                        filename=uploaded_file.name,
                        file_content=uploaded_file.getvalue(),
                    )

                st.success(
                    "Documento enviado e processado com sucesso!"
                )

                st.json(result)

            except APIClientError as exc:

                st.error(
                    f"Erro ao enviar documento: {exc}"
                )


st.divider()


st.info(
    "Após o processamento, o conteúdo do documento poderá "
    "ser utilizado nas conversas com a IA."
)
