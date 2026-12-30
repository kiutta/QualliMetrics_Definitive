import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

from App.Services.Service_database.database_service import DatabaseService
from App.Services.Services_produtividade.Constructor import Constructor
from App.Services.Services_produtividade.produtividade_calculos import ProdutividadeCalculos


CORES_PRODUTOS = {
    "Black": "#1f2937",
    "Big": "#2563eb",
    "80x60": "#eab308",
    "60x60": "#16a34a",
}
CORES_PRODUTOS_EXTRA = ["#db2777", "#7c3aed", "#0891b2", "#ea580c", "#4d7c0f"]


def montar_series_grafico_produtividade(dados):
    produtos = sorted(
        {
            str(linha[chave])
            for linha in dados
            for chave in ("M1 Produto", "M2 Produto")
            if linha.get(chave)
        }
    )
    cores = dict(CORES_PRODUTOS)
    for produto in produtos:
        if produto not in cores:
            cores[produto] = CORES_PRODUTOS_EXTRA[
                len([nome for nome in cores if nome not in CORES_PRODUTOS])
                % len(CORES_PRODUTOS_EXTRA)
            ]

    serie_meta = [
        {"value": [linha["Dia"], float(linha["Meta acumulada"])]}
        for linha in dados
    ]
    serie_total = [
        {"value": [linha["Dia"], float(linha["Producao total"])]}
        for linha in dados
    ]
    series = [
        {
            "type": "line",
            "name": "Meta",
            "data": serie_meta,
            "encode": {"x": 0, "y": 1},
            "symbol": "none",
            "lineStyle": {"color": "#f97316", "width": 2, "type": "dashed"},
            "itemStyle": {"color": "#f97316"},
        },
        {
            "type": "line",
            "name": "Produção total",
            "data": serie_total,
            "encode": {"x": 0, "y": 1},
            "symbol": "circle",
            "symbolSize": 6,
            "lineStyle": {"color": "#9333ea", "width": 3},
            "itemStyle": {"color": "#9333ea"},
            "markLine": {
                "symbol": ["none", "none"],
                "silent": True,
                "lineStyle": {"color": "rgba(148,163,184,.75)", "type": "dashed"},
                "label": {"show": True, "formatter": "Hoje", "position": "insideEndTop"},
                "data": [{"xAxis": date.today().strftime("%d/%m")}],
            },
        },
    ]

    for maquina, cor_linha, simbolo in (
        ("M1", "#2563eb", "circle"),
        ("M2", "#0f766e", "triangle"),
    ):
        pontos = []
        segmentos = []
        ponto_anterior = None
        for linha in dados:
            produto = str(linha.get(f"{maquina} Produto", ""))
            ponto = {
                "value": [linha["Dia"], float(linha[maquina]), produto or "Sem produção"],
                "name": produto or "Sem produção",
                "itemStyle": {
                    "color": cores.get(produto, cor_linha),
                    "borderColor": "#111827",
                    "borderWidth": 0.5,
                },
            }
            pontos.append(ponto)
            if ponto_anterior is not None:
                cor_segmento = cores.get(produto, cor_linha)
                estilo_segmento = {"color": cor_segmento, "width": 3}
                segmentos.append(
                    [
                        {
                            "coord": [ponto_anterior["Dia"], float(ponto_anterior[maquina])],
                            "lineStyle": estilo_segmento,
                        },
                        {
                            "coord": [linha["Dia"], float(linha[maquina])],
                            "lineStyle": estilo_segmento,
                        },
                    ]
                )
            ponto_anterior = linha
        series.append(
            {
                "type": "line",
                "name": maquina,
                "data": pontos,
                "encode": {"x": 0, "y": 1},
                "symbol": simbolo,
                "symbolSize": 9,
                "lineStyle": {"color": cor_linha, "width": 0, "opacity": 0},
                "itemStyle": {"color": cor_linha},
                "markLine": {
                    "symbol": ["none", "none"],
                    "silent": True,
                    "label": {"show": False},
                    "lineStyle": {"color": cor_linha, "width": 2},
                    "data": segmentos,
                },
            }
        )
    return series, cores


