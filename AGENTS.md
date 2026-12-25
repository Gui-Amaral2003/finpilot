# Colaboração no FinPilot

Estas orientações valem para todo o repositório. Consulte o README para preparar o ambiente.

## Antes de editar

- Confira `git status -sb`, a branch e o diff. Preserve o trabalho local e as branches `poc/pierre-api` e `poc/mcp-mobile`.
- Consulte a arquitetura e o roteiro da milestone em `docs/` (pasta local ignorada pelo Git) ou nos anexos fornecidos. Se faltar uma decisão necessária, peça o documento ao responsável.
- Resuma a entrega, explique ferramentas novas e defina uma verificação pequena. Respeite a milestone em andamento. Discuta mudanças de arquitetura com o responsável antes de implementá-las.
- Use GitHub Flow. Para uma nova entrega, parta da main atualizada. Em trabalho já iniciado, continue na branch da entrega. Sugira Conventional Commits em inglês e revisão por pull request. Crie commits, faça push ou abra pull requests apenas quando solicitado.

## Código e dados

- Escreva código, identificadores e commits em inglês. Documente em português e dê exemplos para PowerShell.
- Use Python 3.14, uv e o layout `src/finpilot`. Declare dependências diretas com `uv add` e ferramentas com `uv add --dev`. Revise e versione `uv.lock` junto com `pyproject.toml`.
- Organize o monólito por domínio conforme surgirem casos de uso. Isole integrações e interfaces em adaptadores. Mantenha o domínio independente de configuração, SQL, MCP e clientes externos. Evite efeitos colaterais na importação.
- Use apenas dados sintéticos nos testes. Isole arquivos com `tmp_path` e variáveis com `monkeypatch`. Evite dependência do ambiente pessoal.
- Consulte `.env.example` para conhecer as chaves. Nunca exponha segredos, extratos, dados pessoais, arquivos Bronze ou dumps. Evite imprimir o ambiente e use `docker compose config --quiet`.
- Em falhas de validação, registre apenas campos e códigos previamente selecionados. Oculte entradas com `include_input=False` e revise mensagens e contexto. A máscara de SecretStr não protege toda serialização.
- Preserve volumes e dados locais. Limpe somente objetos de teste criados na própria execução. Não use `docker compose down -v` no fluxo normal.

## Antes de entregar

Execute na raiz e informe o que passou, o que falhou e o que depende de outro ambiente.

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest -q
git diff --check
git diff --cached --check
git status --short --untracked-files=all
```

Revise também os arquivos novos. O comando `git diff --check` não cobre arquivos sem rastreamento. Depois de adicioná-los ao índice, confira `git diff --cached --check`.

Para mudanças de infraestrutura, valide o Compose, a consulta SQL e a persistência conforme o README. Diferencie testes executados de revisões estáticas. Explique decisões novas e proponha um commit por entrega coerente.
