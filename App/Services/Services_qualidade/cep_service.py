"""Constantes e cálculos estatísticos usados pelas páginas de CEP."""

import math

import pandas as pd


CONSTANTE_D2 = {
    2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534,
    7: 2.704, 8: 2.847, 9: 2.970, 10: 3.078, 11: 3.173,
    12: 3.258, 13: 3.336, 14: 3.407, 15: 3.472, 16: 3.532,
    17: 3.588, 18: 3.640, 19: 3.689, 20: 3.735, 21: 3.778,
    22: 3.819, 23: 3.858, 24: 3.895, 25: 3.931,
}

CONSTANTES_CEP = {
    2: {"A2": 1.880, "D3": 0.000, "D4": 3.267, "d2": 1.128},
    3: {"A2": 1.023, "D3": 0.000, "D4": 2.574, "d2": 1.693},
    4: {"A2": 0.729, "D3": 0.000, "D4": 2.282, "d2": 2.059},
    5: {"A2": 0.577, "D3": 0.000, "D4": 2.114, "d2": 2.326},
    6: {"A2": 0.483, "D3": 0.000, "D4": 2.004, "d2": 2.534},
    7: {"A2": 0.419, "D3": 0.076, "D4": 1.924, "d2": 2.704},
    8: {"A2": 0.373, "D3": 0.136, "D4": 1.864, "d2": 2.847},
    9: {"A2": 0.337, "D3": 0.184, "D4": 1.816, "d2": 2.970},
    10: {"A2": 0.308, "D3": 0.223, "D4": 1.777, "d2": 3.078},
}


def calcular_indicadores_capacidade(maquina, dados_producao, dados_paradas, dias_uteis, config, specs):
    from datetime import date

    producao_total = 0
    pecas_refugadas = 0.0
    producao_diaria = {}
    velocidade_ideal = float(config.get(f"capacidade_{maquina}", 0))
    for data, maquina_registro, produto, quantidade, refugo_corte, refugo_palha, refugo_dia in dados_producao:
        if maquina_registro != maquina:
            continue
        quantidade = int(quantidade or 0)
        producao_total += quantidade
        data_registro = date.fromisoformat(data)
        producao_diaria[data_registro] = producao_diaria.get(data_registro, 0) + quantidade
        medidas = specs.get(str(produto), {}).get("Medidas", {})
        peso_produto_kg = float(medidas.get("Peso", 0)) / 1000
        peso_palha_kg = float(medidas.get("Peso_Palha", 0)) / 1000
        if peso_produto_kg > 0:
            pecas_refugadas += float(refugo_corte or 0) / peso_produto_kg
        if peso_palha_kg > 0:
            pecas_refugadas += float(refugo_palha or 0) / peso_palha_kg
        pecas_refugadas += int(refugo_dia or 0)
    minutos_planejados = len(dias_uteis) * float(config.get("horas_planejadas_dia", 0)) * 60
    minutos_parados = sum(float(duracao or 0) for _, maquina_parada, duracao in dados_paradas if maquina_parada == maquina)
    minutos_operacionais = max(minutos_planejados - minutos_parados, 0.0)
    disponibilidade = minutos_operacionais / minutos_planejados if minutos_planejados > 0 else 0.0
    capacidade_operacional = velocidade_ideal * minutos_operacionais
    desempenho = min(producao_total / capacidade_operacional, 1.0) if capacidade_operacional > 0 else 0.0
    quantidade_boas = max(producao_total - pecas_refugadas, 0.0)
    qualidade = quantidade_boas / producao_total if producao_total > 0 else 0.0
    return {"producao": producao_total, "pecas_refugadas": pecas_refugadas, "minutos_parados": minutos_parados,
            "disponibilidade": disponibilidade, "desempenho": desempenho, "qualidade": qualidade,
            "oee": disponibilidade * desempenho * qualidade, "velocidade_ideal": velocidade_ideal,
            "producao_diaria": producao_diaria}


def calcular_ppm_maquina(maquina, dados_cep, specs, caracteristicas):
    registros_por_produto = {produto: [] for produto in specs}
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
        proporcoes = []
        for indice, (_titulo, _coluna, chave_specs) in enumerate(caracteristicas):
            inferior, superior = map(float, specs[produto]["Limites"][chave_specs])
            quantidade = sum(1 for registro in registros if registro[indice + 3] is not None and inferior <= float(registro[indice + 3]) <= superior)
            proporcoes.append(quantidade / quantidade_registros)
        conformidade_ponderada += math.prod(proporcoes) * quantidade_registros
        total_registros += quantidade_registros
    if total_registros == 0:
        return None, 0
    return max((1 - conformidade_ponderada / total_registros) * 1_000_000, 0.0), total_registros


def calcular_proporcoes_qualidade(amostras, especificacoes, caracteristicas):
    indices = {"Peso": 0, "Comprimento_Tapete": 1, "Comprimento_Manta": 2, "Tempo_De_Absorcao": 3, "Tempo_De_Secagem": 4}
    resultado = {}
    for titulo, coluna, _amplitude, chave in caracteristicas:
        inferior, superior = map(float, especificacoes["Limites"][chave])
        valores = [float(amostra[indices[coluna]]) for amostra in amostras if amostra[indices[coluna]] is not None]
        resultado[titulo] = sum(inferior <= valor <= superior for valor in valores) / len(valores) if valores else None
    return resultado


