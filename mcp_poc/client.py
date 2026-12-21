import asyncio
import json

from mcp import Client


MCP_URL = "http://127.0.0.1:8000/mcp"


async def main():

    async with Client(MCP_URL) as client:

        print("\n=== CONEXÃO ESTABELECIDA ===")

        print("\n=== DESCOBERTA DE FERRAMENTAS ===")

        ferramentas = await client.list_tools()

        for ferramenta in ferramentas.tools:

            print(
                json.dumps(
                    ferramenta.model_dump(
                        mode="json",
                        by_alias=True,
                        exclude_none=True,
                    ),
                    indent=4,
                    ensure_ascii=False,
                )
            )

        print("\n=== EXECUÇÃO DA FERRAMENTA ===")

        resultado = await client.call_tool(
            "consultar_saldo",
            {},
        )

        if resultado.is_error:
            raise RuntimeError(resultado.content)

        print(
            json.dumps(
                resultado.structured_content,
                indent=4,
                ensure_ascii=False,
            )
        )

        dados = resultado.structured_content

        assert dados == {
            "saldo_centavos": 435000,
            "moeda": "BRL",
        }

        print("\n=== TESTE APROVADO ===")


if __name__ == "__main__":
    asyncio.run(main())