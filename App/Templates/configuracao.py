import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

from App.Services.Service_database.database_service import DatabaseService
from App.Services.Services_produtividade.produtividade_calculos import ProdutividadeCalculos


class Configuracao:
    CARACTERISTICAS = (
        ("Peso", "Peso", "Peso"),
        ("Comprimento do tapete", "Comp_Tapete", "Comprimento_Tapete"),
        ("Comprimento da manta", "Comp_Manta", "Comprimento_Manta"),
        ("Tempo de absorção", "Tempo_De_Absorcao", "Tempo_De_Absorcao"),
        ("Tempo de secagem", "Tempo_De_Secagem", "Tempo_De_Secagem"),
    )

    def __init__(self):
        usuario = st.session_state.get("usuario")
        if not usuario or usuario["user_type"] != 2:
            st.error("A configuração é exclusiva para usuários de prioridade 2.")
            st.stop()

        self.app_path = Path(__file__).resolve().parents[1]
        self.database_path = self.app_path / "Database" / "quallimetrics.db"
        self.config_path = self.app_path / "Json" / "Config.json"
        self.specs_path = self.app_path / "Json" / "Specs.json"
        self.config = self.carregar_json(self.config_path)
        self.specs = self.carregar_json(self.specs_path)

        st.title("Configuração")
        self.renderizar_paineis()

    def renderizar_paineis(self):
        paineis = (
            (
                "planejamento",
                "Planejamento de produção",
                "Velocidades, tempo diário, meta mensal, amostragem e usuários.",
                self.dialogo_planejamento,
            ),
            (
                "motivos",
                "Motivos de parada",
                "Adicione ou retire motivos usados nos registros de paradas.",
                self.dialogo_motivos_parada,
            ),
            (
                "especificacoes",
                "Especificações de produto",
                "Edite medidas nominais e limites para cada produto.",
                self.dialogo_especificacoes,
            ),
            (
                "calendario",
                "Calendário",
                "Marque os dias úteis do mês no calendário do banco de dados.",
                self.dialogo_calendario,
            ),
            (
                "relatorio",
                "Relatório mensal",
                "Gere um relatório do mês atual ou de um intervalo dentro dele.",
                self.dialogo_relatorio,
            ),
        )
        for chave, titulo, descricao, abrir in paineis:
            with st.container(border=True):
                st.subheader(titulo)
                st.caption(descricao)
                if st.button(
                    "Abrir",
                    key=f"config_abrir_{chave}",
                    icon=":material/open_in_new:",
                ):
                    abrir()

    @st.dialog("Planejamento de produção", width="large")
    def dialogo_planejamento(self):
        self.renderizar_planejamento()

    @st.dialog("Motivos de parada", width="large")
    def dialogo_motivos_parada(self):
        self.renderizar_motivos_parada()

    @st.dialog("Especificações de produto", width="large")
    def dialogo_especificacoes(self):
        self.renderizar_especificacoes()

    @st.dialog("Calendário", width="large")
    def dialogo_calendario(self):
        self.renderizar_calendario()

    @st.dialog("Relatório mensal", width="large")
    def dialogo_relatorio(self):
        self.renderizar_relatorio()

    @staticmethod
    def carregar_json(caminho):
        with caminho.open("r", encoding="utf-8") as arquivo:
            return json.load(arquivo)

    @staticmethod
    def salvar_json(caminho, dados):
        temporario = caminho.with_suffix(caminho.suffix + ".tmp")
        with temporario.open("w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=4)
            arquivo.write("\n")
        temporario.replace(caminho)

    def renderizar_planejamento(self):
        with st.container(border=True):
            st.subheader("Planejamento de produção")
            categorias = ProdutividadeCalculos.CATEGORIAS_PRODUTO
            metas_salvas = self.config.get("meta_produtos_mensal", {})
            with st.form("config_planejamento_form"):
                st.markdown("**Metas mensais por produto e pacote**")
                colunas = st.columns(3)
                metas = {}
                for indice, (produto, pacote) in enumerate(categorias):
                    chave = f"{produto}|{pacote}"
                    with colunas[indice % 3]:
                        metas[chave] = st.number_input(
                            f"{produto} — {pacote}", min_value=0.0,
                            value=float(metas_salvas.get(chave, 0.0)), step=100.0,
                            key=f"config_meta_{produto}_{pacote.replace('/', '')}",
                        )
                meta_mensal = sum(metas.values())
                st.metric("Meta mensal total", f"{meta_mensal:,.0f}".replace(",", "."))
                if not metas_salvas:
                    st.info("As metas anteriores eram agregadas. Defina as seis metas; os valores antigos não serão distribuídos automaticamente.")
                coluna_horas, coluna_amostra = st.columns(2)
                with coluna_horas:
                    horas = st.number_input("Tempo padrão diário (horas)", min_value=0.1, max_value=24.0,
                        value=float(self.config.get("horas_planejadas_dia", 8)), step=0.25, key="config_horas_diarias")
                with coluna_amostra:
                    tamanho_amostra = st.selectbox("Tamanho da amostra CEP", options=list(range(2, 11)),
                        index=list(range(2, 11)).index(int(self.config.get("tamanho_amostra", 5))), key="config_tamanho_amostra")
                coluna_m1, coluna_m2 = st.columns(2)
                with coluna_m1:
                    capacidade_m1 = st.number_input("Velocidade M1 (peças/hora)", min_value=0.1,
                        value=float(self.config.get("capacidade_M1", 1)), step=1.0, key="config_capacidade_m1")
                with coluna_m2:
                    capacidade_m2 = st.number_input("Velocidade M2 (peças/hora)", min_value=0.1,
                        value=float(self.config.get("capacidade_M2", 1)), step=1.0, key="config_capacidade_m2")
                salvar = st.form_submit_button("Salvar planejamento")
            if salvar:
                novo_config = dict(self.config)
                novo_config.update({
                    "meta_produtos_mensal": {chave: float(valor) for chave, valor in metas.items()},
                    "meta_mensal": float(meta_mensal),
                    "horas_planejadas_dia": float(horas),
                    "capacidade_M1": float(capacidade_m1),
                    "capacidade_M2": float(capacidade_m2),
                    "tamanho_amostra": int(tamanho_amostra),
                })
                self.atualizar_metas_semanais(novo_config, date.today())
                self.salvar_json(self.config_path, novo_config)
                self.config = novo_config
                st.success("Planejamento salvo.")

    @staticmethod
    def atualizar_metas_semanais(config, referencia):
        database_service = DatabaseService()
        database_service.preencher_calendario_mes_atual(referencia)
        semanas = database_service.semanas_mes(referencia)
        mes = referencia.strftime("%Y-%m")
        mesmo_mes = config.get("ano_mes_calendario") == mes
        metas_mensais = config.get("meta_produtos_mensal", {})
        bases, ajustadas = {}, {}
        with database_service.conectar() as connection:
            for produto, pacote in ProdutividadeCalculos.CATEGORIAS_PRODUTO:
                chave = f"{produto}|{pacote}"
                meta = float(metas_mensais.get(chave, 0.0))
                base_ant = config.get("meta_semanal_produtos_0", {}).get(chave, []) if mesmo_mes else []
                ajust_ant = config.get("meta_semanal_produtos", {}).get(chave, []) if mesmo_mes else []
                producoes = ProdutividadeCalculos.producao_por_semanas_categoria(connection, semanas, produto, pacote)
                base, ajustada = ProdutividadeCalculos.recalcular_metas_semanais(
                    meta, semanas, base_ant, ajust_ant, producoes, referencia,
                    recalcular_historico=not mesmo_mes or int(config.get("versao_calculo_metas_semanais", 0)) < 3,
                )
                bases[chave], ajustadas[chave] = base, ajustada
        config["meta_semanal_produtos_0"] = bases
        config["meta_semanal_produtos"] = ajustadas
        config["meta_semanal_0"] = [sum(bases[k][i] for k in bases) for i in range(len(semanas))]
        config["meta_semanal"] = [sum(ajustadas[k][i] for k in ajustadas) for i in range(len(semanas))]
        config["versao_calculo_metas_semanais"] = 3
        config["ano_mes_calendario"] = mes

    def renderizar_motivos_parada(self):
        with st.container(border=True):
            st.subheader("Motivos de parada")
            motivos = list(self.config.get("motivos_parada", []))
            st.caption(f"{len(motivos)} motivos cadastrados")
            coluna_adicionar, coluna_remover = st.columns(2)
            with coluna_adicionar:
                with st.form("config_adicionar_motivo_form"):
                    novo_motivo = st.text_input("Novo motivo", key="config_novo_motivo")
                    adicionar = st.form_submit_button("Adicionar motivo")
                if adicionar:
                    motivo = novo_motivo.strip()
                    if not motivo:
                        st.error("Digite um motivo de parada.")
                    elif any(item.casefold() == motivo.casefold() for item in motivos):
                        st.error("Esse motivo já existe.")
                    else:
                        self.config["motivos_parada"] = [*motivos, motivo]
                        self.salvar_json(self.config_path, self.config)
                        st.success("Motivo adicionado.")
                        st.rerun()
            with coluna_remover:
                if motivos:
                    with st.form("config_remover_motivo_form"):
                        motivo_remover = st.selectbox(
                            "Motivo para remover",
                            motivos,
                            key="config_motivo_remover",
                        )
                        remover = st.form_submit_button("Remover motivo")
                    if remover:
                        self.config["motivos_parada"] = [
                            item for item in motivos if item != motivo_remover
                        ]
                        self.salvar_json(self.config_path, self.config)
                        st.success("Motivo removido.")
                        st.rerun()
                else:
                    st.info("Não há motivos cadastrados.")

    def renderizar_especificacoes(self):
        with st.container(border=True):
            st.subheader("Especificações de produto")
            produto = st.selectbox(
                "Produto",
                list(self.specs),
                key="config_specs_produto",
            )
            st.caption("Defina a medida nominal e os limites mínimo e máximo de cada característica.")
            with st.form(f"config_specs_form_{produto}"):
                alteracoes = {}
                for titulo, chave_specs, _coluna in self.CARACTERISTICAS:
                    medidas = self.specs[produto]["Medidas"]
                    limites = self.specs[produto]["Limites"]
                    nominal, minimo, maximo = st.columns(3)
                    with nominal:
                        valor_nominal = st.number_input(
                            f"{titulo} — nominal",
                            value=float(medidas[chave_specs]),
                            step=0.1,
                            format="%.2f",
                            key=f"spec_{produto}_{chave_specs}_nominal",
                        )
                    with minimo:
                        valor_minimo = st.number_input(
                            f"{titulo} — mínimo",
                            value=float(limites[chave_specs][0]),
                            step=0.1,
                            format="%.2f",
                            key=f"spec_{produto}_{chave_specs}_min",
                        )
                    with maximo:
                        valor_maximo = st.number_input(
                            f"{titulo} — máximo",
                            value=float(limites[chave_specs][1]),
                            step=0.1,
                            format="%.2f",
                            key=f"spec_{produto}_{chave_specs}_max",
                        )
                    alteracoes[chave_specs] = (valor_nominal, valor_minimo, valor_maximo)
                peso_palha = st.number_input(
                    "Peso da palha — nominal",
                    value=float(self.specs[produto]["Medidas"].get("Peso_Palha", 0)),
                    min_value=0.0,
                    step=0.1,
                    format="%.2f",
                    key=f"spec_{produto}_Peso_Palha_nominal",
                )
                salvar = st.form_submit_button("Salvar especificações")

            if salvar:
                invalidos = [
                    titulo
                    for titulo, chave_specs, _coluna in self.CARACTERISTICAS
                    if alteracoes[chave_specs][1] > alteracoes[chave_specs][2]
                ]
                if invalidos:
                    st.error("O limite mínimo não pode superar o máximo: " + ", ".join(invalidos))
                else:
                    novo_specs = json.loads(json.dumps(self.specs, ensure_ascii=False))
                    for _titulo, chave_specs, _coluna in self.CARACTERISTICAS:
                        nominal, minimo, maximo = alteracoes[chave_specs]
                        novo_specs[produto]["Medidas"][chave_specs] = float(nominal)
                        novo_specs[produto]["Limites"][chave_specs] = [
                            float(minimo), float(maximo)
                        ]
                    novo_specs[produto]["Medidas"]["Peso_Palha"] = float(peso_palha)
                    self.salvar_json(self.specs_path, novo_specs)
                    self.specs = novo_specs
                    st.success(f"Especificações de {produto} salvas.")

    def renderizar_calendario(self):
        with st.container(border=True):
            st.subheader("Calendário de dias úteis")
            hoje = date.today()
            meses = []
            for deslocamento in range(-24, 25):
                indice_mes = hoje.year * 12 + hoje.month - 1 + deslocamento
                ano, mes_zero = divmod(indice_mes, 12)
                meses.append(f"{ano:04d}-{mes_zero + 1:02d}")
            mes_selecionado = st.selectbox(
                "Mês do calendário",
                meses,
                index=meses.index(hoje.strftime("%Y-%m")),
                key="config_calendario_mes",
            )
            ano, mes = map(int, mes_selecionado.split("-"))
            primeiro_dia = date(ano, mes, 1)
            if mes == 12:
                ultimo_dia = date(ano + 1, 1, 1) - timedelta(days=1)
            else:
                ultimo_dia = date(ano, mes + 1, 1) - timedelta(days=1)

            with sqlite3.connect(self.database_path) as connection:
                rows = connection.execute(
                    "SELECT Data, Util FROM Calendario WHERE date(Data) BETWEEN date(?) AND date(?)",
                    (primeiro_dia.isoformat(), ultimo_dia.isoformat()),
                ).fetchall()
            util_por_data = {str(data): bool(util) for data, util in rows}
            util_salvo = {}
            dia = primeiro_dia
            while dia <= ultimo_dia:
                util_salvo[dia.isoformat()] = util_por_data.get(
                    dia.isoformat(), dia.weekday() < 5
                )
                dia += timedelta(days=1)

            state_key = f"config_calendario_pendente_{mes_selecionado}"
            if state_key not in st.session_state:
                st.session_state[state_key] = dict(util_salvo)
            util_pendente = st.session_state[state_key]

            st.caption(
                "Clique em um dia para alternar entre trabalhado e não trabalhado. "
                "Azul indica dia trabalhado; cinza indica dia não trabalhado."
            )
            cabecalho = st.columns(7)
            for coluna, nome_dia in zip(
                cabecalho,
                ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"),
            ):
                coluna.markdown(f"**{nome_dia}**")

            celulas = [None] * primeiro_dia.weekday()
            dia = primeiro_dia
            while dia <= ultimo_dia:
                celulas.append(dia)
                dia += timedelta(days=1)

            for inicio_semana in range(0, len(celulas), 7):
                semana = celulas[inicio_semana:inicio_semana + 7]
                colunas = st.columns(7)
                for coluna, dia in zip(colunas, semana):
                    if dia is None:
                        coluna.write("")
                        continue
                    chave_data = dia.isoformat()
                    trabalhado = bool(util_pendente[chave_data])
                    coluna.button(
                        f"{dia.day:02d}",
                        key=f"config_cal_dia_{chave_data}",
                        type="primary" if trabalhado else "secondary",
                        help=(
                            f"{dia.strftime('%d/%m/%Y')} — "
                            f"{'trabalhado' if trabalhado else 'não trabalhado'}"
                        ),
                        width="stretch",
                        on_click=self.alternar_dia_calendario,
                        args=(state_key, chave_data),
                    )

            alteracoes = {
                data: util
                for data, util in util_pendente.items()
                if util != util_salvo[data]
            }
            if alteracoes:
                st.caption(f"{len(alteracoes)} alteração(ões) pendente(s).")
                with st.container(horizontal=True, vertical_alignment="center"):
                    confirmar = st.button(
                        "Confirmar alteração" if len(alteracoes) == 1 else "Confirmar alterações",
                        key=f"config_confirmar_calendario_{mes_selecionado}",
                        type="primary",
                        icon=":material/check:",
                    )
                    cancelar = st.button(
                        "Descartar",
                        key=f"config_descartar_calendario_{mes_selecionado}",
                        icon=":material/close:",
                    )
            else:
                confirmar = False
                cancelar = False

            if cancelar:
                st.session_state[state_key] = dict(util_salvo)
                st.rerun()
            if confirmar:
                with sqlite3.connect(self.database_path) as connection:
                    connection.executemany(
                        "INSERT OR REPLACE INTO Calendario (Data, Util) VALUES (?, ?)",
                        [
                            (data, int(util)) for data, util in alteracoes.items()
                        ],
                    )
                st.success("Calendário atualizado no banco de dados.")
                st.session_state.pop(state_key, None)
                st.rerun()

    @staticmethod
    def alternar_dia_calendario(state_key, data):
        valores = st.session_state[state_key]
        valores[data] = not valores[data]

    def renderizar_relatorio(self):
        with st.container(border=True):
            st.subheader("Relatório do mês atual")
            st.caption(
                "No fechamento do mês, o app arquiva um relatório em HTML e PDF, além de uma "
                "planilha Excel com as bases. Depois de gerar todos os arquivos com sucesso, remove do banco "
                "somente os registros do mês fechado; usuários e demais meses são preservados."
            )
            hoje = date.today()
            inicio_mes = hoje.replace(day=1)
            coluna_inicio, coluna_fim = st.columns(2)
            with coluna_inicio:
                inicio = st.date_input(
                    "Data inicial",
                    value=inicio_mes,
                    min_value=inicio_mes,
                    max_value=hoje,
                    key="config_relatorio_inicio",
                )
            with coluna_fim:
                fim = st.date_input(
                    "Data final",
                    value=hoje,
                    min_value=inicio,
                    max_value=hoje,
                    key="config_relatorio_fim",
                )
            if st.button("Gerar relatório do intervalo", key="config_gerar_relatorio"):
                try:
                    from App.Services.monthly_report import gerar_relatorio_periodo

                    pasta = self.app_path / "Reports" / inicio.strftime("%Y-%m")
                    relatorio = gerar_relatorio_periodo(
                        inicio,
                        fim,
                        self.database_path,
                        pasta,
                        parcial=True,
                    )
                    st.session_state.config_relatorio_arquivos = {
                        tipo: str(relatorio[tipo]) for tipo in ("html", "pdf", "excel")
                    }
                except Exception as error:
                    st.error(f"Não foi possível gerar os arquivos do relatório: {error}")

            arquivos_atuais = st.session_state.get("config_relatorio_arquivos")
            if arquivos_atuais:
                st.markdown("**Arquivos do intervalo selecionado**")
                self.renderizar_botoes_download(arquivos_atuais, "intervalo")

            from App.Services.monthly_report import listar_relatorios

            relatorios = listar_relatorios(self.database_path)
            if relatorios:
                st.markdown("**Fechamentos mensais arquivados**")
                for relatorio in relatorios:
                    with st.expander(f"{relatorio['mes']} · fechado em {relatorio['fechado_em']}"):
                        self.renderizar_botoes_download(relatorio, relatorio["mes"])

    @staticmethod
    def renderizar_botoes_download(arquivos, identificador):
        colunas = st.columns(3)
        for coluna, tipo, rotulo, mime in zip(
            colunas,
            ("html", "pdf", "excel"),
            ("HTML", "PDF", "Excel"),
            ("text/html", "application/pdf", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ):
            caminho = Path(arquivos[tipo])
            if not caminho.exists():
                coluna.caption(f"{rotulo} indisponível")
                continue
            coluna.download_button(
                f"Baixar {rotulo}",
                data=caminho.read_bytes(),
                file_name=caminho.name,
                mime=mime,
                key=f"config_download_{identificador}_{tipo}",
                width="stretch",
            )


Configuracao()
