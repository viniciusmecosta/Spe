# Correções da auditoria (itens 5 a 12) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** corrigir os itens 5 a 12 da auditoria sem mudar regra de negócio.

**Architecture:** correções pontuais nos services existentes; depois remoção do acesso síncrono ao banco que só os testes usavam; por fim tipagem dos models para religar o mypy.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.1 assíncrono, PostgreSQL 17, pytest, mypy, ruff.

**Spec:** pedido do usuário de 23/12/2026 (itens 5 a 12 da auditoria); não há documento separado.

## Global Constraints

- Branch `development`, criada de `origin/main`. Um commit por correção, sem linha de coautoria.
- Nenhuma regra de negócio muda. Exceção pedida: em `PUT /users/me`, só o `EMPLOYEE` precisa da senha atual; `MANAGER` e `MAINTAINER` não.
- Sem dependência nova, sem variável de ambiente nova, sem migração nova.
- Nenhum teste some sem que o comportamento continue coberto pelo caminho assíncrono.

## Review Focus

1. Abono pendente dentro do limite continua aprovável (só o que volta de `REJECTED` é revalidado). Tarefa 2.
2. Abono legado sem quantidade, antes rejeitado, continua aprovável. Tarefa 2.
3. Job com falha recente mantém os anexos para nova tentativa; só o vencido some. Tarefa 3.
4. Funcionário que edita nome/e-mail sem mexer na senha não precisa da senha atual. Tarefa 4.
5. Banco sem mantenedor e sem credenciais continua falhando na inicialização. Tarefa 5.

---

### Task 1: Relógio NTP (item 5)
**Files:** Modify `app/shared/trusted_time_service.py` (`_execute_ntp_request`); Test `tests/shared/test_trusted_time_service.py`
- [ ] Teste `test_ntp_offset_ignores_time_lost_on_unavailable_server`: resposta com `offset=0.25` e `tx_time` 2 s à frente → `_ntp_offset == 0.25`. Expected: FAIL.
- [ ] Usar `response.offset`; ajustar os mocks que só definiam `tx_time`. Expected: PASS.
- [ ] Commit `fix: calcula ajuste NTP sem somar espera de servidor indisponível`

### Task 2: Limite de abono na reaprovação (item 6)
**Files:** Modify `app/features/adjustments/adjustment_service.py` (`approve_adjustment`, `revert_adjustment_status`); Test `tests/integration/test_multiple_waivers.py`
- [ ] Teste: abono de 10 h rejeitado + outro de 10 h aprovado no dia → `review` APPROVED e `revert-status` para APPROVED/PENDING respondem 400; sem o segundo abono, a reaprovação responde 200; abono legado sem quantidade segue aprovável. Expected: FAIL.
- [ ] `_validate_waiver_reactivation(db, request)`: só age em `WAIVER` com status `REJECTED` e quantidade preenchida; delega a `_validate_waiver_limit`. Expected: PASS.
- [ ] Commit `fix: valida limite de abono ao reativar solicitação rejeitada`

### Task 3: Retenção da fila e dos anexos (item 7)
**Files:** Modify `app/features/system/notification_jobs.py`, `app/core/lifespan.py`; Test `tests/integration/test_durable_jobs.py`, `tests/core/test_lifespan.py`
**Interfaces:** Produces `async def purge_expired_jobs() -> None`
- [ ] Teste: job `FAILED` com `finished_at` além de `ROUTINE_LOG_RETENTION_DAYS` perde linha e pasta; `FAILED` recente e `PENDING` antigo permanecem; em DEV nada é apagado. Expected: FAIL.
- [ ] Implementar com `FOR UPDATE SKIP LOCKED`, apagando arquivos antes das linhas, e agendar de hora em hora. Expected: PASS.
- [ ] Commit `fix: remove tarefas encerradas e anexos após o prazo de retenção`

