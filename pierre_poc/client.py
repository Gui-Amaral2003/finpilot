import json
import getpass
import warnings

from decimal import Decimal
from http.client import HTTPSConnection
from urllib.parse import urlencode


HOST = "www.pierre.finance"
BASE_PATH = "/tools/api"

ENDPOINTS = {
    "get-accounts",
    "get-balance",
    "get-balance-by-account",
    "get-transactions",
    "get-installments",
    "get-bills",
    "get-bill-summary"
}


def obter_chave():
    with warnings.catch_warnings():
        warnings.simplefilter(
            "error", getpass.GetPassWarning
        )

        chave = getpass.getpass(
            "Chave Pierre: "
        ).strip()

    if not chave.startswith("sk-"):
        raise ValueError("Formato de chave inválido.")

    return chave


def consultar(endpoint, chave, params=None):

    if endpoint not in ENDPOINTS:
        raise ValueError("Endpoint não autorizado.")

    caminho = f"{BASE_PATH}/{endpoint}"

    if params:
        caminho += "?" + urlencode(params)

    conexao = HTTPSConnection(HOST, timeout=30)

    try:
        conexao.request(
            "GET",
            caminho,
            headers={
                "Authorization": f"Bearer {chave}",
                "Accept": "application/json"
            }
        )

        resposta = conexao.getresponse()

        print(f"{endpoint} | HTTP {resposta.status}")

        if resposta.status != 200:
            raise RuntimeError(
                f"Erro HTTP {resposta.status}"
            )

        resultado = json.loads(
            resposta.read(),
            parse_float=Decimal
        )

        if resultado.get("success") is False:
            raise RuntimeError("Falha retornada pela API.")

        return resultado

    finally:
        conexao.close()

def descobrir_esquema(dados):

    esquema = {}

    def explorar(valor, caminho):

        tipo = type(valor).__name__

        esquema.setdefault(caminho, set()).add(tipo)

        if isinstance(valor, dict):

            for chave, conteudo in valor.items():
                explorar(
                    conteudo,
                    f"{caminho}.{chave}"
                )

        elif isinstance(valor, list):

            for item in valor:
                explorar(
                    item,
                    f"{caminho}[]"
                )

    explorar(dados, "root")

    return {
        campo: sorted(tipos)
        for campo, tipos in esquema.items()
    }
