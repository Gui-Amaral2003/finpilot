"""Python 3.9+. Somente leitura. Até três consultas e nenhuma gravação."""
from http.client import HTTPSConnection
import getpass
import warnings
import json
import sys
import time

ROTAS = ("get-accounts", "list-spending-limits", "list-payment-reminders")
MAX = 4 * 1024 * 1024


def classificar(status, mime, corpo):
    tipo = mime.partition(";")[0].strip().lower()
    saida = {"http": status, "mime": tipo if tipo in {
        "text/html", "text/plain", "application/json", "application/problem+json"
    } else ("outro" if tipo else "ausente")}
    if len(corpo) > MAX:
        formato = "acima_de_4_MiB"
    elif not corpo.strip():
        formato = "vazio"
    elif corpo.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        formato = "html"
    else:
        try:
            obj = json.loads(corpo)
        except (ValueError, UnicodeError, RecursionError):
            formato = "nao_interpretado_como_json"
        else:
            formato = "json_" + type(obj).__name__
            if isinstance(obj, dict):
                if type(obj.get("success")) is bool:
                    saida["success"] = obj["success"]
                for k in ("error", "code", "reason", "errorCode"):
                    if obj.get(k) in ("no_subscription","invalid_api_key","forbidden","not_found"):
                        saida["codigo"] = obj[k]
                q = obj.get("quota")
                if not isinstance(q,dict) and isinstance(obj.get("data"),dict):
                    q = obj["data"].get("quota")
                if isinstance(q,dict):
                    plano = str(q.get("subscriptionType")).lower()
                    if plano in ("basic","free","pro","premium"):
                        saida["plano_do_recurso"] = plano
    saida["formato"] = formato
    return saida


def main():
    if not sys.stdin.isatty():
        sys.exit("Use um terminal interativo.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        chave = getpass.getpass("Chave Pierre (oculta): ").strip()
    if not chave.startswith("sk-") or not chave.isascii() or not chave.isprintable() or " " in chave:
        sys.exit("Formato inesperado.")
    resultados = {}
    for i, rota in enumerate(ROTAS):
        if i:
            time.sleep(2)
        con = HTTPSConnection("www.pierre.finance", timeout=30)
        try:
            con.request("GET", "/tools/api/"+rota, headers={
                "Authorization":"Bearer "+chave,"Accept":"application/json"})
            r = con.getresponse()
            d = classificar(r.status, r.getheader("Content-Type",""), r.read(MAX+1))
            resultados[rota] = d
            if (r.status in (401,429) or r.status >= 500 or r.getheader("Retry-After")
                    or any(r.getheader(k) == "0" for k in ("RateLimit-Remaining","X-RateLimit-Remaining"))
                    or (i==0 and (r.status!=200 or d.get("success") is not True))):
                break
        except Exception as e:
            resultados[rota] = {"falha_local":type(e).__name__}
            break
        finally:
            con.close()
    print(json.dumps(resultados, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("Entrada interrompida ou sem ocultação.")
