import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st


class Refugo:
    def __init__(self):
        st.title("Refugo")

        self.database_path = (
            Path(__file__).resolve().parents[1]
            / "Database"
            / "quallimetrics.db"
        )

        corte_total, palha_total = self.totais_mes()
        corte_unidades, palha_unidades = self.unidades_mes_por_tipo()
        corte_maquinas, palha_maquinas = self.totais_por_maquina()
        corte_maquina_unidades, palha_maquina_unidades = self.unidades_por_maquina()

        card_corte, card_palha, card_setor = st.columns(3)

        with card_corte:
            with st.container(border=True):
                st.metric("Corte", f"{corte_total:,.1f} kg".replace(",", "."))
                st.caption(f"≈ {corte_unidades:,.1f} unidades".replace(",", "."))

        with card_palha:
            with st.container(border=True):
                st.metric("Palha", f"{palha_total:,.1f} kg".replace(",", "."))
                st.caption(f"≈ {palha_unidades:,.1f} unidades".replace(",", "."))

        with card_setor:
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
                    "legend": {"bottom": 0},
                    "series": [
                        {
                            "type": "pie",
                            "name": "Palha",
                            "radius": ["20%", "43%"],
                            "label": {"show": True, "formatter": "{b}: {d}%"},
                            "data": [
                                {"name": "Palha M1", "value": palha_maquina_unidades["M1"]},
                                {"name": "Palha M2", "value": palha_maquina_unidades["M2"]},
                            ],
                        },
                        {
                            "type": "pie",
                            "name": "Corte",
                            "radius": ["47%", "70%"],
                            "label": {"show": True, "formatter": "{b}: {d}%"},
                            "data": [
                                {"name": "Corte M1", "value": corte_maquina_unidades["M1"]},
                                {"name": "Corte M2", "value": corte_maquina_unidades["M2"]},
                            ],
                        },
                    ],
                },
                alt="Participação de M1 e M2 nas unidades de palha no anel interno e corte no anel externo.",
                height=180,
            )

        dados_diarios = self.dados_diarios_mes()
        produtividade_data = pd.DataFrame(dados_diarios)

        st.echarts_chart(
            {
                "legend": {"bottom": 0},
                "tooltip": {"trigger": "item", "formatter": "{a}: {c} kg"},
                "xAxis": {
                    "type": "category",
                    "name": "Dia",
                    "data": produtividade_data["Dia"].tolist(),
                },
                "yAxis": {
                    "type": "value",
                    "name": "Peso do refugo (kg)",
                    "min": 0,
                },
                "series": [
                    {
                        "type": "bar",
                        "name": "Corte",
                        "data": [
                            {
                                "value": float(row["Corte"]),
                                "label": {"show": True, "position": "inside", "formatter": f"{row['Corte (%)']}%"},
                            }
                            for _, row in produtividade_data.iterrows()
                        ],
                        "stack": "Refugo",
                        "itemStyle": {"color": "#ef4444"},
                    },
                    {
                        "type": "bar",
                        "name": "Palha",
                        "data": [
                            {
                                "value": float(row["Palha"]),
                                "label": {"show": True, "position": "inside", "formatter": f"{row['Palha (%)']}%"},
                            }
                            for _, row in produtividade_data.iterrows()
                        ],
                        "stack": "Refugo",
                        "itemStyle": {"color": "#f59e0b"},
                    },
                ],
            },
            alt="Peso diário de corte e palha em quilogramas, com o percentual de cada tipo dentro das barras.",
            height=420,
        )

    def periodo_mes(self):
        referencia = date.today()
        inicio = referencia.replace(day=1)

        if referencia.month == 12:
            ultimo = date(referencia.year + 1, 1, 1) - timedelta(days=1)
        else:
            ultimo = date(referencia.year, referencia.month + 1, 1) - timedelta(days=1)

        return inicio, ultimo

    def totais_mes(self):
        inicio, fim = self.periodo_mes()

        with sqlite3.connect(self.database_path) as connection:
            row = connection.execute(
                """
                SELECT
                    COALESCE(SUM(Refugo_Corte), 0),
                    COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                """,
                (inicio.isoformat(), fim.isoformat()),
            ).fetchone()

        return float(row[0] if row else 0), float(row[1] if row else 0)

    def totais_por_maquina(self):
        inicio, fim = self.periodo_mes()

        corte = {"M1": 0.0, "M2": 0.0}
        palha = {"M1": 0.0, "M2": 0.0}

        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT Maquina,
                       COALESCE(SUM(Refugo_Corte), 0),
                       COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY Maquina
                """,
                (inicio.isoformat(), fim.isoformat()),
            ).fetchall()

        for maquina, corte_maquina, palha_maquina in rows:
            corte[maquina] = float(corte_maquina)
            palha[maquina] = float(palha_maquina)

        return corte, palha

    def carregar_specs(self):
        specs_path = Path(__file__).resolve().parents[1] / "Json" / "Specs.json"
        with specs_path.open("r", encoding="utf-8") as specs_file:
            return json.load(specs_file)

    def unidades_mes_por_tipo(self):
        inicio, fim = self.periodo_mes()
        specs = self.carregar_specs()

        corte_unidades = 0.0
        palha_unidades = 0.0

        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT Produto,
                       COALESCE(SUM(Refugo_Corte), 0),
                       COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY Produto
                """,
                (inicio.isoformat(), fim.isoformat()),
            ).fetchall()

        for produto, corte_kg, palha_kg in rows:
            especificacao = specs.get(str(produto), {})
            medidas = especificacao.get("Medidas", {})
            peso_produto_kg = float(medidas.get("Peso", 0)) / 1000
            peso_palha_kg = float(medidas.get("Peso_Palha", 0)) / 1000

            if peso_produto_kg > 0:
                corte_unidades += float(corte_kg) / peso_produto_kg
            if peso_palha_kg > 0:
                palha_unidades += float(palha_kg) / peso_palha_kg

        return corte_unidades, palha_unidades

    def unidades_por_maquina(self):
        inicio, fim = self.periodo_mes()
        specs = self.carregar_specs()

        corte = {"M1": 0.0, "M2": 0.0}
        palha = {"M1": 0.0, "M2": 0.0}

        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT Maquina, Produto,
                       COALESCE(SUM(Refugo_Corte), 0),
                       COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY Maquina, Produto
                """,
                (inicio.isoformat(), fim.isoformat()),
            ).fetchall()

        for maquina, produto, corte_kg, palha_kg in rows:
            if maquina not in corte:
                continue

            medidas = specs.get(str(produto), {}).get("Medidas", {})
            peso_produto_kg = float(medidas.get("Peso", 0)) / 1000
            peso_palha_kg = float(medidas.get("Peso_Palha", 0)) / 1000

            if peso_produto_kg > 0:
                corte[maquina] += float(corte_kg) / peso_produto_kg
            if peso_palha_kg > 0:
                palha[maquina] += float(palha_kg) / peso_palha_kg

        return corte, palha

    def dados_diarios_mes(self):
        inicio, fim = self.periodo_mes()

        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT date(Data),
                       COALESCE(SUM(Refugo_Corte), 0),
                       COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY date(Data)
                ORDER BY date(Data)
                """,
                (inicio.isoformat(), fim.isoformat()),
            ).fetchall()

        perdas_por_dia = {
            date.fromisoformat(str(data)): (float(corte), float(palha))
            for data, corte, palha in rows
        }

        resultado = []
        dia = inicio
        while dia <= fim:
            corte, palha = perdas_por_dia.get(dia, (0.0, 0.0))
            peso_total_refugo = corte + palha
            corte_percentual = round(corte / peso_total_refugo * 100) if peso_total_refugo else 0
            palha_percentual = 100 - corte_percentual if peso_total_refugo else 0
            resultado.append(
                {
                    "Dia": dia.strftime("%d/%m"),
                    "Corte": corte,
                    "Palha": palha,
                    "Corte (%)": corte_percentual,
                    "Palha (%)": palha_percentual,
                }
            )
            dia += timedelta(days=1)

        return resultado


Refugo()
