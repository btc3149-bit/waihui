-- RLS 加固迁移：在数据库层强制租户隔离。
-- 执行方式：
--   psql -h 127.0.0.1 -p 55432 -U forex -d forex -f migrations/001_rls.sql
-- 或：
--   cd backend && python -m app.migrate_rls

-- ============================================================
-- 1. 应用角色：forex_app（不 superuser、不 BYPASSRLS）
-- ============================================================
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'forex_app') THEN
        CREATE ROLE forex_app LOGIN PASSWORD 'change-me' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;
END
$$;

-- 给 forex_app 授予 schema 和序列的默认权限
GRANT USAGE ON SCHEMA public TO forex_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO forex_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO forex_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO forex_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO forex_app;

-- ============================================================
-- 2. 启用 RLS：所有带 tenant_id 的业务表
-- ============================================================
-- tenants 表本身不带 tenant_id，不启用 RLS（所有角色都能看到租户列表）
-- users / rule_configs / audit_logs 的 tenant_id 可空（超管/平台模板），策略需兼容 NULL

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE member_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE trading_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE settlements ENABLE ROW LEVEL SECURITY;
ALTER TABLE settlement_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE settlement_adjustments ENABLE ROW LEVEL SECURITY;
ALTER TABLE rule_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE commission_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE carry_forwards ENABLE ROW LEVEL SECURITY;
ALTER TABLE period_statements ENABLE ROW LEVEL SECURITY;
ALTER TABLE period_summaries ENABLE ROW LEVEL SECURITY;
ALTER TABLE payout_addresses ENABLE ROW LEVEL SECURITY;
ALTER TABLE payout_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE payout_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_exchange_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE platform_settlements ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_flags ENABLE ROW LEVEL SECURITY;
-- tenant_api_credentials 不启用 RLS：它是 connector 认证表，
-- 查询时还没设租户上下文（先有鸡还是先有蛋）；它的 tenant_id 只是归属标记
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE tier_histories ENABLE ROW LEVEL SECURITY;
-- 平台级接入目录（brokers / exchanges）：全租户只读可见，写入仅超管（超管走 superuser 连接，不受 RLS 限制）
ALTER TABLE brokers ENABLE ROW LEVEL SECURITY;
ALTER TABLE exchanges ENABLE ROW LEVEL SECURITY;
-- 信号源（平台级目录，无 tenant_id）：全租户只读，写入仅超管
ALTER TABLE signal_sources ENABLE ROW LEVEL SECURITY;
-- 信号源分成台账（平台级，无 tenant_id）：全租户只读，写入仅超管
ALTER TABLE signal_shares ENABLE ROW LEVEL SECURITY;
-- 接入实例（步骤 5）：带 tenant_id，按租户隔离（超管后台走 superuser；connector 拉配置走租户上下文）
ALTER TABLE broker_connections ENABLE ROW LEVEL SECURITY;

-- ============================================================
-- 3. RLS 策略
-- ============================================================
-- 设计：
--   - 如果会话设了 app.tenant_id（非空），只能看到该 tenant_id 的行
--   - 如果会话没设 app.tenant_id（空或未设），能看到 tenant_id IS NULL 的行（超管/平台模板）
--   - 超管走 NULL 路径，团队长/推广员走具体 tenant_id
--
-- 注意：current_setting('app.tenant_id', true) 的第二个参数 true 表示"缺失时不报错，返回 NULL"

-- 通用的策略函数：会话设了 tenant_id 就按它过滤，没设就只看 NULL
-- 用纯 SQL 函数（不需要 DECLARE/BEGIN，那是 PL/pgSQL 语法）
CREATE OR REPLACE FUNCTION app_tenant_matches(row_tenant_id INT) RETURNS BOOL AS $$
    SELECT CASE
        WHEN current_setting('app.tenant_id', true) IS NULL OR current_setting('app.tenant_id', true) = ''
        THEN row_tenant_id IS NULL
        ELSE row_tenant_id = current_setting('app.tenant_id', true)::INT
    END
$$ LANGUAGE sql STABLE;

-- 给每张表建 USING 策略（SELECT/UPDATE/DELETE 的可见性）和 WITH CHECK 策略（INSERT/UPDATE 的写入校验）

