"""FinPilot | Python 3.9+. Requer auditar_historico.py na mesma pasta.
Somente leitura. Compara datas literais ISO sem conversão de fuso.
Cada observação é um par (transação, janela mensal), inclusive nas bordas.
"""
from collections import Counter, defaultdict
from http.client import HTTPSConnection
import getpass
import json
import sys
import time
import warnings
from auditar_historico import HOST, MAX_BYTES, buscar, analisar, dia, janelas

BLOCO = {"bill_id", "bill_due_date", "bill_period_start", "bill_period_end",
         "official_bill_amount"}


def estado(t):
    chaves = BLOCO.intersection(t)
    if not chaves:
        return "ausente"
    if chaves != BLOCO or any(t[k] is None or t[k] == "" for k in BLOCO):
        return "parcial_ou_nulo"
    return "completo"


def sem_fatura(t):
    return {k:v for k,v in t.items() if k not in BLOCO}


def faturas(chave):
    con = HTTPSConnection(HOST, timeout=45)
    try:
        con.request("GET", "/tools/api/get-bills", headers={
            "Authorization": "Bearer " + chave, "Accept": "application/json"})
        r = con.getresponse()
        print("get-bills | HTTP", r.status, file=sys.stderr)
        if r.status != 200:
            sys.exit("Consulta de faturas interrompida.")
        corpo = r.read(MAX_BYTES + 1)
        if len(corpo) > MAX_BYTES:
            sys.exit("Resposta grande demais.")
        obj = json.loads(corpo)
        dados = obj.get("data")
        if (obj.get("success") is not True or not isinstance(dados, list)
                or obj.get("count") != len(dados)):
            sys.exit("Resposta de faturas inconsistente.")
        indice = {(f["accountId"], f["id"]):f for f in dados}
        if len(indice) != len(dados) or any(not all(k) for k in indice):
            sys.exit("Vínculos de fatura ambíguos.")
        return indice, any(r.getheader(k) == "0" for k in
                           ("ratelimit-remaining", "x-ratelimit-remaining"))
    finally:
        con.close()


def resumo(anual, meses, controle, bills, ampliada):
    estaveis = {k:t for k,t in anual.items() if controle.get(k) == t}
    grupos = defaultdict(list)
    for _,a,b,indice in meses:
        for k,t in indice.items():
            grupos[k].append((a,b,t))
    perdas = {k for k,t in estaveis.items() if k in grupos and estado(t) == "completo"
              and estado(grupos[k][-1][2]) == "ausente"}
    exclusoes, amostra = Counter(), Counter()
    testes, desempate = defaultdict(Counter), defaultdict(Counter)
    faturas_validas, ids_testados = set(), set()
    for k, ocorrencias in grupos.items():
        ref = estaveis.get(k)
        if ref is None or estado(ref) != "completo":
            exclusoes["sem_referencia_anual_estavel_completa"] += len(ocorrencias)
            continue
        chave = (ref.get("account_id"), ref["bill_id"])
        f = bills.get(chave)
        if not f:
            exclusoes["sem_fatura_na_mesma_conta"] += len(ocorrencias)
            continue
        venc, fech = dia(f.get("dueDate")), dia(f.get("billClosingDate"))
        if not fech or not venc or venc != dia(ref.get("bill_due_date")):
            exclusoes["datas_invalidas_ou_vencimento_divergente"] += len(ocorrencias)
            continue
        datas = dict(vencimento=venc, fechamento=fech, transacao=dia(ref.get("date")),
                     parcela=dia(ref.get("installment_due_date")),
                     fim_periodo=dia(ref.get("bill_period_end")))
        for a,b,t in ocorrencias:
            if sem_fatura(ref) != sem_fatura(t) or (estado(t) != "ausente" and t != ref):
                exclusoes["conteudo_divergente_ou_bloco_parcial"] += 1
                continue
            presente = estado(t) == "completo"
            amostra["com_bloco" if presente else "sem_bloco"] += 1
            faturas_validas.add(chave)
            ids_testados.add(k)
            for modo in ("fim_exclusivo","fim_inclusivo"):
                dentro = {nome: a <= d < b or (modo == "fim_inclusivo" and d == b)
                          for nome,d in datas.items() if d}
                for nome,previsto in dentro.items():
                    resultado = ("acerto_presente" if presente else "acerto_ausente") if previsto == presente else (
                        "dentro_sem_bloco" if previsto else "fora_com_bloco")
                    testes[modo + "_" + nome][resultado] += 1
                if dentro["vencimento"] != dentro["fechamento"]:
                    vencedor = "favorece_vencimento" if presente == dentro["vencimento"] else "favorece_fechamento"
                    desempate[modo][vencedor] += 1
                else:
                    desempate[modo]["previsoes_iguais"] += 1
    dez = Counter()
    for k,t in meses[-1][3].items():
        novo = ampliada.get(k)
        if novo is None:
            dez["id_ausente_na_ampliada"] += 1
        elif sem_fatura(t) != sem_fatura(novo):
            dez["outros_campos_mudaram"] += 1
        else:
            dez[estado(t) + "_para_" + estado(novo)] += 1
            if estado(t) == "completo" and estado(novo) == "completo" and t != novo:
                dez["bloco_completo_alterado"] += 1
    return dict(ids_anuais=len(anual), ids_anuais_instaveis=len(anual.keys() | controle.keys())-len(estaveis),
                so_anual=len(anual.keys()-grupos.keys()), so_mensais=len(grupos.keys()-anual.keys()),
                faturas_disponiveis=len(bills), faturas_testadas=len(faturas_validas),
                ids_com_bloco_anual_ausente_na_ultima_mensal=len(perdas),
                desses_ids_testados=len(perdas & ids_testados),
                ids_testados=len(ids_testados), ocorrencias_mensais=amostra, exclusoes=exclusoes,
                desempate=desempate, testes=testes, dezembro_ate_15_jan_mesmos_ids=dez)


def main():
    if not sys.stdin.isatty():
        sys.exit("Use um terminal interativo.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        chave = getpass.getpass("Chave Pierre (oculta): ").strip()
    if not chave.startswith("sk-") or not chave.isascii() or not chave.isprintable() or " " in chave:
        sys.exit("Formato inesperado.")
    bills, parar = faturas(chave)
    plano = list(janelas(False))
    plano += [("dez_ampliado","2026-12-01","2027-01-15"), ("controle", *plano[0][1:])]
    respostas = []
    for nome,a,b in plano:
        if parar:
            sys.exit("Cota esgotada. Teste interrompido.")
        time.sleep(2)
        status,h,obj = buscar(chave,a,b)
        print(nome, "| HTTP", status, file=sys.stderr, flush=True)
        info = {}
        indice = analisar(obj,a,b,info) if status == 200 else None
        if indice is None or info.get("count_confere") is not True or any(
                info.get(k) for k in ("sem_id","repetidos","filtros_divergentes","paginacao")):
            sys.exit("Teste incompleto. Verifique HTTP, filtros, contagem e paginação.")
        respostas.append((nome,a,b,indice))
        parar = any(h.get(k)==0 for k in ("ratelimit-remaining","x-ratelimit-remaining"))
    print(json.dumps(resumo(respostas[0][3], respostas[1:13], respostas[-1][3],
                            bills, respostas[-2][3]), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as erro:
        sys.exit("Teste interrompido: " + type(erro).__name__)
