"""Abre o QualliMetrics numa janela de aplicativo do Google Chrome."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL_BASE = "http://127.0.0.1"


def encontrar_chrome() -> str | None:
    configurado = os.environ.get("CHROME_PATH")
    if configurado and Path(configurado).is_file():
        return configurado

    nomes = ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser")
    for nome in nomes:
        encontrado = shutil.which(nome)
        if encontrado:
            return encontrado

    if sys.platform == "win32":
        bases = [os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")]
        caminhos = [
            Path(base) / "Google/Chrome/Application/chrome.exe"
            for base in bases
            if base
        ]
        for caminho in caminhos:
            if caminho.is_file():
                return str(caminho)
    elif sys.platform == "darwin":
        caminho = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        if caminho.is_file():
            return str(caminho)
    return None


def porta_disponivel() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def aguardar_streamlit(url: str, processo: subprocess.Popen[bytes], timeout: float = 60) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if processo.poll() is not None:
            raise RuntimeError("O Streamlit encerrou antes de iniciar. Confira a saída no terminal.")
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=1) as resposta:
                if resposta.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.4)
    raise RuntimeError("O Streamlit não respondeu dentro de 60 segundos.")


def obter_paginas_chrome(porta: int) -> list[dict[str, object]]:
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{porta}/json/list", timeout=1
        ) as resposta:
            dados = json.load(resposta)
            return dados if isinstance(dados, list) else []
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return []


def aguardar_janela_chrome(
    url: str,
    porta_debug: int,
    processo: subprocess.Popen[bytes],
    timeout: float = 60,
) -> None:
    limite = time.monotonic() + timeout
    encontrou_janela = False
    while True:
        paginas = obter_paginas_chrome(porta_debug)
        janela_aberta = any(
            pagina.get("type") == "page" and pagina.get("url", "").startswith(url)
            for pagina in paginas
        )
        if janela_aberta:
            encontrou_janela = True
        elif encontrou_janela:
            return
        elif time.monotonic() >= limite:
            raise RuntimeError(
                "O Chrome não confirmou a abertura da janela do QualliMetrics."
            )
        if processo.poll() is not None and not paginas and time.monotonic() >= limite:
            raise RuntimeError("O Chrome encerrou antes de abrir a janela do QualliMetrics.")
        time.sleep(0.5)


def main() -> int:
    if sys.version_info < (3, 10):
        print("O QualliMetrics precisa do Python 3.10 ou superior.", file=sys.stderr)
        return 1

    chrome = encontrar_chrome()
    if not chrome:
        print("Google Chrome não encontrado. Instale-o ou defina a variável CHROME_PATH.", file=sys.stderr)
        return 1

    porta = porta_disponivel()
    porta_debug = porta_disponivel()
    while porta_debug == porta:
        porta_debug = porta_disponivel()
    url = f"{URL_BASE}:{porta}"
    comando_streamlit = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(ROOT / "Run.py"),
        "--server.address=127.0.0.1",
        f"--server.port={porta}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
    ]

    print("Iniciando QualliMetrics...", flush=True)
    servidor = subprocess.Popen(comando_streamlit, cwd=ROOT)
    pasta_perfil = Path(tempfile.mkdtemp(prefix="quallimetrics-chrome-"))
    janela = None
    try:
        aguardar_streamlit(url, servidor)
        comando_chrome = [
            chrome,
            f"--app={url}",
            f"--user-data-dir={pasta_perfil}",
            "--no-first-run",
            "--no-default-browser-check",
            f"--remote-debugging-port={porta_debug}",
            "--remote-debugging-address=127.0.0.1",
        ]
        janela = subprocess.Popen(comando_chrome)
        aguardar_janela_chrome(url, porta_debug, janela)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as erro:
        print(f"Não foi possível abrir o QualliMetrics: {erro}", file=sys.stderr)
        return 1
    finally:
        if janela is not None and janela.poll() is None:
            janela.terminate()
        if servidor.poll() is None:
            servidor.terminate()
            try:
                servidor.wait(timeout=10)
            except subprocess.TimeoutExpired:
                servidor.kill()
        shutil.rmtree(pasta_perfil, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
