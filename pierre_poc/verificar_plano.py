"""FinPilot | Python 3.9+. Cinco GETs, sem dependências externas ou gravação.
Não exibe chaves, IDs, mensagens, nomes de instituições nem valores financeiros.
"""
import getpass
import json
import sys
import time
import warnings
from http.client import HTTPSConnection

ROTAS = ("get-api-key-info", "get-accounts", "list-spending-limits",
         "list-payment-reminders", "get-expensive-categories")
CAB = ("ratelimit", "ratelimit-policy", "ratelimit-limit", "ratelimit-remaining",
       "ratelimit-reset", "x-ratelimit-limit", "x-ratelimit-remaining",
       "x-ratelimit-reset", "retry-after")
ERROS = {"invalid_api_key", "no_subscription", "subscription_expired",
         "subscription_canceled", "rate_limit_exceeded", "unauthorized", "forbidden"}


def ler(rota, chave):
    if rota not in ROTAS:
        raise ValueError()
    con = HTTPSConnection("www.pierre.finance", timeout=30)
    try:
        headers = {"Accept": "application/json"}
        if rota != ROTAS[0]:
            headers["Authorization"] = "Bearer " + chave
        con.request("GET", "/tools/api/" + rota, headers=headers)
        r = con.getresponse()
        h = {}
        for k in CAB:
            v = r.getheader(k)
            if v is not None:
                h[k] = int(v) if len(v) <= 10 and v.isdecimal() else "presente"
        corpo = r.read(4 * 1024 * 1024 + 1)
        try:
            obj = json.loads(corpo) if len(corpo) <= 4 * 1024 * 1024 else None
        except (ValueError, UnicodeError):
            obj = None
        return r.status, h, obj
    finally:
        con.close()


def resumir(rota, status, h, obj):
    out = {"http": status, "cabecalhos_http": h}
    if not isinstance(obj, dict):
        return dict(out, formato="inesperado_ou_grande")
    if type(obj.get("success")) is bool:
        out["success"] = obj["success"]
    if status != 200 or obj.get("success") is False:
        for bloco in (obj, obj.get("error"), obj.get("details")):
            if isinstance(bloco, dict):
                for k in ("code", "error", "type", "reason", "errorCode"):
                    v = bloco.get(k)
                    if isinstance(v, str) and v.lower() in ERROS:
                        out["codigo"] = v.lower()
        return out
    data = obj.get("data")
    if rota == "get-accounts" and isinstance(data, list):
        grupos = {}
        for t in data:
            if not isinstance(t, dict):
                continue
            nome = t.get("connectorName")
            if isinstance(nome, str) and nome.strip():
                v = t.get("itemIsActive")
                grupos.setdefault(nome.strip().casefold(), set()).add(v if type(v) is bool else None)
        out.update(contas=len(data), conectores_por_nome=len(grupos),
                   com_alguma_conta_ativa=sum(True in g for g in grupos.values()),
                   todos_itens_inativos=sum(g == {False} for g in grupos.values()),
                   atividade_mista_ou_desconhecida=sum(len(g)>1 or None in g for g in grupos.values()))
    elif rota.startswith("list-"):
        q = obj.get("quota")
        if not isinstance(q, dict) and isinstance(data, dict):
            q = data.get("quota")
        out["quota_presente"] = isinstance(q, dict)
        if isinstance(q, dict):
            plano = str(q.get("subscriptionType", "")).strip().lower()
            out["plano_do_recurso"] = plano if plano in {"basic","free","pro","premium"} else "outro_ou_ausente"
            if type(q.get("limit")) is int:
                out["limite_de_itens"] = q["limit"]
            if type(q.get("canCreate")) is bool:
                out["pode_criar"] = q["canCreate"]
    elif rota == "get-expensive-categories":
        s = obj.get("summary")
        out["tipo_data"] = type(data).__name__
        if isinstance(s, dict) and isinstance(s.get("top3Categories"), list):
            out["quantidade_top"] = len(s["top3Categories"])
    elif rota == ROTAS[0]:
        out["sem_autenticacao"] = True
    return out


def main():
    if not sys.stdin.isatty():
        sys.exit("Use um terminal interativo.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        chave = getpass.getpass("Chave Pierre (oculta): ").strip()
    if not chave.startswith("sk-") or not chave.isascii() or not chave.isprintable() or " " in chave:
        sys.exit("Formato inesperado.")
    saida = {}
    for i, rota in enumerate(ROTAS):
        if i:
            time.sleep(2)
        try:
            status, h, obj = ler(rota, chave)
            saida[rota] = resumir(rota, status, h, obj)
            if (status == 429 or status >= 500 or "retry-after" in h
                    or any(h.get(k)==0 for k in ("ratelimit-remaining","x-ratelimit-remaining"))
                    or saida[rota].get("codigo") == "invalid_api_key"
                    or (i == 1 and status in (401,403))):
                break
        except Exception as e:
            saida[rota] = {"falha_local": type(e).__name__}
            break
    print(json.dumps(saida, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("Entrada interrompida ou sem ocultação.")