def calcular_metricas_caracteristica(valores, amplitudes, alvo, limite_inferior, limite_superior):
    valores = [float(valor) for valor in valores]
    amplitudes = [float(valor) for valor in amplitudes]
    media = sum(valores) / len(valores) if valores else 0.0
    rms = math.sqrt(sum((valor - alvo) ** 2 for valor in valores) / len(valores)) if valores else 0.0
    amplitude_media = sum(amplitudes) / len(amplitudes) if amplitudes else 0.0
    dentro_limites = sum(limite_inferior <= valor <= limite_superior for valor in valores) / len(valores) if valores else 0.0
    coeficiente_variacao = rms / media if media != 0 else 0.0
    return {"media": media, "rms": rms, "amplitude_media": amplitude_media,
            "dentro_limites": dentro_limites, "coeficiente_variacao": coeficiente_variacao}


def calcular_indices_capacidade(valores, amplitudes, limite_inferior, limite_superior, tamanho_amostra):
    valores = [float(valor) for valor in valores]
    if len(valores) < 2:
        return None
    media = sum(valores) / len(valores)
    desvio_total = math.sqrt(sum((valor - media) ** 2 for valor in valores) / (len(valores) - 1))
    amplitudes = [float(valor) for valor in amplitudes]
    d2 = CONSTANTE_D2.get(tamanho_amostra)
    rbarra = sum(amplitudes) / len(amplitudes) if amplitudes else None
    desvio_intragrupo = rbarra / d2 if rbarra is not None and d2 else None

    def cp(desvio):
        return (limite_superior - limite_inferior) / (6 * desvio) if desvio and desvio > 0 else None

    def cpk(desvio):
        return min(limite_superior - media, media - limite_inferior) / (3 * desvio) if desvio and desvio > 0 else None

    return {"media": media, "cp": cp(desvio_intragrupo), "cpk": cpk(desvio_intragrupo),
            "pp": cp(desvio_total), "ppk": cpk(desvio_total)}


def limites_grafico_xbarra(dados, coluna_valor, media_geral, amplitude_media, alvo, d2, tamanho_amostra):
    sigma = amplitude_media / d2 if d2 else 0.0
    erro_padrao = sigma / (tamanho_amostra ** 0.5)
    superior, inferior = media_geral + 3 * erro_padrao, media_geral - 3 * erro_padrao
    menor = min(float(dados[coluna_valor].min()), inferior, alvo)
    maior = max(float(dados[coluna_valor].max()), superior, alvo)
    margem = (maior - menor) * 0.12
    if margem == 0:
        margem = max(abs(media_geral) * 0.01, 0.1)
    return {"superior": superior, "inferior": inferior, "dominio": (menor - margem, maior + margem)}


def dados_grafico_rbarra(amplitude_media, d3, d4):
    return {"superior": d4 * amplitude_media, "inferior": d3 * amplitude_media, "centro": amplitude_media}


def calcular_cusum(valores, amplitudes, referencia, d2):
    if not amplitudes:
        return None
    amplitude_media = sum(float(valor) for valor in amplitudes) / len(amplitudes)
    sigma = amplitude_media / d2 if d2 else 0.0
    if sigma <= 0:
        return None
    k, limite = 0.5 * sigma, 4 * sigma
    positivo = negativo = 0.0
    positivos, negativos = [], []
    for valor in valores:
        valor = float(valor)
        positivo = max(0.0, positivo + valor - referencia - k)
        negativo = max(0.0, negativo + referencia - k - valor)
        positivos.append(positivo)
        negativos.append(negativo)
    limite_y = max(limite, max(positivos, default=0.0), max(negativos, default=0.0))
    margem = limite_y * 0.1 if limite_y > 0 else 1.0
    return {"sigma": sigma, "k": k, "limite": limite, "amplitude_media": amplitude_media, "positivos": positivos,
            "negativos": negativos, "limite_y": limite_y + margem}


def preparar_distribuicao_capacidade(valores, limite_inferior, limite_superior, alvo):
    valores = sorted(float(valor) for valor in valores)
    quantidade = len(valores)
    media = sum(valores) / quantidade
    desvio = math.sqrt(sum((valor - media) ** 2 for valor in valores) / (quantidade - 1)) if quantidade > 1 else 0.0
    histograma = calcular_histograma(valores)
    dominio_minimo = min(valores[0], limite_inferior, alvo)
    dominio_maximo = max(valores[-1], limite_superior, alvo)
    margem = (dominio_maximo - dominio_minimo) * 0.05 or 0.5
    dominio = [dominio_minimo - margem, dominio_maximo + margem]
    curva = []
    if desvio > 0:
        pontos = [dominio_minimo + (dominio_maximo - dominio_minimo) * indice / 199 for indice in range(200)]
        curva = [[valor, quantidade * 0.1 * math.exp(-0.5 * ((valor - media) / desvio) ** 2) /
                  (desvio * math.sqrt(2 * math.pi))] for valor in pontos]
    q1, q3 = float(pd.Series(valores).quantile(0.25)), float(pd.Series(valores).quantile(0.75))
    iqr = q3 - q1
    inferior_bigode, superior_bigode = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    observacoes = [{"Grupo": "Medições CEP", "Valor": valor,
                    "Classificação": "Outlier" if valor < inferior_bigode or valor > superior_bigode
                    else "Dentro dos limites dos bigodes"} for valor in valores]
    extremos = [min(valor for valor in valores if valor >= inferior_bigode),
                max(valor for valor in valores if valor <= superior_bigode)]
    return {"media": media, "desvio": desvio, "quantidade": quantidade, "histograma": histograma,
            "dominio": dominio, "observacoes": observacoes, "extremos_bigodes": extremos, "curva": curva}


def calcular_histograma(valores):
    return (pd.Series(valores, dtype="float64").value_counts().sort_index()
            .rename_axis("Peso").rename("Ocorrências").reset_index())
