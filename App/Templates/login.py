from pathlib import Path

import streamlit as st

from App.Services.auth import AuthService


database_path = Path(__file__).resolve().parents[1] / "Database" / "quallimetrics.db"
auth = AuthService(database_path)
usuario = st.session_state.get("usuario")


@st.dialog("Cadastro de usuário", width="large")
def dialogo_cadastro_usuario():
    st.caption("Cadastre usuários de prioridade 1 ou 2.")
    with st.form("login_new_user_form"):
        coluna_usuario, coluna_senha, coluna_prioridade = st.columns([1, 1, 1.2])
        with coluna_usuario:
            username = st.text_input("Usuário", key="login_new_username")
        with coluna_senha:
            password = st.text_input(
                "Senha (mínimo 8 caracteres)",
                type="password",
                key="login_new_password",
            )
        with coluna_prioridade:
            prioridade = st.selectbox(
                "Prioridade",
                options=[1, 2],
                format_func=lambda valor: (
                    "1 — entrada de dados"
                    if valor == 1
                    else "2 — entrada e configuração"
                ),
                key="login_new_priority",
            )
        cadastrar = st.form_submit_button("Cadastrar usuário")
    if cadastrar:
        try:
            auth.create_user(username, password, prioridade)
            st.success("Usuário cadastrado.")
            st.rerun()
        except ValueError as error:
            st.error(str(error))

    st.markdown("**Usuários cadastrados**")
    for cadastrado in auth.list_users():
        prioridade_texto = (
            "prioridade 1 — entrada"
            if cadastrado["user_type"] == 1
            else "prioridade 2 — entrada e configuração"
        )
        st.caption(f"{cadastrado['username']} · {prioridade_texto}")

st.title("Acesso ao QualliMetrics")

if usuario:
    st.success(
        f"Você está conectado como {usuario['username']} "
        f"(prioridade {usuario['user_type']})."
    )
    if usuario["user_type"] == 2:
        coluna_sair, coluna_cadastrar = st.columns(2)
        with coluna_sair:
            sair = st.button("Sair da conta", key="login_page_logout", width="stretch")
        with coluna_cadastrar:
            cadastrar = st.button(
                "Cadastrar usuário",
                key="login_page_open_user_registration",
                icon=":material/person_add:",
                width="stretch",
            )
        if sair:
            st.session_state.pop("usuario", None)
            st.rerun()
        if cadastrar:
            dialogo_cadastro_usuario()
    elif st.button("Sair da conta", key="login_page_logout"):
        st.session_state.pop("usuario", None)
        st.rerun()
elif auth.count_users() == 0:
    st.caption("Crie a primeira conta administradora para configurar o acesso ao sistema.")
    with st.container(border=True):
        with st.form("login_first_admin_form"):
            username = st.text_input("Usuário", key="login_admin_username")
            password = st.text_input(
                "Senha (mínimo 8 caracteres)",
                type="password",
                key="login_admin_password",
            )
            confirmar = st.text_input(
                "Confirme a senha",
                type="password",
                key="login_admin_confirm_password",
            )
            criar = st.form_submit_button("Criar administrador")
        if criar:
            if password != confirmar:
                st.error("As senhas não coincidem.")
            else:
                try:
                    st.session_state.usuario = auth.create_user(username, password, 2)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
else:
    st.caption("Entre para habilitar a entrada de dados ou a configuração do sistema.")
    with st.container(border=True):
        with st.form("login_form"):
            username = st.text_input("Usuário", key="login_username")
            password = st.text_input("Senha", type="password", key="login_password")
            entrar = st.form_submit_button("Entrar")
        if entrar:
            usuario = auth.authenticate(username, password)
            if usuario:
                st.session_state.usuario = usuario
                st.rerun()
            else:
                st.error("Usuário ou senha inválidos.")
