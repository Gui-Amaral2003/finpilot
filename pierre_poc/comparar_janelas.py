"""FinPilot • diagnóstico de diferenças. Requer auditar_historico.py na mesma pasta.
Só compara dados em memória. Não imprime campos livres, IDs ou valores.
"""
from collections import Counter, defaultdict
import getpass
import json
import sys
import time
import warnings

AUSENTE = object()
CAMPOS = set("""
amount currency_code amount_in_account_currency type status account_id account_type
account_subtype provider_id account_item_id account_name movement_type operationType
operation_type date created_at updated_at installment_due_date description original_description
category original_category tr_confidence tr_source tr_reasoning categoryReviewed
connector_name connector_image_url item_bank_name manual_transaction merchant payment_data
payer receiver document documentNumber value name sameOwnership credit_card_data
purchaseDate installmentNumber totalInstallments totalAmount billId billForecastDate payeeMCC
isFullInstallmentTransaction isIndividualInstallment account_credit_data brand level holderType
creditLimit balanceDueDate minimumPayment isLimitFlexible balanceCloseDate availableCreditLimit
balanceForeignCurrency brandAdditionalInfo bill_id bill_due_date official_bill_amount
bill_period_start bill_period_end
""".split())
CRITICOS = set("amount currency_code type status date account_id installment_due_date".split())


def diferencas(x, y, prefixo=""):
    if x == y:
        return
    if isinstance(x, dict) and isinstance(y, dict):
        for nome in x.keys() | y.keys():
            caminho = prefixo + (nome if nome in CAMPOS else "[outro]")
            yield from diferencas(x.get(nome, AUSENTE), y.get(nome, AUSENTE), caminho + ".")
    else:
        modo = ("so_direita" if x is AUSENTE else "so_esquerda" if y is AUSENTE
                else "nulo_vs_preenchido" if x is None or y is None else "valor")
        yield prefixo.rstrip("."), modo


def comparar(pares):
    total = alterados = essenciais = 0
    campos = defaultdict(Counter)
    for x,y in pares:
        total += 1
        dif = set(diferencas(x, y))
        if dif:
            alterados += 1
            essenciais += int(any(c in CRITICOS for c,_ in dif))
            for c,modo in dif:
                campos[c][modo] += 1
    return {"comparados":total, "diferentes":alterados, "com_mudanca_essencial":essenciais,
            "campos":dict(sorted(campos.items()))}


def relatorio(a, meses, b, marcador):
    por_id = defaultdict(list)
    bordas = Counter()
    for nome,inicio,fim,indice in meses:
        for k,t in indice.items():
            por_id[k].append((nome,t))
            d = marcador(t)
            if not d:
                bordas["sem_data"] += 1
            elif d < inicio:
                bordas["anterior"] += 1
            elif d >= fim:
                bordas["no_dia_final" if d == fim else "apos_dia_final"] += 1
                if d == fim:
                    campo = (t.get("installment_due_date") if t.get("account_type")=="CREDIT" else None) or t.get("date")
                    if campo and campo[11:19]=="00:00:00":
                        bordas["dia_final_hora_00_00_00"] += 1
    comuns = a.keys() & por_id.keys()
    repetidos = {k:v for k,v in por_id.items() if len(v)>1}
    r = {"meses_validos":len(meses), "fora_da_janela_local":dict(bordas),
         "so_anual":len(a.keys()-por_id.keys()), "so_mensais":len(por_id.keys()-a.keys()),
         "anual_vs_ultima_mensal":comparar((a[k],por_id[k][-1][1]) for k in comuns),
         "divergentes_sem_repeticao":sum(k not in repetidos and a[k]!=por_id[k][0][1] for k in comuns),
         "ids_em_varias_janelas":len(repetidos),
         "primeira_vs_ultima_mensal":comparar((v[0][1],v[-1][1]) for v in repetidos.values()),
         "nenhuma_versao_mensal_igual_anual":sum(all(t!=a[k] for _,t in por_id[k]) for k in comuns)}
    if b is not None:
        ab = a.keys() & b.keys()
        estaveis = {k for k in ab if a[k] == b[k]}
        r["controle_anual"] = comparar((a[k],b[k]) for k in ab)
        r["controle_ids_adicionados_ou_ausentes"] = len(a.keys() ^ b.keys())
        r["anual_estavel_vs_ultima_mensal"] = comparar(
            (a[k],por_id[k][-1][1]) for k in comuns & estaveis)
    return r


def main():
    from auditar_historico import buscar, analisar, janelas, marcador
    if not sys.stdin.isatty():
        sys.exit("Use um terminal interativo.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        chave = getpass.getpass("Chave Pierre (oculta): ").strip()
    if not chave.startswith("sk-") or not chave.isascii() or not chave.isprintable() or " " in chave:
        sys.exit("Formato inesperado.")
    a = b = None
    meses = []
    plano = list(janelas(False))
    plano.append(("controle", *plano[0][1:]))
    for i, (nome,inicio,fim) in enumerate(plano):
        if i:
            time.sleep(2)
        try:
            status,h,obj = buscar(chave,inicio,fim)
            print(nome, "| HTTP", status, file=sys.stderr, flush=True)
            if status != 200:
                break
            item = {}
            indice = analisar(obj,inicio,fim,item)
            if indice is None or item.get("count_confere") is not True or any(
                    item.get(k) for k in ("sem_id","repetidos","filtros_divergentes")):
                print("Interrupção por divergência de esquema, filtro ou contagem.",file=sys.stderr)
                break
            if nome=="anual":
                a = indice
            elif nome=="controle":
                b = indice
            else:
                meses.append((nome,inicio,fim,indice))
            if any(h.get(k)==0 for k in ("ratelimit-remaining","x-ratelimit-remaining")):
                break
        except (Exception, KeyboardInterrupt) as e:
            print("Interrupção:",type(e).__name__,file=sys.stderr)
            break
    if a is None or len(meses)!=12:
        sys.exit(f"Comparação incompleta. Meses válidos: {len(meses)}.")
    r = relatorio(a,meses,b,marcador)
    r["controle_concluido"] = b is not None
    print(json.dumps(r,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
