from datetime import date, timedelta
import json
import math
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st


class Capacidade:
    MAQUINAS = ("M1", "M2")
    CONSTANTE_D2 = {
        2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534,
        7: 2.704, 8: 2.847, 9: 2.970, 10: 3.078, 11: 3.173,
        12: 3.258, 13: 3.336, 14: 3.407, 15: 3.472, 16: 3.532,
        17: 3.588, 18: 3.640, 19: 3.689, 20: 3.735, 21: 3.778,
        22: 3.819, 23: 3.858, 24: 3.895, 25: 3.931,
    }
    CARACTERISTICAS_CEP = (
        ("Peso", "Peso", "Peso"),
        (
            "Comprimento do tapete",
            "Comprimento_Tapete",
            "Comp_Tapete",
        ),
        (
            "Comprimento da manta",
            "Comprimento_Manta",
            "Comp_Manta",
        ),
        (
            "Tempo de absorção",
            "Tempo_De_Absorcao",
            "Tempo_De_Absorcao",
        ),
        (
            "Tempo de secagem",
            "Tempo_De_Secagem",
            "Tempo_De_Secagem",
        ),
    )

    def __init__(self):
        self.app_path = Path(__file__).resolve().parents[1]
        self.database_path = self.app_path / "Database" / "quallimetrics.db"
        self.config = self.carregar_json("Config.json")
        self.specs = self.carregar_json("Specs.json")
        self.renderizar()

    def carregar_json(self, nome_arquivo):
        caminho = self.app_path / "Json" / nome_arquivo
        with caminho.open("r", encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def renderizar(self):
        hoje = date.today()
        inicio_mes = hoje.replace(day=1)

        st.title("Capacidade")
        with st.container(border=True):
            st.subheader("Período de consulta")
            coluna_inicio, coluna_fim = st.columns(2)
            with coluna_inicio:
                data_inicio = st.date_input(
                    "Data inicial",
                    value=inicio_mes,
                    max_value=hoje,
                    key="capacidade_data_inicio",
                )
            with coluna_fim:
                data_fim = st.date_input(
                    "Data final",
                    value=hoje,
                    min_value=data_inicio,
                    max_value=hoje,
                    key="capacidade_data_fim",
                )

        dados_producao, dados_paradas = self.consultar_dados(data_inicio, data_fim)
        dados_cep = self.consultar_cep(data_inicio, data_fim)
        dias_uteis = self.dias_uteis_periodo(data_inicio, data_fim)
        indicadores = {
            maquina: self.calcular_indicadores(
                maquina,
                dados_producao,
                dados_paradas,
                dias_uteis,
            )
            for maquina in self.MAQUINAS
        }
        for maquina in self.MAQUINAS:
            ppm, registros_cep = self.calcular_ppm_maquina(maquina, dados_cep)
            indicadores[maquina]["ppm"] = ppm
            indicadores[maquina]["registros_cep"] = registros_cep

        visao_geral, capacidade_tapete = st.tabs(
            ["Visão geral", "Capacidade do tapete"]
        )
        with visao_geral:
            self.renderizar_visao_geral(indicadores)
        with capacidade_tapete:
            self.renderizar_capacidade_tapete(dados_cep)

    def consultar_dados(self, data_inicio, data_fim):
        with sqlite3.connect(self.database_path) as connection:
            producao = connection.execute(
                """
                SELECT date(Data), Maquina, Produto,
                       COALESCE(SUM(Producao), 0),
                       COALESCE(SUM(Refugo_Corte), 0),
                       COALESCE(SUM(Refugo_Palha), 0),
                       COALESCE(SUM(Refugo_Dia), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY date(Data), Maquina, Produto
                ORDER BY date(Data), Maquina, Produto
                """,
                (data_inicio.isoformat(), data_fim.isoformat()),
            ).fetchall()
            paradas = connection.execute(
                """
                SELECT date(Data), Maquina, COALESCE(SUM(Duracao_Minutos), 0)
                FROM Paradas_Maquinas
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY date(Data), Maquina
                ORDER BY date(Data), Maquina
                """,
                (data_inicio.isoformat(), data_fim.isoformat()),
            ).fetchall()

        return producao, paradas

    def consultar_cep(self, data_inicio, data_fim):
        produtos = list(self.specs)
        placeholders = ", ".join("?" for _ in produtos)
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute(
                f"""
                  SELECT date(Data), Maquina, Produto,
                       Peso, Comprimento_Tapete, Comprimento_Manta,
                       Tempo_De_Absorcao, Tempo_De_Secagem,
                       Amplitude_Peso, Amplitude_Comprimento_Tapete,
                       Amplitude_Comprimento_Manta, Amplitude_Tempo_De_Absorcao,
                       Amplitude_Tempo_De_Secagem
                FROM CEP
                WHERE date(Data) BETWEEN date(?) AND date(?)
                  AND Produto IN ({placeholders})
                ORDER BY date(Data), id
                """,
                [data_inicio.isoformat(), data_fim.isoformat(), *produtos],
            ).fetchall()

    def calcular_ppm_maquina(self, maquina, dados_cep):
        registros_por_produto = {produto: [] for produto in self.specs}
        for registro in dados_cep:
            _, maquina_registro, produto = registro[:3]
            if maquina_registro == maquina and produto in registros_por_produto:
                registros_por_produto[produto].append(registro)

        conformidade_ponderada = 0.0
        total_registros = 0
        for produto, registros in registros_por_produto.items():
            quantidade_registros = len(registros)
            if not quantidade_registros:
                continue

            proporcoes_caracteristicas = []
            limites_produto = self.specs[produto]["Limites"]
            for indice, (_titulo, _coluna, chave_specs) in enumerate(self.CARACTERISTICAS_CEP):
                limite_inferior, limite_superior = map(
                    float,
                    limites_produto[chave_specs],
                )
                quantidade_conforme = sum(
                    1
                    for registro in registros
                    if registro[indice + 3] is not None
                    and limite_inferior
                    <= float(registro[indice + 3])
                    <= limite_superior
                )
                proporcoes_caracteristicas.append(
                    quantidade_conforme / quantidade_registros
                )

            conformidade_conjunta = math.prod(proporcoes_caracteristicas)
            conformidade_ponderada += conformidade_conjunta * quantidade_registros
            total_registros += quantidade_registros

        if total_registros == 0:
            return None, 0

        ppm = (1 - conformidade_ponderada / total_registros) * 1_000_000
        return max(ppm, 0.0), total_registros

    def dias_uteis_periodo(self, data_inicio, data_fim):
        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT date(Data), Util
                FROM Calendario
                WHERE date(Data) BETWEEN date(?) AND date(?)
                """,
                (data_inicio.isoformat(), data_fim.isoformat()),
            ).fetchall()

        calendario = {date.fromisoformat(row[0]): bool(row[1]) for row in rows}
        dias = []
        dia = data_inicio
        while dia <= data_fim:
            util = calendario.get(dia, dia.weekday() < 5)
            if util:
                dias.append(dia)
            dia += timedelta(days=1)
        return dias

    def calcular_indicadores(self, maquina, dados_producao, dados_paradas, dias_uteis):
        producao_total = 0
        pecas_refugadas = 0.0
        producao_diaria = {}
        velocidade_ideal = float(self.config.get(f"capacidade_{maquina}", 0))

        for data, maquina_registro, produto, quantidade, refugo_corte, refugo_palha, refugo_dia in dados_producao:
            if maquina_registro != maquina:
                continue

            quantidade = int(quantidade or 0)
            producao_total += quantidade
            data_registro = date.fromisoformat(data)
            producao_diaria[data_registro] = producao_diaria.get(data_registro, 0) + quantidade

            medidas = self.specs.get(str(produto), {}).get("Medidas", {})
            peso_produto_kg = float(medidas.get("Peso", 0)) / 1000
            peso_palha_kg = float(medidas.get("Peso_Palha", 0)) / 1000
            if peso_produto_kg > 0:
                pecas_refugadas += float(refugo_corte or 0) / peso_produto_kg
            if peso_palha_kg > 0:
                pecas_refugadas += float(refugo_palha or 0) / peso_palha_kg
            pecas_refugadas += int(refugo_dia or 0)

        minutos_planejados = (
            len(dias_uteis) * float(self.config.get("horas_planejadas_dia", 0)) * 60
        )
        minutos_parados = sum(
            float(duracao or 0)
            for _, maquina_parada, duracao in dados_paradas
            if maquina_parada == maquina
        )
        minutos_operacionais = max(minutos_planejados - minutos_parados, 0.0)
        disponibilidade = (
            minutos_operacionais / minutos_planejados
            if minutos_planejados > 0
            else 0.0
        )
        capacidade_operacional = velocidade_ideal * minutos_operacionais
        desempenho = (
            min(producao_total / capacidade_operacional, 1.0)
            if capacidade_operacional > 0
            else 0.0
        )
        quantidade_boas = max(producao_total - pecas_refugadas, 0.0)
        qualidade = quantidade_boas / producao_total if producao_total > 0 else 0.0
        oee = disponibilidade * desempenho * qualidade

        return {
            "producao": producao_total,
            "pecas_refugadas": pecas_refugadas,
            "minutos_parados": minutos_parados,
            "disponibilidade": disponibilidade,
            "desempenho": desempenho,
            "qualidade": qualidade,
            "oee": oee,
            "velocidade_ideal": velocidade_ideal,
            "producao_diaria": producao_diaria,
        }

    def renderizar_visao_geral(self, indicadores):
        coluna_m1, coluna_m2 = st.columns(2)
        for coluna, maquina in ((coluna_m1, "M1"), (coluna_m2, "M2")):
            dados = indicadores[maquina]
            with coluna:
                with st.container(border=True):
                    st.subheader(f"OEE — {maquina}")
                    st.metric("OEE no período", f"{dados['oee']:.1%}")
                    st.caption(
                        "Disponibilidade: "
                        f"{dados['disponibilidade']:.1%} · Desempenho: "
                        f"{dados['desempenho']:.1%} · Qualidade: {dados['qualidade']:.1%}"
                    )
                    st.caption(
                        f"Produção: {dados['producao']:,} peças · "
                        f"Paradas consideradas no período: "
                        f"{dados['minutos_parados']:.0f} min"
                    )

                with st.container(border=True):
                    st.subheader(f"Peças fora da especificação — {maquina}")
                    if dados["ppm"] is None:
                        st.metric("PPM — peças fora da especificação", "—")
                        st.caption("Sem registros CEP para a máquina no período selecionado.")
                    else:
                        valor_ppm = f"{dados['ppm']:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
                        st.metric("PPM — peças fora da especificação", valor_ppm)
                        st.caption(
                            f"Conformidade conjunta ponderada por produto, usando "
                            f"{dados['registros_cep']} registros CEP no período."
                        )

        st.caption(
            "OEE = disponibilidade × desempenho × qualidade. O desempenho usa a velocidade "
            "nominal configurada para cada máquina e é limitado a 100%."
        )

    def renderizar_capacidade_tapete(self, dados_cep):
        st.subheader("Distribuição das medições do CEP")
        st.caption(
            "Selecione uma característica e um produto. O histograma mostra a frequência "
            "observada e a curva normal estimada a partir da média e da variância dos registros."
        )
        abas_caracteristicas = st.tabs(
            [titulo for titulo, _coluna, _chave in self.CARACTERISTICAS_CEP]
        )
        for indice, (aba, caracteristica) in enumerate(
            zip(abas_caracteristicas, self.CARACTERISTICAS_CEP)
        ):
            titulo, coluna, chave_specs = caracteristica
            with aba:
                produto = st.selectbox(
                    "Produto",
                    list(self.specs),
                    key=f"capacidade_caracteristica_produto_{chave_specs}",
                )
                self.renderizar_indices_capacidade(
                    dados_cep, produto, indice, titulo, chave_specs
                )
                self.renderizar_grafico_caracteristica(
                    dados_cep,
                    produto,
                    indice,
                    titulo,
                    chave_specs,
                )

    def renderizar_indices_capacidade(
        self, dados_cep, produto, indice_caracteristica, titulo, chave_specs
    ):
        indice_valor = indice_caracteristica + 3
        registros = [
            registro for registro in dados_cep
            if registro[2] == produto and registro[indice_valor] is not None
        ]
        valores = [float(registro[indice_valor]) for registro in registros]
        if len(valores) < 2:
            st.info(f"São necessárias ao menos duas medições de {titulo} para calcular Cp, Cpk, Pp e Ppk.")
            return

        inferior, superior = map(float, self.specs[produto]["Limites"][chave_specs])
        media = sum(valores) / len(valores)
        desvio_total = math.sqrt(
            sum((valor - media) ** 2 for valor in valores) / (len(valores) - 1)
        )
        indice_amplitude = indice_caracteristica + 8
        amplitudes = [
            float(registro[indice_amplitude]) for registro in registros
            if registro[indice_amplitude] is not None
        ]
        tamanho_amostra = int(self.config.get("tamanho_amostra", 5))
        d2 = self.CONSTANTE_D2.get(tamanho_amostra)
        rbarra = sum(amplitudes) / len(amplitudes) if amplitudes else None
        desvio_intragrupo = rbarra / d2 if rbarra is not None and d2 else None

        def cp(desvio):
            return (superior - inferior) / (6 * desvio) if desvio and desvio > 0 else None

        def cpk(desvio):
            return min(superior - media, media - inferior) / (3 * desvio) if desvio and desvio > 0 else None

        cp_valor, cpk_valor = cp(desvio_intragrupo), cpk(desvio_intragrupo)
        pp_valor, ppk_valor = cp(desvio_total), cpk(desvio_total)
        formatado = lambda valor: "—" if valor is None else f"{valor:.3f}"
        colunas = st.columns(4)
        for coluna, rotulo, valor, detalhe in (
            (colunas[0], "Cp", cp_valor, "σ = R̄ / d₂"),
            (colunas[1], "Cpk", cpk_valor, "σ = R̄ / d₂"),
            (colunas[2], "Pp", pp_valor, "σ = desvio padrão total"),
            (colunas[3], "Ppk", ppk_valor, "σ = desvio padrão total"),
        ):
            with coluna:
                st.metric(rotulo, formatado(valor), help=detalhe)
        st.caption(
            f"{titulo}: n = {len(valores)} · média = {media:.4f} · "
            f"R̄ = {rbarra:.4f}" if rbarra is not None else
            f"{titulo}: n = {len(valores)} · média = {media:.4f} · sem amplitudes registradas; Cp/Cpk indisponíveis"
        )

    def renderizar_grafico_caracteristica(
        self,
        dados_cep,
        produto,
        indice_caracteristica,
        titulo,
        chave_specs,
    ):
        indice_valor = indice_caracteristica + 3
        amostras_produto = [
            registro
            for registro in dados_cep
            if registro[2] == produto and registro[indice_valor] is not None
        ]
        if not amostras_produto:
            st.info("Não há medições dessa característica para o produto no período selecionado.")
            return

        valores = sorted(float(registro[indice_valor]) for registro in amostras_produto)

        medidas = self.specs[produto]["Medidas"]
        limites = self.specs[produto]["Limites"]
        limite_inferior, limite_superior = map(float, limites[chave_specs])
        alvo = float(medidas[chave_specs])
        quantidade = len(valores)
        media = sum(valores) / quantidade
        desvio = (
            math.sqrt(sum((valor - media) ** 2 for valor in valores) / (quantidade - 1))
            if quantidade > 1
            else 0.0
        )

        histograma = self.calcular_histograma(valores)
        dominio_minimo = min(valores[0], limite_inferior, alvo)
        dominio_maximo = max(valores[-1], limite_superior, alvo)
        curva_normal = pd.DataFrame(columns=["Valor", "Frequência estimada"])
        if desvio > 0:
            largura_intervalo = 0.1
            pontos_curva = [
                dominio_minimo
                + (dominio_maximo - dominio_minimo) * indice / 199
                for indice in range(200)
            ]
            curva_normal = pd.DataFrame(
                {
                    "Valor": pontos_curva,
                    "Frequência estimada": [
                        quantidade
                        * largura_intervalo
                        * math.exp(-0.5 * ((valor - media) / desvio) ** 2)
                        / (desvio * math.sqrt(2 * math.pi))
                        for valor in pontos_curva
                    ],
                }
            )

        margem = (dominio_maximo - dominio_minimo) * 0.05
        if margem == 0:
            margem = 0.5
        dominio_grafico = [dominio_minimo - margem, dominio_maximo + margem]
        primeiro_quartil = float(pd.Series(valores).quantile(0.25))
        terceiro_quartil = float(pd.Series(valores).quantile(0.75))
        amplitude_interquartilica = terceiro_quartil - primeiro_quartil
        limite_bigode_inferior = primeiro_quartil - 1.5 * amplitude_interquartilica
        limite_bigode_superior = terceiro_quartil + 1.5 * amplitude_interquartilica
        observacoes_df = pd.DataFrame(
            [
                {
                    "Grupo": "Medições CEP",
                    "Valor": valor,
                    "Classificação": (
                        "Outlier"
                        if valor < limite_bigode_inferior or valor > limite_bigode_superior
                        else "Dentro dos limites dos bigodes"
                    ),
                }
                for indice, valor in enumerate(valores)
            ]
        )
        extremos_bigodes = pd.DataFrame(
            [
                {
                    "Grupo": "Medições CEP",
                    "Extremo": "Mínimo do bigode",
                    "Valor": min(valor for valor in valores if valor >= limite_bigode_inferior),
                },
                {
                    "Grupo": "Medições CEP",
                    "Extremo": "Máximo do bigode",
                    "Valor": max(valor for valor in valores if valor <= limite_bigode_superior),
                },
            ]
        )
        minimo_bigode = float(extremos_bigodes.iloc[0]["Valor"])
        maximo_bigode = float(extremos_bigodes.iloc[1]["Valor"])
        pontos_serie = [
            {
                "value": [float(row.Valor), 0],
                "name": row.Classificação,
                "itemStyle": {
                    "color": "#0f766e" if row.Classificação == "Outlier" else "#5eead4",
                    "borderColor": "#111827",
                    "borderWidth": 1,
                },
            }
            for row in observacoes_df.itertuples()
        ]
        histograma_pontos = [
            [float(row.Peso), int(row.Ocorrências)] for row in histograma.itertuples()
        ]
        curva_pontos = [
            [float(valor), float(frequencia)]
            for valor, frequencia in curva_normal.itertuples(index=False, name=None)
        ]
        referencias = [
            {
                "xAxis": limite_inferior,
                "name": "Limite inferior",
                "lineStyle": {"color": "#1e3a8a", "width": 2, "type": "dashed"},
                "label": {"color": "#1e3a8a"},
            },
            {
                "xAxis": alvo,
                "name": "Valor alvo",
                "lineStyle": {"color": "#7e22ce", "width": 2.5, "type": "dashed"},
                "label": {"color": "#7e22ce"},
            },
            {
                "xAxis": limite_superior,
                "name": "Limite superior",
                "lineStyle": {"color": "#1e3a8a", "width": 2, "type": "dashed"},
                "label": {"color": "#1e3a8a"},
            },
        ]
        grafico = {
            "animation": True,
            "animationDuration": 1000,
            "animationEasing": "cubicOut",
            "animationDurationUpdate": 600,
            "grid": [
                {"left": 64, "right": 28, "top": 18, "height": "40%"},
                {"left": 64, "right": 28, "top": "58%", "bottom": 48},
            ],
            "tooltip": {"trigger": "item"},
            "xAxis": [
                {
                    "type": "value",
                    "min": dominio_grafico[0],
                    "max": dominio_grafico[1],
                    "gridIndex": 0,
                    "axisLabel": {"show": False},
                    "axisTick": {"show": False},
                    "axisLine": {"show": False},
                    "splitLine": {"show": False},
                },
                {
                    "type": "value",
                    "min": dominio_grafico[0],
                    "max": dominio_grafico[1],
                    "gridIndex": 1,
                    "name": "Peso",
                    "splitLine": {"show": False},
                },
            ],
            "yAxis": [
                {
                    "type": "value",
                    "min": -0.7,
                    "max": 0.7,
                    "gridIndex": 0,
                    "axisLabel": {"show": False},
                    "axisTick": {"show": False},
                    "axisLine": {"show": False},
                    "splitLine": {"show": False},
                },
                {
                    "type": "value",
                    "gridIndex": 1,
                    "name": "Quantidade de registros",
                    "min": 0,
                    "splitLine": {"lineStyle": {"color": "#e2e8f0"}},
                },
            ],
            "series": [
                {
                    "name": "Medições CEP",
                    "type": "scatter",
                    "xAxisIndex": 0,
                    "yAxisIndex": 0,
                    "data": pontos_serie,
                    "symbolSize": 8,
                    "z": 4,
                    "tooltip": {"formatter": "{b}: {c}"},
                    "markArea": {
                        "silent": True,
                        "itemStyle": {
                            "color": "#99f6e4",
                            "opacity": 0.9,
                            "borderColor": "#111827",
                            "borderWidth": 2,
                        },
                        "data": [[
                            {"xAxis": primeiro_quartil, "yAxis": -0.18},
                            {"xAxis": terceiro_quartil, "yAxis": 0.18},
                        ]],
                    },
                    "markLine": {
                        "silent": True,
                        "symbol": "none",
                        "data": [
                            {"xAxis": minimo_bigode, "lineStyle": {"color": "#111827", "width": 2}},
                            {"xAxis": maximo_bigode, "lineStyle": {"color": "#111827", "width": 2}},
                            {"xAxis": float(pd.Series(valores).median()), "lineStyle": {"color": "#b91c1c", "width": 4}},
                        ],
                    },
                },
                {
                    "name": "Média",
                    "type": "scatter",
                    "xAxisIndex": 0,
                    "yAxisIndex": 0,
                    "data": [
                        {
                            "name": "Média",
                            "value": [media, 0],
                            "tooltip": {"formatter": f"Média: {media:.2f}"},
                        }
                    ],
                    "symbol": "diamond",
                    "symbolSize": 15,
                    "itemStyle": {"color": "#0891b2", "borderColor": "#ffffff", "borderWidth": 2},
                },
                {
                    "name": "Frequência observada",
                    "type": "bar",
                    "xAxisIndex": 1,
                    "yAxisIndex": 1,
                    "data": histograma_pontos,
                    "barWidth": 10,
                    "itemStyle": {
                        "color": "#5eead4",
                        "borderColor": "#0f766e",
                        "borderWidth": 1,
                        "borderRadius": 0,
                    },
                    "markLine": {
                        "symbol": "none",
                        "label": {"show": True},
                        "lineStyle": {"type": "dashed", "width": 1.5},
                        "data": referencias,
                    },
                },
                {
                    "name": "Curva normal estimada",
                    "type": "line",
                    "xAxisIndex": 1,
                    "yAxisIndex": 1,
                    "data": curva_pontos,
                    "showSymbol": False,
                    "smooth": True,
                    "lineStyle": {"color": "#0f766e", "width": 2.5},
                },
            ],
        }

        st.caption(
            f"Média = {media:.4f} · variância amostral = {desvio ** 2:.4f} · "
            f"alvo = {alvo:g} · limite inferior = {limite_inferior:g} · "
            f"limite superior = {limite_superior:g} · n = {quantidade}. "
            "Cada barra representa um peso registrado no CEP; a altura indica quantas vezes ele aparece. "
            "A curva normal usa a média e a variância amostral, escaladas para a frequência do histograma. "
            "A distribuição consolida os registros das duas máquinas."
        )
        st.echarts_chart(
            grafico,
            alt=(
                f"Frequência dos valores de {titulo} para {produto}, mostrando a quantidade de "
                "boxplot, frequência por valor, curva normal estimada e limites de especificação."
            ),
            height=500,
        )

    @staticmethod
    def calcular_histograma(valores):
        """Conta quantas vezes cada valor medido aparece no CEP."""
        return (
            pd.Series(valores, dtype="float64")
            .value_counts()
            .sort_index()
            .rename_axis("Peso")
            .rename("Ocorrências")
            .reset_index()
        )


Capacidade()
