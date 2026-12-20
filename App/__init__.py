import streamlit as st
from pathlib import Path

from App.Services.auth import AuthService


class Main:
    def __init__(self):
        st.set_page_config(
            page_title="QualliMetrics",
            page_icon=":material/analytics:",
            layout="wide",
        )

        database_path = Path(__file__).resolve().parent / "Database" / "quallimetrics.db"
        self.auth = AuthService(database_path)
        usuario = st.session_state.get("usuario")
        prioridade = usuario["user_type"] if usuario else 0

        login = st.Page(
            "App/Templates/login.py",
            title="Entrar",
            icon=":material/login:",
            url_path="login",
        )

        produtividade = st.Page(
            "App/Templates/produtividade.py",
            title="Produtividade",
            icon=":material/monitoring:",
            url_path="produtividade",
            help="Acompanhar indicadores e comparativos de produtividade.",
        )
        qualidade = st.Page(
            "App/Templates/qualidade.py",
            title="Qualidade",
            icon=":material/science:",
            url_path="qualidade",
            help="Acompanhar indicadores e análises de qualidade.",
        )
        refugo = st.Page(
            "App/Templates/refugo.py",
            title="Refugo",
            icon=":material/recycling:",
            url_path="refugo",
            help="Acompanhar perdas e indicadores de refugo.",
        )
        capacidade = st.Page(
            "App/Templates/capacidade.py",
            title="Capacidade",
            icon=":material/speed:",
            url_path="capacidade",
            help="Acompanhar capacidade produtiva das máquinas.",
        )
        estatistica = st.Page(
            "App/Templates/estatistica.py",
            title="Estatística",
            icon=":material/query_stats:",
            url_path="estatistica",
            help="Acessar estatísticas gerais da operação.",
        )
        paradas = st.Page(
            "App/Templates/paradas.py",
            title="Paradas",
            icon=":material/pause_circle:",
            url_path="paradas",
            help="Acompanhar paradas e tempos de indisponibilidade das máquinas.",
        )

        modulos = [produtividade, qualidade, refugo, capacidade, estatistica, paradas]

        paginas = {"": modulos}
        paginas_internas = [login, *modulos]

        if prioridade >= 2:
            configuracao = st.Page(
                "App/Templates/configuracao.py",
                title="Configuração",
                icon=":material/settings:",
                url_path="configuracao",
                help="Gerenciar configurações da aplicação.",
            )
            entrada = st.Page(
                "App/Templates/entrada.py",
                title="Entrada",
                icon=":material/input:",
                url_path="entrada",
                help="Informar dados operacionais no sistema.",
            )
            paginas["Sistema"] = [configuracao, entrada]
            paginas_internas.extend([configuracao, entrada])
        elif prioridade == 1:
            entrada = st.Page(
                "App/Templates/entrada.py",
                title="Entrada",
                icon=":material/input:",
                url_path="entrada",
                help="Informar dados operacionais no sistema.",
            )
            paginas["Sistema"] = [entrada]
            paginas_internas.append(entrada)

        self.pages = st.navigation(paginas_internas, position="hidden")

        with st.sidebar:
            st.page_link(
                login,
                label="QualliMetrics",
                icon=":material/analytics:",
            )
            st.divider()
            if usuario:
                st.caption(f"Conectado: {usuario['username']} · prioridade {prioridade}")
                if st.button("Sair", key="auth_logout", width="stretch"):
                    st.session_state.pop("usuario", None)
                    st.rerun()
            else:
                st.caption("Modo consulta")

            st.markdown("**Navegação**")
            for pagina, titulo, icone in (
                (produtividade, "Produtividade", ":material/monitoring:"),
                (qualidade, "Qualidade", ":material/science:"),
                (refugo, "Refugo", ":material/recycling:"),
                (capacidade, "Capacidade", ":material/speed:"),
                (estatistica, "Estatística", ":material/query_stats:"),
                (paradas, "Paradas", ":material/pause_circle:"),
            ):
                st.page_link(pagina, label=titulo, icon=icone)
            if prioridade >= 1:
                st.markdown("**Sistema**")
                st.page_link(entrada, label="Entrada", icon=":material/input:")
                if prioridade >= 2:
                    st.page_link(
                        configuracao,
                        label="Configuração",
                        icon=":material/settings:",
                    )

    def run(self):
        self.verificar_fechamento_mensal()
        self.pages.run()

    @st.fragment(run_every="5m")
    def verificar_fechamento_mensal(self):
        from App.Services.monthly_report import fechar_meses_pendentes

        database_path = Path(__file__).resolve().parent / "Database" / "quallimetrics.db"
        try:
            fechamentos = fechar_meses_pendentes(
                database_path,
                Path(__file__).resolve().parent,
            )
            if fechamentos:
                st.success(
                    "Relatórios mensais arquivados: "
                    + ", ".join(fechamento["mes"] for fechamento in fechamentos)
                )
        except Exception as error:
            st.error(
                "O fechamento mensal não foi concluído. Os dados do banco foram mantidos. "
                f"Detalhes: {error}"
            )


