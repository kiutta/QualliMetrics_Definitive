import calendar
import json
import math
import sqlite3
import threading
import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape


_CLOSE_LOCK = threading.Lock()


def _intervalos_semanais(inicio, fim, dias_uteis, producao_por_dia, config):
    primeiro_mes = inicio.replace(day=1)
    ultimo_mes = date(inicio.year, inicio.month, calendar.monthrange(inicio.year, inicio.month)[1])
    dias_mes = []
    dia = primeiro_mes
    while dia <= ultimo_mes:
        dias_mes.append(dia)
        dia += timedelta(days=1)

    quantidade_dias_uteis = sum(
        dias_uteis.get(dia.isoformat(), int(dia.weekday() < 5)) for dia in dias_mes
    )
    meta_mensal = float(config.get("meta_mensal", 0))
    # A tela de Produtividade já grava meta_semanal com os déficits
    # redistribuídos. O relatório recalcula esse ajuste a partir da base para
    # não somar o déficit uma segunda vez.
    metas_base_salvas = config.get("meta_semanal_0", [])
    metas_ajustadas_salvas = config.get("meta_semanal", [])
    config_mes = config.get("ano_mes_calendario")
    velocidade_total = float(config.get("capacidade_M1", 0)) + float(
        config.get("capacidade_M2", 0)
    )
    horas_dia = float(config.get("horas_planejadas_dia", 0))

    semanas = []
    dias_por_semana = []
    indice_semana = 0
    semana_inicio = primeiro_mes - timedelta(days=primeiro_mes.weekday())
    while semana_inicio <= ultimo_mes:
        semana_fim = semana_inicio + timedelta(days=6)
        intervalo_inicio = max(semana_inicio, primeiro_mes)
        intervalo_fim = min(semana_fim, ultimo_mes)
        dias_da_semana = [
            data for data in dias_mes if intervalo_inicio <= data <= intervalo_fim
        ]
        uteis = sum(
            dias_uteis.get(data.isoformat(), int(data.weekday() < 5))
            for data in dias_da_semana
        )
        if config_mes == inicio.strftime("%Y-%m") and indice_semana < len(metas_base_salvas):
            meta = float(metas_base_salvas[indice_semana])
        else:
            meta = meta_mensal * uteis / quantidade_dias_uteis if quantidade_dias_uteis else 0
        produzido = sum(
            quantidade
            for data, quantidade in producao_por_dia.items()
            if intervalo_inicio <= date.fromisoformat(data) <= intervalo_fim
        )
        capacidade = velocidade_total * horas_dia * 60 * uteis
        dias_por_semana.append(
            [
                {"data": data, "util": dias_uteis.get(data.isoformat(), int(data.weekday() < 5))}
                for data in dias_da_semana
            ]
        )
        semanas.append(
            {
                "inicio": intervalo_inicio,
                "fim": intervalo_fim,
                "dias_uteis": uteis,
                "meta": meta,
                "produzido": produzido,
                "saturacao": None,
                "atingida": produzido >= meta and meta > 0,
            }
        )
        indice_semana += 1
        semana_inicio += timedelta(days=7)

    from App.Services.Services_produtividade.produtividade_calculos import (
        ProdutividadeCalculos,
    )

    mesma_config_mes = (
        config_mes == inicio.strftime("%Y-%m")
        and len(metas_base_salvas) == len(semanas)
        and len(metas_ajustadas_salvas) == len(semanas)
    )
    producoes_semanais = [semana["produzido"] for semana in semanas]
    referencia_metas = min(date.today(), fim)
    _, metas_recalculadas = ProdutividadeCalculos.recalcular_metas_semanais(
        meta_mensal,
        dias_por_semana,
        [float(valor) for valor in metas_base_salvas] if mesma_config_mes else [],
        [float(valor) for valor in metas_ajustadas_salvas] if mesma_config_mes else [],
        producoes_semanais,
        referencia_metas,
        recalcular_historico=int(config.get("versao_calculo_metas_semanais", 0)) < 2,
    )
    for semana, meta in zip(semanas, metas_recalculadas):
        semana["meta"] = meta
        semana["atingida"] = semana["produzido"] >= meta and meta > 0

    for semana in semanas:
        capacidade = velocidade_total * horas_dia * 60 * semana["dias_uteis"]
        semana["saturacao"] = (
            semana["meta"] / capacidade * 100 if capacidade > 0 else None
        )
    return semanas


