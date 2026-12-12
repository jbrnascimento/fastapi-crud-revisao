
import streamlit as st

from frontend.services.api_client import (
    APIClient,
    APIClientError,
)
from frontend.services.task_service import TaskService


st.set_page_config(
    page_title="Minhas Tarefas",
    page_icon="📋",
    layout="wide",
)


# Verifica a autenticação
if not st.session_state.get("authenticated", False):
    st.warning("Faça login para acessar suas tarefas.")
    st.stop()


# Inicializa o serviço
api_client = APIClient()
task_service = TaskService(api_client)

access_token = st.session_state.access_token


st.title("📋 Minhas Tarefas")
st.write("Gerencie suas tarefas pessoais.")


# --------------------------------------------------
# Criação de tarefas
# --------------------------------------------------

st.subheader("Nova tarefa")

with st.form("create_task_form"):

    title = st.text_input("Título")

    description = st.text_area("Descrição")

    submitted = st.form_submit_button(
        "Adicionar tarefa",
        use_container_width=True,
    )

    if submitted:

        if not title.strip():
            st.warning("Informe o título da tarefa.")

        else:
            try:
                task_service.create_task(
                    access_token=access_token,
                    title=title,
                    description=description or None,
                )

                st.success("Tarefa criada com sucesso.")
                
            except APIClientError as exc:
                st.error(f"Erro ao criar tarefa: {exc}")


st.divider()


# --------------------------------------------------
# Listagem de tarefas
# --------------------------------------------------

st.subheader("Minhas tarefas")

try:

    tasks = task_service.list_tasks(
        access_token=access_token,
    )

    if not tasks:
        st.info("Você ainda não possui tarefas cadastradas.")

    for task in tasks:

        task_id = task["id"]

        status = (
            "Concluída"
            if task["done"]
            else "Pendente"
        )

        with st.expander(
            f"{task['title']} — {status}"
        ):

            with st.form(f"edit_task_{task_id}"):

                edited_title = st.text_input(
                    "Título",
                    value=task["title"],
                    key=f"title_{task_id}",
                )

                edited_description = st.text_area(
                    "Descrição",
                    value=task["description"] or "",
                    key=f"description_{task_id}",
                )

                edited_done = st.checkbox(
                    "Tarefa concluída",
                    value=task["done"],
                    key=f"done_{task_id}",
                )

                updated = st.form_submit_button(
                    "Salvar alterações",
                    use_container_width=True,
                )

                if updated:

                    if not edited_title.strip():
                        st.warning(
                            "O título não pode ficar vazio."
                        )

                    else:
                        try:
                            task_service.update_task(
                                access_token=access_token,
                                task_id=task_id,
                                data={
                                    "title": edited_title,
                                    "description": (
                                        edited_description or None
                                    ),
                                    "done": edited_done,
                                },
                            )

                            st.success(
                                "Tarefa atualizada com sucesso."
                            )

                            st.rerun()

                        except APIClientError as exc:
                            st.error(
                                f"Erro ao atualizar tarefa: {exc}"
                            )

            if st.button(
                "Excluir tarefa",
                key=f"delete_{task_id}",
            ):

                try:
                    task_service.delete_task(
                        access_token=access_token,
                        task_id=task_id,
                    )

                    st.success(
                        "Tarefa excluída com sucesso."
                    )

                    st.rerun()

                except APIClientError as exc:
                    st.error(
                        f"Erro ao excluir tarefa: {exc}"
                    )

except APIClientError as exc:
    st.error(f"Não foi possível carregar as tarefas: {exc}")
