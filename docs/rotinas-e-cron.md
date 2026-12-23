# Rotinas agendadas (cron), fila de jobs e notificações

[![APScheduler](https://img.shields.io/badge/APScheduler-3.11%2B-4B8BBE)](https://apscheduler.readthedocs.io/) [![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-D71F00)](https://www.sqlalchemy.org/) [![asyncpg](https://img.shields.io/badge/asyncpg-0.32%2B-336791)](https://magicstack.github.io/asyncpg/) [![ntplib](https://img.shields.io/badge/ntplib-0.4%2B-555555)](https://pypi.org/project/ntplib/)

Funcionamento das rotinas automáticas agendadas no servidor, da fila de jobs no banco e do envio de relatórios e alertas por e-mail e Telegram. As variáveis de horário e retenção estão em [`configuracao-e-limites.md`](configuracao-e-limites.md).

## Bibliotecas utilizadas

- `apscheduler`: agendador assíncrono (`AsyncIOScheduler`) no fuso definido em `TIMEZONE`.
- `sqlalchemy` e `asyncpg`: persistência e consumo da tabela `background_jobs` usando `FOR UPDATE SKIP LOCKED`.
- `requests`: envio de mensagens e documentos para a API do Telegram.
- `smtplib` e `email` (biblioteca padrão): envio de e-mails SMTP com anexos.
- `ntplib`: medição da diferença entre o relógio do servidor e os servidores `pool.ntp.br`, `pool.ntp.org` e `time.google.com`, nessa ordem, em [`TrustedTimeService`](../app/shared/trusted_time_service.py).

## Rotinas do APScheduler

As rotinas são registradas na inicialização da API, em [`app/core/lifespan.py`](../app/core/lifespan.py). As de envio são verificadas a cada 10 minutos: o [`RoutineOrchestrator`](../app/features/system/routine_orchestrator.py) confere se já está no horário e se aquele envio ainda não foi feito, e então cria a tarefa na fila. Assim, um envio perdido por queda do servidor sai na próxima verificação.

| Job | Frequência | O que faz |
| --- | --- | --- |
| `daily_backup_email` | A cada 10 min, somente em `PROD`; um envio por dia a partir de `DAILY_REPORT_HOUR` | Envia por e-mail o backup criptografado, o relatório e os logs aos mantenedores. |
| `hourly_backup_telegram` | A cada 10 min, somente em `PROD`; um envio por hora entre `HOURLY_BACKUP_START_HOUR` e `HOURLY_BACKUP_END_HOUR` | Envia o backup criptografado ao Telegram. |
| `daily_report_telegram` | A cada 10 min, exceto em `DEV`; um envio por dia a partir de `DAILY_REPORT_HOUR` | Envia o relatório do dia anterior e os logs ao Telegram. |
| `cleanup_routine_logs` | A cada 10 min, exceto em `DEV`; uma limpeza por dia | Apaga registros de `routine_logs` mais antigos que `ROUTINE_LOG_RETENTION_DAYS`. |
| `expired_refresh_tokens` | A cada 10 min | Apaga refresh tokens vencidos. |
| `hourly_ntp_sync` | Minuto `0` de cada hora | Atualiza a diferença do relógio via NTP. Na inicialização há também uma sincronização com novas tentativas até obter resposta. |
| `durable_jobs` | A cada 30 s e logo após uma tarefa ser criada | Processa a próxima tarefa de `background_jobs`. Desligado com `BACKGROUND_JOBS_ENABLED=false`. |
| `delivery_cleanup` | A cada hora | Remove de `UPLOAD_DIR/.delivery_queue` anexos de envios concluídos com sucesso. |
| `expired_jobs` | A cada hora, exceto em `DEV` | Apaga tarefas encerradas há mais de `ROUTINE_LOG_RETENTION_DAYS` dias, com qualquer resultado, e seus anexos. |

Se o último relatório ou backup diário não saiu, o próximo envio cobre todos os dias desde o último sucesso.

## Anexo único de logs

Quando o envio cobre mais de um dia de log, [`notification_jobs.py`](../app/features/system/notification_jobs.py) junta os arquivos em um só, separados pelo cabeçalho `=== log_DDMMAAAA.log ===`, com dados sensíveis mascarados. O arquivo recebe o nome `log_<primeiro dia>_<último dia>.log`.

## Fila de jobs no banco (`background_jobs`)

As tarefas são criadas e processadas por [`job_queue.py`](../app/features/system/job_queue.py):

- `kind` indica o tipo: `NOTIFICATION` (envios por e-mail e Telegram) ou `REPROCESS` (reprocessamento de apurações). `payload` guarda o pedido e `result`, o andamento.
- `status` pode ser `PENDING`, `PROCESSING`, `RETRY`, `SUCCESS`, `PARTIAL`, `FAILED` ou `UNCERTAIN`. `PARTIAL` indica que só parte foi entregue; `UNCERTAIN`, que o serviço parou durante um envio e a entrega precisa ser conferida.
- `deduplication_key` impede criar duas vezes o mesmo envio agendado.
- A tarefa é reservada por 5 minutos (`lease_until` e `lease_token`), renovados durante a execução. Se o servidor cair, ela volta a ser processada quando a reserva vence.
- Em falha temporária, a tarefa vai para `RETRY` e tenta de novo em `next_attempt_at`, até quatro tentativas.
- O reprocessamento de apurações (`POST /api/v1/daily-summaries/admin/reprocess`) roda nessa mesma fila, em lotes de `REPROCESS_BATCH_SIZE`, com os limites `REPROCESS_MAX_DAYS` e `REPROCESS_MAX_ITEMS`.

## Endpoints de controle e monitoramento

Os controllers em [`monitoring.py`](../app/features/system/monitoring.py) e [`system_router.py`](../app/features/system/system_router.py) expõem as rotas abaixo para mantenedores:

- `POST /api/v1/operations/jobs`: cria um envio manual e retorna `202 Accepted` com `job_id` e `status_url`. O campo `operation` aceita `BACKUP_EMAIL`, `BACKUP_TELEGRAM` ou `REPORT_TELEGRAM`; este último exige `start_date` e `end_date`.
- `GET /api/v1/operations`: retorna a situação do banco, contadores e tarefas recentes da fila e a última execução de cada rotina.
- `GET /api/v1/routine-logs/`: consulta `routine_logs` filtrando por `routine_type`, `status`, `start_date` e `end_date`.
- `GET /api/v1/routine-logs/jobs/{job_id}`: mostra o andamento e as falhas de uma tarefa.
- `POST /api/v1/routine-logs/jobs/{job_id}/retry`: recoloca na fila uma tarefa `FAILED` ou `PARTIAL`, reenviando só o que não foi entregue. Entregas incertas precisam ser conferidas no destino.
