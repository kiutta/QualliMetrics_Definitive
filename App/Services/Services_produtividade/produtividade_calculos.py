from datetime import date
from sqlite3 import Connection


class ProdutividadeCalculos:
    # Cada combinação representa uma meta independente de produto e pacote.
    CATEGORIAS_PRODUTO = (
        ("Black", "C/30"),
        ("Big", "C/30"),
        ("80x60", "C/7"),
        ("80x60", "C/30"),
        ("60x60", "C/7"),
        ("60x60", "C/30"),
    )

    @staticmethod
    def producao_por_semanas_categoria(connection, semanas, produto, tipo_pacote):
        producoes = []
        for semana in semanas:
            inicio = min(dia["data"] for dia in semana)
            fim = max(dia["data"] for dia in semana)
            row = connection.execute(
                """SELECT COALESCE(SUM(Producao), 0) FROM Producao
                   WHERE date(Data) BETWEEN date(?) AND date(?)
                   AND Produto = ? AND Tipo_Pacote = ?""",
                (inicio.isoformat(), fim.isoformat(), produto, tipo_pacote),
            ).fetchone()
            producoes.append(int(row[0] if row else 0))
        return producoes

    @staticmethod
    def dados_grafico_categorias(connection, data_inicio, data_fim, dias_uteis, metas_mensais):
        chaves = [f"{produto}|{pacote}" for produto, pacote in ProdutividadeCalculos.CATEGORIAS_PRODUTO]
        acumulados = {chave: 0.0 for chave in chaves}
        metas_acumuladas = {chave: 0.0 for chave in chaves}
        por_dia = {}
        rows = connection.execute(
            """SELECT date(Data), Produto, Tipo_Pacote, COALESCE(SUM(Producao), 0)
               FROM Producao WHERE date(Data) BETWEEN date(?) AND date(?)
               GROUP BY date(Data), Produto, Tipo_Pacote""",
            (data_inicio.isoformat(), data_fim.isoformat()),
        ).fetchall()
        for data_sql, produto, pacote, quantidade in rows:
            chave = f"{produto}|{pacote}"
            if chave in acumulados:
                por_dia[(str(data_sql), chave)] = (
                    por_dia.get((str(data_sql), chave), 0.0) + float(quantidade or 0)
                )
        resultado = {}
        total_dias_uteis = len(dias_uteis)
        data_atual = data_inicio
        while data_atual <= data_fim:
            dia = data_atual.strftime("%d/%m")
            for chave in chaves:
                acumulados[chave] += por_dia.get((data_atual.isoformat(), chave), 0.0)
                if data_atual in dias_uteis and total_dias_uteis:
                    metas_acumuladas[chave] += float(metas_mensais.get(chave, 0.0)) / total_dias_uteis
                resultado.setdefault(dia, {})[f"Produção {chave}"] = acumulados[chave]
                resultado[dia][f"Meta {chave}"] = metas_acumuladas[chave]
            data_atual += __import__("datetime").timedelta(days=1)
        return resultado

    @staticmethod
    def producao_periodo(
        connection: Connection,
        data_inicio: date,
        data_fim: date,
        maquina: str | None = None,
        produto: str | None = None,
    ) -> int:
        query = """
            SELECT COALESCE(SUM(Producao), 0)
            FROM Producao
            WHERE Data BETWEEN ? AND ?
        """
        parameters: list[object] = [data_inicio.isoformat(), data_fim.isoformat()]

        if maquina:
            query += " AND Maquina = ?"
            parameters.append(maquina)

        if produto:
            query += " AND Produto = ?"
            parameters.append(produto)

        result = connection.execute(query, parameters).fetchone()
        return int(result[0] if result else 0)

    @staticmethod
    def refugo_periodo(
        connection: Connection,
        data_inicio: date,
        data_fim: date,
    ) -> dict[str, float]:
        query = """
            SELECT
                COALESCE(SUM(Refugo_Corte), 0),
                COALESCE(SUM(Refugo_Palha), 0),
                COALESCE(SUM(Refugo_Dia), 0)
            FROM Producao
            WHERE Data BETWEEN ? AND ?
        """
        row = connection.execute(
            query,
            (data_inicio.isoformat(), data_fim.isoformat()),
        ).fetchone()

        corte = float(row[0] if row else 0)
        palha = float(row[1] if row else 0)
        diario = float(row[2] if row else 0)

        return {
            "refugo_corte": corte,
            "refugo_palha": palha,
            "refugo_dia": diario,
            "refugo_total": corte + palha + diario,
        }

    @staticmethod
    def tempo_parado_periodo(
        connection: Connection,
        data_inicio: date,
        data_fim: date,
        maquina: str | None = None,
    ) -> float:
        query = """
            SELECT COALESCE(SUM(Duracao_Minutos), 0)
            FROM Paradas_Maquinas
            WHERE Data BETWEEN ? AND ?
        """
        parameters: list[object] = [data_inicio.isoformat(), data_fim.isoformat()]

        if maquina:
            query += " AND Maquina = ?"
            parameters.append(maquina)

        result = connection.execute(query, parameters).fetchone()
        return float(result[0] if result else 0)

    @staticmethod
    def dias_uteis_periodo(
        connection: Connection,
        data_inicio: date,
        data_fim: date,
    ) -> int:
        query = """
            SELECT COUNT(*)
            FROM Calendario
            WHERE Data BETWEEN ? AND ? AND Util = 1
        """
        result = connection.execute(
            query,
            (data_inicio.isoformat(), data_fim.isoformat()),
        ).fetchone()
        return int(result[0] if result else 0)

    @staticmethod
    def aderencia_real(producao_real: float, meta: float) -> float:
        if meta == 0:
            return 0.0
        return (producao_real / meta) * 100

    @staticmethod
    def saturacao(tempo_disponivel_minutos: float, tempo_parado_minutos: float) -> float:
        if tempo_disponivel_minutos <= 0:
            return 0.0
        tempo_trabalhado = max(tempo_disponivel_minutos - tempo_parado_minutos, 0)
        return (tempo_trabalhado / tempo_disponivel_minutos) * 100

    @staticmethod
    def refugo_percentual(refugo_total: float, producao_total: float) -> float:
        if producao_total <= 0:
            return 0.0
        return (refugo_total / producao_total) * 100

    @staticmethod
    def producao_mes_atual(connection: Connection, data_referencia: date | None = None) -> int:
        referencia = data_referencia or date.today()
        inicio_mes = referencia.replace(day=1)

        query = """
            SELECT COALESCE(SUM(Producao), 0)
            FROM Producao
            WHERE date(Data) BETWEEN date(?) AND date(?)
        """
        result = connection.execute(
            query,
            (inicio_mes.isoformat(), referencia.isoformat()),
        ).fetchone()

        return int(result[0] if result else 0)

    @staticmethod
    def aderencia_real_mensal(
        producao_real: float,
        meta_mensal: float,
        dias_uteis_mes: int,
        dias_uteis_decorridos: int,
    ) -> float:
        if meta_mensal <= 0 or dias_uteis_mes <= 0:
            return 0.0

        producao_esperada = (
            meta_mensal / dias_uteis_mes
        ) * dias_uteis_decorridos

        if producao_esperada <= 0:
            return 0.0

        percentual_real = (producao_real / meta_mensal) * 100
        percentual_esperado = (producao_esperada / meta_mensal) * 100

        return percentual_real - percentual_esperado

    @staticmethod
    def metas_semanais_originais(
        meta_mensal: float,
        semanas: list[list[dict[str, object]]],
    ) -> list[float]:
        dias_uteis_mes = sum(
            int(dia["util"])
            for semana in semanas
            for dia in semana
        )

        if meta_mensal <= 0 or dias_uteis_mes <= 0:
            return [0.0 for _ in semanas]

        producao_media_diaria = meta_mensal / dias_uteis_mes

        return [
            sum(int(dia["util"]) for dia in semana) * producao_media_diaria
            for semana in semanas
        ]

    @staticmethod
    def metas_semanais_com_historico(
        meta_mensal: float,
        semanas: list[list[dict[str, object]]],
        metas_anteriores: list[float],
        data_referencia: date,
    ) -> list[float]:
        """Recalcula metas atuais/futuras e mantém intactas as semanas encerradas."""
        metas_calculadas = ProdutividadeCalculos.metas_semanais_originais(
            meta_mensal,
            semanas,
        )
        if len(metas_anteriores) != len(semanas):
            return metas_calculadas

        quantidade_encerradas = 0
        for semana in semanas:
            if max(dia["data"] for dia in semana) >= data_referencia:
                break
            quantidade_encerradas += 1

        metas = [float(valor) for valor in metas_anteriores[:quantidade_encerradas]]
        dias_restantes = sum(
            int(dia["util"])
            for semana in semanas[quantidade_encerradas:]
            for dia in semana
        )
        meta_restante = max(
            float(meta_mensal) - sum(metas),
            0.0,
        )
        producao_por_dia = meta_restante / dias_restantes if dias_restantes else 0.0
        metas.extend(
            sum(int(dia["util"]) for dia in semana) * producao_por_dia
            for semana in semanas[quantidade_encerradas:]
        )
        return metas

    @staticmethod
    def producao_por_semanas(
        connection: Connection,
        semanas: list[list[dict[str, object]]],
    ) -> list[int]:
        producoes: list[int] = []

        for semana in semanas:
            data_inicio = min(dia["data"] for dia in semana)
            data_fim = max(dia["data"] for dia in semana)

            row = connection.execute(
                """
                SELECT COALESCE(SUM(Producao), 0)
                FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                """,
                (data_inicio.isoformat(), data_fim.isoformat()),
            ).fetchone()

            producoes.append(int(row[0] if row else 0))

        return producoes

    @staticmethod
    def distribuir_variacao_semanal(
        metas: list[float],
        semanas: list[list[dict[str, object]]],
        indices_subsequentes,
        variacao: float,
    ) -> None:
        """Distribui déficit (positivo) ou superprodução (negativo) adiante."""
        indices = list(indices_subsequentes)
        dias_por_semana = {
            indice: sum(int(dia["util"]) for dia in semanas[indice])
            for indice in indices
        }
        dias_subsequentes = sum(dias_por_semana.values())
        if not indices or dias_subsequentes <= 0 or abs(variacao) < 1e-9:
            return

        if variacao > 0:
            for indice in indices:
                metas[indice] += variacao * dias_por_semana[indice] / dias_subsequentes
            return

        reducao_restante = -variacao
        indices_ativos = [indice for indice in indices if dias_por_semana[indice] > 0]
        while reducao_restante > 1e-9 and indices_ativos:
            dias_ativos = sum(dias_por_semana[indice] for indice in indices_ativos)
            reducao_aplicada = 0.0
            novos_ativos = []
            for indice in indices_ativos:
                reducao = reducao_restante * dias_por_semana[indice] / dias_ativos
                aplicada = min(max(metas[indice], 0.0), reducao)
                metas[indice] = max(metas[indice] - aplicada, 0.0)
                reducao_aplicada += aplicada
                if metas[indice] > 1e-9:
                    novos_ativos.append(indice)
            if reducao_aplicada <= 1e-9:
                break
            reducao_restante -= reducao_aplicada
            indices_ativos = novos_ativos

    @staticmethod
    def metas_semanais_ajustadas(
        metas_originais: list[float],
        producoes_semanais: list[int],
        semanas: list[list[dict[str, object]]],
        data_referencia: date,
    ) -> list[float]:
        metas = list(metas_originais)

        for indice, semana in enumerate(semanas):
            data_fim = max(dia["data"] for dia in semana)
            if data_fim >= data_referencia:
                break

            variacao = metas[indice] - producoes_semanais[indice]
            ProdutividadeCalculos.distribuir_variacao_semanal(
                metas,
                semanas,
                range(indice + 1, len(semanas)),
                variacao,
            )

        return metas

    @staticmethod
    def recalcular_metas_semanais(
        meta_mensal: float,
        semanas: list[list[dict[str, object]]],
        metas_base_anteriores: list[float],
        metas_ajustadas_anteriores: list[float],
        producoes_semanais: list[int],
        data_referencia: date,
        recalcular_historico: bool = False,
    ) -> tuple[list[float], list[float]]:
        """Mantém metas finais passadas e redistribui mudanças apenas adiante."""
        base = ProdutividadeCalculos.metas_semanais_com_historico(
            meta_mensal,
            semanas,
            metas_base_anteriores,
            data_referencia,
        )
        if recalcular_historico or len(metas_ajustadas_anteriores) != len(semanas):
            return base, ProdutividadeCalculos.metas_semanais_ajustadas(
                base, producoes_semanais, semanas, data_referencia
            )

        quantidade_encerradas = 0
        for semana in semanas:
            if max(dia["data"] for dia in semana) >= data_referencia:
                break
            quantidade_encerradas += 1

        ajustadas = list(base)
        ajustadas_anteriores = [float(valor) for valor in metas_ajustadas_anteriores]
        ajustadas[:quantidade_encerradas] = ajustadas_anteriores[:quantidade_encerradas]

        # A diferença entre meta e produção pode carregar déficit ou superprodução.
        # Parte dela já está embutida nas metas finais de semanas encerradas.
        variacao_acumulada = sum(
            ajustadas_anteriores[indice] - producoes_semanais[indice]
            for indice in range(quantidade_encerradas)
        )
        variacao_absorvida = sum(
            ajustadas_anteriores[indice] - base[indice]
            for indice in range(quantidade_encerradas)
        )
        saldo_variacao = variacao_acumulada - variacao_absorvida
        ProdutividadeCalculos.distribuir_variacao_semanal(
            ajustadas,
            semanas,
            range(quantidade_encerradas, len(semanas)),
            saldo_variacao,
        )
        return base, ajustadas

    @staticmethod
    def impacto_medio_variacoes_distribuidas(
        metas_anteriores: list[float],
        producoes_semanais: list[int],
        semanas: list[list[dict[str, object]]],
        data_referencia: date,
    ) -> tuple[float, list[dict[str, object]]]:
        metas_novas = list(metas_anteriores)

        for indice, semana in enumerate(semanas):
            if max(dia["data"] for dia in semana) >= data_referencia:
                break
            variacao = metas_novas[indice] - producoes_semanais[indice]
            ProdutividadeCalculos.distribuir_variacao_semanal(
                metas_novas,
                semanas,
                range(indice + 1, len(semanas)),
                variacao,
            )

        impactos = []
        for indice in range(1, len(semanas)):
            if max(dia["data"] for dia in semanas[indice]) < data_referencia:
                continue
            meta_anterior = float(metas_anteriores[indice])
            meta_nova = float(metas_novas[indice])
            diferenca = meta_nova - meta_anterior
            if meta_anterior <= 0 or abs(diferenca) < 1e-9:
                continue
            impactos.append(
                {
                    "semana": indice + 1,
                    "meta_anterior": meta_anterior,
                    "meta_nova": meta_nova,
                    "acrescimo": diferenca,
                    "meta_corrente": meta_anterior,
                    "impacto": diferenca / meta_anterior * 100,
                }
            )

        if not impactos:
            return 0.0, []
        impacto_medio = sum(item["impacto"] for item in impactos) / len(impactos)
        return float(impacto_medio), impactos

    @staticmethod
    def saturacao_mensal(
        meta_mensal: float,
        capacidade_m1: float,
        capacidade_m2: float,
        horas_planejadas_dia: float,
        dias_trabalhaveis_mes: int,
    ) -> float:
        capacidade_total = (
            (capacidade_m1 + capacidade_m2)
            * horas_planejadas_dia
            * 60
            * dias_trabalhaveis_mes
        )

        if capacidade_total <= 0:
            return 0.0

        razao_saturacao = meta_mensal / capacidade_total
        return razao_saturacao * 100

    @staticmethod
    def dados_grafico_produtividade(
        connection: Connection,
        data_inicio: date,
        data_fim: date,
        meta_mensal: float,
        dias_uteis: set[date],
    ) -> list[dict[str, object]]:
        cursor = connection.execute(
            """
            SELECT date(Data), Maquina, Produto, COALESCE(SUM(Producao), 0) AS Producao,
                   MAX(CASE WHEN Tipo_Pacote = 'C/7' THEN 1 ELSE 0 END) AS Pacote_C7
            FROM Producao
            WHERE date(Data) BETWEEN date(?) AND date(?)
            GROUP BY date(Data), Maquina, Produto
            ORDER BY date(Data), Maquina, Produto
            """,
            (data_inicio.isoformat(), data_fim.isoformat()),
        )
        producoes = cursor.fetchall()

        diarios: dict[date, dict[str, object]] = {}
        dia_atual = data_inicio
        while dia_atual <= data_fim:
            diarios[dia_atual] = {
                "M1": 0.0,
                "M1 Produto": "",
                "M1 C/7": False,
                "M1 Maior produção": -1.0,
                "M2": 0.0,
                "M2 Produto": "",
                "M2 C/7": False,
                "M2 Maior produção": -1.0,
            }
            dia_atual = date.fromordinal(dia_atual.toordinal() + 1)

        for row in producoes:
            data = date.fromisoformat(str(row[0]))
            maquina = str(row[1])
            if maquina not in ("M1", "M2"):
                continue
            produto = str(row[2])
            quantidade = float(row[3] or 0)
            diario = diarios[data]
            diario[maquina] = float(diario[maquina]) + quantidade
            if bool(row[4]):
                diario[f"{maquina} C/7"] = True
            chave_maior = f"{maquina} Maior produção"
            if quantidade > 0 and quantidade > float(diario[chave_maior]):
                diario[chave_maior] = quantidade
                diario[f"{maquina} Produto"] = produto

        quantidade_dias_uteis = len(dias_uteis)
        meta_diaria = meta_mensal / quantidade_dias_uteis if quantidade_dias_uteis else 0.0
        acumulado_m1 = 0.0
        acumulado_m2 = 0.0
        acumulado_total = 0.0
        meta_acumulada = 0.0
        resultado: list[dict[str, object]] = []

        for data, valores in diarios.items():
            acumulado_m1 += float(valores["M1"])
            acumulado_m2 += float(valores["M2"])
            acumulado_total += float(valores["M1"]) + float(valores["M2"])
            if data in dias_uteis:
                meta_acumulada += meta_diaria
            resultado.append(
                {
                    "Data": data.isoformat(),
                    "Dia": data.strftime("%d/%m"),
                    "M1": acumulado_m1,
                    "M1 Produto": valores["M1 Produto"],
                    "M1 C/7": valores["M1 C/7"],
                    "M2": acumulado_m2,
                    "M2 Produto": valores["M2 Produto"],
                    "M2 C/7": valores["M2 C/7"],
                    "Producao total": acumulado_total,
                    "Meta acumulada": meta_acumulada,
                }
            )
        return resultado

    @staticmethod
    def velocidade_media_maquina(
        producao: float,
        dias_uteis_decorridos: int,
        horas_planejadas_dia: float,
    ) -> float:
        minutos_trabalhados = (
            dias_uteis_decorridos * horas_planejadas_dia * 60
        )
        if minutos_trabalhados <= 0:
            return 0.0
        return producao / minutos_trabalhados

    @staticmethod
    def diferenca_percentual_velocidade(
        velocidade_media: float,
        velocidade_esperada: float,
    ) -> float:
        if velocidade_esperada <= 0:
            return 0.0
        return ((velocidade_media / velocidade_esperada) - 1) * 100
