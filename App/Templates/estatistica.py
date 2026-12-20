from datetime import date
import json
from pathlib import Path

import pandas as pd
import streamlit as st
from App.Services.Services_qualidade.cep_service import CONSTANTES_CEP
from App.Services.Services_qualidade.cep_repository import CepRepository
from App.Services.Services_qualidade.Constructor import Constructor as CepConstructor
from App.Services.Services_qualidade.cep_service import calcular_cusum, dados_grafico_rbarra, limites_grafico_xbarra


class Estatistica:
    CARACTERISTICAS = [
        ("Peso", "Peso", "Amplitude_Peso", "Peso"),
        (
            "Comprimento do tapete",
            "Comprimento_Tapete",
            "Amplitude_Comprimento_Tapete",
            "Comp_Tapete",
        ),
        (
            "Comprimento da manta",
            "Comprimento_Manta",
            "Amplitude_Comprimento_Manta",
            "Comp_Manta",
        ),
        (
            "Tempo de absorção",
            "Tempo_De_Absorcao",
            "Amplitude_Tempo_De_Absorcao",
            "Tempo_De_Absorcao",
        ),
        (
            "Tempo de secagem",
            "Tempo_De_Secagem",
            "Amplitude_Tempo_De_Secagem",
            "Tempo_De_Secagem",
        ),
    ]
    CONSTANTES_CEP = CONSTANTES_CEP

    def __init__(self):
        self.app_path = Path(__file__).resolve().parents[1]
        self.database_path = self.app_path / "Database" / "quallimetrics.db"
        self.repository = CepRepository(self.database_path)
        self.specs = self.carregar_json("Specs.json")
        self.config = self.carregar_json("Config.json")
        self.tamanho_amostra = int(self.config.get("tamanho_amostra", 5))
        if self.tamanho_amostra not in self.CONSTANTES_CEP:
            self.tamanho_amostra = 5

        self.renderizar()

    def carregar_json(self, nome_arquivo):
        caminho = self.app_path / "Json" / nome_arquivo
        with caminho.open("r", encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def opcoes_filtros(self):
        return self.repository.opcoes_filtros(self.specs)

    def consultar_amostras(self, maquina, produtos, data_inicio, data_fim):
        return self.repository.consultar_amostras(maquina, produtos, data_inicio, data_fim)

    def renderizar(self):
        inicio_mes = date.today().replace(day=1)
        hoje = date.today()
        maquinas, produtos = self.opcoes_filtros()

        with st.container(border=True):
            st.title("Controle estatístico do processo", anchor=False)
            st.caption(
                "Acompanhe a estabilidade das características do produto por período, máquina e produto."
            )
            col_inicio, col_fim, col_maquina = st.columns(3)
            with col_inicio:
                data_inicio = st.date_input(
                    "Data inicial",
                    value=inicio_mes,
                    max_value=hoje,
                    key="estatistica_data_inicio",
                )
            with col_fim:
                data_fim = st.date_input(
                    "Data final",
                    value=hoje,
                    min_value=data_inicio,
                    max_value=hoje,
                    key="estatistica_data_fim",
                )
            with col_maquina:
                maquina = st.selectbox(
                    "Máquina",
                    maquinas,
                    key="estatistica_maquina",
                )
        amostras = self.consultar_amostras(
            maquina,
            produtos,
            data_inicio,
            data_fim,
        )

        with st.container(border=True):
            st.subheader("Indicadores por característica")
            abas_produtos = st.tabs(produtos)
            for aba_produto, produto in zip(abas_produtos, produtos):
                with aba_produto:
                    dados_produto = amostras.loc[amostras["Produto"] == produto].copy()
                    abas_caracteristicas = st.tabs(
                        [caracteristica[0] for caracteristica in self.CARACTERISTICAS]
                    )
                    for aba_caracteristica, caracteristica in zip(
                        abas_caracteristicas,
                        self.CARACTERISTICAS,
                    ):
                        with aba_caracteristica:
                            titulo, coluna_valor, coluna_amplitude, chave_specs = caracteristica
                            if dados_produto.empty:
                                st.info(
                                    "Não há amostras para este produto nos filtros selecionados."
                                )
                                continue

                            dados_caracteristica = dados_produto.copy()
                            dados_caracteristica[coluna_valor] = pd.to_numeric(
                                dados_caracteristica[coluna_valor], errors="coerce"
                            )
                            dados_caracteristica[coluna_amplitude] = pd.to_numeric(
                                dados_caracteristica[coluna_amplitude], errors="coerce"
                            )
                            dados_caracteristica = dados_caracteristica.dropna(
                                subset=[coluna_valor]
                            )
                            if dados_caracteristica.empty:
                                st.info(
                                    "Não há amostras para esta característica nos filtros selecionados."
                                )
                                continue

                            alvo = float(self.specs[produto]["Medidas"][chave_specs])
                            self.renderizar_graficos(
                                dados_caracteristica,
                                titulo,
                                coluna_valor,
                                coluna_amplitude,
                                alvo,
                            )

    def renderizar_graficos(
        self,
        dados,
        titulo,
        coluna_valor,
        coluna_amplitude,
        alvo,
    ):
        constantes = self.CONSTANTES_CEP[self.tamanho_amostra]
        dados = dados.reset_index(drop=True)
        dados["Amostra"] = [
            f"{indice + 1} · {pd.to_datetime(data).strftime('%d/%m')}"
            for indice, data in enumerate(dados["Data"])
        ]
        dados_amplitude = dados.dropna(subset=[coluna_amplitude]).copy()
        media_geral = float(dados[coluna_valor].mean())
        amplitude_media = (
            float(dados_amplitude[coluna_amplitude].mean())
            if not dados_amplitude.empty
            else 0.0
        )

        st.markdown("**X̄ — médias das amostras**")
        self.grafico_xbarra(
            dados,
            coluna_valor,
            media_geral,
            amplitude_media,
            alvo,
            constantes["d2"],
            self.tamanho_amostra,
            titulo,
        )
        sigma_media = (
            amplitude_media
            / constantes["d2"]
            / (self.tamanho_amostra ** 0.5)
        )
        st.caption(
            f"Centro = {media_geral:.3f} · LSC = {media_geral + 3 * sigma_media:.3f} "
            f"· LIC = {media_geral - 3 * sigma_media:.3f} · m = {self.tamanho_amostra}"
        )

        rbarra, cusum = st.columns(2)
        with rbarra:
            st.markdown("**R̄ — amplitudes das amostras**")
            if dados_amplitude.empty:
                st.info("Sem amplitudes registradas para calcular o gráfico R̄.")
            else:
                self.grafico_rbarra(
                    dados_amplitude,
                    coluna_amplitude,
                    amplitude_media,
                    constantes["D3"],
                    constantes["D4"],
                    titulo,
                )
        with cusum:
            st.markdown("**CUSUM — desvios acumulados do centro do processo**")
            self.grafico_cusum(
                dados,
                dados_amplitude,
                coluna_valor,
                coluna_amplitude,
                media_geral,
                constantes["d2"],
                titulo,
            )

    @staticmethod
    def renderizar_linhas(
        df,
        series,
        alt,
        eixo_y,
        limites_y=None,
        mostrar_legenda=True,
    ):
        CepConstructor.renderizar_linhas(df, series, alt, eixo_y, limites_y, mostrar_legenda)

    def grafico_xbarra(
        self,
        dados,
        coluna_valor,
        media_geral,
        amplitude_media,
        alvo,
        constante_d2,
        tamanho_amostra,
        titulo,
    ):
        limites = limites_grafico_xbarra(
            dados, coluna_valor, media_geral, amplitude_media, alvo, constante_d2, tamanho_amostra
        )
        limite_superior, limite_inferior = limites["superior"], limites["inferior"]
        grafico = pd.DataFrame(
            {
                "Amostra": dados["Amostra"],
                "Média da amostra": dados[coluna_valor],
            }
        )
        self.renderizar_linhas(
            grafico,
            [
                {
                    "type": "line",
                    "name": "Média da amostra",
                    "encode": {"x": "Amostra", "y": "Média da amostra"},
                    "symbol": "circle",
                    "symbolSize": 6,
                    "markLine": {
                        "silent": True,
                        "symbol": ["none", "none"],
                        "label": {"show": True, "position": "insideEndTop"},
                        "data": [
                            {
                                "name": "LSC",
                                "yAxis": limite_superior,
                                "lineStyle": {
                                    "color": "#ef4444",
                                    "type": "dashed",
                                    "width": 2,
                                },
                                "label": {"formatter": "LSC"},
                            },
                            {
                                "name": "Linha central",
                                "yAxis": media_geral,
                                "lineStyle": {
                                    "color": "#94a3b8",
                                    "type": "solid",
                                    "width": 1.5,
                                },
                                "label": {"formatter": "Centro"},
                            },
                            {
                                "name": "Alvo",
                                "yAxis": alvo,
                                "lineStyle": {
                                    "color": "#3b82f6",
                                    "type": "dotted",
                                    "width": 1.5,
                                },
                                "label": {"formatter": "Alvo"},
                            },
                            {
                                "name": "LIC",
                                "yAxis": limite_inferior,
                                "lineStyle": {
                                    "color": "#ef4444",
                                    "type": "dashed",
                                    "width": 2,
                                },
                                "label": {"formatter": "LIC"},
                            },
                        ],
                    },
                },
            ],
            f"Médias de {titulo} com limites de controle e alvo.",
            titulo,
            limites["dominio"],
            mostrar_legenda=False,
        )

    def grafico_rbarra(
        self,
        dados,
        coluna_amplitude,
        amplitude_media,
        constante_d3,
        constante_d4,
        titulo,
    ):
        limites = dados_grafico_rbarra(amplitude_media, constante_d3, constante_d4)
        limite_superior, limite_inferior = limites["superior"], limites["inferior"]
        grafico = pd.DataFrame(
            {
                "Amostra": dados["Amostra"],
                "Amplitude": dados[coluna_amplitude],
                "LSC": limite_superior,
                "Centro": amplitude_media,
                "LIC": limite_inferior,
            }
        )
        self.renderizar_linhas(
            grafico,
            [
                {
                    "type": "line",
                    "name": "Amplitude",
                    "encode": {"x": "Amostra", "y": "Amplitude"},
                    "symbol": "circle",
                    "symbolSize": 6,
                },
                *[
                    {
                        "type": "line",
                        "name": nome,
                        "encode": {"x": "Amostra", "y": nome},
                        "symbol": "none",
                        "lineStyle": {"type": "dashed", "width": 1.5},
                    }
                    for nome in ("LSC", "Centro", "LIC")
                ],
            ],
            f"Amplitudes de {titulo} com limites de controle.",
            f"Amplitude de {titulo}",
        )

    def grafico_cusum(
        self,
        dados,
        dados_amplitude,
        coluna_valor,
        coluna_amplitude,
        referencia,
        constante_d2,
        titulo,
    ):
        if dados_amplitude.empty:
            st.info("Sem amplitudes registradas para estimar a variação do processo.")
            return

        resultado = calcular_cusum(
            dados[coluna_valor].tolist(), dados_amplitude[coluna_amplitude].tolist(), referencia, constante_d2
        )
        if resultado is None:
            st.info("A variação estimada é zero; não é possível calcular o CUSUM.")
            return
        amplitude_media = resultado["amplitude_media"]
        sigma, k, limite_cusum = resultado["sigma"], resultado["k"], resultado["limite"]

        grafico = pd.DataFrame(
            {
                "Amostra": dados["Amostra"],
                "CUSUM positivo": resultado["positivos"],
                "CUSUM negativo": resultado["negativos"],
                "Limite de decisão": limite_cusum,
            }
        )
        self.renderizar_linhas(
            grafico,
            [
                {
                    "type": "line",
                    "name": "CUSUM positivo",
                    "encode": {"x": "Amostra", "y": "CUSUM positivo"},
                    "symbol": "circle",
                    "symbolSize": 5,
                },
                {
                    "type": "line",
                    "name": "CUSUM negativo",
                    "encode": {"x": "Amostra", "y": "CUSUM negativo"},
                    "symbol": "circle",
                    "symbolSize": 5,
                },
                {
                    "type": "line",
                    "name": "Limite de decisão (4σ)",
                    "encode": {"x": "Amostra", "y": "Limite de decisão"},
                    "symbol": "none",
                    "lineStyle": {"type": "dashed", "width": 1.5},
                },
            ],
            f"CUSUM de {titulo} em relação ao centro do processo.",
            "CUSUM acumulado",
            (0.0, resultado["limite_y"]),
        )
        st.caption(
            f"Referência = centro ({referencia:.3f}) · σ = R̄/d₂ = {sigma:.3f} "
            f"· k = 0,5σ = {k:.3f} · limite h = 4σ = {limite_cusum:.3f}"
        )


Estatistica()
