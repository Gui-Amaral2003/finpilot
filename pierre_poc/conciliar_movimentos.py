"""FinPilot: testar pares na janela dos snapshots. Apenas contagens no terminal."""
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from unicodedata import normalize

JANELA = {"startDate": "2026-11-20", "endDate": "2026-12-24", "format": "raw"}
SP = timezone(timedelta(hours=-3))  # São Paulo no intervalo desta PoC


def categoria(t):
    nome = normalize("NFC", t.get("category") or "").casefold()
    if "mesma titularidade" in nome:
        return "propria"
    if nome == "pagamento de cartão de crédito":
        return "fatura"
    return "outra"


def dia(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return (d.astimezone(SP) if d.tzinfo else d).date()


def preparar(t):
    n = Decimal(str(t["amount"]))
    if not n.is_finite():
        raise ValueError()
    return {
        "conta": t.get("account_id"), "produto": t.get("account_type"),
        "tipo": t.get("type"), "dia": dia(t["date"]), "moeda": t.get("currency_code"),
        "valor": int((n * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        "grupo": categoria(t), "status": t.get("status"),
        "titular": (t.get("payment_data") or {}).get("sameOwnership")
    }


def testar(linhas, grupo, tolerancia):
    # Inclui todas as saídas bancárias na disputa por uma contrapartida.
    # Assim um crédito compatível com duas saídas nunca é marcado como único.
    bancos = [i for i, t in enumerate(linhas)
              if t["produto"] == "BANK" and t["tipo"] == "DEBIT"]
    alvos = [i for i in bancos if linhas[i]["grupo"] == grupo]
    produto = "BANK" if grupo == "propria" else "CREDIT"
    entradas = [i for i, t in enumerate(linhas)
                if t["produto"] == produto and t["tipo"] == "CREDIT"]
    opcoes = {i: [] for i in bancos}
    disputa = Counter()
    for i in bancos:
        a = linhas[i]
        for j in entradas:
            b = linhas[j]
            if not (a["conta"] and b["conta"]) or a["conta"] == b["conta"]:
                continue
            if not a["moeda"] or a["moeda"] != b["moeda"]:
                continue
            # Banco DEBIT negativo, banco CREDIT positivo, cartão CREDIT negativo.
            esperado = -a["valor"] if produto == "BANK" else a["valor"]
            if a["valor"] >= 0 or b["valor"] != esperado:
                continue
            if abs((b["dia"] - a["dia"]).days) <= tolerancia:
                opcoes[i].append(j)
                disputa[j] += 1
    pares = [(linhas[i], linhas[js[0]]) for i in alvos
             if len(js := opcoes[i]) == 1 and disputa[js[0]] == 1]
    sem = sum(not opcoes[i] for i in alvos)
    r = {
        "saidas_alvo": len(alvos), "pares_unicos_candidatos": len(pares),
        "sem_candidato": sem, "ambiguas": len(alvos) - sem - len(pares),
        "ambas_posted": sum(a["status"] == b["status"] == "POSTED" for a,b in pares),
        "com_pending": sum("PENDING" in (a["status"], b["status"]) for a,b in pares)
    }
    if grupo == "propria":
        r["ambas_categorizadas_proprias"] = sum(b["grupo"] == grupo for a,b in pares)
        r["alguma_ponta_sameOwnership_false"] = sum(
            a["titular"] is False or b["titular"] is False for a,b in pares)
    return r


def analisar(transacoes):
    ids = [t.get("id") for t in transacoes]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError()
    linhas = [preparar(t) for t in transacoes]
    return {
        "total_raw": len(linhas),
        "entradas_bancarias_mesma_titularidade": sum(
            t["grupo"] == "propria" and t["produto"] == "BANK" and t["tipo"] == "CREDIT"
            for t in linhas),
        "creditos_cartao_sem_conta": sum(
            t["produto"] == "CREDIT" and t["tipo"] == "CREDIT" and not t["conta"]
            for t in linhas),
        "transferencias": {f"tolerancia_{d}d": testar(linhas, "propria", d) for d in (0, 1)},
        "pagamentos_fatura": {f"tolerancia_{d}d": testar(linhas, "fatura", d) for d in (0, 3)}
    }


def main():
    from client import consultar, obter_chave
    r = consultar("get-transactions", obter_chave(), params=JANELA)
    if r.get("success") is not True or not isinstance(r.get("data"), list) or r.get("count") != len(r["data"]):
        raise ValueError()
    print(json.dumps(analisar(r["data"]), indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit("Verifique a consulta, IDs e esquema. Erro: " + type(exc).__name__) from None
