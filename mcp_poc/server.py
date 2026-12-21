from mcp.server import MCPServer
from pydantic import BaseModel


mcp = MCPServer("FinPilot")


class Saldo(BaseModel):
    saldo_centavos: int
    moeda: str


@mcp.tool()
def consultar_saldo() -> Saldo:
    """
    Consulta o saldo disponível na conta fictícia do usuário.

    Retorna o saldo em centavos e a moeda correspondente.
    """

    return Saldo(
        saldo_centavos=435419,
        moeda="BRL",
    )


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000,
    )