from datetime import date
import json
import math
import sqlite3
from pathlib import Path

import streamlit as st


class Qualidade:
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

    def __init__(self):
        st.title("Qualidade")

        inicio_mes = date.today().replace(day=1)

        with st.container(border=True):
            col_inicio, col_fim = st.columns(2)

            with col_inicio:
                data_inicio = st.date_input(
                    "Data inicial",
                    value=inicio_mes,
                    max_value=date.today(),
                    key="qualidade_data_inicio",
                )

            with col_fim:
                data_fim = st.date_input(
                    "Data final",
                    value=date.today(),
                    min_value=data_inicio,
                    max_value=date.today(),
                    key="qualidade_data_fim",
                )

        resumo_tab, m1_tab, m2_tab = st.tabs(
            ["Resumo da qualidade", "Qualidade M1", "Qualidade M2"]
        )

        with resumo_tab:
            st.subheader("Resumo da qualidade")
            specs = self.carregar_specs()

            resumo_m1, resumo_m2 = st.columns(2)
            for coluna, maquina in ((resumo_m1, "M1"), (resumo_m2, "M2")):
                with coluna:
                    st.markdown(f"**Máquina {maquina}**")
                    for produto in specs:
                        amostras = self.consultar_amostras(
                            maquina,
                            produto,
                            data_inicio,
                            data_fim,
                        )
                        proporcoes = self.proporcoes_por_caracteristica(
                            amostras,
                            specs[produto],
                        )

                        with st.container(border=True):
                            st.markdown(f"**{produto}**")
                            if not amostras:
                                st.metric("Proporção conjunta dentro dos limites", "—")
                                st.caption("Sem amostras no período selecionado.")
                                continue

                            if any(proporcao is None for proporcao in proporcoes.values()):
                                st.metric("Proporção conjunta dentro dos limites", "—")
                                st.caption(
                                    "Não foi possível calcular: falta dado para uma ou mais características."
                                )
                                continue

                            proporcao_conjunta = math.prod(proporcoes.values())
                            st.metric(
                                "Proporção conjunta dentro dos limites",
                                f"{proporcao_conjunta:.1%}",
                            )
                            pior_caracteristica, pior_proporcao = min(
                                proporcoes.items(),
                                key=lambda item: item[1],
                            )
                            st.caption(
                                f"Pior característica: {pior_caracteristica} "
                                f"({pior_proporcao:.1%}; {len(amostras)} amostras)"
                            )

        with m1_tab:
            self.qualidade_maquina(
                maquina="M1",
                produtos=["80x60", "60x60", "Big", "Black"],
                data_inicio=data_inicio,
                data_fim=data_fim,
            )

        with m2_tab:
            self.qualidade_maquina(
                maquina="M2",
                produtos=["80x60", "60x60", "Big", "Black"],
                data_inicio=data_inicio,
                data_fim=data_fim,
            )

    def carregar_specs(self):
        specs_path = Path(__file__).resolve().parents[1] / "Json" / "Specs.json"
        with specs_path.open("r", encoding="utf-8") as specs_file:
            return json.load(specs_file)

    def consultar_amostras(self, maquina, produto, data_inicio, data_fim):
        database_path = (
            Path(__file__).resolve().parents[1]
            / "Database"
            / "quallimetrics.db"
        )

        with sqlite3.connect(database_path) as connection:
            rows = connection.execute(
                """
                SELECT Peso,
                       Comprimento_Tapete,
                       Comprimento_Manta,
                       Tempo_De_Absorcao,
                       Tempo_De_Secagem,
                       Amplitude_Peso,
                       Amplitude_Comprimento_Tapete,
                       Amplitude_Comprimento_Manta,
                       Amplitude_Tempo_De_Absorcao,
                       Amplitude_Tempo_De_Secagem
                FROM CEP
                WHERE Maquina = ?
                  AND Produto = ?
                  AND date(Data) BETWEEN date(?) AND date(?)
                """,
                (maquina, produto, data_inicio.isoformat(), data_fim.isoformat()),
            ).fetchall()

        return rows

    def qualidade_maquina(self, maquina, produtos, data_inicio, data_fim):
        specs = self.carregar_specs()
        produto_tabs = st.tabs(produtos)

        caracteristicas = self.CARACTERISTICAS

        for indice_produto, produto_tab in enumerate(produto_tabs):
            produto = produtos[indice_produto]

            with produto_tab:
                amostras = self.consultar_amostras(
                    maquina,
                    produto,
                    data_inicio,
                    data_fim,
                )

                caracteristica_tabs = st.tabs(
                    [caracteristica[0] for caracteristica in caracteristicas]
                )

                for indice_caracteristica, caracteristica_tab in enumerate(caracteristica_tabs):
                    titulo, coluna, coluna_amplitude, chave_specs = caracteristicas[indice_caracteristica]

                    with caracteristica_tab:
                        indices_coluna = {
                            "Peso": 0,
                            "Comprimento_Tapete": 1,
                            "Comprimento_Manta": 2,
                            "Tempo_De_Absorcao": 3,
                            "Tempo_De_Secagem": 4,
                        }
                        indices_amplitude = {
                            "Amplitude_Peso": 5,
                            "Amplitude_Comprimento_Tapete": 6,
                            "Amplitude_Comprimento_Manta": 7,
                            "Amplitude_Tempo_De_Absorcao": 8,
                            "Amplitude_Tempo_De_Secagem": 9,
                        }

                        indice_valor = indices_coluna[coluna]
                        indice_amplitude = indices_amplitude[coluna_amplitude]

                        valores = [
                            float(amostra[indice_valor])
                            for amostra in amostras
                            if amostra[indice_valor] is not None
                        ]
                        amplitudes = [
                            float(amostra[indice_amplitude])
                            for amostra in amostras
                            if amostra[indice_amplitude] is not None
                        ]

                        medidas = specs[produto]["Medidas"]
                        limites = specs[produto]["Limites"]

                        alvo = float(medidas[chave_specs])
                        limite_inferior = float(limites[chave_specs][0])
                        limite_superior = float(limites[chave_specs][1])

                        media = sum(valores) / len(valores) if valores else 0.0
                        rms = (
                            (sum((valor - alvo) ** 2 for valor in valores) / len(valores)) ** 0.5
                            if valores
                            else 0.0
                        )
                        amplitude_media = (
                            sum(amplitudes) / len(amplitudes)
                            if amplitudes
                            else 0.0
                        )
                        dentro_limites = (
                            sum(
                                1
                                for valor in valores
                                if limite_inferior <= valor <= limite_superior
                            ) / len(valores)
                            if valores
                            else 0.0
                        )
                        coeficiente_variacao = (
                            rms / media
                            if media != 0
                            else 0.0
                        )

                        coluna_esquerda, coluna_direita = st.columns(2)

                        with coluna_esquerda:
                            with st.container(border=True):
                                st.metric("Média", f"{media:.2f}")
                            with st.container(border=True):
                                st.metric("Desvio RMS", f"{rms:.2f}")
                            with st.container(border=True):
                                st.metric("Amplitude média", f"{amplitude_media:.2f}")
                            with st.container(border=True):
                                st.metric("Dentro dos limites", f"{dentro_limites:.1%}")
                            with st.container(border=True):
                                st.metric("RMS / média", f"{coeficiente_variacao:.4f}")

                        with coluna_direita:
                            with st.container(border=True):
                                st.metric("Valor alvo", f"{alvo:.2f}")
                            with st.container(border=True):
                                st.metric("Limite superior", f"{limite_superior:.2f}")
                            with st.container(border=True):
                                st.metric("Limite inferior", f"{limite_inferior:.2f}")

    def proporcoes_por_caracteristica(self, amostras, especificacoes):
        indices_coluna = {
            "Peso": 0,
            "Comprimento_Tapete": 1,
            "Comprimento_Manta": 2,
            "Tempo_De_Absorcao": 3,
            "Tempo_De_Secagem": 4,
        }
        proporcoes = {}

        for titulo, coluna, _coluna_amplitude, chave_specs in self.CARACTERISTICAS:
            indice = indices_coluna[coluna]
            limite_inferior, limite_superior = map(
                float,
                especificacoes["Limites"][chave_specs],
            )
            valores = [
                float(amostra[indice])
                for amostra in amostras
                if amostra[indice] is not None
            ]
            proporcoes[titulo] = (
                sum(
                    limite_inferior <= valor <= limite_superior
                    for valor in valores
                )
                / len(valores)
                if valores
                else None
            )

        return proporcoes


Qualidade()
