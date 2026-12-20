"""Consultas de leitura para refugo e paradas de produção."""

import sqlite3
from pathlib import Path


class ProductionRepository:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    def consultar_paradas(self, data_inicio, data_fim, maquina):
        query = """SELECT Data, Hora_Inicio, Hora_Termino, Maquina, Motivo, Duracao_Minutos
                   FROM Paradas_Maquinas WHERE date(Data) BETWEEN date(?) AND date(?)"""
        params = [data_inicio.isoformat(), data_fim.isoformat()]
        if maquina != "Ambas":
            query += " AND Maquina = ?"
            params.append(maquina)
        query += " ORDER BY date(Data), Hora_Inicio"
        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(query, params).fetchall()
        return [[str(row[0]), str(row[1]), str(row[2]), str(row[3]), str(row[4]), float(row[5])] for row in rows]

    def totais_refugo(self, inicio, fim):
        with sqlite3.connect(self.database_path) as connection:
            row = connection.execute("""SELECT COALESCE(SUM(Refugo_Corte), 0), COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao WHERE date(Data) BETWEEN date(?) AND date(?)""", (inicio.isoformat(), fim.isoformat())).fetchone()
        return float(row[0] if row else 0), float(row[1] if row else 0)

    def refugo_por_maquina(self, inicio, fim):
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute("""SELECT Maquina, COALESCE(SUM(Refugo_Corte), 0), COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao WHERE date(Data) BETWEEN date(?) AND date(?) GROUP BY Maquina""", (inicio.isoformat(), fim.isoformat())).fetchall()

    def refugo_por_produto(self, inicio, fim):
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute("""SELECT Produto, COALESCE(SUM(Refugo_Corte), 0), COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao WHERE date(Data) BETWEEN date(?) AND date(?) GROUP BY Produto""", (inicio.isoformat(), fim.isoformat())).fetchall()

    def refugo_por_maquina_produto(self, inicio, fim):
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute("""SELECT Maquina, Produto, COALESCE(SUM(Refugo_Corte), 0), COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao WHERE date(Data) BETWEEN date(?) AND date(?) GROUP BY Maquina, Produto""", (inicio.isoformat(), fim.isoformat())).fetchall()

    def refugo_por_dia(self, inicio, fim):
        with sqlite3.connect(self.database_path) as connection:
            return connection.execute("""SELECT date(Data), COALESCE(SUM(Refugo_Corte), 0), COALESCE(SUM(Refugo_Palha), 0)
                FROM Producao WHERE date(Data) BETWEEN date(?) AND date(?) GROUP BY date(Data) ORDER BY date(Data)""", (inicio.isoformat(), fim.isoformat())).fetchall()
