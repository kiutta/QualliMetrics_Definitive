CREATE TABLE IF NOT EXISTS CEP (
    id INTEGER PRIMARY KEY,
    Data DATE,
    Maquina TEXT,
    Produto TEXT,
    Peso REAL,
    Comprimento_Tapete REAL,
    Comprimento_Manta REAL,
    Tempo_De_Absorcao REAL,
    Tempo_De_Secagem REAL,
    Amplitude_Peso REAL,
    Amplitude_Comprimento_Tapete REAL,
    Amplitude_Comprimento_Manta REAL,
    Amplitude_Tempo_De_Absorcao REAL,
    Amplitude_Tempo_De_Secagem REAL
);

CREATE TABLE IF NOT EXISTS Calendario (
    Data DATE,
    Util INT
);

CREATE TABLE IF NOT EXISTS Paradas_Maquinas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    Data DATE NOT NULL,
    Hora_Inicio TEXT NOT NULL,
    Hora_Termino TEXT NOT NULL,
    Maquina TEXT NOT NULL CHECK (Maquina IN ('M1', 'M2')),
    Motivo TEXT NOT NULL,
    Duracao_Minutos REAL NOT NULL CHECK (Duracao_Minutos > 0)
);

CREATE TABLE IF NOT EXISTS Producao (
    id INTEGER PRIMARY KEY,
    Data DATE,
    Maquina TEXT,
    Produto TEXT,
    Producao INTEGER,
    Tipo_Pacote TEXT NOT NULL DEFAULT 'C/30',
    Refugo_Corte REAL,
    Refugo_Palha REAL,
    Refugo_Dia INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    user_type INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_paradas_data_maquina
ON Paradas_Maquinas (Data, Maquina);

CREATE UNIQUE INDEX IF NOT EXISTS idx_calendario_data
ON Calendario (Data);
