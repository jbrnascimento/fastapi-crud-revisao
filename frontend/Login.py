
import streamlit as st

from frontend.services.api_client import (
    APIClient,
    APIClientError,
)
from frontend.services.auth_service import AuthService
from frontend.components.register import show_register


# Configuração da página
st.set_page_config(
    page_title="Sistema de Gestão",
    page_icon="🤖",
    layout="wide",
)


# Inicialização da sessão
if "access_token" not in st.session_state:
    st.session_state.access_token = None

if "refresh_token" not in st.session_state:
    st.session_state.refresh_token = None

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False


# Instancia os serviços
api_client = APIClient()
auth_service = AuthService(api_client)


def show_login():

    st.title("Sistema de Gestão")
    st.subheader("Acesso ao sistema")

    with st.form("login_form"):

        email = st.text_input("E-mail")

        password = st.text_input(
            "Senha",
            type="password",
        )

        submitted = st.form_submit_button(
            "Entrar",
            use_container_width=True,
        )

        if submitted:

            if not email or not password:
                st.warning(
                    "Informe o e-mail e a senha."
                )
                return

            try:
                tokens = auth_service.login(
                    email=email,
                    password=password,
                )

                st.session_state.access_token = (
                    tokens["access_token"]
                )

                st.session_state.refresh_token = (
                    tokens["refresh_token"]
                )

                st.session_state.authenticated = True

                st.success("Login realizado com sucesso.")

                st.rerun()

            except APIClientError:
                st.error(
                    "Não foi possível autenticar. "
                    "Verifique suas credenciais e a disponibilidade da API."
                )

            except (KeyError, ValueError):
                st.error(
                    "A API retornou uma resposta de autenticação inválida."
                )


def main():

    if not st.session_state.authenticated:

        page = st.radio(
            "Acesso",
            ["Entrar", "Criar conta"],
            horizontal=True,
        )

        if page == "Entrar":
            show_login()
        else:
            show_register()

        return

    st.title("Sistema de Gestão")

    st.success("Usuário autenticado.")

    st.write(
        "Utilize o menu lateral para acessar as funcionalidades."
    )

    if st.sidebar.button("Sair"):

        try:
            auth_service.logout(
                refresh_token=st.session_state.refresh_token,
                access_token=st.session_state.access_token,
            )

        except APIClientError:
            st.warning(
                "Não foi possível revogar a sessão no servidor."
            )

        finally:
            st.session_state.access_token = None
            st.session_state.refresh_token = None
            st.session_state.authenticated = False

            st.rerun()


if __name__ == "__main__":
    main()