### Task 4: Senha atual do funcionário (item 8)
**Files:** Modify `app/features/users/user_schemas.py` (`UserUpdateMe.current_password`), `user_service.py` (`update_user_me`); Test `tests/integration/test_user_authorization_sessions.py`
- [ ] Testes: `EMPLOYEE` sem senha atual ou com senha errada → 400 e senha antiga continua valendo; com a correta → 200; `MANAGER` e `MAINTAINER` sem senha atual → 200; `EMPLOYEE` mudando só o nome → 200. Expected: FAIL.
- [ ] Implementar com `security.verify_password` em thread. Expected: PASS.
- [ ] Commit `fix: exige senha atual do funcionário ao trocar a própria senha`

### Task 5: Inicialização sem FIRST_SUPERUSER (item 9)
**Files:** Modify `app/initial_data.py`; Test `tests/test_initial_data.py`
- [ ] Teste: credenciais vazias com mantenedor ativo → retorna sem criar; sem mantenedor → `ValueError`. Expected: FAIL.
- [ ] Implementar em `init_db`. Expected: PASS.
- [ ] Commit `fix: permite iniciar sem credenciais iniciais quando já há mantenedor`

### Task 5b: Fechamento com ajustes pendentes (item 3, pedido depois)
**Files:** Modify `app/features/payroll/payroll_service.py` (`close_period`), `payroll_exceptions.py`; Test `tests/integration/test_api_workflows.py`
- [ ] Teste: mês com ajuste `PENDING` → 409 e folha aberta; ajuste pendente excluído ou de outro mês não bloqueia; após revisar → fecha. Expected: FAIL.
- [ ] Consulta dentro do lock exclusivo da competência. Expected: PASS.
- [ ] Commit `fix: impede fechar folha com ajustes pendentes`

### Task 6: Remover acesso síncrono (item 12)
**Files:** repositories `*_repository.py`, services com `hasattr(..., "sync_session")`, `app/shared/deps.py`, `app/database/unit_of_work.py`; testes que usam `db_session_mock`
**Interfaces:** Produces: services aceitam só `AsyncSession`. Permanecem síncronos: `calculate_in_session` e o que ele chama (`run_sync`/eventos), `initial_data`.
- [ ] Remover o ramo síncrono de cada service e a classe síncrona de cada repository sem chamador.
- [ ] Migrar os testes para `async_db_mock` mantendo as mesmas asserções; apagar só os que testavam a classe removida e têm par assíncrono.
- [ ] Suíte completa e integração. Expected: PASS.
- [ ] Commit `refactor: remove acesso síncrono ao banco usado apenas em testes`

### Task 7: Consultas em excesso (item 10)
**Files:** Modify `time_record_repository.py` (`get_last_by_user`), `report_service.py`, `dashboard_service.py`, `excel_service.py`; Test integração
**Interfaces:** Consumes services assíncronos da Task 6.
- [ ] Testes: a última batida carrega 1 registro; o número de consultas das horas da equipe é igual para 2 e 10 funcionários, com os mesmos totais. Expected: FAIL.
- [ ] `.limit(1)` e carga em lote compartilhada entre dashboard e Excel. Expected: PASS.
- [ ] Commits `perf: busca somente a última batida` e `perf: carrega relatórios da equipe em lote`

### Task 8: Mypy (item 12)
**Files:** `pyproject.toml`, `*_models.py`, pontos apontados pelo mypy
- [ ] Models com `Mapped[...]`/`mapped_column`, sem alterar schema (`test_alembic_metadata_matches_migrated_schema`).
- [ ] Remover `disable_error_code` e zerar os erros. Expected: `Success: no issues found`.
- [ ] Commit `refactor: tipa models e reativa verificações do mypy`

### Task 9: Documentação (item 11)
**Files:** `README.md`, `docs/*.md`
- [ ] Conferir cada afirmação com o código: rotinas, fila, backup, cabeçalho `X-API-KEY`, autenticação, rotas.
- [ ] Commit `docs: alinha documentação ao comportamento da API`
