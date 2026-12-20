import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st


class Paradas:
    def __init__(self):
        st.title("Paradas")

        self.database_path = (
            Path(__file__).resolve().parents[1]
            / "Database"
            / "quallimetrics.db"
        )

        inicio_mes = date.today().replace(day=1)
        hoje = date.today()

        with st.container(border=True):
            col_inicio, col_fim, col_maquina = st.columns(3)
            with col_inicio:
                data_inicio = st.date_input(
                    "Data inicial",
                    value=inicio_mes,
                    max_value=hoje,
                    key="paradas_data_inicio",
                )
            with col_fim:
                data_fim = st.date_input(
                    "Data final",
                    value=hoje,
                    min_value=data_inicio,
                    max_value=hoje,
                    key="paradas_data_fim",
                )
            with col_maquina:
                maquina_filtro = st.selectbox(
                    "Máquina",
                    ["Ambas", "M1", "M2"],
                    key="paradas_maquina",
                )

        ocorrencias = self.consultar_paradas(
            data_inicio,
            data_fim,
            maquina_filtro,
        )

        card_m1, card_m2 = st.columns(2)

        with card_m1:
            self.indicadores_maquina(
                "M1",
                ocorrencias,
            )

        with card_m2:
            self.indicadores_maquina(
                "M2",
                ocorrencias,
            )

        ocorrencias_tab, pareto_tab = st.tabs(
            ["Ocorrências", "Análise de Pareto"]
        )

        with ocorrencias_tab:
            if ocorrencias:
                tabela = pd.DataFrame(
                    ocorrencias,
                    columns=[
                        "Data",
                        "Hora início",
                        "Hora término",
                        "Máquina",
                        "Motivo",
                        "Tempo de parada",
                    ],
                )
                st.dataframe(
                    tabela,
                    hide_index=True,
                    width="stretch",
                    alt="Ocorrências de paradas das máquinas no período selecionado.",
                )
            else:
                st.info("Nenhuma parada encontrada para os filtros selecionados.")

        with pareto_tab:
            ocorrencias_pareto = ocorrencias
            if not ocorrencias_pareto:
                st.info("Não há dados suficientes para análise de Pareto.")
            else:
                tempos_por_motivo: dict[str, float] = {}
                for ocorrencia in ocorrencias_pareto:
                    motivo = ocorrencia[4]
                    tempo = float(ocorrencia[5])
                    tempos_por_motivo[motivo] = (
                        tempos_por_motivo.get(motivo, 0.0) + tempo
                    )

                pareto = sorted(
                    tempos_por_motivo.items(),
                    key=lambda item: item[1],
                    reverse=True,
                )

                total = sum(tempo for _, tempo in pareto)
                acumulado = 0.0
                dados_pareto = []

                for motivo, tempo in pareto:
                    acumulado += tempo
                    dados_pareto.append(
                        {
                            "Motivo": motivo,
                            "Tempo": tempo,
                            "Acumulado": (acumulado / total * 100) if total > 0 else 0.0,
                        }
                    )

                pareto_df = pd.DataFrame(dados_pareto)

                st.echarts_chart(
                    {
                        "legend": {},
                        "tooltip": {"trigger": "axis"},
                        "dataset": {"source": pareto_df},
                        "xAxis": {
                            "type": "category",
                            "axisLabel": {"rotate": 35, "interval": 0},
                        },
                        "yAxis": [
                            {"type": "value", "name": "Minutos"},
                            {"type": "value", "name": "Acumulado (%)", "max": 100},
                        ],
                        "series": [
                            {
                                "type": "bar",
                                "name": "Tempo",
                                "encode": {"x": "Motivo", "y": "Tempo"},
                                "itemStyle": {"color": "#ef4444"},
                            },
                            {
                                "type": "line",
                                "name": "Acumulado",
                                "encode": {"x": "Motivo", "y": "Acumulado"},
                                "yAxisIndex": 1,
                                "smooth": True,
                                "symbol": "circle",
                                "symbolSize": 8,
                                "lineStyle": {"color": "#2563eb", "width": 2},
                            },
                        ],
                    },
                    alt="Pareto dos motivos de parada por tempo acumulado no período.",
                    height=420,
                )

    def consultar_paradas(self, data_inicio, data_fim, maquina):
        query = """
            SELECT
                Data,
                Hora_Inicio,
                Hora_Termino,
                Maquina,
                Motivo,
                Duracao_Minutos
            FROM Paradas_Maquinas
            WHERE date(Data) BETWEEN date(?) AND date(?)
        """
        parameters: list[object] = [
            data_inicio.isoformat(),
            data_fim.isoformat(),
        ]

        if maquina != "Ambas":
            query += " AND Maquina = ?"
            parameters.append(maquina)

        query += " ORDER BY date(Data), Hora_Inicio"

        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(query, parameters).fetchall()

        return [
            [
                str(row[0]),
                str(row[1]),
                str(row[2]),
                str(row[3]),
                str(row[4]),
                float(row[5]),
            ]
            for row in rows
        ]

    def indicadores_maquina(self, maquina, ocorrencias):
        ocorrencias_maquina = [
            ocorrencia for ocorrencia in ocorrencias
            if ocorrencia[3] == maquina
        ]

        total = sum(float(item[5]) for item in ocorrencias_maquina)
        quantidade = len(ocorrencias_maquina)
        media = total / quantidade if quantidade > 0 else 0.0

        motivo_maior = "Nenhum"
        tempo_maior = 0.0

        tempos_por_motivo: dict[str, float] = {}
        for ocorrencia in ocorrencias_maquina:
            motivo = ocorrencia[4]
            tempo = float(ocorrencia[5])
            tempos_por_motivo[motivo] = tempos_por_motivo.get(motivo, 0.0) + tempo

        if tempos_por_motivo:
            motivo_maior, tempo_maior = max(
                tempos_por_motivo.items(),
                key=lambda item: item[1],
            )

        container_key = f"paradas_{maquina.lower()}"

        with st.container(border=True, key=container_key):
            header = st.container(horizontal=True, vertical_alignment="center")
            with header:
                st.markdown(f"**Máquina {maquina}**")

            st.html(
                f"""
                <style>
                .st-key-{container_key} p {{
                    font-size: 0.78rem;
                    line-height: 1.05;
                    margin-top: 0;
                    margin-bottom: 0;
                    white-space: normal;
                    overflow-wrap: anywhere;
                }}
                .st-key-{container_key} [data-testid="stMetric"] {{
                    gap: 2px;
                }}
                </style>
                """
            )

            coluna_esquerda, coluna_direita = st.columns(2, gap="medium")

            with coluna_esquerda:
                st.metric("Tempo total", f"{total:,.1f} min".replace(",", "."))
                st.metric(
                    "Maior motivo",
                    motivo_maior,
                    f"{tempo_maior:,.1f} min".replace(",", "."),
                )

            with coluna_direita:
                st.metric("Tempo médio", f"{media:,.1f} min".replace(",", "."))
                st.metric("Quantidade", quantidade)


Paradas()
