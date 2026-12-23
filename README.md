# FinPilot | API REST do Pierre
## Registro técnico da PoC · versão 1.1 · 21/12/2026

**Escopo.** Exploração em Python com dados de uma conta, entre 20 e 21/12/2026. Documento independente para o planejamento do FinPilot. Os resultados vêm dos diagnósticos executados localmente pelo titular. Não há credenciais, documentos, nomes de pessoas, IDs reais, extratos nem saldos individuais neste arquivo. Os exemplos JSON são sintéticos e reduzidos. Nomes de instituições foram omitidos e volumes do histórico foram omitidos ou convertidos em percentuais. Os scripts citados estão em `pierre_poc/` e pedem a chave no terminal, sem gravá-la.

**Recomendação ao planejamento.** Usar contas e transações raw como base. Validar parcelamentos, faturas e movimentações internas antes de calcular orçamento. O acesso observado a mais de uma instituição ainda depende de confirmação no Básico. O primeiro lançamento deve admitir importação complementar de extratos.

**Cobertura da prova de conceito.** Das 23 operações do índice REST, 11 foram consultadas. Nove retornaram HTTP 200 em pelo menos uma chamada, incluindo uma consulta pública. Duas listagens retornaram 404 em duas rodadas, com HTML confirmado na segunda, e 12 operações ficaram sem teste. A seção 1 detalha as sete rotas financeiras iniciais e a seção 13 reúne os testes adicionais e as pendências.

**Decisão de escopo.** O protótipo pode avançar com dados de dezembro, cronogramas de compras anteriores e conciliação assistida. Não condicionar a primeira versão à sincronização contínua de vários bancos, aos alertas do Pierre ou ao acesso a faturas ainda abertas. Tratar a cobertura por instituição como informação visível ao usuário.

| Evidência | Uso neste documento |
|---|---|
| Observado | Resultado do teste na conta durante a janela indicada |
| Hipótese | Explicação compatível com o teste que exige nova evidência |
| Recomendação | Decisão proposta para o FinPilot, sujeita a validação |
| Pendente | Teste ainda sem resposta conclusiva |

## 1. Acesso e inventário

Host usado pelo cliente local: `https://www.pierre.finance/tools/api/`. Métodos testados: GET. Cabeçalho: `Authorization: Bearer <chave>`. Entrada oculta pelo terminal. Nenhuma chamada de atualização manual, escrita, pagamento ou configuração.

