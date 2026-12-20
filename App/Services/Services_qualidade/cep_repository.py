"""Consultas de leitura do controle estatístico de processo."""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd


class CepRepository:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    def opcoes_filtros(self, produtos_configurados):
        with sqlite3.connect(self.database_path) as connection:
            maquinas = [row[0] for row in connection.execute(
                "SELECT DISTINCT Maquina FROM CEP WHERE Maquina IS NOT NULL ORDER BY Maquina"
            ).fetchall()]
            produtos_db = [row[0] for row in connection.execute(
                "SELECT DISTINCT Produto FROM CEP WHERE Produto IS NOT NULL ORDER BY Produto"
            ).fetchall()]
        maquinas = maquinas or ["M1", "M2"]
        produtos_disponiveis = [produto for produto in produtos_configurados if produto in produtos_db]
        return maquinas, produtos_disponiveis or list(produtos_configurados)

    def consultar_amostras(self, maquina, produtos, data_inicio, data_fim):
        if not produtos:
            return pd.DataFrame()
        colunas_caracteristicas = (
            "Peso", "Amplitude_Peso", "Comprimento_Tapete", "Amplitude_Comprimento_Tapete",
            "Comprimento_Manta", "Amplitude_Comprimento_Manta", "Tempo_De_Absorcao",
            "Amplitude_Tempo_De_Absorcao", "Tempo_De_Secagem", "Amplitude_Tempo_De_Secagem",
        )
        colunas = ("id", "Data", "Maquina", "Produto", *colunas_caracteristicas)
        placeholders = ", ".join("?" for _ in produtos)
        query = f"""SELECT {", ".join(colunas)} FROM CEP
            WHERE Maquina = ? AND Produto IN ({placeholders})
              AND date(Data) BETWEEN date(?) AND date(?) ORDER BY date(Data), id"""
        params = [maquina, *produtos, data_inicio.isoformat(), data_fim.isoformat()]
        with sqlite3.connect(self.database_path) as connection:
            return pd.read_sql_query(query, connection, params=params)

    def consultar_amostras_produto(self, maquina, produto, data_inicio, data_fim):
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute("""
                SELECT Peso, Comprimento_Tapete, Comprimento_Manta, Tempo_De_Absorcao,
                       Tempo_De_Secagem, Amplitude_Peso, Amplitude_Comprimento_Tapete,
                       Amplitude_Comprimento_Manta, Amplitude_Tempo_De_Absorcao, Amplitude_Tempo_De_Secagem
                FROM CEP WHERE Maquina = ? AND Produto = ?
                  AND date(Data) BETWEEN date(?) AND date(?)
            """, (maquina, produto, data_inicio.isoformat(), data_fim.isoformat())).fetchall()

    def consultar_producao_e_paradas(self, data_inicio, data_fim):
        with sqlite3.connect(self.database_path) as connection:
            producao = connection.execute("""
                SELECT date(Data), Maquina, Produto, COALESCE(SUM(Producao), 0),
                       COALESCE(SUM(Refugo_Corte), 0), COALESCE(SUM(Refugo_Palha), 0),
                       COALESCE(SUM(Refugo_Dia), 0) FROM Producao
                WHERE date(Data) BETWEEN date(?) AND date(?)
                GROUP BY date(Data), Maquina, Produto ORDER BY date(Data), Maquina, Produto
            """, (data_inicio.isoformat(), data_fim.isoformat())).fetchall()
            paradas = connection.execute("""
                SELECT date(Data), Maquina, COALESCE(SUM(Duracao_Minutos), 0) FROM Paradas_Maquinas
                WHERE date(Data) BETWEEN date(?) AND date(?) GROUP BY date(Data), Maquina
                ORDER BY date(Data), Maquina
            """, (data_inicio.isoformat(), data_fim.isoformat())).fetchall()
        return producao, paradas

    def consultar_cep_periodo(self, produtos, data_inicio, data_fim):
        if not produtos:
            return []
        placeholders = ", ".join("?" for _ in produtos)
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute(f"""
                SELECT date(Data), Maquina, Produto, Peso, Comprimento_Tapete, Comprimento_Manta,
                       Tempo_De_Absorcao, Tempo_De_Secagem, Amplitude_Peso,
                       Amplitude_Comprimento_Tapete, Amplitude_Comprimento_Manta,
                       Amplitude_Tempo_De_Absorcao, Amplitude_Tempo_De_Secagem
                FROM CEP WHERE date(Data) BETWEEN date(?) AND date(?) AND Produto IN ({placeholders})
                ORDER BY date(Data), id
            """, [data_inicio.isoformat(), data_fim.isoformat(), *produtos]).fetchall()

    def dias_uteis_periodo(self, data_inicio: date, data_fim: date):
        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute("""
                SELECT date(Data), Util FROM Calendario
                WHERE date(Data) BETWEEN date(?) AND date(?)
            """, (data_inicio.isoformat(), data_fim.isoformat())).fetchall()
        calendario = {date.fromisoformat(row[0]): bool(row[1]) for row in rows}
        resultado, dia = [], data_inicio
        while dia <= data_fim:
            if calendario.get(dia, dia.weekday() < 5):
                resultado.append(dia)
            dia += timedelta(days=1)
        return resultado
