-- RLS 回滚：删除策略、禁用 RLS、删除 app_tenant_matches 函数。
-- 执行方式：
--   cd backend && python -m app.migrate_rls --revert

-- 删除所有 RLS 策略
DROP POLICY IF EXISTS users_isolation ON users;
DROP POLICY IF EXISTS member_nodes_isolation ON member_nodes;
DROP POLICY IF EXISTS trading_accounts_isolation ON trading_accounts;
DROP POLICY IF EXISTS settlements_isolation ON settlements;
DROP POLICY IF EXISTS settlement_items_isolation ON settlement_items;
DROP POLICY IF EXISTS settlement_adjustments_isolation ON settlement_adjustments;
DROP POLICY IF EXISTS rule_configs_isolation ON rule_configs;
DROP POLICY IF EXISTS commission_entries_isolation ON commission_entries;
DROP POLICY IF EXISTS carry_forwards_isolation ON carry_forwards;
DROP POLICY IF EXISTS period_statements_isolation ON period_statements;
DROP POLICY IF EXISTS period_summaries_isolation ON period_summaries;
DROP POLICY IF EXISTS payout_addresses_isolation ON payout_addresses;
DROP POLICY IF EXISTS payout_batches_isolation ON payout_batches;
DROP POLICY IF EXISTS payout_items_isolation ON payout_items;
DROP POLICY IF EXISTS tenant_exchange_configs_isolation ON tenant_exchange_configs;
DROP POLICY IF EXISTS platform_settlements_isolation ON platform_settlements;
DROP POLICY IF EXISTS risk_flags_isolation ON risk_flags;
DROP POLICY IF EXISTS tenant_api_credentials_isolation ON tenant_api_credentials;
DROP POLICY IF EXISTS audit_logs_isolation ON audit_logs;
DROP POLICY IF EXISTS tier_histories_isolation ON tier_histories;

-- 禁用 RLS
ALTER TABLE users DISABLE ROW LEVEL SECURITY;
ALTER TABLE member_nodes DISABLE ROW LEVEL SECURITY;
ALTER TABLE trading_accounts DISABLE ROW LEVEL SECURITY;
ALTER TABLE settlements DISABLE ROW LEVEL SECURITY;
ALTER TABLE settlement_items DISABLE ROW LEVEL SECURITY;
ALTER TABLE settlement_adjustments DISABLE ROW LEVEL SECURITY;
ALTER TABLE rule_configs DISABLE ROW LEVEL SECURITY;
ALTER TABLE commission_entries DISABLE ROW LEVEL SECURITY;
ALTER TABLE carry_forwards DISABLE ROW LEVEL SECURITY;
ALTER TABLE period_statements DISABLE ROW LEVEL SECURITY;
ALTER TABLE period_summaries DISABLE ROW LEVEL SECURITY;
ALTER TABLE payout_addresses DISABLE ROW LEVEL SECURITY;
ALTER TABLE payout_batches DISABLE ROW LEVEL SECURITY;
ALTER TABLE payout_items DISABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_exchange_configs DISABLE ROW LEVEL SECURITY;
ALTER TABLE platform_settlements DISABLE ROW LEVEL SECURITY;
ALTER TABLE risk_flags DISABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_api_credentials DISABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY;
ALTER TABLE tier_histories DISABLE ROW LEVEL SECURITY;
ALTER TABLE brokers DISABLE ROW LEVEL SECURITY;
ALTER TABLE exchanges DISABLE ROW LEVEL SECURITY;
ALTER TABLE signal_sources DISABLE ROW LEVEL SECURITY;
ALTER TABLE signal_shares DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS brokers_read_all ON brokers;
DROP POLICY IF EXISTS exchanges_read_all ON exchanges;
DROP POLICY IF EXISTS signal_sources_read_all ON signal_sources;
DROP POLICY IF EXISTS signal_shares_read_all ON signal_shares;
ALTER TABLE broker_connections DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS broker_connections_isolation ON broker_connections;

-- 删除函数
DROP FUNCTION IF EXISTS app_tenant_matches(INT);

-- 信号源会员自助上架写策略回滚（2027-01）
DROP POLICY IF EXISTS signal_sources_tenant_write ON signal_sources;
REVOKE INSERT, UPDATE ON signal_sources FROM forex_app;

-- 信号源会员自助上架 P1 回滚（2027-01）：审核记录表策略与权限
DROP POLICY IF EXISTS signal_reviews_isolation ON signal_reviews;
DROP POLICY IF EXISTS signal_reviews_member_insert ON signal_reviews;
ALTER TABLE signal_reviews DISABLE ROW LEVEL SECURITY;
GRANT INSERT, UPDATE, DELETE ON signal_reviews TO forex_app;

-- 信号源会员自助上架 P1 第三批回滚（2027-01）：治理表策略与权限
DROP POLICY IF EXISTS member_verifications_isolation ON member_verifications;
DROP POLICY IF EXISTS member_verifications_member_insert ON member_verifications;
DROP POLICY IF EXISTS member_verifications_member_update ON member_verifications;
ALTER TABLE member_verifications DISABLE ROW LEVEL SECURITY;
GRANT DELETE ON member_verifications TO forex_app;

DROP POLICY IF EXISTS signal_revisions_isolation ON signal_revisions;
DROP POLICY IF EXISTS signal_revisions_member_insert ON signal_revisions;
ALTER TABLE signal_revisions DISABLE ROW LEVEL SECURITY;
GRANT UPDATE, DELETE ON signal_revisions TO forex_app;

DROP POLICY IF EXISTS signal_reports_isolation ON signal_reports;
DROP POLICY IF EXISTS signal_reports_member_insert ON signal_reports;
ALTER TABLE signal_reports DISABLE ROW LEVEL SECURITY;
GRANT UPDATE, DELETE ON signal_reports TO forex_app;

DROP POLICY IF EXISTS signal_ratings_isolation ON signal_ratings;
ALTER TABLE signal_ratings DISABLE ROW LEVEL SECURITY;
GRANT DELETE ON signal_ratings TO forex_app;

DROP POLICY IF EXISTS platform_settings_read_all ON platform_settings;
ALTER TABLE platform_settings DISABLE ROW LEVEL SECURITY;
GRANT INSERT, UPDATE, DELETE ON platform_settings TO forex_app;

-- 信号广场风险揭示确认留痕回滚（P1 第四批，2027-01）
DROP POLICY IF EXISTS risk_disclosure_acks_isolation ON risk_disclosure_acks;
DROP POLICY IF EXISTS risk_disclosure_acks_member_insert ON risk_disclosure_acks;
ALTER TABLE risk_disclosure_acks DISABLE ROW LEVEL SECURITY;
GRANT UPDATE, DELETE ON risk_disclosure_acks TO forex_app;

-- 历史业绩导入留证回滚（P2 导入认证批次，2027-01）
DROP POLICY IF EXISTS signal_import_statements_isolation ON signal_import_statements;
DROP POLICY IF EXISTS signal_import_statements_member_insert ON signal_import_statements;
ALTER TABLE signal_import_statements DISABLE ROW LEVEL SECURITY;
GRANT UPDATE, DELETE ON signal_import_statements TO forex_app;

-- 信号曝光/转化事件回滚（P2-1 漏斗埋点，2027-01）
DROP POLICY IF EXISTS signal_events_isolation ON signal_events;
DROP POLICY IF EXISTS signal_events_member_insert ON signal_events;
ALTER TABLE signal_events DISABLE ROW LEVEL SECURITY;
GRANT UPDATE, DELETE ON signal_events TO forex_app;
