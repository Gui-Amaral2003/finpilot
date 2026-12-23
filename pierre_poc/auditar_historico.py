"""FinPilot • auditoria local de get-transactions, somente leitura, Python 3.9+.
python auditar_historico.py             2026 + 12 janelas mensais + sondagem 2025
python auditar_historico.py --sem-2025  omite a sondagem anterior
Sem arquivos, sem retentativas, sem redirecionamentos. Saída agregada.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import date
import getpass
from http.client import HTTPSConnection
import json
import sys
import time
from urllib.parse import urlencode
import warnings

HOST = "www.pierre.finance"
ROTA = "/tools/api/get-transactions"
MAX_BYTES = 32 * 1024 * 1024
CABECALHOS = ("ratelimit", "ratelimit-policy", "ratelimit-limit", "ratelimit-remaining",
              "ratelimit-reset", "x-ratelimit-limit", "x-ratelimit-remaining",
              "x-ratelimit-reset", "retry-after", "link", "x-total-count",
              "x-page", "x-per-page", "x-next-page", "x-total-pages")
PAGINA = ("page", "pageSize", "perPage", "limit", "offset", "cursor", "nextCursor",
          "next_cursor", "next", "nextPage", "total", "totalCount", "totalPages",
          "hasMore", "has_more", "pagination", "links")


def janelas(ano_anterior):
    limites = [f"2026-{m:02d}-01" for m in range(1, 13)] + ["2027-01-01"]
    yield "anual", limites[0], limites[-1]
    for a, b in zip(limites, limites[1:]):
        yield a[:7], a, b
    if ano_anterior:
        yield "sondagem_2025", "2025-01-01", "2026-01-01"


def buscar(chave, a, b):
    params = urlencode(dict(startDate=a, endDate=b, format="raw"))
    con = HTTPSConnection(HOST, timeout=45)
    try:
        con.request("GET", ROTA + "?" + params, headers={
            "Authorization": "Bearer " + chave, "Accept": "application/json"})
        r = con.getresponse()
        # Não imprimir URLs de paginação, tokens de cursor ou texto livre.
        h = {}
        for nome in CABECALHOS:
            v = r.getheader(nome)
            if v is not None:
                h[nome] = int(v) if v.isdecimal() and len(v) <= 12 else "presente"
        if r.status != 200:
            return r.status, h, None
        corpo = r.read(MAX_BYTES + 1)
        if len(corpo) > MAX_BYTES:
            return r.status, h, None
        return r.status, h, json.loads(corpo, parse_float=Decimal)
    finally:
        con.close()


def dia(v):
    try:
        return date.fromisoformat(v[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def marcador(t):
    # Para cartões, a data da compra pode preceder o mês da parcela.
    return (dia(t.get("installment_due_date")) if t.get("account_type") == "CREDIT"
            else None) or dia(t.get("date"))


def origem(t):
    return t.get("connector_name") or "Sem conector"


def cobertura(registros, a, b):
    grupos = defaultdict(list)
    for t in registros.values():
        d = marcador(t)
        if d and a <= d < b:
            grupos[origem(t)].append(d[:7])
    return {nome: {"ids": len(meses), "primeiro_mes": min(meses),
                   "ultimo_mes": max(meses), "meses_distintos": len(set(meses))}
            for nome, meses in sorted(grupos.items())}


def analisar(obj, a, b, item):
    if not isinstance(obj, dict) or obj.get("success") is not True or not isinstance(obj.get("data"), list):
        item["erro"] = "resposta inesperada ou acima de 32 MiB"
        return None
    ts = obj["data"]
    filtros = obj.get("filters") or {}
    item["linhas"] = len(ts)
    item["count_confere"] = obj.get("count") == len(ts) if "count" in obj else None
    item["paginacao"] = [k for k in PAGINA if k in obj]
    for bloco in ("meta", "pagination", "filters"):
        if isinstance(obj.get(bloco), dict):
            item["paginacao"].extend(bloco + "." + k for k in PAGINA if k in obj[bloco])
    if not item["paginacao"]:
        del item["paginacao"]
    if isinstance(filtros, dict):
        for campo, esperado in (("startDate", a), ("endDate", b), ("format", "raw")):
            if campo in filtros:
                v = filtros[campo] if campo == "format" else dia(filtros[campo])
                if v != esperado:
                    item.setdefault("filtros_divergentes", []).append(campo)
    indice = {}
    sem_id = repetidos = fora = sem_data = 0
    for t in ts:
        ident = t.get("id")
        d = marcador(t)
        if d is None:
            sem_data += 1
        elif not a <= d < b:
            fora += 1
        if not isinstance(ident, str) or not ident.strip():
            sem_id += 1
        elif ident in indice:
            repetidos += 1
        else:
            indice[ident] = t
    item["ids"] = len(indice)
    for nome, valor in (("sem_id", sem_id), ("repetidos", repetidos),
                        ("fora_pelo_marcador", fora), ("sem_data", sem_data)):
        if valor:
            item[nome] = valor
    return indice


def auditar(chave, anterior=True, consulta=buscar, pausa=time.sleep):
    rel = {"consultas": {}, "cabecalhos": {}, "interrompido": False}
    dados = {}
    for i, (nome, a, b) in enumerate(janelas(anterior)):
        if i:
            pausa(2)
        item = rel["consultas"][nome] = {}
        try:
            status, h, obj = consulta(chave, a, b)
            item["http"] = status
            print(nome, "| HTTP", status, file=sys.stderr, flush=True)
            if h:
                rel["cabecalhos"][nome] = h
            if status == 200:
                indice = analisar(obj, a, b, item)
                if indice is not None:
                    dados[nome] = indice
            if status not in (200, 400, 413, 422) or any(
                    h.get(k) == 0 for k in ("ratelimit-remaining", "x-ratelimit-remaining")):
                rel["interrompido"] = True
                break
        except (Exception, KeyboardInterrupt) as exc:
            item["erro"] = type(exc).__name__
            rel["interrompido"] = True
            break
    meses = [k for k in dados if k.startswith("2026-")]
    uniao = {}
    ocorrencias = Counter()
    for m in meses:
        ocorrencias.update(dados[m].keys())
        uniao.update(dados[m])
    rel["meses_validos"] = len(meses)
    rel["ids_mensais_distintos"] = len(uniao)
    rel["ids_em_varios_meses"] = sum(n > 1 for n in ocorrencias.values())
    rel["cobertura_mensal_2026"] = cobertura(uniao, "2026-01-01", "2027-01-01")
    if "sondagem_2025" in dados:
        rel["cobertura_2025"] = cobertura(dados["sondagem_2025"], "2025-01-01", "2026-01-01")
    if "anual" in dados and len(meses) == 12:
        anual = dados["anual"]
        juntos = anual.keys() & uniao.keys()
        rel["comparacao"] = {
            "mesmos_ids": anual.keys() == uniao.keys(),
            "comuns": len(juntos),
            "so_anual": len(anual.keys() - uniao.keys()),
            "so_mensais": len(uniao.keys() - anual.keys()),
            "conteudo_diferente_mesmo_id": sum(anual[k] != uniao[k] for k in juntos),
            "ids_ausentes_na_anual_por_mes": {
                m: len(dados[m].keys() - anual.keys()) for m in meses if dados[m].keys() - anual.keys()},
            "alertas_de_integridade": [n for n in ["anual"] + meses
                if any(rel["consultas"][n].get(k) for k in ("sem_id","repetidos","filtros_divergentes"))
                or rel["consultas"][n]["count_confere"] is not True]
        }
    else:
        rel["comparacao"] = "incompleta"
    return rel


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sem-2025", action="store_true")
    args = p.parse_args()
    if not sys.stdin.isatty():
        sys.exit("Execute em um terminal interativo.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        chave = getpass.getpass("Chave Pierre (oculta): ").strip()
    if not chave.startswith("sk-") or not chave.isascii() or not chave.isprintable() or " " in chave:
        sys.exit("Formato de chave inesperado.")
    print(json.dumps(auditar(chave, not args.sem_2025), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        sys.exit("Leitura segura cancelada ou indisponível.")
