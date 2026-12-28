# Banco local SQLite

Arquivo: `%LOCALAPPDATA%\LiveLoop\liveloop.db`, com WAL habilitado.

| Tabela | Finalidade |
|---|---|
| `profiles` | Nome e configuração JSON versionável por perfil |
| `sessions` | Estado, início, fim e perfil usado |
| `gift_events` | Eventos recebidos e resultado do processamento |
| `audit_log` | Mudanças relevantes e ações do operador |
| `telemetry` | Métricas numéricas com tags locais |
| `settings` | Preferências globais chave/valor |
| `schema_migrations` | Versões de migração aplicadas |

O esquema é criado de forma idempotente e registra a versão inicial. O aplicativo recupera sessões interrompidas como `FAILED` e oferece backup consistente pela própria conexão SQLite. Antes de produção, ainda é necessária uma política de retenção e redação de dados pessoais.
