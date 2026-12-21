# FinPilot | PoC de conexão MCP pelo celular

21/12/2026 · Resultado aprovado para consultas de saldo fictício

## Decisão proposta para a arquitetura

Adotar o ChatGPT Plus como primeira interface do MVP para consultas de voz e texto no Android. Manter o servidor MCP próprio como adaptador de entrada do monólito Python. Deixar regras financeiras e acesso a dados no backend. Adiar PWA, assinatura adicional e integração direta com uma API de LLM. Reavaliar se houver limitações nas escritas ou na implantação em nuvem.

## Ambiente e caminho da consulta

O aplicativo do ChatGPT no Galaxy S25 enviou a solicitação por 5G. O plugin FinPilot PoC usou o Secure MCP Tunnel da OpenAI. No Windows, o tunnel-client 0.0.23 encaminhou as chamadas ao servidor Python via Streamable HTTP em `http://127.0.0.1:8000/mcp`. O servidor fornecia um saldo fixo fictício em BRL. O Pierre e os bancos reais ficaram fora do teste.

A chave de execução foi configurada com permissões Tunnels Read + Use. O servidor local não exigia OAuth. A autenticação do túnel foi demonstrada. A autorização de um usuário para consultar ou alterar dados financeiros continua em aberto.

## Evidências e alcance

| Teste | Evidência | Resultado |
|---|---|---|
| Cliente Python local | tools/list descobriu consultar_saldo sem parâmetros. tools/call retornou saldo_centavos e moeda. | Aprovado |
| Túnel | doctor retornou ok, /healthz retornou live e /readyz retornou ready. O controle estava em polling com zero falhas consecutivas. | Aprovado |
| ChatGPT Web | Consulta direta pelo plugin retornou 435000 centavos, BRL, isError falso. Uma chamada levou cerca de 4,6 s. | Aprovado |
| Android por voz | O usuário perguntou quanto tinha disponível sem citar o nome técnico da ferramenta. | Aprovado pelo usuário |
| Repetição pelo 5G | O usuário confirmou sucesso no teste proposto com saldo alterado. O segundo valor e os logs específicos da chamada móvel não foram registrados. | Aprovado pelo usuário |

O resultado se aplica à conta Plus e ao aparelho testados. Não houve medição sistemática de latência ou disponibilidade. O teste pelo 5G comprovou acesso de outra rede com o Windows ligado.

## Custos

Foi usada a assinatura Plus existente. Não foi relatada compra de créditos nem contratação adicional. O limite mensal configurado na chave foi de US$ 1. Não houve conferência de faturamento. O custo recorrente do túnel e da hospedagem permanece em aberto.

## Próximas decisões

1. Definir onde executar o servidor e o cliente do túnel sem o PC pessoal. Comparar processo contínuo com endpoint HTTPS protegido por OAuth. Medir custo, disponibilidade e tempo de resposta com o PC desligado.
2. Definir a autorização das operações e como confirmar valor, destinatário da alteração e cancelamento antes de gravar. Testar repetição de pedidos, ambiguidades e idempotência.
3. Validar persistência após reinício, orçamento, listagem, registro, alteração e exclusão de despesas com dados fictícios. Repetir pelo Android e por voz antes de considerar dados reais.

## Referências técnicas

- [Conexão de servidor MCP ao ChatGPT](https://developers.openai.com/api/docs/guides/custom-mcp-server)
- [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
- [Configuração do cliente 0.0.23](https://github.com/openai/tunnel-client/blob/v0.0.23/docs/onboarding.md)
- [SDK Python do MCP](https://py.sdk.modelcontextprotocol.io/)
