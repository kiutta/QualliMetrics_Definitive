import sqlite3
from datetime import date, timedelta
from pathlib import Path


class DatabaseService:
    def __init__(self, database_path: str | Path | None = None):
        if database_path is None:
            database_path = (
                Path(__file__).resolve().parents[2]
                / "Database"
                / "quallimetrics.db"
            )

        self.database_path = Path(database_path)
        self._garantir_coluna_tipo_pacote()

    def _garantir_coluna_tipo_pacote(self) -> None:
        """Migra bancos existentes para armazenar o tipo de pacote."""
        with sqlite3.connect(self.database_path) as connection:
            colunas = {
                str(row[1]) for row in connection.execute("PRAGMA table_info(Producao)")
            }
            if colunas and "Tipo_Pacote" not in colunas:
                connection.execute(
                    "ALTER TABLE Producao ADD COLUMN Tipo_Pacote TEXT NOT NULL DEFAULT 'C/30'"
                )

    def conectar(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def preencher_calendario_mes_atual(
        self,
        data_referencia: date | None = None,
    ) -> int:
        referencia = data_referencia or date.today()
        inicio_mes = referencia.replace(day=1)
        ultimo_dia = self._ultimo_dia_mes(inicio_mes)

        with self.conectar() as connection:
            inseridos = 0
            dia = inicio_mes

            while dia <= ultimo_dia:
                util = 1 if dia.weekday() < 5 else 0
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO Calendario (Data, Util)
                    VALUES (?, ?)
                    """,
                    (dia.isoformat(), util),
                )
                inseridos += cursor.rowcount
                dia += timedelta(days=1)

        return inseridos

    def dias_uteis_mes(
        self,
        data_referencia: date | None = None,
    ) -> int:
        referencia = data_referencia or date.today()
        inicio_mes = referencia.replace(day=1)

        with self.conectar() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*)
                FROM Calendario
                WHERE date(Data) >= date(?)
                  AND date(Data) <= date(?)
                  AND Util = 1
                """,
                (
                    inicio_mes.isoformat(),
                    self._ultimo_dia_mes(inicio_mes).isoformat(),
                ),
            ).fetchone()

        return int(row[0] if row else 0)

    def dias_uteis_decorridos(
        self,
        data_referencia: date | None = None,
    ) -> int:
        referencia = data_referencia or date.today()
        inicio_mes = referencia.replace(day=1)

        with self.conectar() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*)
                FROM Calendario
                WHERE date(Data) >= date(?)
                  AND date(Data) <= date(?)
                  AND Util = 1
                """,
                (inicio_mes.isoformat(), referencia.isoformat()),
            ).fetchone()

        return int(row[0] if row else 0)

    def calendario_mes(
        self,
        data_referencia: date | None = None,
    ) -> list[dict[str, object]]:
        referencia = data_referencia or date.today()
        inicio_mes = referencia.replace(day=1)
        ultimo_dia = self._ultimo_dia_mes(inicio_mes)

        with self.conectar() as connection:
            rows = connection.execute(
                """
                SELECT Data, Util
                FROM Calendario
                WHERE date(Data) BETWEEN date(?) AND date(?)
                ORDER BY date(Data)
                """,
                (inicio_mes.isoformat(), ultimo_dia.isoformat()),
            ).fetchall()

        return [
            {
                "data": date.fromisoformat(str(row["Data"])),
                "util": int(row["Util"]),
            }
            for row in rows
        ]

    def semanas_mes(
        self,
        data_referencia: date | None = None,
    ) -> list[list[dict[str, object]]]:
        calendario = self.calendario_mes(data_referencia)
        semanas: list[list[dict[str, object]]] = []

        semana_atual: list[dict[str, object]] = []
        for dia in calendario:
            if dia["data"].weekday() == 0 and semana_atual:
                semanas.append(semana_atual)
                semana_atual = []
            semana_atual.append(dia)

        if semana_atual:
            semanas.append(semana_atual)

        return semanas

    @staticmethod
    def _ultimo_dia_mes(data: date) -> date:
        if data.month == 12:
            proximo_mes = date(data.year + 1, 1, 1)
        else:
            proximo_mes = date(data.year, data.month + 1, 1)

        return proximo_mes - timedelta(days=1)