-- users（tenant_id 可空）
DROP POLICY IF EXISTS users_isolation ON users;
CREATE POLICY users_isolation ON users
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- member_nodes
DROP POLICY IF EXISTS member_nodes_isolation ON member_nodes;
CREATE POLICY member_nodes_isolation ON member_nodes
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- trading_accounts
DROP POLICY IF EXISTS trading_accounts_isolation ON trading_accounts;
CREATE POLICY trading_accounts_isolation ON trading_accounts
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- settlements
DROP POLICY IF EXISTS settlements_isolation ON settlements;
CREATE POLICY settlements_isolation ON settlements
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- settlement_items
DROP POLICY IF EXISTS settlement_items_isolation ON settlement_items;
CREATE POLICY settlement_items_isolation ON settlement_items
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- settlement_adjustments
DROP POLICY IF EXISTS settlement_adjustments_isolation ON settlement_adjustments;
CREATE POLICY settlement_adjustments_isolation ON settlement_adjustments
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- rule_configs（tenant_id 可空）
-- 租户会话可读取平台默认模板（tenant_id IS NULL），但只能写入/修改/删除本租户的覆盖行
DROP POLICY IF EXISTS rule_configs_isolation ON rule_configs;
CREATE POLICY rule_configs_isolation ON rule_configs
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

DROP POLICY IF EXISTS rule_configs_platform_template_read ON rule_configs;
CREATE POLICY rule_configs_platform_template_read ON rule_configs
    FOR SELECT TO forex_app
    USING (tenant_id IS NULL);

-- commission_entries
DROP POLICY IF EXISTS commission_entries_isolation ON commission_entries;
CREATE POLICY commission_entries_isolation ON commission_entries
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- carry_forwards
DROP POLICY IF EXISTS carry_forwards_isolation ON carry_forwards;
CREATE POLICY carry_forwards_isolation ON carry_forwards
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- period_statements
DROP POLICY IF EXISTS period_statements_isolation ON period_statements;
CREATE POLICY period_statements_isolation ON period_statements
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- period_summaries
DROP POLICY IF EXISTS period_summaries_isolation ON period_summaries;
CREATE POLICY period_summaries_isolation ON period_summaries
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- payout_addresses
DROP POLICY IF EXISTS payout_addresses_isolation ON payout_addresses;
CREATE POLICY payout_addresses_isolation ON payout_addresses
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- payout_batches
DROP POLICY IF EXISTS payout_batches_isolation ON payout_batches;
CREATE POLICY payout_batches_isolation ON payout_batches
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- payout_items
DROP POLICY IF EXISTS payout_items_isolation ON payout_items;
CREATE POLICY payout_items_isolation ON payout_items
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- tenant_exchange_configs
DROP POLICY IF EXISTS tenant_exchange_configs_isolation ON tenant_exchange_configs;
CREATE POLICY tenant_exchange_configs_isolation ON tenant_exchange_configs
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- platform_settlements
DROP POLICY IF EXISTS platform_settlements_isolation ON platform_settlements;
CREATE POLICY platform_settlements_isolation ON platform_settlements
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- risk_flags
DROP POLICY IF EXISTS risk_flags_isolation ON risk_flags;
CREATE POLICY risk_flags_isolation ON risk_flags
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- tenant_api_credentials 不启用 RLS（见上方说明）

-- audit_logs（tenant_id 可空）
DROP POLICY IF EXISTS audit_logs_isolation ON audit_logs;
CREATE POLICY audit_logs_isolation ON audit_logs
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- tier_histories（晋级记录）
DROP POLICY IF EXISTS tier_histories_isolation ON tier_histories;
CREATE POLICY tier_histories_isolation ON tier_histories
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- brokers / exchanges（平台级公共目录，无 tenant_id）：forex_app 只读
DROP POLICY IF EXISTS brokers_read_all ON brokers;
CREATE POLICY brokers_read_all ON brokers
    FOR SELECT TO forex_app
    USING (true);

DROP POLICY IF EXISTS exchanges_read_all ON exchanges;
CREATE POLICY exchanges_read_all ON exchanges
    FOR SELECT TO forex_app
    USING (true);

