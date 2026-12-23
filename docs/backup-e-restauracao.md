# Backup criptografado e restore do PostgreSQL

[![Cryptography](https://img.shields.io/badge/Cryptography-50.0%2B-3776AB)](https://cryptography.io/) [![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/) [![psycopg2](https://img.shields.io/badge/psycopg2-2.9%2B-336791)](https://www.psycopg.org/) [![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-D71F00)](https://www.sqlalchemy.org/) [![GNU Make](https://img.shields.io/badge/Make-automação-A42E2B)](https://www.gnu.org/software/make/)

Funcionamento da geração de dump, compactação, criptografia, validação de manifesto e restore do PostgreSQL no SPE. Sobre o agendamento do backup de hora em hora, veja [`rotinas-e-cron.md`](rotinas-e-cron.md).

## Bibliotecas utilizadas

- `cryptography`: criptografia autenticada `AES-256-GCM` do pacote `.zip`, com a chave derivada da `SECRET_KEY` por `HKDF-SHA256`.
- `hashlib` (biblioteca padrão): hash `SHA-256` do SQL salvo no manifesto.
- `zipfile` (biblioteca padrão): compactação da estrutura e dos dados antes de criptografar.
- `psycopg2-binary`: snapshot consistente e contagem das tabelas na geração, e execução do SQL no restore. O dump usa o `pg_dump`, que precisa estar instalado no servidor.

## Como o arquivo `spe.zip.enc` é gerado

O script [`scripts/db_manager.py`](../scripts/db_manager.py) e o [`BackupService`](../app/features/system/backup_service.py) montam o arquivo `spe.zip.enc` em três passos:

1. Dump SQL: em um único snapshot do banco, exporta a estrutura (`spe-db.sql`) e os dados (`spe_dump.sql`) com o `pg_dump`.
2. Manifesto de integridade: grava na primeira linha de `spe_dump.sql` o hash `SHA-256` do SQL e a quantidade de linhas de cada tabela no momento do dump.
3. Compactação e criptografia: junta os dois arquivos em um `.zip` temporário, criptografa com a chave derivada da `SECRET_KEY` e apaga os arquivos temporários. `make dump` não sobrescreve um `spe.zip.enc` que já exista na raiz.

## Comandos do `Makefile`

Os atalhos do [`Makefile`](../Makefile) rodam os scripts direto no `.venv`:

```bash
# Gera o backup completo criptografado (spe.zip.enc)
make dump

# Exporta só a estrutura (DDL) do PostgreSQL
make db-dump-ddl

# Exporta só os INSERTs com os dados atuais
make db-dump-data

# Testa o backup restaurando em um banco temporário sem mexer no banco principal
make db-restore-test

# Restaura o spe.zip.enc no banco configurado no .env
make restore
```

## Validação e restore (`apply_sql_to_postgresql.py` e `verify_backup_restore.py`)

Ao rodar `make restore`, o script [`scripts/apply_sql_to_postgresql.py`](../scripts/apply_sql_to_postgresql.py) valida o pacote antes de escrever no banco:

1. Procura o `spe.zip.enc` em `scripts/` e depois na raiz do projeto.
2. Descriptografa o pacote com a `SECRET_KEY` do `.env`. Ela precisa ser a mesma do servidor que gerou o backup; se for outra, ou se o arquivo estiver corrompido, a execução para antes de alterar o banco.
3. Confere o `SHA-256` do SQL, as tabelas e a revisão do Alembic com o banco de destino.
4. Em uma única transação, limpa as tabelas, grava os dados e confere a contagem de registros e os vínculos entre tabelas. Se algo falhar, nada é alterado.

**Os dados atuais do banco são apagados e substituídos pelos do backup.** O restore não cria a estrutura: rode `make upgrade` antes, em um banco vazio.

Batidas e ajustes apontam uns para os outros, então nenhuma ordem de gravação atende às duas chaves estrangeiras. Durante o restore elas são conferidas só no final da transação, depois de todos os dados gravados, e voltam ao normal em seguida.

### Arquivo com outro nome

Quando o navegador renomeia o download (por exemplo, `spe.zip (3).enc`), copie o arquivo para a raiz como `spe.zip.enc` ou informe o caminho:

```bash
uv run python scripts/apply_sql_to_postgresql.py --restore --yes --file "spe.zip (3).enc"
```

### Backup de uma versão anterior do banco

Se a revisão do backup for diferente da revisão do banco, o restore é recusado. Em um banco vazio, suba até a revisão informada na mensagem de erro, restaure e depois atualize:

```bash
uv run alembic upgrade 008
make restore
make upgrade
```

### Arquivos enviados não fazem parte do backup

O pacote contém somente o banco. Anexos de ajustes, logo da empresa, planilhas de fechamento e firmwares ficam em `UPLOAD_DIR` e precisam de uma cópia separada.

Para testar se um backup está íntegro sem alterar o banco em uso, `make db-restore-test` ([`scripts/verify_backup_restore.py`](../scripts/verify_backup_restore.py)) sobe um banco temporário no PostgreSQL, restaura o `spe.zip.enc` nele, confere se a contagem de registros de todas as tabelas bate com o manifesto e apaga o banco temporário no final.

## Backup automático

Em `PROD`, a API gera e envia o `spe.zip.enc` sozinha:

- Telegram: uma vez por hora, entre `HOURLY_BACKUP_START_HOUR` e `HOURLY_BACKUP_END_HOUR` (padrão das 06h às 19h).
- E-mail: uma vez por dia, a partir de `DAILY_REPORT_HOUR`, para os mantenedores ativos com e-mail cadastrado, junto com o relatório e os logs do período.