def adicionar_series_categorias(series, dados_categorias):
    cores = ["#db2777", "#7c3aed", "#0891b2", "#ea580c", "#4d7c0f", "#64748b"]
    for indice, (produto, pacote) in enumerate(ProdutividadeCalculos.CATEGORIAS_PRODUTO):
        chave = f"{produto}|{pacote}"
        cor = cores[indice % len(cores)]
        for tipo, prefixo, estilo in (("Produção", "Produção", "solid"), ("Meta", "Meta", "dashed")):
            campo = f"{prefixo} {chave}"
            series.append({
                "type": "line", "name": f"{produto} {pacote} — {tipo}",
                "data": [{"value": [dia, float(valores.get(campo, 0.0))]} for dia, valores in dados_categorias.items()],
                "encode": {"x": 0, "y": 1}, "symbol": "none",
                "lineStyle": {"color": cor, "width": 1.6 if tipo == "Produção" else 1.2, "type": estilo, "opacity": 0.9 if tipo == "Produção" else 0.65},
            })


class Produtividade:
    def __init__(self):
        self.constructor = Constructor()
        self.database_service = DatabaseService()
        self.database_service.preencher_calendario_mes_atual()
        self.config = self.carregar_config()
        self.META_MENSAL = float(self.config.get("meta_mensal", sum(self.config.get("meta_produtos_mensal", {}).values())))
        self.atualizar_metas_semanais()
        self.config = self.carregar_config()

        periodo = st.segmented_control(
            "Período da produtividade",
            ["Mensal", "Semanal"],
            default="Mensal",
            selection_mode="single",
            label_visibility="collapsed",
            key="produtividade_periodo",
        )

        st.title("Produtividade")

        if periodo == "Mensal":
            produtividade_tab, comparativo_tab = st.tabs(
                ["Produtividade", "Comparativo"]
            )

            self.produtividade_mensal(produtividade_tab)
            self.comparativo_mensal(comparativo_tab)
        else:
            produtividade_tab, comparativo_tab = st.tabs(
                ["Produtividade", "Comparativo"]
            )

            self.produtividade_semanal(produtividade_tab)
            self.comparativo_semanal(comparativo_tab)

    def carregar_config(self):
        config_path = Path(__file__).resolve().parents[1] / "Json" / "Config.json"

        with config_path.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)

        return config

    def producao_mes_atual(self) -> int:
        database_path = (
            Path(__file__).resolve().parents[1]
            / "Database"
            / "quallimetrics.db"
        )

        with sqlite3.connect(database_path) as connection:
            return ProdutividadeCalculos.producao_mes_atual(connection)

    def atualizar_metas_semanais(self) -> tuple[list[float], list[float]]:
        """Atualiza as metas semanais por categoria sem sobrescrevê-las com o total agregado."""
        from App.Templates.configuracao import Configuracao

        referencia = date.today()
        config_path = Path(__file__).resolve().parents[1] / "Json" / "Config.json"
        config = self.carregar_config()
        categorias = ProdutividadeCalculos.CATEGORIAS_PRODUTO
        metas_individuais = config.get("meta_produtos_mensal", {})
        chaves_esperadas = {f"{produto}|{pacote}" for produto, pacote in categorias}

        # Configurações antigas ainda sem as seis metas individuais permanecem intactas.
        if not chaves_esperadas.issubset(metas_individuais):
            return (
                [float(valor) for valor in config.get("meta_semanal_0", [])],
                [float(valor) for valor in config.get("meta_semanal", [])],
            )

        Configuracao.atualizar_metas_semanais(config, referencia)
        with config_path.open("w", encoding="utf-8") as config_file:
            json.dump(config, config_file, ensure_ascii=False, indent=4)
            config_file.write("\n")

        return (
            [float(valor) for valor in config.get("meta_semanal_0", [])],
            [float(valor) for valor in config.get("meta_semanal", [])],
        )

    def produtividade_mensal(self, tab):
        producao_mes = self.producao_mes_atual()
        percentual_meta = ProdutividadeCalculos.aderencia_real(
            producao_real=producao_mes,
            meta=self.META_MENSAL,
        )
        referencia = date.today()
        semanas_meta = self.database_service.semanas_mes(referencia)
        config_path = Path(__file__).resolve().parents[1] / "Json" / "Config.json"
        with config_path.open("r", encoding="utf-8") as config_file:
            config_semanal = json.load(config_file)
        metas_anteriores = [
            float(valor)
            for valor in config_semanal.get(
                "meta_semanal_0", config_semanal.get("meta_semanal", [])
            )
        ]
        database_path = Path(__file__).resolve().parents[1] / "Database" / "quallimetrics.db"
        with sqlite3.connect(database_path) as connection:
            producoes_semanais = ProdutividadeCalculos.producao_por_semanas(
                connection,
                semanas_meta,
            )
        impacto_medio, impactos_semanais = (
            ProdutividadeCalculos.impacto_medio_variacoes_distribuidas(
                metas_anteriores,
                producoes_semanais,
                semanas_meta,
                referencia,
            )
        )
        detalhes_variacao = " · ".join(
            f"Semana {item['semana']}: {item['meta_anterior']:,.0f} → "
            f"{item['meta_nova']:,.0f} ({item['impacto']:+.1f}%)"
            for item in impactos_semanais
        )
        if not detalhes_variacao:
            detalhes_variacao = "Nenhuma meta semanal futura foi alterada."

        with tab:
            card1, card2, card3, card4 = st.columns(4)

            with card1:
                meta_formatada = f"{self.META_MENSAL:,.0f}".replace(",", ".")

                metas_mensais_produto = self.config.get("meta_produtos_mensal", {})
                inicio_mes = referencia.replace(day=1)
                if referencia.month == 12:
                    inicio_proximo_mes = referencia.replace(
                        year=referencia.year + 1, month=1, day=1
                    )
                else:
                    inicio_proximo_mes = referencia.replace(
                        month=referencia.month + 1, day=1
                    )
                database_path = (
                    Path(__file__).resolve().parents[1]
                    / "Database"
                    / "quallimetrics.db"
                )
                with sqlite3.connect(database_path) as connection:
                    producoes_mensais_produto = connection.execute(
                        """
                        SELECT TRIM(Produto), TRIM(Tipo_Pacote), COALESCE(SUM(Producao), 0)
                        FROM Producao
                        WHERE date(Data) >= date(?) AND date(Data) < date(?)
                        GROUP BY TRIM(Produto), TRIM(Tipo_Pacote)
                        """,
                        (inicio_mes.isoformat(), inicio_proximo_mes.isoformat()),
                    ).fetchall()

                producao_mensal_por_categoria = {
                    f"{produto}|{pacote}": float(quantidade or 0)
                    for produto, pacote, quantidade in producoes_mensais_produto
                }
                linhas_hover_mensal = []
                for produto, pacote in ProdutividadeCalculos.CATEGORIAS_PRODUTO:
                    chave = f"{produto}|{pacote}"
                    meta_categoria = float(metas_mensais_produto.get(chave, 0.0))
                    produzido_categoria = producao_mensal_por_categoria.get(chave, 0.0)
                    percentual_categoria = (
                        produzido_categoria / meta_categoria * 100
                        if meta_categoria > 0
                        else 0.0
                    )
                    linhas_hover_mensal.append(
                        f"{produto} {pacote} — Meta: {meta_categoria:,.0f}; "
                        f"produzido: {produzido_categoria:,.0f}; "
                        f"{percentual_categoria:.2f}%"
                    )

                self.constructor.indicator_card(
                    titulo="Meta mensal",
                    valor=meta_formatada,
                    delta=(
                        f"{producao_mes:,.0f}".replace(",", ".")
                        + f" · {percentual_meta:.1f}% da meta"
                    ),
                    hover="\n".join(linhas_hover_mensal).replace(",", "."),
                    key="meta_mensal_card",
                )

            with card2:
                dias_uteis_mes = self.database_service.dias_uteis_mes()
                dias_uteis_decorridos = self.database_service.dias_uteis_decorridos()

                producao_esperada = 0.0
                media_meta_diaria = 0.0
                if dias_uteis_mes > 0:
                    media_meta_diaria = self.META_MENSAL / dias_uteis_mes
                    producao_esperada = media_meta_diaria * dias_uteis_decorridos

                aderencia_real = ProdutividadeCalculos.aderencia_real_mensal(
                    producao_real=producao_mes,
                    meta_mensal=self.META_MENSAL,
                    dias_uteis_mes=dias_uteis_mes,
                    dias_uteis_decorridos=dias_uteis_decorridos,
                )

                sinal = "+" if aderencia_real >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Aderência real",
                    valor=f"{sinal}{aderencia_real:.1f}%",
                    delta=f"{sinal}{aderencia_real:.1f} p.p.",
                    help=(
                        "Cálculo: (produção realizada - produção esperada) "
                        "÷ meta mensal × 100."
                    ),
                )

            with card3:
                self.constructor.indicator_card(
                    titulo="Variação média das metas seguintes",
                    valor=f"{impacto_medio:+.1f}%",
                    delta=f"{impacto_medio:+.1f}%",
                    delta_color="inverse",
                    help=(
                        "Média da diferença percentual entre as novas metas semanais "
                        "e as metas anteriores. Déficit aumenta; produção acima da meta reduz."
                    ),
                )

            with card4:
                config_path = Path(__file__).resolve().parents[1] / "Json" / "Config.json"
                with config_path.open("r", encoding="utf-8") as config_file:
                    config_saturacao = json.load(config_file)

                dias_uteis_mes = self.database_service.dias_uteis_mes()
                capacidade_m1 = float(config_saturacao["capacidade_M1"])
                capacidade_m2 = float(config_saturacao["capacidade_M2"])
                horas_planejadas = float(config_saturacao["horas_planejadas_dia"])

                saturacao_mensal = ProdutividadeCalculos.saturacao_mensal(
                    meta_mensal=self.META_MENSAL,
                    capacidade_m1=capacidade_m1,
                    capacidade_m2=capacidade_m2,
                    horas_planejadas_dia=horas_planejadas,
                    dias_trabalhaveis_mes=dias_uteis_mes,
                )

                capacidade_total = (
                    (capacidade_m1 + capacidade_m2)
                    * horas_planejadas
                    * 60
                    * dias_uteis_mes
                )
                delta_saturacao = saturacao_mensal - 100

                razao_saturacao = self.META_MENSAL / capacidade_total if capacidade_total > 0 else 0.0
                accent = "danger" if razao_saturacao > 1 else "success"

                sinal = "+" if delta_saturacao >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Saturação mensal",
                    valor=f"{saturacao_mensal:.1f}%",
                    delta=f"{sinal}{delta_saturacao:.1f} p.p.",
                    hover=(
                        f"Meta mensal / capacidade produtiva mensal: "
                        f"{self.META_MENSAL:,.0f} / {capacidade_total:,.0f} "
                        f"= {razao_saturacao:.2f}"
                    ).replace(",", "."),
                    key="saturacao_mensal_card",
                    accent=accent,
                    delta_color="inverse",
                )

            self.grafico_produtividade()

    def grafico_produtividade(self):
        referencia = date.today()
        inicio_mes = referencia.replace(day=1)
        ultimo_dia = (
            date(referencia.year + 1, 1, 1)
            if referencia.month == 12
            else date(referencia.year, referencia.month + 1, 1)
        ) - timedelta(days=1)

        dias_uteis = {
            dia["data"]
            for dia in self.database_service.calendario_mes(referencia)
            if int(dia["util"]) == 1
        }

        database_path = (
            Path(__file__).resolve().parents[1]
            / "Database"
            / "quallimetrics.db"
        )

        with sqlite3.connect(database_path) as connection:
            dados = ProdutividadeCalculos.dados_grafico_produtividade(
                connection=connection,
                data_inicio=inicio_mes,
                data_fim=ultimo_dia,
                meta_mensal=self.META_MENSAL,
                dias_uteis=dias_uteis,
            )

        series, cores_produtos = montar_series_grafico_produtividade(dados)
        with sqlite3.connect(database_path) as connection:
            dados_categorias = ProdutividadeCalculos.dados_grafico_categorias(
                connection, inicio_mes, ultimo_dia, dias_uteis,
                self.config.get("meta_produtos_mensal", {}),
            )
        limite_y = max(
            [
                float(linha[chave])
                for linha in dados
                for chave in ("Meta acumulada", "Producao total", "M1", "M2")
            ] or [1.0]
        )
        limite_y = max(limite_y * 1.08, 1.0)
        for indice_serie, maquina, cor_faixa in (
            (2, "M1", "rgba(147, 197, 253, 0.38)"),
            (3, "M2", "rgba(134, 239, 172, 0.38)"),
        ):
            indices_c7 = [
                indice
                for indice, linha in enumerate(dados)
                if linha.get(f"{maquina} C/7")
            ]
            intervalos = []
            for indice in indices_c7:
                if intervalos and indice == intervalos[-1][1] + 1:
                    intervalos[-1][1] = indice
                else:
                    intervalos.append([indice, indice])
            if intervalos:
                series[indice_serie]["markArea"] = {
                    "silent": True,
                    "itemStyle": {"color": cor_faixa, "borderWidth": 0},
                    "data": [
                        [
                            {"xAxis": inicio - 0.5, "yAxis": 0},
                            {"xAxis": fim + 0.5, "yAxis": limite_y},
                        ]
                        for inicio, fim in intervalos
                    ],
                }
        st.echarts_chart(
            {
                "legend": {"show": False},
                "tooltip": {"trigger": "axis"},
                "xAxis": {
                    "type": "category",
                    "name": "Dia",
                    "data": [linha["Dia"] for linha in dados],
                },
                "yAxis": {"max": limite_y},
                "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                "series": series,
            },
            alt="Meta, produção total e produção acumulada de M1 e M2; a cor dos pontos de cada máquina indica o produto registrado no dia.",
            height=420,
        )
        if cores_produtos:
            legenda_produtos = " · ".join(
                f"<span style='color:{cor}'>●</span> {produto}"
                for produto, cor in cores_produtos.items()
                if produto in {
                    str(linha[chave])
                    for linha in dados
                    for chave in ("M1 Produto", "M2 Produto")
                    if linha.get(chave)
                }
            )
            st.markdown(
                f"<div style='font-size:0.85rem;color:#475569'>Cor dos pontos por produto: {legenda_produtos}</div>",
                unsafe_allow_html=True,
            )

    def comparativo_mensal(self, tab):
        with tab:
            referencia = date.today()
            inicio_mes = referencia.replace(day=1)
            dias_uteis_decorridos = self.database_service.dias_uteis_decorridos(referencia)

            database_path = (
                Path(__file__).resolve().parents[1]
                / "Database"
                / "quallimetrics.db"
            )

            with sqlite3.connect(database_path) as connection:
                producao_por_maquina = {
                    row[0]: int(row[1])
                    for row in connection.execute(
                        """
                        SELECT Maquina, COALESCE(SUM(Producao), 0)
                        FROM Producao
                        WHERE date(Data) BETWEEN date(?) AND date(?)
                        GROUP BY Maquina
                        """,
                        (inicio_mes.isoformat(), referencia.isoformat()),
                    ).fetchall()
                }

            horas_planejadas = float(self.config["horas_planejadas_dia"])
            producao_m1 = producao_por_maquina.get("M1", 0)
            producao_m2 = producao_por_maquina.get("M2", 0)

            velocidade_m1 = ProdutividadeCalculos.velocidade_media_maquina(
                producao_m1,
                dias_uteis_decorridos,
                horas_planejadas,
            )
            velocidade_m2 = ProdutividadeCalculos.velocidade_media_maquina(
                producao_m2,
                dias_uteis_decorridos,
                horas_planejadas,
            )

            velocidade_esperada_m1 = float(self.config["capacidade_M1"])
            velocidade_esperada_m2 = float(self.config["capacidade_M2"])

            diferenca_m1 = ProdutividadeCalculos.diferenca_percentual_velocidade(
                velocidade_m1,
                velocidade_esperada_m1,
            )
            diferenca_m2 = ProdutividadeCalculos.diferenca_percentual_velocidade(
                velocidade_m2,
                velocidade_esperada_m2,
            )

            card_m1, card_m2 = st.columns(2)

            with card_m1:
                sinal_m1 = "+" if diferenca_m1 >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Velocidade média M1",
                    valor=f"{velocidade_m1:,.2f} unidades/min",
                    delta=f"{sinal_m1}{diferenca_m1:.1f}%",
                    hover=(
                        f"Velocidade esperada: {velocidade_esperada_m1:,.2f} unidades/min. "
                        f"Diferença: {sinal_m1}{diferenca_m1:.1f}%."
                    ).replace(",", "."),
                    key="velocidade_media_m1",
                )

            with card_m2:
                sinal_m2 = "+" if diferenca_m2 >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Velocidade média M2",
                    valor=f"{velocidade_m2:,.2f} unidades/min",
                    delta=f"{sinal_m2}{diferenca_m2:.1f}%",
                    hover=(
                        f"Velocidade esperada: {velocidade_esperada_m2:,.2f} unidades/min. "
                        f"Diferença: {sinal_m2}{diferenca_m2:.1f}%."
                    ).replace(",", "."),
                    key="velocidade_media_m2",
                )

            producao_total = producao_m1 + producao_m2

            dados_contribuicao = []
            if producao_total > 0:
                dados_contribuicao = [
                    {"name": "M1", "value": producao_m1},
                    {"name": "M2", "value": producao_m2},
                ]

            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
                    "legend": {"bottom": 0},
                    "series": [
                        {
                            "type": "pie",
                            "name": "Contribuição por máquina",
                            "radius": ["35%", "70%"],
                            "avoidLabelOverlap": True,
                            "label": {"show": True, "formatter": "{b}: {d}%"},
                            "data": dados_contribuicao,
                        }
                    ],
                },
                alt="Contribuição percentual da produção acumulada de M1 e M2.",
                height=420,
            )

    def semana_atual(self):
        referencia = date.today()
        semanas = self.database_service.semanas_mes(referencia)

        for indice, semana in enumerate(semanas):
            datas = [dia["data"] for dia in semana]
            if min(datas) <= referencia <= max(datas):
                return indice, semana

        return 0, semanas[0] if semanas else []

    def producao_semana_atual(self, semana):
        inicio = min(dia["data"] for dia in semana)
        fim = max(dia["data"] for dia in semana)
        database_path = Path(__file__).resolve().parents[1] / "Database" / "quallimetrics.db"

        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                """
                SELECT COALESCE(SUM(Producao), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                  AND date(Data) <= date(?)
                """,
                (inicio.isoformat(), fim.isoformat(), date.today().isoformat()),
            ).fetchone()

        return int(row[0] if row else 0)

    def produtividade_semanal(self, tab):
        referencia = date.today()
        indice_semana, semana = self.semana_atual()

        datas_semana = [dia["data"] for dia in semana]
        dias_uteis_semana = [dia for dia in semana if int(dia["util"]) == 1]
        dias_uteis_decorridos = sum(
            1 for dia in dias_uteis_semana
            if dia["data"] <= referencia
        )
        dias_restantes = sum(
            1 for dia in dias_uteis_semana
            if dia["data"] >= referencia
        )

        metas_semanais = [
            float(valor)
            for valor in self.config.get("meta_semanal", [])
        ]
        if indice_semana < len(metas_semanais):
            meta_semanal = metas_semanais[indice_semana]
        else:
            meta_semanal = 0.0

        producao_semana = self.producao_semana_atual(semana)
        producao_esperada = 0.0
        if dias_uteis_semana:
            producao_esperada = (
                meta_semanal / len(dias_uteis_semana)
            ) * dias_uteis_decorridos

        deficit = producao_semana - producao_esperada
        aderencia_semanal = (
            ((producao_semana - producao_esperada) / meta_semanal) * 100
            if meta_semanal > 0
            else 0.0
        )

        capacidade_m1 = float(self.config["capacidade_M1"])
        capacidade_m2 = float(self.config["capacidade_M2"])
        horas_planejadas = float(self.config["horas_planejadas_dia"])

        denominador_saturacao = (
            (capacidade_m1 + capacidade_m2)
            * horas_planejadas
            * 60
            * dias_restantes
        )
        saturacao_semanal = (
            ((meta_semanal - producao_semana) / denominador_saturacao) * 100
            if denominador_saturacao > 0
            else 0.0
        )

        with tab:
            card1, card2, card3, card4 = st.columns(4)

            with card1:
                capacidade_semanal = (
                    (float(self.config["capacidade_M1"]) + float(self.config["capacidade_M2"]))
                    * float(self.config["horas_planejadas_dia"])
                    * 60
                    * len(dias_uteis_semana)
                )

                razao_semanal = (
                    meta_semanal / capacidade_semanal
                    if capacidade_semanal > 0
                    else 0.0
                )

                metas_base = [
                    float(valor) for valor in self.config.get("meta_semanal_0", [])
                ]
                meta_anterior = (
                    metas_base[indice_semana]
                    if indice_semana < len(metas_base)
                    else meta_semanal
                )
                diferenca_meta_percentual = (
                    (meta_semanal / meta_anterior - 1) * 100
                    if meta_anterior != 0
                    else 0.0
                )

                metas_por_produto = self.config.get("meta_semanal_produtos", {})
                database_path = (
                    Path(__file__).resolve().parents[1]
                    / "Database"
                    / "quallimetrics.db"
                )
                inicio_semana = min(dia["data"] for dia in semana)
                fim_semana = max(dia["data"] for dia in semana)
                with sqlite3.connect(database_path) as connection:
                    producoes_por_produto = connection.execute(
                        """
                        SELECT TRIM(Produto), TRIM(Tipo_Pacote), COALESCE(SUM(Producao), 0)
                        FROM Producao
                        WHERE date(Data) BETWEEN date(?) AND date(?)
                        GROUP BY TRIM(Produto), TRIM(Tipo_Pacote)
                        """,
                        (inicio_semana.isoformat(), fim_semana.isoformat()),
                    ).fetchall()

                producao_por_categoria = {
                    f"{produto}|{pacote}": float(quantidade or 0)
                    for produto, pacote, quantidade in producoes_por_produto
                }
                linhas_hover = []
                for produto, pacote in ProdutividadeCalculos.CATEGORIAS_PRODUTO:
                    chave = f"{produto}|{pacote}"
                    metas_categoria = metas_por_produto.get(chave, [])
                    meta_categoria = (
                        float(metas_categoria[indice_semana])
                        if indice_semana < len(metas_categoria)
                        else 0.0
                    )
                    produzido_categoria = producao_por_categoria.get(chave, 0.0)
                    percentual_categoria = (
                        produzido_categoria / meta_categoria * 100
                        if meta_categoria > 0
                        else 0.0
                    )
                    linhas_hover.append(
                        f"{produto} {pacote} — Meta: {meta_categoria:,.0f}; "
                        f"produzido: {produzido_categoria:,.0f}; "
                        f"{percentual_categoria:.2f}%"
                    )

                self.constructor.indicator_card(
                    titulo="Meta semanal",
                    valor=f"{meta_semanal:,.0f}".replace(",", "."),
                    delta=producao_semana,
                    hover="\n".join(linhas_hover).replace(",", "."),
                    key="meta_semanal_card",
                )

            with card2:
                sinal = "+" if aderencia_semanal >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Aderência real semanal",
                    valor=f"{sinal}{aderencia_semanal:.1f}%",
                    delta=f"{sinal}{aderencia_semanal:.1f} p.p.",
                    help=(
                        "Cálculo: (produção atual - produção esperada) ÷ meta semanal × 100."
                    ),
                )

            with card3:
                sinal_deficit = "+" if deficit >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Déficit semanal",
                    valor=f"{sinal_deficit}{deficit:,.0f}".replace(",", "."),
                    delta=f"{sinal_deficit}{deficit:,.0f}".replace(",", "."),
                    help=(
                        f"Produção atual: {producao_semana:,.0f}. "
                        f"Produção esperada: {producao_esperada:,.0f}. "
                        f"Diferença: produção atual - produção esperada."
                    ).replace(",", "."),
                )

            with card4:
                sinal_saturacao = "+" if saturacao_semanal >= 0 else ""
                capacidade_semanal = (
                    (capacidade_m1 + capacidade_m2)
                    * horas_planejadas
                    * 60
                    * len(dias_uteis_semana)
                )
                capacidade_diaria = (
                    (capacidade_m1 + capacidade_m2)
                    * horas_planejadas
                    * 60
                )
                razao_semanal = (
                    ((producao_semana - meta_semanal) / capacidade_diaria)
                    * dias_restantes
                    if capacidade_diaria > 0
                    else 0.0
                )
                accent_semanal = "danger" if razao_semanal > 1 else "success"

                self.constructor.indicator_card(
                    titulo="Saturação semanal",
                    valor=f"{sinal_saturacao}{saturacao_semanal:.1f}%",
                    delta=f"{sinal_saturacao}{saturacao_semanal:.1f} p.p.",
                    hover=(
                        f"(Realizado - meta semanal) / capacidade diária × dias restantes: "
                        f"({producao_semana:,.0f} - {meta_semanal:,.0f}) / "
                        f"{capacidade_diaria:,.0f} × {dias_restantes} "
                        f"= {razao_semanal:.2f}"
                    ).replace(",", "."),
                    key="saturacao_semanal_card",
                    accent=accent_semanal,
                    delta_color="inverse",
                )

            self.grafico_semanal(semana)

    def grafico_semanal(self, semana):
        inicio = min(dia["data"] for dia in semana)
        fim = max(dia["data"] for dia in semana)
        dias_uteis = {
            dia["data"] for dia in semana if int(dia["util"]) == 1
        }

        indice_semana, _ = self.semana_atual()
        metas_semanais = [float(valor) for valor in self.config.get("meta_semanal", [])]
        meta_semanal = (
            metas_semanais[indice_semana]
            if indice_semana < len(metas_semanais)
            else 0.0
        )

        database_path = Path(__file__).resolve().parents[1] / "Database" / "quallimetrics.db"
        with sqlite3.connect(database_path) as connection:
            dados = ProdutividadeCalculos.dados_grafico_produtividade(
                connection=connection,
                data_inicio=inicio,
                data_fim=fim,
                meta_mensal=meta_semanal,
                dias_uteis=dias_uteis,
            )

        series, cores_produtos = montar_series_grafico_produtividade(dados)
        metas_semanais_categoria = self.config.get("meta_semanal_produtos", {})
        metas_semanais_grafico = {
            chave: valores[indice_semana] if indice_semana < len(valores) else 0.0
            for chave, valores in metas_semanais_categoria.items()
        }
        with sqlite3.connect(database_path) as connection:
            dados_categorias = ProdutividadeCalculos.dados_grafico_categorias(
                connection, inicio, fim, dias_uteis, metas_semanais_grafico,
            )
        adicionar_series_categorias(series, dados_categorias)
        st.echarts_chart(
            {
                "legend": {"show": False},
                "tooltip": {"trigger": "axis"},
                "xAxis": {"type": "category", "name": "Dia"},
                "yAxis": {},
                "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                "series": series,
            },
            alt="Meta, produção total e produção acumulada da semana por M1 e M2; a cor dos pontos indica o produto registrado no dia.",
            height=420,
        )
        if cores_produtos:
            produtos_presentes = {
                str(linha[chave])
                for linha in dados
                for chave in ("M1 Produto", "M2 Produto")
                if linha.get(chave)
            }
            legenda_produtos = " · ".join(
                f"<span style='color:{cores_produtos[produto]}'>●</span> {produto}"
                for produto in cores_produtos
                if produto in produtos_presentes
            )
            st.markdown(
                f"<div style='font-size:0.85rem;color:#475569'>Cor dos pontos por produto: {legenda_produtos}</div>",
                unsafe_allow_html=True,
            )

    def comparativo_semanal(self, tab):
        with tab:
            referencia = date.today()
            _, semana = self.semana_atual()
            inicio = min(dia["data"] for dia in semana)
            fim = max(dia["data"] for dia in semana)

            dias_uteis_decorridos = sum(
                1 for dia in semana
                if int(dia["util"]) == 1 and dia["data"] <= referencia
            )

            database_path = Path(__file__).resolve().parents[1] / "Database" / "quallimetrics.db"
            with sqlite3.connect(database_path) as connection:
                producao_por_maquina = {
                    row[0]: int(row[1])
                    for row in connection.execute(
                        """
                        SELECT Maquina, COALESCE(SUM(Producao), 0)
                        FROM Producao
                        WHERE date(Data) BETWEEN date(?) AND date(?)
                        GROUP BY Maquina
                        """,
                        (inicio.isoformat(), referencia.isoformat()),
                    ).fetchall()
                }

            producao_m1 = producao_por_maquina.get("M1", 0)
            producao_m2 = producao_por_maquina.get("M2", 0)

            horas_planejadas = float(self.config["horas_planejadas_dia"])
            velocidade_m1 = ProdutividadeCalculos.velocidade_media_maquina(
                producao_m1,
                dias_uteis_decorridos,
                horas_planejadas,
            )
            velocidade_m2 = ProdutividadeCalculos.velocidade_media_maquina(
                producao_m2,
                dias_uteis_decorridos,
                horas_planejadas,
            )

            velocidade_esperada_m1 = float(self.config["capacidade_M1"])
            velocidade_esperada_m2 = float(self.config["capacidade_M2"])
            diferenca_m1 = ProdutividadeCalculos.diferenca_percentual_velocidade(
                velocidade_m1, velocidade_esperada_m1
            )
            diferenca_m2 = ProdutividadeCalculos.diferenca_percentual_velocidade(
                velocidade_m2, velocidade_esperada_m2
            )

            card_m1, card_m2 = st.columns(2)

            with card_m1:
                sinal_m1 = "+" if diferenca_m1 >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Velocidade média M1",
                    valor=f"{velocidade_m1:,.2f} unidades/min",
                    delta=f"{sinal_m1}{diferenca_m1:.1f}%",
                    hover=(
                        f"Velocidade esperada: {velocidade_esperada_m1:,.2f} unidades/min. "
                        f"Diferença: {sinal_m1}{diferenca_m1:.1f}% na semana atual."
                    ).replace(",", "."),
                    key="velocidade_media_m1_semanal",
                )

            with card_m2:
                sinal_m2 = "+" if diferenca_m2 >= 0 else ""
                self.constructor.indicator_card(
                    titulo="Velocidade média M2",
                    valor=f"{velocidade_m2:,.2f} unidades/min",
                    delta=f"{sinal_m2}{diferenca_m2:.1f}%",
                    hover=(
                        f"Velocidade esperada: {velocidade_esperada_m2:,.2f} unidades/min. "
                        f"Diferença: {sinal_m2}{diferenca_m2:.1f}% na semana atual."
                    ).replace(",", "."),
                    key="velocidade_media_m2_semanal",
                )

            producao_total = producao_m1 + producao_m2
            dados_contribuicao = (
                [{"name": "M1", "value": producao_m1},
                 {"name": "M2", "value": producao_m2}]
                if producao_total > 0
                else []
            )

            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
                    "legend": {"bottom": 0},
                    "series": [{
                        "type": "pie",
                        "name": "Contribuição semanal por máquina",
                        "radius": ["35%", "70%"],
                        "avoidLabelOverlap": True,
                        "label": {"show": True, "formatter": "{b}: {d}%"},
                        "data": dados_contribuicao,
                    }],
                },
                alt="Contribuição percentual da produção semanal de M1 e M2.",
                height=420,
            )


Produtividade()