DROP POLICY IF EXISTS signal_sources_read_all ON signal_sources;
CREATE POLICY signal_sources_read_all ON signal_sources
    FOR SELECT TO forex_app
    USING (true);

DROP POLICY IF EXISTS signal_shares_read_all ON signal_shares;
CREATE POLICY signal_shares_read_all ON signal_shares
    FOR SELECT TO forex_app
    USING (true);

DROP POLICY IF EXISTS broker_connections_isolation ON broker_connections;
CREATE POLICY broker_connections_isolation ON broker_connections
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));

-- ============================================================
-- 4. 安全护栏
-- ============================================================
-- PostgreSQL 不支持 REVOKE ALTER/DROP/TRUNCATE（这些是 OWNER 权限）。
-- forex_app 是非 OWNER 角色，天然不能 ALTER/DROP/TRUNCATE。
-- 只需确保 tenants 表对 forex_app 只读（其他表已 GRANT SELECT/INSERT/UPDATE/DELETE）。
REVOKE INSERT, UPDATE, DELETE ON tenants FROM forex_app;
GRANT SELECT ON tenants TO forex_app;
-- 平台级接入目录：应用角色只读（写入仅超管走 superuser）
REVOKE INSERT, UPDATE, DELETE ON brokers FROM forex_app;
GRANT SELECT ON brokers TO forex_app;
REVOKE INSERT, UPDATE, DELETE ON exchanges FROM forex_app;
GRANT SELECT ON exchanges TO forex_app;
REVOKE INSERT, UPDATE, DELETE ON signal_sources FROM forex_app;
GRANT SELECT ON signal_sources TO forex_app;
REVOKE INSERT, UPDATE, DELETE ON signal_shares FROM forex_app;
GRANT SELECT ON signal_shares TO forex_app;

-- 兼容旧库的增量列（create_all 不会给已存在的表加列；重复执行幂等）
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS base_capital NUMERIC(20,8) NOT NULL DEFAULT 10000;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS platform_share_pct NUMERIC(8,4) NOT NULL DEFAULT 0;
-- 同一「券商 + master 账户」只能绑定一个信号源（仅约束非空 master；API 层已有 409 校验，这里兜底并发）
CREATE UNIQUE INDEX IF NOT EXISTS uq_signal_sources_broker_master ON signal_sources (broker_id, master_account)
    WHERE broker_id IS NOT NULL AND master_account <> '';
ALTER TABLE tenant_api_credentials ADD COLUMN IF NOT EXISTS last_used_at TIMESTAMPTZ;

-- ============================================================
-- 5. 信号源会员自助上架：归属列 + 租户写策略（2027-01）
-- ============================================================
-- 旧库增量列（create_all 不会给已存在的表加列；ADD COLUMN IF NOT EXISTS 幂等）
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS tenant_id INT;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS owner_user_id INT;
CREATE INDEX IF NOT EXISTS ix_signal_sources_tenant_id ON signal_sources (tenant_id);

-- 写策略：租户会话（app.tenant_id 已设）只能写自己租户的行；
--         平台自营（tenant_id IS NULL）仍只由超管（superuser，绕过 RLS）维护。
-- 1) 显式写 tenant_id IS NOT NULL：app_tenant_matches(NULL) 在“未设租户上下文”时返回 true，
--    不加这一条，忘了设租户上下文的会话就能改平台自营信号源。
-- 2) permissive 策略之间是 OR：read_all(FOR SELECT USING(true)) 与本条（FOR ALL）叠加后
--    SELECT 仍然全表可见（广场不被收窄）；UPDATE/DELETE 只受本条约束（read_all 只对 SELECT 生效）。
DROP POLICY IF EXISTS signal_sources_tenant_write ON signal_sources;
CREATE POLICY signal_sources_tenant_write ON signal_sources
    FOR ALL TO forex_app
    USING (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id))
    WITH CHECK (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));

-- 放开 INSERT/UPDATE；**故意不授 DELETE**：作者不得自删（只能下线/归档），由数据库权限兜底
GRANT INSERT, UPDATE ON signal_sources TO forex_app;

