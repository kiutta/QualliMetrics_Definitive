"""Construtores reutilizáveis de visualizações CEP."""

import streamlit as st


class Constructor:
    @staticmethod
    def renderizar_linhas(df, series, alt, eixo_y, limites_y=None, mostrar_legenda=True):
        eixo_vertical = {"type": "value", "name": eixo_y}
        if limites_y is not None:
            eixo_vertical["min"], eixo_vertical["max"] = limites_y
        st.echarts_chart(
            {
                "legend": {"type": "scroll"} if mostrar_legenda else {"show": False},
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": df},
                "xAxis": {"type": "category", "name": "Amostra"},
                "yAxis": eixo_vertical,
                "dataZoom": [{"type": "inside"}],
                "series": series,
            },
            alt=alt,
            height=330,
        )
