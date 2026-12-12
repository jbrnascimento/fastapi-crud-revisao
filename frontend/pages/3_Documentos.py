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

# Contador usado para limpar o campo de upload após o envio
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0


st.title("📄 Documentos")
st.write(
    "Envie documentos PDF para utilização nas conversas com a IA."
)

# Mensagem exibida após uma ação que recarrega a página
flash = st.session_state.pop("documents_flash", None)

if flash:
    st.success(flash)


st.divider()


# Envio de documento
st.subheader("Enviar documento PDF")

uploaded_file = st.file_uploader(
    "Selecione um arquivo PDF",
    type=["pdf"],
    help="Tamanho máximo permitido pelo backend: 10 MB.",
    key=f"uploader_{st.session_state.uploader_key}",
)

if uploaded_file is not None:

    st.write(f"**Arquivo selecionado:** {uploaded_file.name}")
    st.write(f"**Tamanho:** {uploaded_file.size / 1024:.2f} KB")

    if st.button("Enviar documento", use_container_width=True):

        if uploaded_file.size == 0:
            st.warning("O arquivo está vazio.")

        elif uploaded_file.size > 10 * 1024 * 1024:
            st.error("O arquivo ultrapassa o limite de 10 MB.")

        else:

            try:

                with st.spinner("Enviando e processando documento..."):

                    document_service.upload_document(
                        access_token=access_token,
                        filename=uploaded_file.name,
                        file_content=uploaded_file.getvalue(),
                    )

                st.session_state.documents_flash = (
                    f"Documento '{uploaded_file.name}' enviado e "
                    "processado com sucesso!"
                )
                st.session_state.uploader_key += 1
                st.rerun()

            except APIClientError as exc:

                st.error(f"Erro ao enviar documento: {exc}")


st.divider()


# Lista de documentos do usuário
st.subheader("Meus documentos")

try:
    documents = document_service.list_documents(access_token)

except APIClientError as exc:
    st.error(f"Erro ao carregar documentos: {exc}")
    documents = []

if not documents:
    st.info("Você ainda não enviou nenhum documento.")

for document in documents:

    col_name, col_date, col_action = st.columns([5, 3, 1])

    col_name.write(f"📄 {document.get('filename', '(sem nome)')}")

    created_at = document.get("created_at")

    if created_at:
        col_date.write(str(created_at)[:16].replace("T", " "))

    if col_action.button(
        "Excluir",
        key=f"delete_{document['id']}",
    ):

        try:

            document_service.delete_document(
                access_token=access_token,
                document_id=document["id"],
            )

            st.session_state.documents_flash = (
                f"Documento '{document.get('filename')}' excluído."
            )
            st.rerun()

        except APIClientError as exc:

            st.error(f"Erro ao excluir documento: {exc}")


st.divider()

st.info(
    "Os documentos enviados podem ser utilizados nas conversas com a IA."
)