-- ============================================================
-- 6. 信号源会员自助上架 P1：审核/展示列 + 审核记录表（2027-01）
-- ============================================================
-- 旧库增量列（create_all 不会给已存在的表加列；ADD COLUMN IF NOT EXISTS 幂等）
-- 默认值对齐存量平台自营信号：owner_kind=platform / review_status=approved / verification_level=L2 / discoverable=true
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS owner_kind VARCHAR(16) NOT NULL DEFAULT 'platform';
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS review_status VARCHAR(16) NOT NULL DEFAULT 'approved';
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS submitted_at TIMESTAMPTZ;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS reviewed_by INT;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS reject_reason VARCHAR(500) NOT NULL DEFAULT '';
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS verification_level VARCHAR(4) NOT NULL DEFAULT 'L2';
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS discoverable BOOL NOT NULL DEFAULT true;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS ea_declared VARCHAR(16) NOT NULL DEFAULT '';
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS version INT NOT NULL DEFAULT 1;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS stale_at TIMESTAMPTZ;
ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS flags JSON NOT NULL DEFAULT '[]';

-- 审核记录表：
--   * 租户侧只读且仅限本租户行（平台自营 tenant_id IS NULL 的审核记录租户侧不可见）；
--   * 会员侧动作（submit/pause/resume/offline）由租户会话在同一个事务里追加，只授 INSERT 且
--     WITH CHECK 限定 action 只能是这四种 —— 作者会话无法伪造 approve/reject/restore 记录；
--   * 不授 UPDATE/DELETE（append-only，超管审核动作走 superuser）。
ALTER TABLE signal_reviews ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS signal_reviews_isolation ON signal_reviews;
CREATE POLICY signal_reviews_isolation ON signal_reviews
    FOR SELECT TO forex_app
    USING (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS signal_reviews_member_insert ON signal_reviews;
CREATE POLICY signal_reviews_member_insert ON signal_reviews
    FOR INSERT TO forex_app
    WITH CHECK (
        tenant_id IS NOT NULL
        AND app_tenant_matches(tenant_id)
        AND action IN ('submit', 'pause', 'resume', 'offline')
    );
REVOKE UPDATE, DELETE ON signal_reviews FROM forex_app;
GRANT SELECT, INSERT ON signal_reviews TO forex_app;

-- ============================================================
-- 7. 信号源会员自助上架 P1 第三批：治理表（实名 / 修订 / 举报 / 评价 / 平台参数）（2027-01）
-- ============================================================
-- 口径：租户表一律「同租户可见 + 仅本租户会话可写」，且会员会话被数据库层限制在
--       「提交态 / 追加态」—— 实名审核结论、举报处置、申报状态都能由 RLS 兜底挡住篡改。

-- 7.1 会员实名认证：会员只能写 status='pending'；verified/rejected 只由超管（superuser）写
ALTER TABLE member_verifications ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS member_verifications_isolation ON member_verifications;
CREATE POLICY member_verifications_isolation ON member_verifications
    FOR SELECT TO forex_app
    USING (app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS member_verifications_member_insert ON member_verifications;
CREATE POLICY member_verifications_member_insert ON member_verifications
    FOR INSERT TO forex_app
    WITH CHECK (app_tenant_matches(tenant_id) AND status = 'pending');
DROP POLICY IF EXISTS member_verifications_member_update ON member_verifications;
CREATE POLICY member_verifications_member_update ON member_verifications
    FOR UPDATE TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id) AND status = 'pending');
REVOKE DELETE ON member_verifications FROM forex_app;

