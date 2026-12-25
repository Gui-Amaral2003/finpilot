# FinPilot

O FinPilot é um projeto de gestão financeira pessoal em Python. A M0 prepara o pacote instalável, a validação de configurações e o PostgreSQL local. A integração com fontes financeiras e as consultas por MCP pertencem às próximas etapas.

## Instalação no Windows

Use PowerShell com Git e [uv](https://docs.astral.sh/uv/getting-started/installation/) instalados. O [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) com containers Linux é necessário apenas para o banco.

```powershell
git clone https://github.com/Gui-Amaral2003/finpilot.git
Set-Location finpilot
```

Em um clone existente, use a branch da entrega. Execute os demais comandos na raiz do repositório.

```powershell
uv python install 3.14
uv sync --locked
uv run --locked python -I -c "import finpilot; print(finpilot.__file__)"
```

O uv usa a série definida em `.python-version`, cria `.venv` e instala o pacote e as ferramentas conforme `uv.lock`. Aponte a IDE para `.venv\Scripts\python.exe`. O modo `--locked` falha se a resolução precisar mudar.

## Testes sem banco

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest -q
uv run --isolated --locked --no-editable python -m pytest -q
```

O último comando testa o pacote instalado em um ambiente separado. Os testes de configuração usam dados fictícios e dispensam um `.env` pessoal.

## Configuração local

`Settings()` em `src/finpilot/config.py` valida os valores quando instanciado. Variáveis do processo têm prioridade sobre o arquivo `.env` da pasta atual. Reserve esse arquivo ao FinPilot. Chaves extras no arquivo provocam erro.

| Variável | Uso |
|---|---|
| `FINPILOT_DB_PORT` | Porta no Windows, de 1 a 65535. Padrão 5432. |
| `FINPILOT_DB_PASSWORD` | Senha local obrigatória. Use uma senha exclusiva, por exemplo 48 caracteres hexadecimais aleatórios. Evite espaços, `#` e `$` para que Python e Compose leiam o mesmo valor. |

Se ainda não houver `.env`, o comando abaixo cria um arquivo novo com senha aleatória sem exibi-la. O modo de abertura exclusivo protege um arquivo existente. Para personalizar manualmente, use `.env.example` como referência.

```powershell
git check-ignore -v .env
if (-not (Test-Path .env)) {
    uv run --locked python -c "import secrets; open('.env', 'x', encoding='utf-8').write('FINPILOT_DB_PORT=5432\nFINPILOT_DB_PASSWORD=' + secrets.token_hex(24) + '\n')"
}
uv run --locked python -c "from finpilot.config import Settings; print(Settings().db_port)"
```

Não compartilhe o arquivo, o ambiente ou a saída expandida do Compose. Guarde extratos em `extratos/` ou `extracts/` e arquivos privados em `data/` ou `bronze/`, na raiz. O Git ignora essas pastas.

## PostgreSQL local

O [Neon suporta PostgreSQL 18](https://neon.com/docs/postgresql/postgres-version-support). Usamos a mesma versão principal no desenvolvimento. A [imagem oficial](https://github.com/docker-library/docs/blob/master/postgres/README.md) da série 18 usa o volume em `/var/lib/postgresql`. A tag permite atualizações dentro da série 18.

```powershell
docker desktop status
# Se estiver parado, execute docker desktop start
docker info --format '{{.ServerVersion}}'
docker compose config --quiet
docker compose up -d --wait
docker compose ps
docker compose exec postgres psql -X -v ON_ERROR_STOP=1 -h postgres -U finpilot -d finpilot -c "SELECT current_database(), current_user, current_setting('server_version');"
```

Espere o estado `healthy`. O healthcheck verifica disponibilidade. Para testar a senha, a consulta usa o nome do serviço na rede do Compose. O loopback interno pode aceitar conexões sem senha. Quando o psql solicitar a senha, digite a credencial atual de FINPILOT_DB_PASSWORD, considerando que a variável do processo tem prioridade sobre o arquivo. Não a inclua na linha de comando. Espere o banco e o usuário finpilot. Sem solicitação de senha, a consulta sozinha não comprova a autenticação.

O serviço publica a porta apenas em 127.0.0.1 no host. Para testar separadamente a porta TCP a partir do Windows, execute o bloco abaixo.

```powershell
$dbPort = uv run --locked python -c "from finpilot.config import Settings; print(Settings().db_port)"
Test-NetConnection -ComputerName 127.0.0.1 -Port $dbPort -InformationLevel Quiet
```

Espere `True`. Esse teste não valida a senha da futura aplicação. O usuário `finpilot` é administrador local. A imagem aplica a senha inicial somente na criação do banco em volume vazio. Alterar o arquivo depois não redefine a senha gravada. Clones com o mesmo nome de projeto podem compartilhar o volume. Se a senha falhar, confira o projeto e as credenciais originais antes de qualquer alteração. Preserve o volume. Se a porta estiver ocupada, altere a porta externa e rode `docker compose up -d --wait` novamente.

## Prova de persistência opcional

Use somente no ambiente local de desenvolvimento. A recriação interrompe conexões do serviço. Execute o bloco inteiro na mesma sessão, com o banco saudável. O identificador aleatório isola a tabela do teste. A consulta final verifica o registro e o bloco de limpeza remove apenas essa tabela.

```powershell
$table = 'm0_probe_' + [guid]::NewGuid().ToString('N')
function Invoke-FinPilotProbeSql([string]$Sql) {
    docker compose exec -T postgres psql -X -qAt -v ON_ERROR_STOP=1 -U finpilot -d finpilot -c $Sql
    if ($LASTEXITCODE -ne 0) { throw 'Falha na consulta de teste' }
}
$before = docker compose ps -q postgres
if (-not $before) { throw 'Inicie o serviço postgres antes do teste' }
Write-Output $table
Invoke-FinPilotProbeSql "CREATE TABLE public.$table AS SELECT 42 AS marker"
try {
    docker compose up -d --force-recreate --wait postgres
    if ($LASTEXITCODE -ne 0) { throw 'Falha na recriação' }
    $after = docker compose ps -q postgres
    if (-not $after -or $before -eq $after) { throw 'Troca de container não confirmada' }
    $value = Invoke-FinPilotProbeSql "SELECT marker FROM public.$table"
    if ($value -ne '42') { throw 'Registro ausente ou incorreto' }
    Write-Output 'Persistência confirmada'
} finally {
    Invoke-FinPilotProbeSql "DROP TABLE public.$table"
}
```

Caso o banco fique indisponível durante a limpeza, restaure o serviço e remova apenas a tabela de teste cujo nome foi impresso. No dia a dia, use `docker compose stop` e `docker compose up -d --wait`. O comando `docker compose down` preserva o volume nomeado. A opção `-v` apaga o volume. Um volume persistente não substitui backup.

Consulte [AGENTS.md](AGENTS.md) para o fluxo de contribuição e as verificações do projeto.