def _formatar_numero(valor, casas=0):
    if valor is None:
        return "—"
    return f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _montar_html(inicio, fim, meta, produzido, percentual, semanas, parcial=False, indicadores=None):
    indicadores = indicadores or {}
    situacao = "Meta alcançada" if produzido >= meta and meta > 0 else "Meta não alcançada"
    classe = "atingida" if situacao == "Meta alcançada" else "nao-atingida"
    linhas = "".join(
        "<tr>"
        f"<td>{semana['inicio'].strftime('%d/%m')} a {semana['fim'].strftime('%d/%m')}</td>"
        f"<td>{semana['dias_uteis']}</td>"
        f"<td>{_formatar_numero(semana['meta'])}</td>"
        f"<td>{_formatar_numero(semana['produzido'])}</td>"
        f"<td>{'—' if semana['saturacao'] is None else _formatar_numero(semana['saturacao'], 1) + '%'}</td>"
        f"<td><span class='{ 'atingida' if semana['atingida'] else 'nao-atingida' }'>"
        f"{'Meta alcançada' if semana['atingida'] else 'Meta não alcançada'}</span></td>"
        "</tr>"
        for semana in semanas
    )
    percentual_texto = "—" if percentual is None else f"{_formatar_numero(percentual, 1)}%"
    qualidade_linhas = "".join(
        f"<tr><td>{maquina}</td><td>{produto}</td><td>{_formatar_numero(valor, 1)}%</td></tr>"
        for maquina, produto, valor in indicadores.get("qualidade", [])
    ) or '<tr><td colspan="3">Sem dados CEP no período.</td></tr>'
    capacidade_linhas = "".join(
        f"<tr><td>{produto}</td><td>{caracteristica}</td><td>{_formatar_numero(cp, 2)}</td><td>{_formatar_numero(cpk, 2)}</td></tr>"
        for produto, caracteristica, cp, cpk in indicadores.get("capacidade", [])
    ) or '<tr><td colspan="4">Sem dados suficientes de capacidade.</td></tr>'
    cep_linhas = "".join(
        f"<tr><td>{maquina}</td><td>{produto}</td><td>{caracteristica}</td><td>{sinais}</td><td>{quantidade}</td><td>{_formatar_numero(media, 2)}</td><td>{_formatar_numero(rbarra, 2)}</td></tr>"
        for maquina, produto, caracteristica, quantidade, media, rbarra, sinais in indicadores.get("cep", [])
    ) or '<tr><td colspan="7">Nenhum sinal de instabilidade detectado.</td></tr>'
    perdas = indicadores.get("perdas", {})
    paradas = indicadores.get("paradas", {})
    oee = indicadores.get("oee", {})
    pareto_svg = indicadores.get("pareto_svg", "")
    graficos_cep = indicadores.get("graficos_cep", [])
    relatorio_tipo = "Relatório parcial" if parcial else "Relatório mensal"
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{relatorio_tipo} QualliMetrics — {inicio.strftime('%m/%Y')}</title>
<style>
@page {{ size:A4; margin:16mm; }}
* {{ box-sizing:border-box; }} body {{ margin:0; color:#172033; background:#f1f5f9; font:14px Arial, sans-serif; }}
main {{ max-width:1080px; margin:28px auto; padding:0 20px 36px; }}
.cabecalho,.painel {{ background:#fff; border:1px solid #dbe3ed; border-radius:14px; padding:22px; margin-bottom:16px; }}
.cabecalho {{ border-top:5px solid #2563eb; }} h1 {{ margin:0 0 6px; font-size:27px; }} h2 {{ margin:0 0 16px; font-size:19px; }}
.muted {{ color:#64748b; }} .cards {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; }}
.card {{ background:#f8fafc; border:1px solid #dbe3ed; border-radius:10px; padding:15px; min-height:88px; }}
.card small {{ display:block; color:#64748b; font-weight:700; margin-bottom:9px; }} .card strong {{ font-size:20px; }}
.atingida {{ color:#0f766e; background:#ccfbf1; }} .nao-atingida {{ color:#be123c; background:#ffe4e6; }}
span.atingida,span.nao-atingida {{ display:inline-block; border-radius:999px; padding:5px 9px; font-weight:700; font-size:12px; }}
.scroll {{ overflow-x:auto; }} table {{ width:100%; border-collapse:collapse; }} th,td {{ padding:10px; border-bottom:1px solid #e7edf3; text-align:left; }}
th {{ color:#475569; background:#f8fafc; font-size:12px; }} .rodape {{ margin-top:15px; color:#64748b; font-size:11px; }}
.nota {{ color:#64748b; font-size:12px; }} .painel svg {{ display:block;width:100%;height:auto; }} .cep-figure {{ margin:14px 0;padding:12px;border:1px solid #dbe3ed;border-radius:10px;background:#fff; }}
@media(max-width:700px) {{ .cards {{ grid-template-columns:repeat(2,1fr); }} }}
@media print {{ body {{ background:#fff; }} main {{ margin:0; max-width:none; padding:0; }} .cabecalho,.painel {{ break-inside:avoid; }} }}
</style></head><body><main>
<header class="cabecalho"><h1>QualliMetrics · {relatorio_tipo}</h1>
<div class="muted">Período: {inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')} · Gerado em {date.today().strftime('%d/%m/%Y')}</div></header>
<section class="painel"><h2>Produção mensal</h2><div class="cards">
<div class="card"><small>Meta mensal</small><strong>{_formatar_numero(meta)} peças</strong></div>
<div class="card"><small>Produção realizada</small><strong>{_formatar_numero(produzido)} peças</strong></div>
<div class="card"><small>Meta atingida</small><strong>{percentual_texto}</strong></div>
<div class="card"><small>Situação</small><strong class="{classe}">{situacao}</strong></div>
</div></section>
<section class="painel"><h2>Desempenho semanal</h2><div class="scroll"><table>
<thead><tr><th>Semana</th><th>Dias úteis</th><th>Meta atualizada</th><th>Produção</th><th>Saturação</th><th>Situação</th></tr></thead>
<tbody>{linhas or '<tr><td colspan="6">Sem semanas no período.</td></tr>'}</tbody></table></div>
<div class="rodape">Saturação semanal = meta semanal ÷ ((velocidade M1 + velocidade M2) × tempo padrão diário em horas × 60 × dias úteis da semana) × 100.</div></section>
<section class="painel"><h2>Resumo da qualidade</h2><div class="scroll"><table><thead><tr><th>Máquina</th><th>Produto</th><th>Conformidade</th></tr></thead><tbody>{qualidade_linhas}</tbody></table></div></section>
<section class="painel"><h2>Perdas</h2><div class="cards"><div class="card"><small>Refugo de corte</small><strong>{_formatar_numero(perdas.get('corte', 0), 1)} kg</strong></div><div class="card"><small>Refugo de palha</small><strong>{_formatar_numero(perdas.get('palha', 0), 1)} kg</strong></div><div class="card"><small>Corte M1 sobre o total</small><strong>{_formatar_numero(perdas.get('percentual_corte_m1', 0), 1)}%</strong></div><div class="card"><small>Corte M2 sobre o total</small><strong>{_formatar_numero(perdas.get('percentual_corte_m2', 0), 1)}%</strong></div></div></section>
<section class="painel"><h2>OEE e peças fora da especificação por milhão</h2><div class="cards">{''.join(f'<div class="card"><small>OEE — {maquina}</small><strong>{_formatar_numero(valores.get("oee", 0) * 100, 1)}%</strong><p class="nota">Disponibilidade {_formatar_numero(valores.get("disponibilidade", 0) * 100, 1)}% · Desempenho {_formatar_numero(valores.get("desempenho", 0) * 100, 1)}% · Qualidade {_formatar_numero(valores.get("qualidade", 0) * 100, 1)}%</p></div><div class="card"><small>PPM — {maquina}</small><strong>{_formatar_numero(valores.get("ppm", 0), 0)}</strong></div>' for maquina, valores in oee.items())}</div><p class="nota">OEE = disponibilidade × desempenho × qualidade; desempenho limitado a 100%.</p></section>
<section class="painel"><h2>Controle de paradas</h2><div class="cards"><div class="card"><small>Tempo total</small><strong>{_formatar_numero(paradas.get('total', 0), 1)} min</strong></div><div class="card"><small>Média por ocorrência</small><strong>{_formatar_numero(paradas.get('media', 0), 1)} min</strong></div><div class="card"><small>Maior parada</small><strong>{_formatar_numero(paradas.get('maior_minutos', 0), 1)} min</strong><p class="nota">{paradas.get('maior_motivo', '—')} — {paradas.get('maior_maquina', '—')}</p></div></div></section>
<section class="painel"><h2>Pareto de paradas — tempo total combinado</h2>{pareto_svg or '<p class="nota">Sem paradas registradas no período para montar o Pareto.</p>'}</section>
<section class="painel"><h2>Capacidade limitante por produto</h2><p class="nota">Mostra a característica com menor Cpk de cada produto.</p><div class="scroll"><table><thead><tr><th>Produto</th><th>Característica</th><th>Cp</th><th>Cpk</th></tr></thead><tbody>{capacidade_linhas}</tbody></table></div></section>
<section class="painel"><h2>Controle estatístico de processo</h2><p class="nota">Lista características com sinais fora de controle em X̄, R̄ ou CUSUM.</p><div class="scroll"><table><thead><tr><th>Máquina</th><th>Produto</th><th>Característica</th><th>Sinal</th><th>Subgrupos</th><th>Média</th><th>R̄</th></tr></thead><tbody>{cep_linhas}</tbody></table></div></section>
<section class="painel"><h2>Cartas de controle CEP</h2><p class="nota">Séries X̄, R̄ e CUSUM por produto e característica.</p>{''.join(f'<figure class="cep-figure"><figcaption>{escape(titulo)}</figcaption>{svg}</figure>' for titulo, svg in graficos_cep) if graficos_cep else '<p class="nota">Sem subgrupos CEP suficientes para gerar as cartas.</p>'}</section>
</main></body></html>"""


def _buscar_tabela(connection, sql, parametros):
    cursor = connection.execute(sql, parametros)
    nomes = [coluna[0] for coluna in cursor.description]
    return nomes, cursor.fetchall()


def _exportar_excel(caminho, tabelas, resumo, semanas):
    planilhas = dict(tabelas)
    planilhas["Resumo"] = (["Indicador", "Valor"], [tuple(item.values()) for item in resumo])
    colunas_semanas = list(semanas[0]) if semanas else [
        "Início da semana", "Fim da semana", "Dias úteis", "Meta atualizada",
        "Produção", "Saturação (%)", "Situação",
    ]
    planilhas["Metas semanais"] = (
        colunas_semanas,
        [tuple(item[coluna] for coluna in colunas_semanas) for item in semanas],
    )

    def numero_coluna(indice):
        letras = ""
        while indice:
            indice, resto = divmod(indice - 1, 26)
            letras = chr(65 + resto) + letras
        return letras

    def celula_xml(referencia, valor):
        if valor is None:
            return f'<c r="{referencia}"/>'
        if isinstance(valor, bool):
            return f'<c r="{referencia}" t="b"><v>{int(valor)}</v></c>'
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            numero = str(valor) if math.isfinite(float(valor)) else ""
            return f'<c r="{referencia}"><v>{numero}</v></c>'
        texto = escape(str(valor))
        return (
            f'<c r="{referencia}" t="inlineStr"><is><t xml:space="preserve">'
            f"{texto}</t></is></c>"
        )

    partes_planilhas = []
    for indice, (nome, (colunas, linhas)) in enumerate(planilhas.items(), start=1):
        todas_linhas = [colunas, *linhas]
        linhas_xml = []
        for numero_linha, linha in enumerate(todas_linhas, start=1):
            celulas = "".join(
                celula_xml(f"{numero_coluna(numero_celuna)}{numero_linha}", valor)
                for numero_celuna, valor in enumerate(linha, start=1)
            )
            linhas_xml.append(f'<row r="{numero_linha}">{celulas}</row>')
        ultima_coluna = numero_coluna(max(1, len(colunas)))
        ultima_linha = max(1, len(todas_linhas))
        partes_planilhas.append(
            (
                f"xl/worksheets/sheet{indice}.xml",
                f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<dimension ref="A1:{ultima_coluna}{ultima_linha}"/>'
                f'<sheetData>{"".join(linhas_xml)}</sheetData></worksheet>',
            )
        )

    workbook_sheets = "".join(
        f'<sheet name="{escape(nome[:31])}" sheetId="{indice}" r:id="rId{indice}"/>'
        for indice, nome in enumerate(planilhas, start=1)
    )
    workbook_rels = "".join(
        f'<Relationship Id="rId{indice}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{indice}.xml"/>'
        for indice in range(1, len(planilhas) + 1)
    )
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{indice}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for indice in range(1, len(planilhas) + 1)
    )
    tipos = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        f"{overrides}</Types>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{workbook_sheets}</sheets></workbook>"
    )
    workbook_relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{workbook_rels}</Relationships>"
    )
    raiz_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>'
    )
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.writestr("[Content_Types].xml", tipos)
        arquivo.writestr("_rels/.rels", raiz_rels)
        arquivo.writestr("xl/workbook.xml", workbook)
        arquivo.writestr("xl/_rels/workbook.xml.rels", workbook_relationships)
        for caminho_planilha, conteudo in partes_planilhas:
            arquivo.writestr(caminho_planilha, conteudo)


def _montar_pdf(inicio, fim, meta, produzido, percentual, semanas, parcial, indicadores=None):
    """Gera um PDF A4 paisagem equivalente ao resumo HTML sem dependências externas."""
    largura, altura = 842, 595
    comandos = []

    def cor_rgb(hexadecimal):
        return tuple(int(hexadecimal[indice:indice + 2], 16) / 255 for indice in (1, 3, 5))

    def retangulo(x, topo, w, h, cor_fundo, cor_borda=None):
        r, g, b = cor_rgb(cor_fundo)
        comandos.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
        if cor_borda:
            rb, gb, bb = cor_rgb(cor_borda)
            comandos.append(f"{rb:.3f} {gb:.3f} {bb:.3f} RG 0.8 w")
            comandos.append(f"{x} {altura - topo - h} {w} {h} re B")
        else:
            comandos.append(f"{x} {altura - topo - h} {w} {h} re f")

    def texto(x, topo, conteudo, tamanho=10, negrito=False, cor="#172033"):
        r, g, b = cor_rgb(cor)
        codificado = str(conteudo).encode("cp1252", errors="replace").hex().upper()
        nome_fonte = "F2" if negrito else "F1"
        y = altura - topo - tamanho
        comandos.append(
            f"BT /{nome_fonte} {tamanho} Tf {r:.3f} {g:.3f} {b:.3f} rg "
            f"1 0 0 1 {x} {y} Tm <{codificado}> Tj ET"
        )

    parcial_texto = "Relatório parcial" if parcial else "Relatório mensal"
    situacao = "Meta alcançada" if produzido >= meta and meta > 0 else "Meta não alcançada"
    percentual_texto = "—" if percentual is None else f"{_formatar_numero(percentual, 1)}%"
    retangulo(24, 22, 794, 84, "#FFFFFF", "#DCE3ED")
    retangulo(24, 22, 794, 5, "#2563EB")
    texto(42, 45, f"QualliMetrics · {parcial_texto}", 22, True)
    texto(42, 78, f"Período: {inicio:%d/%m/%Y} a {fim:%d/%m/%Y} · Gerado em {date.today():%d/%m/%Y}", 10, False, "#64748B")

    retangulo(24, 122, 794, 112, "#FFFFFF", "#DCE3ED")
    texto(42, 138, "Produção mensal", 15, True)
    cards = [
        ("Meta mensal", f"{_formatar_numero(meta)} peças", "#172033"),
        ("Produção realizada", f"{_formatar_numero(produzido)} peças", "#172033"),
        ("Meta atingida", percentual_texto, "#172033"),
        ("Situação", situacao, "#0F766E" if situacao == "Meta alcançada" else "#BE123C"),
    ]
    largura_card = 180
    for indice, (rotulo, valor, cor) in enumerate(cards):
        x = 42 + indice * 190
        retangulo(x, 165, largura_card, 51, "#F8FAFC", "#DCE3ED")
        texto(x + 10, 174, rotulo, 8, True, "#64748B")
        texto(x + 10, 191, valor, 13, True, cor)

    retangulo(24, 250, 794, 304, "#FFFFFF", "#DCE3ED")
    texto(42, 265, "Desempenho semanal", 15, True)
    cabecalho_topo = 296
    colunas = [42, 220, 300, 405, 510, 625]
    titulos = ["Semana", "Dias úteis", "Meta atualizada", "Produção", "Saturação", "Situação"]
    larguras = [178, 80, 105, 105, 115, 165]
    retangulo(42, cabecalho_topo, 754, 26, "#F8FAFC")
    for x, titulo in zip(colunas, titulos):
        texto(x + 5, cabecalho_topo + 8, titulo, 8, True, "#475569")
    for indice, semana in enumerate(semanas):
        topo = cabecalho_topo + 26 + indice * 31
        if topo + 31 > 542:
            break
        if indice % 2 == 0:
            retangulo(42, topo, 754, 31, "#FFFFFF")
        valores = [
            f"{semana['inicio']:%d/%m} a {semana['fim']:%d/%m}",
            str(semana["dias_uteis"]),
            _formatar_numero(semana["meta"]),
            _formatar_numero(semana["produzido"]),
            "—" if semana["saturacao"] is None else f"{_formatar_numero(semana['saturacao'], 1)}%",
            "Meta alcançada" if semana["atingida"] else "Meta não alcançada",
        ]
        for coluna, (x, valor) in enumerate(zip(colunas, valores)):
            texto(
                x + 5,
                topo + 9,
                valor,
                8,
                coluna == 5,
                ("#0F766E" if semana["atingida"] else "#BE123C") if coluna == 5 else "#172033",
            )
    texto(42, 534, "Saturação = meta semanal ÷ capacidade planejada da semana.", 8, False, "#64748B")

    fluxo = "\n".join(comandos).encode("ascii")
    comandos = []
    indicadores = indicadores or {}
    texto(32, 30, "Indicadores de qualidade e operação", 20, True)
    texto(32, 60, f"Período: {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}", 10, False, "#64748B")
    y = 100
    texto(32, y, "Qualidade por produto e máquina", 14, True)
    y += 25
    for maquina, produto, conformidade in indicadores.get("qualidade", [])[:12]:
        texto(40, y, f"{maquina} · {produto}: conformidade {_formatar_numero(conformidade, 1)}%", 10)
        y += 18
    y += 10
    texto(32, y, "Perdas e paradas", 14, True)
    perdas = indicadores.get("perdas", {})
    paradas = indicadores.get("paradas", {})
    texto(40, y + 22, f"Refugo de corte: {_formatar_numero(perdas.get('corte', 0), 1)} kg · refugo de palha: {_formatar_numero(perdas.get('palha', 0), 1)} kg", 10)
    texto(40, y + 40, f"Paradas: {_formatar_numero(paradas.get('total', 0), 1)} min · média {_formatar_numero(paradas.get('media', 0), 1)} min · maior: {paradas.get('maior_motivo', '—')} ({paradas.get('maior_maquina', '—')})", 10)
    y += 75
    texto(32, y, "OEE e peças fora da especificação por milhão", 14, True)
    for maquina, valores in indicadores.get("oee", {}).items():
        texto(40, y + 22, f"{maquina}: OEE {_formatar_numero(valores.get('oee', 0) * 100, 1)}% · disponibilidade {_formatar_numero(valores.get('disponibilidade', 0) * 100, 1)}% · desempenho {_formatar_numero(valores.get('desempenho', 0) * 100, 1)}% · qualidade {_formatar_numero(valores.get('qualidade', 0) * 100, 1)}% · PPM {_formatar_numero(valores.get('ppm', 0), 0)}", 9)
        y += 18
    y += 20
    texto(32, y, "Capacidade limitante por produto (menor Cpk)", 14, True)
    y += 22
    for produto, caracteristica, cp, cpk in indicadores.get("capacidade", [])[:12]:
        texto(40, y, f"{produto} · {caracteristica}: Cp {_formatar_numero(cp, 2)} · Cpk {_formatar_numero(cpk, 2)}", 9)
        y += 17
    y += 12
    texto(32, y, "Sinais CEP: X̄, R̄ e CUSUM", 14, True)
    y += 22
    for maquina, produto, caracteristica, quantidade, media, rbarra, sinais in indicadores.get("cep", [])[:10]:
        texto(40, y, f"{maquina} · {produto} · {caracteristica}: {sinais}; {quantidade} subgrupos; média {_formatar_numero(media, 2)}; R̄ {_formatar_numero(rbarra, 2)}", 9)
        y += 17
    if not indicadores.get("cep"):
        texto(40, y, "Nenhum sinal fora de controle detectado no período.", 9)
    fluxo_indicadores = "\n".join(comandos).encode("ascii")
    fluxos_graficos = []
    pareto = indicadores.get("pareto_data", [])
    if pareto:
        comandos = []
        texto(30, 28, "Pareto de paradas — tempo total combinado", 20, True)
        total = sum(v for _, v in pareto) or 1
        maximo = max(v for _, v in pareto) or 1
        x0, x1, ybottom, chart_height = 62, 780, 420, 300
        step = (x1 - x0) / len(pareto)
        acum = 0.0
        xs, ys = [], []
        for i, (motivo, valor) in enumerate(pareto):
            x = x0 + i * step
            bar_h = chart_height * valor / maximo
            retangulo(x + step * .15, ybottom - bar_h, max(step * .70, 4), bar_h, "#EF4444")
            texto(x + 1, ybottom + 10, str(motivo)[:14], 7, False, "#475569")
            texto(x + 1, max(ybottom - bar_h - 15, 70), _formatar_numero(valor, 1), 8, True)
            acum += valor
            xs.append(x + step / 2)
            ys.append(altura - (ybottom - chart_height * acum / total))
            texto(x + 1, altura - (ybottom - chart_height * acum / total) - 14, f"{acum / total * 100:.0f}%", 8, True, "#2563EB")
        rgb = cor_rgb("#2563EB")
        comandos.append(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG 2 w")
        for idx, (x, ypoint) in enumerate(zip(xs, ys)):
            comandos.append(f"{x:.2f} {ypoint:.2f} {'m' if idx == 0 else 'l'}")
        comandos.append("S")
        texto(62, 480, "Barras: minutos totais de M1 + M2 · linha azul: percentual acumulado", 9, False, "#64748B")
        fluxos_graficos.append("\n".join(comandos).encode("ascii"))

    for carta in indicadores.get("dados_cartas", []):
        comandos = []
        texto(30, 25, f"Cartas CEP — {carta['titulo']}", 18, True)
        valores = carta["valores"]
        amplitudes = carta["amplitudes"]
        cplus = carta["cusum_positivo"]
        cminus = carta["cusum_negativo"]
        sample_n = carta["tamanho"]
        margem_x = 3 * carta["sigma"] / math.sqrt(sample_n) if carta["sigma"] and sample_n else 0
        def plot_linha(topo, titulo, series, central, lower, upper, cores, referencia=None, cusum=False):
            texto(38, topo, titulo, 12, True)
            valores_escala = [v for serie in series for v in serie] + [central, lower, upper]
            minimo, maximo = min(valores_escala), max(valores_escala)
            if cusum:
                minimo = 0.0
                maximo = max(maximo, 0.0) * 1.1 or 1.0
            else:
                if maximo <= minimo:
                    minimo -= 1; maximo += 1
                margem = (maximo - minimo) * .12
                minimo -= margem; maximo += margem
            x0, x1 = 65, 790
            ytop, ybottom = topo + 18, topo + 125
            def xy(i, valor):
                x = x0 + (x1-x0) * i / max(len(series[0])-1,1)
                y = altura - (ybottom - (valor-minimo)/(maximo-minimo)*(ybottom-ytop))
                return x,y
            linhas_limite = ((upper,"#DC2626","[4 3] 0 d"),) if cusum else ((lower,"#DC2626","[4 3] 0 d"),(central,"#64748B","[] 0 d"),(upper,"#DC2626","[4 3] 0 d"))
            for limite, cor, dash in linhas_limite:
                yy = xy(0, limite)[1]
                comandos.append(f"{cor_rgb(cor)[0]:.3f} {cor_rgb(cor)[1]:.3f} {cor_rgb(cor)[2]:.3f} RG 1 w {dash} {x0} {yy:.2f} m {x1} {yy:.2f} l S [] 0 d")
            if cusum:
                yy = xy(0, 0.0)[1]
                rgb = cor_rgb("#64748B")
                comandos.append(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG 1.5 w [] 0 d {x0} {yy:.2f} m {x1} {yy:.2f} l S")
            if referencia is not None:
                yy=xy(0,referencia)[1]
                rgb=cor_rgb("#3B82F6")
                comandos.append(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG 1 w [2 4] 0 d {x0} {yy:.2f} m {x1} {yy:.2f} l S [] 0 d")
            for serie, cor in zip(series, cores):
                rgb=cor_rgb(cor)
                comandos.append(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG 1.5 w")
                for idx, valor in enumerate(serie):
                    x,ypt=xy(idx,valor)
                    comandos.append(f"{x:.2f} {ypt:.2f} {'m' if idx==0 else 'l'}")
                comandos.append("S")
        plot_linha(70,"X̄ — médias, centro, limites e alvo",[valores],carta["media"],carta["media"]-margem_x,carta["media"]+margem_x,["#2563EB"],carta["alvo"])
        plot_linha(235,"R̄ — amplitudes",[amplitudes],carta["rbarra"],carta["d3"]*carta["rbarra"],carta["d4"]*carta["rbarra"],["#0F766E"])
        plot_linha(400,"CUSUM — C+ e C−",[cplus,cminus],0,0,carta["h"],["#DC2626","#2563EB"],cusum=True)
        fluxos_graficos.append("\n".join(comandos).encode("ascii"))

    fluxos = [fluxo, fluxo_indicadores, *fluxos_graficos]
    quantidade_paginas = len(fluxos)
    id_font1 = 3 + quantidade_paginas
    id_font2 = id_font1 + 1
    id_conteudo_inicio = id_font2 + 1
    page_ids = list(range(3, 3 + quantidade_paginas))
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        (f"<< /Type /Pages /Kids [{' '.join(f'{page_id} 0 R' for page_id in page_ids)}] /Count {quantidade_paginas} >>").encode("ascii"),
    ]
    for indice in range(quantidade_paginas):
        content_id = id_conteudo_inicio + indice
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 {id_font1} 0 R /F2 {id_font2} 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
    objetos.extend([
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ])
    for fluxo_pagina in fluxos:
        objetos.append(f"<< /Length {len(fluxo_pagina)} >>\nstream\n".encode("ascii") + fluxo_pagina + b"\nendstream")
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{numero} 0 obj\n".encode("ascii"))
        pdf.extend(objeto)
        pdf.extend(b"\nendobj\n")
    inicio_xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF".encode("ascii")
    )
    return bytes(pdf)


def _svg_pareto_paradas(paradas):
    totais = {}
    for row in paradas:
        motivo = str(row[4])
        totais[motivo] = totais.get(motivo, 0.0) + float(row[5] or 0)
    ordenados = sorted(totais.items(), key=lambda item: item[1], reverse=True)
    largura_svg = max(1000, 90 * len(ordenados))
    partes = [f'<svg viewBox="0 0 {largura_svg} 430" role="img" aria-label="Pareto de tempo total de paradas com percentual acumulado" xmlns="http://www.w3.org/2000/svg"><rect width="{largura_svg}" height="430" fill="#fff"/>']
    if not ordenados:
        return ''.join(partes + ['<text x="40" y="80" font-size="14" fill="#64748b">Sem paradas registradas</text></svg>'])
    x0, x1, ytop, ybottom = 65, largura_svg - 70, 55, 315
    maximo = max(v for _, v in ordenados) or 1
    total = sum(v for _, v in ordenados) or 1
    passo = (x1 - x0) / len(ordenados)
    acumulado = 0.0
    pontos = []
    partes.append('<text x="65" y="28" font-size="17" font-weight="bold" fill="#172033">Tempo total por motivo e percentual acumulado</text>')
    for indice, (motivo, minutos) in enumerate(ordenados):
        x = x0 + indice * passo
        altura_barra = (ybottom - ytop) * minutos / maximo
        y = ybottom - altura_barra
        partes.append(f'<rect x="{x+passo*.16:.1f}" y="{y:.1f}" width="{max(passo*.68,4):.1f}" height="{altura_barra:.1f}" fill="#ef4444"/>')
        partes.append(f'<text x="{x+passo/2:.1f}" y="{max(y-5,48):.1f}" text-anchor="middle" font-size="10" fill="#334155">{_formatar_numero(minutos,1)}</text>')
        partes.append(f'<text x="{x+passo/2:.1f}" y="340" text-anchor="end" transform="rotate(-35 {x+passo/2:.1f} 340)" font-size="10" fill="#334155">{escape(motivo[:36])}</text>')
        acumulado += minutos
        percent = acumulado / total * 100
        py = ybottom - (percent / 100) * (ybottom - ytop)
        pontos.append(f"{x+passo/2:.1f},{py:.1f}")
        partes.append(f'<circle cx="{x+passo/2:.1f}" cy="{py:.1f}" r="4" fill="#2563eb"/><text x="{x+passo/2:.1f}" y="{py-8:.1f}" text-anchor="middle" font-size="9" fill="#1d4ed8">{percent:.0f}%</text>')
    partes.append(f'<polyline points="{" ".join(pontos)}" fill="none" stroke="#2563eb" stroke-width="2.5"/>')
    partes.append(f'<text x="{x0}" y="410" font-size="10" fill="#64748b">Barras: minutos totais (M1 + M2) · linha: percentual acumulado</text>')
    partes.append("</svg>")
    return "".join(partes)


def _svg_carta_cep(registros, produto, caracteristica, alvo, limite_inf, limite_sup, tamanho, maquina, indice_caracteristica):
    n = max(int(tamanho), 1)
    constantes_d2 = {2:1.128,3:1.693,4:2.059,5:2.326,6:2.534,7:2.704,8:2.847,9:2.970,10:3.078,11:3.173,12:3.258,13:3.336,14:3.407,15:3.472,16:3.532,17:3.588,18:3.640,19:3.689,20:3.735,21:3.778,22:3.819,23:3.858,24:3.895,25:3.931}
    d2 = constantes_d2.get(n)
    if n not in range(2, 11):
        n = 5
        d2 = constantes_d2[n]
    pontos_svg = []
    linhas = [f'<svg viewBox="0 0 980 555" role="img" aria-label="Cartas X barra, R barra e CUSUM de {escape(maquina)} {escape(produto)} {escape(caracteristica)}" xmlns="http://www.w3.org/2000/svg"><rect width="980" height="555" fill="#fff"/>']
    indice_valor = indice_caracteristica + 3
    indice_amplitude = indice_caracteristica + 8
    valores = [float(row[indice_valor]) for row in registros]
    amplitudes = [None if row[indice_amplitude] is None else float(row[indice_amplitude]) for row in registros]
    r_validas = [v for v in amplitudes if v is not None]
    media = sum(valores) / len(valores)
    rbarra = sum(r_validas)/len(r_validas) if r_validas else 0.0
    sigma = sum(v/d2 for v in r_validas)/len(r_validas) if r_validas and d2 else 0.0
    k, h = 0.5*sigma, 4*sigma
    cpos = cneg = 0.0
    cusum_pos, cusum_neg = [], []
    for v in valores:
        cpos=max(0.0,cpos+v-media-k); cneg=max(0.0,cneg+media-k-v)
        cusum_pos.append(cpos); cusum_neg.append(cneg)
    xmin, xmax, largura = 64, 946, 882
    xcoord=lambda i: xmin + (largura*i/max(len(valores)-1,1))
    def chart(y_top, titulo, serie, centro, lcl, ucl, color, secundaria=None, referencia=None, positions=None, cusum=False):
        altura=125
        conjunto=list(serie)+(list(secundaria) if secundaria is not None else [])+[centro,lcl,ucl]
        if referencia is not None:
            conjunto.append(referencia)
        lo=min(conjunto); hi=max(conjunto)
        if cusum:
            lo=0.0
            hi=max(max(conjunto), 0.0) * 1.1 or 1.0
        else:
            margem=(hi-lo)*0.12 if hi>lo else max(abs(hi)*0.1,1)
            lo-=margem; hi+=margem
        ycoord=lambda v: y_top+altura-(v-lo)/(hi-lo)*altura
        linhas.append(f'<text x="25" y="{y_top-8}" font-size="15" font-weight="bold" fill="#172033">{escape(titulo)}</text>')
        if cusum:
            linhas.append(f'<line x1="{xmin}" y1="{ycoord(ucl):.1f}" x2="{xmin+largura}" y2="{ycoord(ucl):.1f}" stroke="#dc2626" stroke-width="1.3" stroke-dasharray="5 4"/>')
            linhas.append(f'<line x1="{xmin}" y1="{ycoord(0):.1f}" x2="{xmin+largura}" y2="{ycoord(0):.1f}" stroke="#64748b" stroke-width="1.5"/>')
        else:
            for value, dash, colorline in ((lcl,"5 4","#dc2626"),(centro,"","#64748b"),(ucl,"5 4","#dc2626")):
                linhas.append(f'<line x1="{xmin}" y1="{ycoord(value):.1f}" x2="{xmin+largura}" y2="{ycoord(value):.1f}" stroke="{colorline}" stroke-width="1.3" stroke-dasharray="{dash}"/>')
        if referencia is not None:
            linhas.append(f'<line x1="{xmin}" y1="{ycoord(referencia):.1f}" x2="{xmin+largura}" y2="{ycoord(referencia):.1f}" stroke="#3b82f6" stroke-width="1.3" stroke-dasharray="2 4"/>')
        index_for=lambda i: positions[i] if positions is not None else i
        pts=" ".join(f"{xcoord(index_for(i)):.1f},{ycoord(v):.1f}" for i,v in enumerate(serie))
        linhas.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
        for i,v in enumerate(serie):
            linhas.append(f'<circle cx="{xcoord(index_for(i)):.1f}" cy="{ycoord(v):.1f}" r="2.4" fill="{color}"/>')
        if secundaria is not None:
            pts=" ".join(f"{xcoord(index_for(i)):.1f},{ycoord(v):.1f}" for i,v in enumerate(secundaria))
            linhas.append(f'<polyline points="{pts}" fill="none" stroke="#2563eb" stroke-width="1.8"/>')
    margem=3*sigma/(math.sqrt(n)) if n and sigma else 0
    chart(40,f"Carta X̄ — {maquina} · centro, limites e alvo",valores,media,media-margem,media+margem,"#2563eb",referencia=alvo)
    d3={2:0,3:0,4:0,5:0,6:0,7:.076,8:.136,9:.184,10:.223}.get(n,0)
    d4={2:3.267,3:2.574,4:2.282,5:2.114,6:2.004,7:1.924,8:1.864,9:1.816,10:1.777}.get(n,2.114)
    posicoes_r=[i for i,a in enumerate(amplitudes) if a is not None]
    chart(220,f"Carta R̄ — {maquina} · amplitudes registradas",r_validas,rbarra,d3*rbarra,d4*rbarra,"#0f766e",positions=posicoes_r)
    chart(400,f"CUSUM — {maquina} · C+ e C− em relação à média",cusum_pos,0,0,h,"#dc2626",cusum_neg,cusum=True)
    linhas.append(f'<text x="65" y="548" font-size="10" fill="#64748b">{len(valores)} subgrupos · centro X̄ = média geral · alvo azul pontilhado · limites vermelhos · CUSUM usa a média geral; H = {escape(_formatar_numero(h,3))}</text></svg>')
    return "".join(linhas)


def _indicadores_relatorio(tabelas, config, specs, semanas, periodo_inicio, periodo_fim):
    producao = tabelas["Producao"][1]
    cep = tabelas["CEP"][1]
    paradas_rows = tabelas["Paradas"][1]
    chaves = ["Peso", "Comp_Tapete", "Comp_Manta", "Tempo_De_Absorcao", "Tempo_De_Secagem"]
    chaves_limite = ["Peso", "Comp_Tapete", "Comp_Manta", "Tempo_De_Absorcao", "Tempo_De_Secagem"]
    nomes = ["Peso", "Comprimento do tapete", "Comprimento da manta", "Tempo de absorção", "Tempo de secagem"]
    perdas = {"corte": sum(float(r[4] or 0) for r in producao), "palha": sum(float(r[5] or 0) for r in producao)}
    corte_maquina = {m: sum(float(r[4] or 0) for r in producao if r[1] == m) for m in ("M1", "M2")}
    perdas["percentual_corte_m1"] = corte_maquina["M1"] / perdas["corte"] * 100 if perdas["corte"] else 0
    perdas["percentual_corte_m2"] = corte_maquina["M2"] / perdas["corte"] * 100 if perdas["corte"] else 0
    qualidade, capacidade, cep_alertas = [], [], []
    oee = {}
    calendario = {date.fromisoformat(str(row[0])): int(row[1]) for row in tabelas["Calendario"][1]}
    dias_uteis_periodo = 0
    dia = periodo_inicio
    while dia <= periodo_fim:
        dias_uteis_periodo += calendario.get(dia, int(dia.weekday() < 5))
        dia += timedelta(days=1)
    minutos_planejados = dias_uteis_periodo * float(config.get("horas_planejadas_dia", 0)) * 60
    for maquina in ("M1", "M2"):
        total = sum(float(r[3] or 0) for r in producao if r[1] == maquina)
        paradas_maquina = sum(float(r[5] or 0) for r in paradas_rows if r[3] == maquina)
        operacionais = max(minutos_planejados - paradas_maquina, 0)
        disponibilidade = operacionais / minutos_planejados if minutos_planejados else 0
        velocidade = float(config.get(f"capacidade_{maquina}", 0))
        desempenho = min(total / (velocidade * operacionais), 1) if velocidade * operacionais else 0
        pecas_refugadas = 0.0
        for row in producao:
            if row[1] != maquina:
                continue
            medidas = specs.get(str(row[2]), {}).get("Medidas", {})
            peso_produto = float(medidas.get("Peso", 0)) / 1000
            peso_palha = float(medidas.get("Peso_Palha", 0)) / 1000
            if peso_produto > 0:
                pecas_refugadas += float(row[4] or 0) / peso_produto
            if peso_palha > 0:
                pecas_refugadas += float(row[5] or 0) / peso_palha
            pecas_refugadas += int(row[6] or 0)
        qualidade_oee = max(total - pecas_refugadas, 0.0) / total if total > 0 else 0.0
        oee_valor = disponibilidade * desempenho * qualidade_oee

        regs_maquina = [r for r in cep if r[1] == maquina and r[2] in specs]
        conformidade_ponderada = 0.0
        total_registros_cep = 0
        for produto in sorted({r[2] for r in regs_maquina}):
            regs = [r for r in regs_maquina if r[2] == produto]
            conformidades = []
            for idx, chave in enumerate(chaves_limite):
                vals = [float(r[idx + 3]) for r in regs if r[idx + 3] is not None]
                lo, hi = map(float, specs[produto]["Limites"][chave])
                conformidades.append(sum(lo <= v <= hi for v in vals) / len(regs) if regs else 0.0)
                if not vals:
                    continue
                media = sum(vals) / len(vals)
                amplitudes = [float(r[idx+8]) for r in regs if r[idx+8] is not None]
                sinais = []
                tamanho = int(config.get("tamanho_amostra", 5))
                d2_map = {2:1.128,3:1.693,4:2.059,5:2.326,6:2.534,7:2.704,8:2.847,9:2.970,10:3.078}
                d3_map = {2:0,3:0,4:0,5:0,6:0,7:.076,8:.136,9:.184,10:.223}
                d4_map = {2:3.267,3:2.574,4:2.282,5:2.114,6:2.004,7:1.924,8:1.864,9:1.816,10:1.777}
                if tamanho not in d2_map:
                    tamanho = 5
                alvo = float(specs[produto]["Medidas"][chaves[idx]])
                media = sum(vals) / len(vals)
                sigma_intragrupo = sum(a / d2_map[tamanho] for a in amplitudes) / len(amplitudes) if amplitudes else 0.0
                margem_x = 3 * sigma_intragrupo / math.sqrt(tamanho)
                if margem_x and any(v < media - margem_x or v > media + margem_x for v in vals):
                    sinais.append("X̄")
                rbarra = sum(amplitudes) / len(amplitudes) if amplitudes else 0
                if amplitudes and (any(a > d4_map[tamanho] * rbarra or a < d3_map[tamanho] * rbarra for a in amplitudes)):
                    sinais.append("R̄")
                k, h = 0.5 * sigma_intragrupo, 4 * sigma_intragrupo
                cp, cn = 0.0, 0.0
                for valor in (vals if amplitudes else []):
                    cp = max(0.0, cp + valor - media - k)
                    cn = max(0.0, cn + media - k - valor)
                    if h > 0 and (cp > h or cn > h):
                        sinais.append("CUSUM")
                        break
                if sinais:
                    cep_alertas.append((maquina, produto, nomes[idx], len(vals), media, rbarra, ", ".join(dict.fromkeys(sinais))))
            if regs:
                conjunta = math.prod(conformidades)
                qualidade.append((maquina, produto, conjunta * 100))
                conformidade_ponderada += conjunta * len(regs)
                total_registros_cep += len(regs)
        ppm = (1 - conformidade_ponderada / total_registros_cep) * 1_000_000 if total_registros_cep else None
        oee[maquina] = {"oee": oee_valor, "disponibilidade": disponibilidade,
                        "desempenho": desempenho, "qualidade": qualidade_oee, "ppm": ppm}
    # Capacidade consolidada entre M1 e M2, igual à aba Capacidade do tapete.
    tamanho_capacidade = int(config.get("tamanho_amostra", 5))
    d2_capacidade = {2:1.128,3:1.693,4:2.059,5:2.326,6:2.534,7:2.704,8:2.847,9:2.970,10:3.078}
    if tamanho_capacidade not in d2_capacidade:
        tamanho_capacidade = 5
    capacidade = []
    for produto in sorted({r[2] for r in cep if r[2] in specs}):
        regs_produto = [r for r in cep if r[2] == produto]
        for idx, caracteristica in enumerate(nomes):
            regs = [r for r in regs_produto if r[idx+3] is not None]
            valores = [float(r[idx+3]) for r in regs]
            amplitudes = [float(r[idx+8]) for r in regs if r[idx+8] is not None]
            if len(valores) < 2 or not amplitudes:
                continue
            media = sum(valores) / len(valores)
            rbarra_capacidade = sum(amplitudes) / len(amplitudes)
            sigma_within = rbarra_capacidade / d2_capacidade[tamanho_capacidade]
            if sigma_within <= 0:
                continue
            lo, hi = map(float, specs[produto]["Limites"][chaves_limite[idx]])
            cp = (hi - lo) / (6 * sigma_within)
            cpk = min(hi - media, media - lo) / (3 * sigma_within)
            capacidade.append((produto, caracteristica, cp, cpk))
    limitantes = [
        min((row for row in capacidade if row[0] == produto), key=lambda row: row[3])
        for produto in sorted({row[0] for row in capacidade})
    ]
    total_paradas = sum(float(r[5] or 0) for r in paradas_rows)
    maior = max(paradas_rows, key=lambda r: float(r[5] or 0), default=None)
    paradas = {"total": total_paradas, "media": total_paradas/len(paradas_rows) if paradas_rows else 0,
               "maior_minutos": float(maior[5] or 0) if maior else 0,
               "maior_motivo": str(maior[4]) if maior else "—", "maior_maquina": str(maior[3]) if maior else "—"}
    graficos_cep = []
    totais_pareto = {}
    for row in paradas_rows:
        motivo = str(row[4])
        totais_pareto[motivo] = totais_pareto.get(motivo, 0.0) + float(row[5] or 0)
    pareto_data = sorted(totais_pareto.items(), key=lambda item: item[1], reverse=True)
    dados_cartas = []
    d2_constantes = {2:1.128,3:1.693,4:2.059,5:2.326,6:2.534,7:2.704,8:2.847,9:2.970,10:3.078,11:3.173,12:3.258,13:3.336,14:3.407,15:3.472,16:3.532,17:3.588,18:3.640,19:3.689,20:3.735,21:3.778,22:3.819,23:3.858,24:3.895,25:3.931}
    d3_constantes = {2:0,3:0,4:0,5:0,6:0,7:.076,8:.136,9:.184,10:.223,11:.256,12:.283,13:.307,14:.328,15:.347,16:.363,17:.378,18:.391,19:.403,20:.415,21:.425,22:.434,23:.443,24:.451,25:.459}
    d4_constantes = {2:3.267,3:2.574,4:2.282,5:2.114,6:2.004,7:1.924,8:1.864,9:1.816,10:1.777,11:1.744,12:1.717,13:1.693,14:1.672,15:1.653,16:1.637,17:1.622,18:1.608,19:1.597,20:1.585,21:1.575,22:1.566,23:1.557,24:1.548,25:1.541}
    tamanho = int(config.get("tamanho_amostra",5))
    if tamanho not in d2_constantes:
        tamanho = 5
    for maquina in ("M1", "M2"):
        for produto in sorted({row[2] for row in cep if row[1] == maquina and row[2] in specs}):
            regs_produto=[row for row in cep if row[1] == maquina and row[2]==produto]
            for idx,nome in enumerate(nomes):
                regs=[row for row in regs_produto if row[idx+3] is not None]
                if len(regs)<2:
                    continue
                valores=[float(row[idx+3]) for row in regs]
                amplitudes=[None if row[idx+8] is None else float(row[idx+8]) for row in regs]
                validas=[a for a in amplitudes if a is not None]
                d2=d2_constantes[tamanho]
                rbarra=sum(validas)/len(validas) if validas else 0
                sigma=rbarra/d2 if validas else 0
                media=sum(valores)/len(valores)
                alvo=float(specs[produto]["Medidas"][chaves[idx]])
                cpos=cneg=0.0; positivos=[]; negativos=[]
                for valor in valores:
                    cpos=max(0.0,cpos+valor-media-.5*sigma)
                    cneg=max(0.0,cneg+media-.5*sigma-valor)
                    positivos.append(cpos)
                    negativos.append(cneg)
                titulo = f"{maquina} · {produto} · {nome}"
                carta_regs = [row for row in regs if row[idx+8] is not None]
                graficos_cep.append((titulo, _svg_carta_cep(regs, produto, nome, alvo, 0, 0, tamanho, maquina, idx)))
                dados_cartas.append({"titulo":titulo,"valores":valores,"amplitudes":[float(row[idx+8]) for row in carta_regs],
                                     "alvo":alvo,"media":media,"sigma":sigma,"rbarra":rbarra,"cusum_positivo":positivos,
                                     "cusum_negativo":negativos,"h":4*sigma,"tamanho":tamanho,
                                     "d3":d3_constantes.get(tamanho,0),"d4":d4_constantes.get(tamanho,2.114)})
    return {"qualidade": qualidade, "capacidade": limitantes, "cep": cep_alertas, "perdas": perdas,
            "paradas": paradas, "oee": oee, "pareto_svg": _svg_pareto_paradas(paradas_rows),
            "graficos_cep": graficos_cep, "pareto_data": pareto_data, "dados_cartas": dados_cartas}


def gerar_relatorio_periodo(inicio, fim, database_path, output_dir, parcial=False):
    inicio = date.fromisoformat(inicio) if isinstance(inicio, str) else inicio
    fim = date.fromisoformat(fim) if isinstance(fim, str) else fim
    database_path = Path(database_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    config_path = database_path.parent.parent / "Json" / "Config.json"
    with config_path.open("r", encoding="utf-8") as arquivo:
        config = json.load(arquivo)

    with sqlite3.connect(database_path) as connection:
        ultimo_dia_mes = date(
            inicio.year,
            inicio.month,
            calendar.monthrange(inicio.year, inicio.month)[1],
        )
        tabelas = {
            "Producao": _buscar_tabela(
                connection,
                """SELECT Data, Maquina, Produto, Producao, Refugo_Corte,
                    Refugo_Palha, Refugo_Dia FROM Producao
                    WHERE date(Data) BETWEEN date(?) AND date(?) ORDER BY Data, Maquina, Produto""",
                (inicio.isoformat(), fim.isoformat()),
            ),
            "CEP": _buscar_tabela(
                connection,
                """SELECT Data, Maquina, Produto, Peso, Comprimento_Tapete,
                    Comprimento_Manta, Tempo_De_Absorcao, Tempo_De_Secagem,
                    Amplitude_Peso, Amplitude_Comprimento_Tapete, Amplitude_Comprimento_Manta,
                    Amplitude_Tempo_De_Absorcao, Amplitude_Tempo_De_Secagem FROM CEP
                    WHERE date(Data) BETWEEN date(?) AND date(?) ORDER BY date(Data), id""",
                (inicio.isoformat(), fim.isoformat()),
            ),
            "Paradas": _buscar_tabela(
                connection,
                """SELECT Data, Hora_Inicio, Hora_Termino, Maquina, Motivo, Duracao_Minutos
                    FROM Paradas_Maquinas WHERE date(Data) BETWEEN date(?) AND date(?)
                    ORDER BY Data, Maquina, Hora_Inicio""",
                (inicio.isoformat(), fim.isoformat()),
            ),
            "Calendario": _buscar_tabela(
                connection,
                "SELECT Data, Util FROM Calendario WHERE date(Data) BETWEEN date(?) AND date(?) ORDER BY Data",
                (inicio.replace(day=1).isoformat(), ultimo_dia_mes.isoformat()),
            ),
        }

    producao_rows = tabelas["Producao"][1]
    producao_por_dia = {}
    for row in producao_rows:
        dia = str(row[0])
        producao_por_dia[dia] = producao_por_dia.get(dia, 0.0) + float(row[3] or 0)
    dias_uteis = {str(row[0]): int(row[1]) for row in tabelas["Calendario"][1]}
    semanas = _intervalos_semanais(inicio, fim, dias_uteis, producao_por_dia, config)
    total_produzido = sum(producao_por_dia.values())
    meta_mensal = float(config.get("meta_mensal", 0))
    percentual = total_produzido / meta_mensal * 100 if meta_mensal > 0 else None
    specs_path = database_path.parent.parent / "Json" / "Specs.json"
    with specs_path.open("r", encoding="utf-8") as arquivo:
        specs = json.load(arquivo)
    indicadores = _indicadores_relatorio(tabelas, config, specs, semanas, inicio, fim)
    html_documento = _montar_html(
        inicio, fim, meta_mensal, total_produzido, percentual, semanas, parcial, indicadores
    )

    resumo = [
        {"Indicador": "Data inicial", "Valor": inicio.isoformat()},
        {"Indicador": "Data final", "Valor": fim.isoformat()},
        {"Indicador": "Meta mensal (peças)", "Valor": meta_mensal},
        {"Indicador": "Produção (peças)", "Valor": total_produzido},
        {"Indicador": "Meta atingida (%)", "Valor": percentual},
        {
            "Indicador": "Situação",
            "Valor": "Meta alcançada" if total_produzido >= meta_mensal else "Meta não alcançada",
        },
        {"Indicador": "Refugo de corte (kg)", "Valor": indicadores["perdas"]["corte"]},
        {"Indicador": "Refugo de palha (kg)", "Valor": indicadores["perdas"]["palha"]},
        {"Indicador": "Tempo total de parada (min)", "Valor": indicadores["paradas"]["total"]},
        *[{"Indicador": f"OEE {maquina} (%)", "Valor": dados["oee"] * 100} for maquina, dados in indicadores["oee"].items()],
        *[{"Indicador": f"PPM {maquina}", "Valor": dados["ppm"]} for maquina, dados in indicadores["oee"].items()],
    ]
    semanas_excel = [
        {
            "Início da semana": semana["inicio"].isoformat(),
            "Fim da semana": semana["fim"].isoformat(),
            "Dias úteis": semana["dias_uteis"],
            "Meta atualizada": semana["meta"],
            "Produção": semana["produzido"],
            "Saturação (%)": semana["saturacao"],
            "Situação": "Meta alcançada" if semana["atingida"] else "Meta não alcançada",
        }
        for semana in semanas
    ]
    identificador = f"{inicio.year:04d}-{inicio.month:02d}"
    if inicio.day != 1 or fim.month != inicio.month:
        identificador += f"_{inicio:%Y%m%d}_{fim:%Y%m%d}"
    base = output_dir / f"Relatorio_{identificador}"
    html_path = base.with_suffix(".html")
    pdf_path = base.with_suffix(".pdf")
    excel_path = output_dir / f"Bases_{identificador}.xlsx"
    html_path.write_text(html_documento, encoding="utf-8")

    pdf_path.write_bytes(
        _montar_pdf(inicio, fim, meta_mensal, total_produzido, percentual, semanas, parcial, indicadores)
    )
    _exportar_excel(excel_path, tabelas, resumo, semanas_excel)
    return {
        "html": html_path,
        "pdf": pdf_path,
        "excel": excel_path,
        "total_produzido": total_produzido,
        "meta_mensal": meta_mensal,
        "percentual_meta": percentual,
        "semanas": semanas,
    }


def fechar_meses_pendentes(database_path, app_path, hoje=None):
    """Arquiva meses encerrados e remove seus dados operacionais após os exports."""
    hoje = hoje or date.today()
    primeiro_mes_atual = hoje.replace(day=1).isoformat()
    database_path = Path(database_path)
    app_path = Path(app_path)
    with _CLOSE_LOCK, sqlite3.connect(database_path, timeout=30) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS Fechamentos_Mensais (
                Ano_Mes TEXT PRIMARY KEY,
                HTML TEXT NOT NULL,
                PDF TEXT NOT NULL,
                Excel TEXT NOT NULL,
                Fechado_Em TEXT NOT NULL
            )"""
        )
        meses = set()
        for tabela in ("Producao", "CEP", "Paradas_Maquinas"):
            meses.update(
                str(row[0])
                for row in connection.execute(
                    f"SELECT DISTINCT substr(Data, 1, 7) FROM {tabela} "
                    "WHERE date(Data) < date(?) AND Data IS NOT NULL",
                    (primeiro_mes_atual,),
                )
                if row[0]
            )
        fechados = {
            str(row[0])
            for row in connection.execute("SELECT Ano_Mes FROM Fechamentos_Mensais")
        }
        resultados = []
        for ano_mes in sorted(meses - fechados):
            ano, mes = map(int, ano_mes.split("-"))
            inicio = date(ano, mes, 1)
            fim = date(ano, mes, calendar.monthrange(ano, mes)[1])
            connection.execute("BEGIN IMMEDIATE")
            try:
                already_closed = connection.execute(
                    "SELECT 1 FROM Fechamentos_Mensais WHERE Ano_Mes = ?",
                    (ano_mes,),
                ).fetchone()
                if already_closed:
                    connection.rollback()
                    continue
                pasta = app_path / "Reports" / ano_mes
                relatorio = gerar_relatorio_periodo(
                    inicio,
                    fim,
                    database_path,
                    pasta,
                )
                for tabela in ("Producao", "CEP", "Paradas_Maquinas", "Calendario"):
                    connection.execute(
                        f"DELETE FROM {tabela} WHERE date(Data) BETWEEN date(?) AND date(?)",
                        (inicio.isoformat(), fim.isoformat()),
                    )
                connection.execute(
                    """INSERT INTO Fechamentos_Mensais
                    (Ano_Mes, HTML, PDF, Excel, Fechado_Em) VALUES (?, ?, ?, ?, ?)""",
                    (
                        ano_mes,
                        str(relatorio["html"]),
                        str(relatorio["pdf"]),
                        str(relatorio["excel"]),
                        date.today().isoformat(),
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            resultados.append({"mes": ano_mes, **relatorio})
        return resultados


def listar_relatorios(database_path):
    with sqlite3.connect(database_path) as connection:
        existe = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='Fechamentos_Mensais'"
        ).fetchone()
        if not existe:
            return []
        rows = connection.execute(
            "SELECT Ano_Mes, HTML, PDF, Excel, Fechado_Em "
            "FROM Fechamentos_Mensais ORDER BY Ano_Mes DESC"
        ).fetchall()
    return [
        {"mes": mes, "html": Path(html_path), "pdf": Path(pdf_path),
         "excel": Path(excel_path), "fechado_em": fechado_em}
        for mes, html_path, pdf_path, excel_path, fechado_em in rows
    ]