-- 7.2 修订记录（append-only 留证）：同租户 SELECT / INSERT，不授 UPDATE / DELETE
ALTER TABLE signal_revisions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS signal_revisions_isolation ON signal_revisions;
CREATE POLICY signal_revisions_isolation ON signal_revisions
    FOR SELECT TO forex_app
    USING (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS signal_revisions_member_insert ON signal_revisions;
CREATE POLICY signal_revisions_member_insert ON signal_revisions
    FOR INSERT TO forex_app
    WITH CHECK (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
REVOKE UPDATE, DELETE ON signal_revisions FROM forex_app;

-- 7.3 举报：会员只能建 status='open' 的新举报；处置（dismissed/actioned）只由超管写
ALTER TABLE signal_reports ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS signal_reports_isolation ON signal_reports;
CREATE POLICY signal_reports_isolation ON signal_reports
    FOR SELECT TO forex_app
    USING (app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS signal_reports_member_insert ON signal_reports;
CREATE POLICY signal_reports_member_insert ON signal_reports
    FOR INSERT TO forex_app
    WITH CHECK (app_tenant_matches(tenant_id) AND status = 'open');
REVOKE UPDATE, DELETE ON signal_reports FROM forex_app;

-- 7.4 评价：同租户读写（不授 DELETE；每人每信号一条由唯一约束兜底）
ALTER TABLE signal_ratings ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS signal_ratings_isolation ON signal_ratings;
CREATE POLICY signal_ratings_isolation ON signal_ratings
    FOR ALL TO forex_app
    USING (app_tenant_matches(tenant_id))
    WITH CHECK (app_tenant_matches(tenant_id));
REVOKE DELETE ON signal_ratings FROM forex_app;

-- 7.5 平台参数：全租户只读（开关键/词库要给租户会话读），写入仅超管（superuser）
ALTER TABLE platform_settings ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS platform_settings_read_all ON platform_settings;
CREATE POLICY platform_settings_read_all ON platform_settings
    FOR SELECT TO forex_app
    USING (true);
REVOKE INSERT, UPDATE, DELETE ON platform_settings FROM forex_app;

-- ============================================================
-- 8. 信号广场风险揭示确认留痕（P1 第四批，合规缓解 G3）（2027-01）
-- ============================================================
-- 口径：append-only（一人一版本一行，唯一约束 uq_risk_ack_user_version）；
--       同租户 SELECT / INSERT，不授 UPDATE / DELETE（留痕不可改）。
ALTER TABLE risk_disclosure_acks ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS risk_disclosure_acks_isolation ON risk_disclosure_acks;
CREATE POLICY risk_disclosure_acks_isolation ON risk_disclosure_acks
    FOR SELECT TO forex_app
    USING (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS risk_disclosure_acks_member_insert ON risk_disclosure_acks;
CREATE POLICY risk_disclosure_acks_member_insert ON risk_disclosure_acks
    FOR INSERT TO forex_app
    WITH CHECK (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
REVOKE UPDATE, DELETE ON risk_disclosure_acks FROM forex_app;
GRANT SELECT, INSERT ON risk_disclosure_acks TO forex_app;

-- ============================================================
-- 9. 历史业绩导入留证（P2 导入认证批次）（2027-01）
-- ============================================================
-- 口径：作者上传 → 留证 pending；核验 verified/rejected 只由超管（admin 引擎）写；
--       同租户 SELECT / INSERT，不授 UPDATE / DELETE（核验不可由租户侧改动）。
ALTER TABLE signal_import_statements ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS signal_import_statements_isolation ON signal_import_statements;
CREATE POLICY signal_import_statements_isolation ON signal_import_statements
    FOR SELECT TO forex_app
    USING (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS signal_import_statements_member_insert ON signal_import_statements;
CREATE POLICY signal_import_statements_member_insert ON signal_import_statements
    FOR INSERT TO forex_app
    WITH CHECK (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
REVOKE UPDATE, DELETE ON signal_import_statements FROM forex_app;
GRANT SELECT, INSERT ON signal_import_statements TO forex_app;

-- ============================================================
-- 10. 信号曝光/转化事件（P2-1 漏斗埋点）（2027-01）
-- ============================================================
-- 口径：append-only 埋点：租户会话 SELECT（本租户）/ INSERT（本租户），不授 UPDATE / DELETE；
--       super_admin 的上报端点直接跳过不落库。
ALTER TABLE signal_events ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS signal_events_isolation ON signal_events;
CREATE POLICY signal_events_isolation ON signal_events
    FOR SELECT TO forex_app
    USING (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
DROP POLICY IF EXISTS signal_events_member_insert ON signal_events;
CREATE POLICY signal_events_member_insert ON signal_events
    FOR INSERT TO forex_app
    WITH CHECK (tenant_id IS NOT NULL AND app_tenant_matches(tenant_id));
REVOKE UPDATE, DELETE ON signal_events FROM forex_app;
GRANT SELECT, INSERT ON signal_events TO forex_app;
