
import streamlit as st

from frontend.services.api_client import (
    APIClient,
    APIClientError,
)
from frontend.services.user_service import UserService


def show_register():

    st.title("Cadastro de usuário")

    api_client = APIClient()
    user_service = UserService(api_client)

    with st.form("register_form"):

        name = st.text_input("Nome")

        email = st.text_input("E-mail")

        password = st.text_input(
            "Senha",
            type="password",
        )

        confirm_password = st.text_input(
            "Confirme a senha",
            type="password",
        )

        submitted = st.form_submit_button(
            "Cadastrar",
            use_container_width=True,
        )

        if submitted:

            if not all([
                name.strip(),
                email.strip(),
                password,
                confirm_password,
            ]):
                st.warning(
                    "Preencha todos os campos."
                )
                return

            if password != confirm_password:
                st.error(
                    "As senhas não são iguais."
                )
                return

            if len(password) < 8 or len(password) > 128:
                st.error(
                    "A senha deve ter entre 8 e 128 caracteres."
                )
                return

            try:
                user = user_service.create_user(
                    name=name,
                    email=email,
                    password=password,
                )

                st.success(
                    f"Usuário {user['name']} cadastrado com sucesso!"
                )

            except APIClientError as exc:
                if exc.args:
                    st.error(str(exc))
                else:
                    st.error(
                        "Não foi possível realizar o cadastro."
                    )
