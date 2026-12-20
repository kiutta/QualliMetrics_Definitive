import json
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import streamlit as st


class Entrada:
    MAQUINAS = ("M1", "M2")
    CARACTERISTICAS_CEP = (
        ("Peso", "Peso", "Amplitude_Peso", "Peso"),
        (
            "Comprimento do tapete", "Comprimento_Tapete",
            "Amplitude_Comprimento_Tapete", "Comp_Tapete",
        ),
        (
            "Comprimento da manta", "Comprimento_Manta",
            "Amplitude_Comprimento_Manta", "Comp_Manta",
        ),
        (
            "Tempo de absorção", "Tempo_De_Absorcao",
            "Amplitude_Tempo_De_Absorcao", "Tempo_De_Absorcao",
        ),
        (
            "Tempo de secagem", "Tempo_De_Secagem",
            "Amplitude_Tempo_De_Secagem", "Tempo_De_Secagem",
        ),
    )

    def __init__(self):
        usuario = st.session_state.get("usuario")
        if not usuario or usuario["user_type"] not in (1, 2):
            st.error("Entre com um usuário autorizado para inserir dados.")
            st.stop()

        self.app_path = Path(__file__).resolve().parents[1]
        self.database_path = self.app_path / "Database" / "quallimetrics.db"
        self.specs = self.carregar_json("Specs.json")
        self.config = self.carregar_json("Config.json")

        st.title("Entrada de dados")
        producao, cep, paradas = st.tabs(
            ["Produção diária", "Controle estatístico", "Parada de máquinas"]
        )
        with producao:
            self.renderizar_producao_diaria()
        with cep:
            self.renderizar_controle_estatistico()
        with paradas:
            self.renderizar_parada_maquinas()

    def carregar_json(self, nome):
        caminho = self.app_path / "Json" / nome
        with caminho.open("r", encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def renderizar_producao_diaria(self):
        st.subheader("Produção diária")
        with st.form("entrada_producao_form"):
            data_registro = st.date_input("Data", value=date.today(), key="entrada_producao_data")
            maquina = st.selectbox("Máquina", self.MAQUINAS, key="entrada_producao_maquina")
            produto = st.selectbox("Produto", list(self.specs), key="entrada_producao_produto")
            tipo_pacote = st.selectbox(
                "Itens por pacote",
                ["C/30", "C/7"],
                index=0,
                key="entrada_producao_tipo_pacote",
            )
            producao = st.number_input(
                "Quantidade produzida (peças)",
                min_value=0,
                step=1,
                key="entrada_producao_quantidade",
            )
            coluna_corte, coluna_palha = st.columns(2)
            with coluna_corte:
                refugo_corte = st.number_input(
                    "Peso de corte (kg)", min_value=0.0, step=0.1,
                    key="entrada_producao_refugo_corte",
                )
            with coluna_palha:
                refugo_palha = st.number_input(
                    "Peso de palha (kg)", min_value=0.0, step=0.1,
                    key="entrada_producao_refugo_palha",
                )
            salvar = st.form_submit_button("Registrar produção")

        if salvar:
            try:
                with sqlite3.connect(self.database_path) as connection:
                    connection.execute(
                        """INSERT INTO Producao
                        (Data, Maquina, Produto, Producao, Tipo_Pacote, Refugo_Corte, Refugo_Palha)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            data_registro.isoformat(), maquina, produto, int(producao), tipo_pacote,
                            float(refugo_corte), float(refugo_palha),
                        ),
                    )
                st.success("Produção diária registrada.")
            except sqlite3.Error as error:
                st.error(f"Não foi possível registrar a produção: {error}")

    def renderizar_controle_estatistico(self):
        st.subheader("Controle estatístico do processo")
        with st.form("entrada_cep_form"):
            data_registro = st.date_input("Data", value=date.today(), key="entrada_cep_data")
            coluna_maquina, coluna_produto = st.columns(2)
            with coluna_maquina:
                maquina = st.selectbox("Máquina", self.MAQUINAS, key="entrada_cep_maquina")
            with coluna_produto:
                produto = st.selectbox("Produto", list(self.specs), key="entrada_cep_produto")

            st.markdown("**Medições**")
            valores = {}
            for titulo, coluna, _amplitude, chave_medida in self.CARACTERISTICAS_CEP:
                alvo = float(self.specs[produto]["Medidas"][chave_medida])
                valores[coluna] = st.number_input(
                    titulo,
                    value=alvo,
                    step=0.1,
                    format="%.1f",
                    key=f"entrada_cep_valor_{coluna}",
                )

            st.markdown("**Amplitudes das amostras**")
            amplitudes = {}
            for titulo, _coluna, coluna_amplitude, _chave_medida in self.CARACTERISTICAS_CEP:
                amplitudes[coluna_amplitude] = st.number_input(
                    f"Amplitude — {titulo}",
                    min_value=0.0,
                    step=0.1,
                    format="%.1f",
                    key=f"entrada_cep_{coluna_amplitude}",
                )
            salvar = st.form_submit_button("Registrar medições CEP")

        if salvar:
            nomes_colunas = [
                coluna for _titulo, coluna, _amplitude, _chave in self.CARACTERISTICAS_CEP
            ]
            nomes_amplitudes = [
                coluna_amplitude
                for _titulo, _coluna, coluna_amplitude, _chave in self.CARACTERISTICAS_CEP
            ]
            colunas_sql = ", ".join(["Data", "Maquina", "Produto", *nomes_colunas, *nomes_amplitudes])
            placeholders = ", ".join("?" for _ in range(3 + len(nomes_colunas) + len(nomes_amplitudes)))
            parametros = [
                data_registro.isoformat(), maquina, produto,
                *(float(valores[coluna]) for coluna in nomes_colunas),
                *(float(amplitudes[coluna]) for coluna in nomes_amplitudes),
            ]
            try:
                with sqlite3.connect(self.database_path) as connection:
                    connection.execute(
                        f"INSERT INTO CEP ({colunas_sql}) VALUES ({placeholders})",
                        parametros,
                    )
                st.success("Medições CEP registradas.")
            except sqlite3.Error as error:
                st.error(f"Não foi possível registrar as medições: {error}")

    def renderizar_parada_maquinas(self):
        st.subheader("Parada de máquinas")
        motivos = self.config.get("motivos_parada", []) or ["Outros"]
        with st.form("entrada_parada_form"):
            data_registro = st.date_input("Data", value=date.today(), key="entrada_parada_data")
            coluna_maquina, coluna_motivo = st.columns(2)
            with coluna_maquina:
                maquina = st.selectbox("Máquina", self.MAQUINAS, key="entrada_parada_maquina")
            with coluna_motivo:
                motivo = st.selectbox("Motivo", motivos, key="entrada_parada_motivo")
            coluna_inicio, coluna_termino = st.columns(2)
            with coluna_inicio:
                hora_inicio = st.time_input("Hora de início", key="entrada_parada_inicio")
            with coluna_termino:
                hora_termino = st.time_input("Hora de término", key="entrada_parada_termino")
            salvar = st.form_submit_button("Registrar parada")

        if salvar:
            inicio = datetime.combine(data_registro, hora_inicio)
            termino = datetime.combine(data_registro, hora_termino)
            if termino <= inicio:
                termino += timedelta(days=1)
            duracao_minutos = (termino - inicio).total_seconds() / 60
            try:
                with sqlite3.connect(self.database_path) as connection:
                    connection.execute(
                        """INSERT INTO Paradas_Maquinas
                        (Data, Hora_Inicio, Hora_Termino, Maquina, Motivo, Duracao_Minutos)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            data_registro.isoformat(), hora_inicio.strftime("%H:%M"),
                            hora_termino.strftime("%H:%M"), maquina, motivo, duracao_minutos,
                        ),
                    )
                st.success(f"Parada registrada: {duracao_minutos:.0f} minutos.")
            except sqlite3.Error as error:
                st.error(f"Não foi possível registrar a parada: {error}")


Entrada()