Referências de acesso revistas em 21/12/2026. A [Central de Ajuda](https://ajuda.pierre.finance/pt-BR/articles/17694936-como-conectar-o-pierre-ao-claude-cursor-e-outros-apps-de-ia-api-e-mcp) indica REST disponível no Básico e MCP do fornecedor para assinantes. A [referência de autenticação](https://docs.pierre.finance/api-services/authentication) menciona assinatura ativa. A [tabela de planos](https://ajuda.pierre.finance/pt-BR/articles/16035183-quais-sao-os-planos-do-pierre) indica um banco no Básico. O app apresentou indicações conflitantes. Repetir a validação com o plano inequívoco. Em HTTP 401, distinguir invalid_api_key e no_subscription se presentes. Em 429, interromper e observar Retry-After. Limites de uso, validade da chave e paginação seguem em aberto.

| Rota | Parâmetros usados | Evidência |
|---|---|---|
| [get-accounts](https://docs.pierre.finance/api-reference/rest/get-accounts) | Sem filtro | 200, todos os registros com IDs distintos |
| [get-balance](https://docs.pierre.finance/api-reference/rest/get-balance) | Sem filtro | 200, contas BANK com saldos iguais aos de get-accounts |
| [get-balance-by-account](https://docs.pierre.finance/api-reference/rest/get-balance-by-account) | accountId | 200 para conta bancária, 400 para cartão da mesma instituição. Causa não capturada |
| [get-transactions](https://docs.pierre.finance/api-reference/rest/get-transactions) | startDate, endDate, format=raw ou structured | 200 nos dois formatos, com registros comparáveis |
| [get-installments](https://docs.pierre.finance/api-reference/rest/get-installments) | startDate, endDate | 200 em janelas diárias, mensais, futura e histórica |
| [get-bills](https://docs.pierre.finance/api-reference/rest/get-bills) | Sem filtro | 200, faturas com IDs distintos. Resposta com filters.onlyPastDue=true |
| [get-bill-summary](https://docs.pierre.finance/api-reference/rest/get-bill-summary) | Sem filtro | 200, valores não oficiais |

[Índice oficial](https://docs.pierre.finance/llms.txt). A tabela cobre os sete endpoints financeiros testados. A seção 13 inventaria as demais referências. O status 200 confirma acesso na coleta, sem garantir cobertura integral ou acesso futuro.

## 2. Dicionário observado e contas

Tipos abaixo são os observados após leitura pelo Python. Decimal corresponde a número JSON lido via parse_float. Um campo visto em alguma linha pode faltar nas demais. Separar chave ausente, null, vazio e zero.

| Caminho dentro de data | Tipo | Observação |
|---|---|---|
| get-accounts[].id | str | Relaciona contas, saldos, faturas e transações com conta |
| name, customName, marketingName | str ou null | marketingName somente nulo na amostra |
| type, subtype, currencyCode | str | BANK ou CREDIT. CHECKING_ACCOUNT, SAVINGS e CREDIT_CARD. BRL na amostra |
| balance | str | Saldo bancário ou limite usado nos cartões observados |
| connectorName, connectorImageUrl | str ou null | Carteira interna sem conector |
| itemLastUpdatedAt, itemIsActive | str ISO, bool | Atualização e atividade da conexão |
| get-balance.total_balance, accounts[].balance | Decimal ou int | Consolidado e valores individuais |
| accounts[].id, name, account_type, account_subtype | str | ID comum com get-accounts |
| get-balance-by-account.name, balance, account_type, account_subtype | str e número | ID de entrada ausente no retorno observado |

O exemplo oficial de get-accounts usa accountId, accountType e accountBalance. A conta testada retornou id, type e balance. Uma mesma instituição pode apresentar conta e cartão. Banco e corretora do mesmo grupo podem aparecer como contas correntes distintas. A carteira interna do Pierre apareceu como BANK/SAVINGS. A conta da corretora não comprova acesso a posições aplicadas.

Nos cartões externos, balance coincidiu com limite total menos disponível. Para as contas bancárias, o consolidado coincidiu com a soma após arredondamento para centavos. O total tinha 13 casas e foi reproduzido por soma em float. Preservar a representação original, processar com Decimal e comparar em centavos com ROUND_HALF_UP para estes testes em BRL.

## 3. Transações

### Janelas de referência

| Intervalo solicitado | Medida |
|---|---|
| 01/12 a 20/12/2026 | IDs todos distintos, com registros POSTED e PENDING |
| 20/11 a 24/12/2026 | Mesma quantidade em cada formato. Janela dos snapshots e da conciliação |
| 01/09 a 21/12/2026 | Usada na análise de créditos de cartão e estornos |

São janelas sobrepostas. Não somar suas contagens. A quantidade declarada igual à lista não prova ausência de truncamento. Os limites temporais precisam de validação por endpoint.

### Dicionário raw

| Campo | Tipo observado | Interpretação |
|---|---|---|
| id | str | Candidato a chave com usuário e origem |
| provider_id, account_id, account_item_id | str, podem faltar | Referências de provedor, conta e conexão. Na amostra de dezembro, 89% preenchidos por campo |
| account_name, account_type, account_subtype, connector_name, item_bank_name, connector_image_url | str, alguns opcionais | Contexto da origem. Não usar nome como chave |
| amount, currency_code, amount_in_account_currency | Decimal/int, str, null observado | Preservar sinal e moeda |
| type, status, movement_type | str, último opcional | Direção, estado e natureza informada |
| operation_type, operationType | str opcionais | Zero divergências entre os pares preenchidos |
| description, original_description | str | Atual sempre preenchida, original em 89% |
| category, original_category | str ou null, original pode faltar | 79% e 66% preenchidas. Não inferir reclassificação pela ausência da original |
| categoryReviewed, tr_source, tr_confidence, tr_reasoning | str, opcionais ou nulos | Confiança preenchida em apenas 5% |
| date, created_at, installment_due_date | str | 100%, 89% e 89% preenchidos. Sem updated_at da transação observado |
| manual_transaction | bool opcional | false em 89% e ausente no restante |
| payment_data | objeto ou null, opcional | payer, receiver, documentNumber e sameOwnership. Dados sensíveis. Evitar retenção |
| merchant | objeto ou null | category e name, último observado nulo |
| credit_card_data | objeto ou null, opcional | purchaseDate, installmentNumber, totalInstallments, totalAmount, billId, billForecastDate, payeeMCC, isFullInstallmentTransaction, isIndividualInstallment |
| account_credit_data | objeto opcional | brand, level, status, creditLimit, availableCreditLimit, minimumPayment, balanceDueDate, balanceCloseDate e outros |
| bill_id, bill_due_date, bill_period_start, bill_period_end, official_bill_amount | str e Decimal, opcionais | Mais de um registro com o mesmo bill_id. Não somar valor integral repetido |

### Convenção de sinais na amostra

| Produto | DEBIT | CREDIT |
|---|---|---|
| BANK | negativo | positivo |
| CREDIT | positivo | negativo (um só caso) |

Manter amount original. Para analisar direção econômica nesta amostra, inverter o sinal apenas em CREDIT como produto. Classificar separadamente consumo, receita, transferência, pagamento de fatura, aporte, resgate, cashback e estorno. Houve categoria da origem corrigida pelo titular. Preservar categoria da origem e regra de correção separadas.

### Equivalência raw e structured

Em data.transactions.accounts, percorrer bank_transfer, received e credit_cards.*.purchases ou payments. As chaves de conta variam. Excluir summary e top_transactions da contagem de fatos. A lista payments veio vazia na amostra. Em summary aparecem total_spent, total_received, total_bank_transfer e agregações por categoria, dia e mês.

| Chave cumulativa de comparação | Registros com par único nos dois |
|---|---:|
| Moeda e valor absoluto em centavos | 42% |
| Acrescentar dia literal | 67% |
| Acrescentar tipo de conta e direção | 100% |
| Acrescentar descrição normalizada | 100% |

Comparação por multiconjunto. A correspondência é válida para esses atributos. Não comprova igualdade de todos os campos ou dos sinais. Nenhuma diferença entre amount e effectiveAmount no structured. Preferir raw na ingestão, pois o structured não trouxe IDs individuais nem status no esquema observado.

Algumas compras com account_type=CREDIT, movement_type=authorization_hold e sem account_id no raw coincidiram individualmente com o grupo Cartão Pierre no structured. Todas POSTED. Um INNER JOIN com contas as descartaria. Preservar account_id opcional e classificação inferida. O cartão não apareceu como produto de crédito nos endpoints de contas e faturas.

## 4. Conciliação interna · teste de 21/12/2026

O script conciliar_movimentos.py examinou em raw a janela de 20/11 a 24/12/2026. Comparou valor em centavos, moeda, direção, contas identificadas e distintas e distância entre datas em São Paulo. Só aceitou um candidato quando cada saída tinha exatamente uma opção e nenhuma outra saída bancária concorria por aquela entrada.

| Teste | Saídas | Pares únicos candidatos | Sem candidato | Ambíguas | Ambos POSTED | Com PENDING |
|---|---:|---:|---:|---:|---:|---:|
| Mesma titularidade, mesmo dia | 4 | 4 | 0 | 0 | 4 | 0 |
| Mesma titularidade, ±1 dia | 4 | 4 | 0 | 0 | 4 | 0 |
| Fatura, mesmo dia | 2 | 1 | 1 | 0 | 0 | 1 |
| Fatura, ±3 dias corridos | 2 | 2 | 0 | 0 | 1 | 1 |

As quatro entradas bancárias também tinham categoria de mesma titularidade. Nenhum par teve sameOwnership explicitamente false. Esse resultado admite valores nulos e ausentes. Para pagamentos, uma contrapartida adicional apareceu com a janela ampliada. A distância exata e o sentido da defasagem continuam desconhecidos. Não houve crédito de cartão sem conta nessa janela.

**Recomendação.** Preservar as duas pontas e o motivo da associação. Para indicadores consolidados, excluir transferências internas confirmadas da receita e do consumo. Quando a compra já é contabilizada, registrar o pagamento da fatura no fluxo de caixa sem repetir a despesa. Manter pares com PENDING em revisão. A janela de ±3 dias é exploratória. Validar também fatura, emissor e natureza do crédito, pois um estorno de mesmo valor pode ser candidato.

## 5. Parcelamentos e estornos

Usar data.purchases como granularidade de compra e installments[] como granularidade de parcela. Na primeira consulta, purchases e summary na raiz repetiam seus equivalentes em data. Não concatenar as duas versões ou purchasesByCard.

| Nível | Campos e tipos |
|---|---|
| summary | totalAmount e totalAmountRemaining numéricos, totalPurchases, totalInstallments e totalInstallmentsRemaining inteiros, installmentDistribution lista |
| purchases[] | purchaseDate, description, accountId, accountName e currencyCode textuais. Sem ID único de compra identificado |
| Valores da compra | totalAmount, amountPaid, amountRemaining, installmentValue, roundingDelta e limites estimados numéricos |
| Cobertura | installmentsPaid, installmentsRemaining, totalInstallments, installmentsInDb, firstInstallmentInDb e lastInstallmentInDb inteiros. totalAmountEstimated e hasPartialSyncData booleanos |
| installments[] | amount numérico, installmentNumber e totalInstallments inteiros, dueDate textual, category e billId anuláveis, status pode faltar, isProjected e isPaid booleanos |

| Janela solicitada | Observação |
|---|---|
| 01 a 20/12/2026 | Inclui compras anteriores ao início da janela |
| 01/12/2026 a 01/01/2027 | Cronogramas completos, com parcelas PENDING |
| 01 a 31/01/2027 | Nenhuma compra originada em janeiro |
| 01/07 a 20/12/2026 | Parte das compras parcial ou estimada, com parcelas projetadas |

A janela histórica trouxe parcelas POSTED, PENDING e sem status. Todas as sem status eram projetadas. Nas demais, isPaid coincidiu com POSTED. O titular confirmou que a primeira parcela de uma compra estava marcada como paga antes do pagamento da fatura. isPaid também apareceu verdadeiro em projeções sem status. Separar lançamento, competência, vencimento e liquidação.

**Fronteiras.** Uma janela terminada no dia das compras não devolveu nenhuma, e as terminadas no dia seguinte devolveram todas. Uma consulta com início e fim no mesmo dia encontrou uma parcela à meia-noite. Evidência compatível com corte no início do último dia. Solicitar até o dia seguinte e filtrar localmente em [início, fim), mantendo o cronograma integral para projeções. Validar por rota. Datas à meia-noite UTC podem representar datas civis. Preservar a entrada original antes da conversão.

**Estornos.** Entre os créditos de cartão, os marcados ESTORNO tinham categoria de impostos. Um crédito classificado PAGAMENTO coincidiu com o total de uma compra com todas as parcelas vinculadas a uma única fatura e com a primeira parcela de outro cronograma parcial. Foi o mesmo ID, provedor, conta, fatura, valor, descrição e instante. Há forte suspeita de reconstrução indevida do crédito como nova compra. Isolar essas projeções para revisão. Não atribuir o mesmo crédito a duas compras nem excluir automaticamente parcelas futuras de toda compra reembolsada.

## 6. Faturas

| Endpoint | Campos principais |
|---|---|
| get-bills | id, accountId, itemId, userId, dueDate, billClosingDate, totalAmount, totalAmountCurrencyCode, minimumPaymentAmount e updatedAt como strings |
| get-bill-summary.data | totalTransactions inteiro, totalAmount numérico, isOfficialBillAmount booleano, accounts lista, generatedAt e userId textuais |
| accounts[] | id, name, currency_code, payment_status, due_date, closing_date textuais. closing_day e transactionCount inteiros. is_advance_paid e isOfficialBillAmount booleanos |
| Valores por cartão | credit_limit, available_credit_limit, current_bill_amount, remaining_amount, minimum_payment e totalAmount numéricos |
| transactions[] | id, description, date, kind, category anulável, amount numérico, installmentNumber e totalInstallments inteiros |

Faturas observadas de dois emissores, todas com IDs distintos e updatedAt. O limite histórico da API continua desconhecido. Nos resumos abertos, isOfficialBillAmount=false. A soma interna conferiu, mas só um dos emissores coincidiu com o app. Os itens eram todos parcelados. No outro emissor, parte dos IDs não foi encontrada no raw mesmo após ampliar o período. A reconstrução com débitos à vista adicionais e uma cobrança conhecida ficou acima do valor real. Não usar a estimativa como única fonte.

## 7. Incremental e limites observados

Mesma janela raw, duas capturas, em 20 e 21/12. O horário informado de uma das conexões avançou cerca de 24 horas. Os IDs e os status permaneceram os mesmos. Zero alterações, entradas ou ausências observadas. Ainda falta validar eventos reais de mudança. Monitorar também o cartão nativo, sem depender do horário de um banco externo.

- Considerar chave (usuário, origem, id). Repetir a mesma carga deve inserir zero fatos adicionais. Guardar data da coleta e versão do conteúdo. Aplicar as regras da seção 11 antes de atualizar registros.
- Reprocessar janelas sobrepostas. Tratar 45 dias como hipótese inicial. Ausência em uma consulta exige verificar cobertura, conta e filtros antes de marcar exclusão.
- Manter snapshots pseudonimizados e segredo local fora do Git. Não publicar respostas brutas, descrições, documentos ou identificadores.
- As buscas por dois lançamentos conhecidos pelo titular não tiveram correspondência nas janelas testadas, inclusive em effectiveAmount. O assistente do Pierre mencionou um deles. A origem dessa informação permanece desconhecida.

## 8. Exemplos sintéticos reduzidos

Duas pontas de uma transferência entre contas próprias em raw:

```json
{"success":true,"count":2,"data":[
  {"id":"t1","account_id":"a1","account_type":"BANK","type":"DEBIT","amount":-25.50,"currency_code":"BRL","date":"2026-12-02T15:00:00Z","category":"Transferência mesma titularidade","status":"POSTED"},
  {"id":"t2","account_id":"a2","account_type":"BANK","type":"CREDIT","amount":25.50,"currency_code":"BRL","date":"2026-12-02T15:01:00Z","category":"Transferência mesma titularidade","status":"POSTED"}
]}
```

Compra com parcela projetada e status ausente:

```json
{"data":{"purchases":[{"accountId":"a3","purchaseDate":"2026-12-02","totalInstallments":2,"hasPartialSyncData":true,"totalAmountEstimated":true,"installments":[
  {"installmentNumber":1,"amount":12.50,"dueDate":"2026-12-02T00:00:00Z","status":"POSTED","isProjected":false,"isPaid":true},
  {"installmentNumber":2,"amount":12.50,"dueDate":"2027-01-02T00:00:00Z","isProjected":true,"isPaid":false}
]}]}}
```

## 9. Reprodução da projeção notificada pelo app

O mesmo mês foi o pico em todos os cenários testados. Três combinações reproduziram o valor da notificação. Uma delas mistura parcelas de um emissor em janeiro com parcelas de outro em dezembro, sincronizadas e marcadas com `isPaid=false`. A soma dos valores de referência bateu com a notificação. A soma dos valores individuais ficou dois centavos abaixo, distribuídos entre duas parcelas.

O cálculo selecionou a segunda parcela de uma compra, embora o titular tenha confirmado a primeira na fatura com vencimento em janeiro. A coincidência do total deixa em aberto a lógica interna e a competência correta. Guardar valor observado, referência e projeção separadamente. Para prever desembolso, conferir a composição por fatura e seu vencimento.

## 10. Cobertura e efeito da janela em get-transactions

Em 21/12/2026, `auditar_historico.py` consultou 2026 de 01/01/2026 a 01/01/2027, os 12 meses do primeiro dia ao primeiro do mês seguinte e uma sondagem de 2025. As 14 consultas retornaram HTTP 200 com contagens coerentes. Não apareceram os indicadores de paginação ou quota monitorados. Uma resposta com centenas de registros foi possível sem paginação explícita. O teto segue desconhecido.

| Recorte | Resultado |
|---|---|
| Anual | IDs todos distintos |
| União mensal | Mesmo conjunto de IDs da anual, com 6% deles em dois meses |
| Origem em 2026 | Profundidade diferente por conector, de 12 meses a apenas os 2 mais recentes. Há registros sem conector |
| Sondagem de 2025 | Todos com marcador em dezembro, exceto um fora da janela local |

O marcador local usa `installment_due_date` para crédito quando disponível e `date` nos demais casos. Na comparação com [início, fim), parte das ocorrências caiu no dia final, 36% delas às 00:00:00 e 64% em outros horários. Uma caiu depois do dia final. A hipótese de corte à meia-noite de get-installments não explica sozinha este resultado. A regra de seleção do servidor permanece aberta. Não descartar ocorrências antes de conferir os IDs e suas versões.

### Controle de conteúdo

`comparar_janelas.py` executou anual A, 12 meses e anual B. Os objetos anuais permaneceram iguais por ID, sem entradas ou saídas. As consultas mensais cobriram os mesmos IDs. Só cinco campos variaram, sempre em bloco e por ausência da chave.

| Campo no raw | Significado operacional |
|---|---|
| bill_id | Referência de fatura a validar com get-bills.id e conta |
| bill_due_date | Vencimento informado |
| bill_period_start, bill_period_end | Limites informados do ciclo |
| official_bill_amount | Total da fatura repetível em várias linhas. Contar uma vez por fatura |

| Versão mensal escolhida | IDs iguais à anual | IDs com menos campos que a anual |
|---|---:|---:|
| Primeira por ordem de mês | 84% | 16% |
| Última por ordem de mês | 86% | 14% |

A primeira linha é derivada. Os IDs divergentes na última versão apareceram em um único mês cada. Entre os repetidos, 47% receberam os cinco campos na segunda janela e passaram a coincidir com a anual. Os demais permaneceram iguais. Nenhum outro campo comparado mudou. A estabilidade do controle favorece a hipótese de enriquecimento condicionado à janela. A comparação a seguir investiga qual data explica a variação.

### Validação do vínculo por vencimento · 21/12/2026

Em `validar_vinculos.py`, as 16 consultas responderam HTTP 200. As duas anuais permaneceram idênticas. Entre as ocorrências mensais, 58% ficaram fora do teste por falta de uma referência anual completa e estável. As demais cobrem todas as faturas disponíveis, exceto uma. Os IDs com perda de campos na última versão mensal foram todos avaliados.

O teste cruzou `account_id` e `bill_id` da anual com `accountId` e `id` de `get-bills`, exigindo concordância de vencimento. Para cada transação já retornada na janela mensal, comparou a presença dos cinco campos com a inclusão de cada data na janela. Foram usados os primeiros dez caracteres das datas ISO, sem conversão de fuso.

| Data usada para prever a presença do bloco | Acertos com fim inclusivo | Acertos com fim exclusivo |
|---|---:|---:|
| Vencimento | 100% | 38% |
| Fechamento | 99% | 99% |
| Fim do período | 99% | 99% |
| Transação | 67% | 71% |
| Parcela | 63% | 69% |

**Regra empírica.** Nos casos elegíveis, o bloco apareceu em todas as ocorrências em que `startDate <= dueDate <= endDate` e faltou em todas as restantes. Incluir o último dia eliminou todos os erros do modelo por vencimento. Com fim inclusivo, só três ocorrências distinguiram fechamento e vencimento. Todas favoreceram o vencimento. Várias linhas pertencem à mesma fatura. A comparação não mede ciclos independentes nem estabelece a regra de seleção das próprias transações.

**Ciclo em aberto.** Ampliar o fim de 01/01 para 15/01/2027 preservou o estado dos IDs de dezembro, quase todos sem o bloco. Essa contagem inclui registros que podem não pertencer a cartões. Na coleta de 21/12, os vencimentos de janeiro eram futuros e a consulta histórica anterior indicava `onlyPastDue=true`. O teste não determina quando a fatura passa a estar disponível.

**Próximo controle.** Quando uma fatura de janeiro aparecer em `get-bills`, fixar a conta e o início da consulta em 01/12. Variar apenas o fim entre a véspera do vencimento, o vencimento e o dia seguinte. Comparar IDs comuns ligados àquela fatura na janela maior, separando ausências de transação de ausências do bloco. A hipótese prevê ausência, presença e presença. Repetir por emissor e contar também faturas distintas.

## 11. Proposta para a ingestão experimental

1. **Capturar** a janela, o formato, a hora UTC, a origem e a presença das chaves. Restringir dados pessoais ao mínimo necessário. Guardar versões protegidas localmente.
2. **Identificar** cada transação por usuário, origem e ID. Aceitar conta ausente. Comparar o conteúdo transacional separadamente dos cinco campos de fatura. Repetir uma carga idêntica deve gerar zero fatos novos.
3. **Vincular** a fatura em separado. Uma janela que omite o bloco mantém o último vínculo conhecido com sua proveniência. Se vier nulo explícito, vínculo conflitante ou bloco parcial, registrar a evidência e revalidar antes de alterar. Evitar combinar campos de duas faturas diferentes.
4. **Reconciliar** períodos amplos e incrementais sobrepostos. Em dezembro, preservar compras anteriores com parcelas relevantes e separar projeções suspeitas. Atribuir competência em uma etapa posterior à coleta. Separar data civil, instante com fuso, fechamento, vencimento e pagamento.
5. **Verificar** o resultado em ambas as ordens de carga, anual seguida de mensais e mensais seguidas de anual. Espera-se o mesmo conjunto de fatos e os mesmos vínculos conhecidos desta amostra. Esses critérios ainda precisam de teste na implementação.

## 12. Pendências e fontes complementares

- Reconsultar o ciclo de dezembro quando as faturas de janeiro estiverem disponíveis. Incluir o vencimento real no intervalo e preservar os vínculos conhecidos em janelas menores. Testar se há defasagem entre publicação da fatura e enriquecimento.
- Repetir snapshots após fechamento e pagamento. Procurar transições PENDING, correções, remoções e mudança de ID. Verificar os pagamentos candidatos e os lançamentos conhecidos que não apareceram.
- Verificar plano efetivo, credencial, paginação, quota e profundidade por conector. A equivalência entre janelas não mede a cobertura em relação ao banco.
- Usar extratos e faturas dos emissores para conferência, inclusive do cartão nativo. Complementar posições de renda fixa e demais investimentos com extratos de bancos e corretoras. Preservar correções manuais de categoria.


## 13. Plano gratuito e cobertura da API · 21/12/2026

**Decisão para o planejamento.** Projetar o MCP próprio do FinPilot para operar com uma instituição ativa e permitir importações complementares. A [Central de Ajuda sobre integrações](https://ajuda.pierre.finance/pt-BR/articles/17694936-como-conectar-o-pierre-ao-claude-cursor-e-outros-apps-de-ia-api-e-mcp) distingue a API REST, incluída no Básico, do servidor MCP do Pierre, que exige Pro ou Premium. A [página de planos](https://ajuda.pierre.finance/pt-BR/articles/16035183-quais-sao-os-planos-do-pierre) prevê pausa de bancos excedentes ao retornar ao Básico. O [guia técnico](https://docs.pierre.finance/api-services/authentication) exige assinatura ativa para dados financeiros e descreve erros 401. A conta da PoC respondeu com mais de uma instituição. A continuidade da sincronização simultânea segue sem confirmação.

### Operações adicionais e estado dos testes

O [índice REST](https://docs.pierre.finance/llms.txt) contém 23 páginas de operações. As sete iniciais estão na seção 1. Das 16 abaixo, quatro foram consultadas nesta rodada. Os links identificam páginas, sem presumir que cada uma corresponde a um único método HTTP.

| Finalidade | Referências | Decisão na PoC |
|---|---|---|
| Orientação sobre chave | [get-api-key-info](https://docs.pierre.finance/api-reference/rest/get-api-key-info) | HTTP 200 em GET sem credencial. O conteúdo de orientação não comprova validade da chave pessoal |
| Configuração do cartão | [manage-closing-date](https://docs.pierre.finance/api-reference/rest/manage-closing-date) | Adiar operações de gestão |
| Consultas de limites | [list-spending-limits](https://docs.pierre.finance/api-reference/rest/list-spending-limits), [get-spending-limit-transactions](https://docs.pierre.finance/api-reference/rest/get-spending-limit-transactions) | Listagem com HTTP 404 e HTML. Detalhe sem teste, depende de um limite existente |
| Alterações de limites | [create-spending-limit](https://docs.pierre.finance/api-reference/rest/create-spending-limit), [update-spending-limit](https://docs.pierre.finance/api-reference/rest/update-spending-limit), [delete-spending-limit](https://docs.pierre.finance/api-reference/rest/delete-spending-limit), [confirm-spending-limit](https://docs.pierre.finance/api-reference/rest/confirm-spending-limit) | Fora do escopo de leitura |
| Lembretes | [list-payment-reminders](https://docs.pierre.finance/api-reference/rest/list-payment-reminders) | Listagem com HTTP 404 e HTML. Recorrência configurada pelo usuário difere de recorrência inferida do extrato |
| Alterações de lembretes | [create-payment-reminder](https://docs.pierre.finance/api-reference/rest/create-payment-reminder), [update-payment-reminder](https://docs.pierre.finance/api-reference/rest/update-payment-reminder), [delete-payment-reminder](https://docs.pierre.finance/api-reference/rest/delete-payment-reminder) | Fora do escopo de leitura |
| Categorias | [get-expensive-categories](https://docs.pierre.finance/api-reference/rest/get-expensive-categories) | HTTP 200. data textual e três elementos em summary.top3Categories. Período padrão documentado de sete dias |
| Contexto, conexão e sincronização | [get-memories](https://docs.pierre.finance/api-reference/rest/get-memories), [get-open-finance-connection-flow](https://docs.pierre.finance/api-reference/rest/get-open-finance-connection-flow), [manual-update](https://docs.pierre.finance/api-reference/rest/manual-update) | Adiar. Podem registrar contexto, enviar comunicação ou disparar sincronização |

A [introdução](https://docs.pierre.finance/api-reference/introduction) menciona investimentos. O índice consultado não lista consultas dedicadas a posições por ativo, catálogo completo de categorias e subcategorias, cadastro de estabelecimentos ou detecção de despesas recorrentes. Os campos de transação podem ajudar na classificação. Para patrimônio, manter uma fonte independente. O histórico de [faturas](https://docs.pierre.finance/api-reference/rest/get-bills) é descrito para ciclos fechados com vencimento passado.

### Credenciais, limites e paginação

- Gerar a chave no app ou no [painel](https://pierre.finance/api-key). A chave completa aparece na criação. O titular pode desativá-la ou excluí-la. A documentação consultada não fixa prazo de expiração da chave. Distinguir vigência da assinatura de validade da credencial.
- As respostas exemplificadas nas duas listagens incluem `quota.subscriptionType`, `limit`, `remaining` e `canCreate`. São cotas de itens do recurso. Não converter em requisições por minuto ou por dia. Os exemplos de limites não são coerentes entre todas as páginas. Evitar fixar cotas no código.
- Não foi identificado teto numérico geral de requisições nas referências consultadas nem mecanismo de paginação confirmado para [transações](https://docs.pierre.finance/api-reference/rest/get-transactions). Comparar janelas, observar cabeçalhos e interromper em 429. Não inferir acesso ilimitado.
- A chave permanece local, fora de logs e do código. Para o MCP próprio, disponibilizar apenas as consultas necessárias sem enviar a credencial ao modelo.

### Resultado de verificar_plano.py · 21/12/2026

A consulta de contas autenticada teve sucesso entre a chamada pública e as listagens. A análise de categorias autenticada também funcionou depois delas. A chave permitiu essas leituras. Nenhuma das cinco respostas apresentou os cabeçalhos de cota ou espera monitorados.

| Indicador | Evidência | Limite da interpretação |
|---|---|---|
| Conexões | Mais de um nome de conector, todos os grupos com atividade e sem estados mistos ou desconhecidos | Nomes agrupados não identificam contratos de conexão. Atividade não garante sincronização recente |
| Plano | Os dois GETs de listagem documentados retornaram 404. Nenhum valor de quota.subscriptionType foi obtido | A causa permanece desconhecida. Não classificar como bloqueio Pro |
| Formato de erro | Na segunda rodada, ambas as listagens retornaram HTTP 404 com text/html e corpo reconhecido como HTML | O controle get-accounts retornou HTTP 200 com application/json e success=true usando a mesma chave |
| Categorias | success booleano verdadeiro, data do tipo string e três itens em summary.top3Categories | Preferir a lista para testes estruturados. Os valores e a classificação não foram reconciliados |

### Diagnóstico final das listagens

Em 21/12/2026, `diagnosticar_listagens.py` repetiu os dois GETs com o mesmo host, chave e cabeçalho `Accept: application/json` do controle. O resultado é compatível com uma página de erro de roteamento ou de uma camada intermediária. O teste não identifica qual componente respondeu nem estabelece se houve restrição de plano. O 200 do controle mostra que a chave funcionou para contas naquela coleta.

**Tratamento recomendado.** Classificar cada listagem como indisponível na coleta. Verificar o status e o tipo de conteúdo antes de interpretar o JSON. Um erro de listagem não equivale a zero itens. Preservar qualquer estado anterior e registrar a falha sem armazenar o corpo HTML ou a chave. Manter o fluxo principal independente das duas rotas.

### Critérios para revisar a decisão

1. Registrar localmente o plano e a data efetiva de encerramento do período promocional mostrados na conta, se disponíveis. Não inferir o plano pela quantidade de conectores.
2. Comparar itemIsActive e itemLastUpdatedAt por conexão em coletas sucessivas. Confirmar novos movimentos conhecidos por instituição. Se houver defasagem, indicar a última atualização e permitir extrato complementar.
3. Se essas funções entrarem no escopo, consultar o suporte sobre a disponibilidade dessas duas rotas. Informar método, caminho, horário, status e tipo de resposta. Omitir credenciais e conteúdo financeiro.
4. Para janeiro, repetir o controle de vencimento da seção 10. Antes de publicar totais, reconciliar faturas oficiais e separar estornos e projeções pendentes.

## 14. Resumo para o chat de planejamento

**Parecer da PoC** — Avançar com a importação de dezembro de 2026 e o levantamento de parcelamentos ativos. A evidência é suficiente para planejar um protótipo de leitura com conferência humana. A cobertura multibanco no Básico e a exatidão das faturas abertas continuam em validação.

| Decisão | Critério de aceitação proposto |
|---|---|
| Importar transações raw e preservar lançamentos sem conta | Repetir a mesma carga sem criar fatos adicionais. Conferir também as compras do cartão interno |
| Reconciliar faturas separadamente | Consultar o período incluindo o vencimento e manter vínculos conhecidos se uma janela menor omitir campos |
| Separar projeção, lançamento e liquidação | Não concluir que a fatura foi paga com base apenas em isPaid. Isolar projeções associadas a créditos suspeitos |
| Exibir cobertura por instituição | Mostrar horário da última atualização e oferecer importação complementar quando faltarem dados |
| Manter limites e lembretes opcionais | A indisponibilidade das duas listagens não bloqueia a importação. O plano efetivo permanece desconhecido |

O relatório encerra a rodada de exploração estrutural. Os próximos testes dependem de evidências novas, como fechamento de ciclo, fatura histórica disponível ou sincronização após o término do período promocional.
