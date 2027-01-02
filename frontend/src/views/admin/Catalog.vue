<template>
  <div class="page">
    <header class="page-head">
      <div class="page-heading">
        <h1 class="page-title">接入管理</h1>
        <p class="page-desc">券商 / 交易所目录与 connector 接入实例统一维护；全平台所有成员可见，停用后对三端隐藏。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="load">
          <AppIcon name="refresh" :size="16" />
          <span class="btn-label">刷新</span>
        </el-button>
      </div>
    </header>

    <el-tabs v-model="tab">
      <!-- ============ 券商 ============ -->
      <el-tab-pane label="券商" name="brokers">
        <SectionCard>
          <div class="bar">
            <span class="muted">已接入 {{ brokers.length }} 家券商 · 停用后对三端隐藏</span>
            <el-button type="primary" @click="openBroker()">
              <AppIcon name="plus" :size="16" />
              <span class="btn-label">新增券商</span>
            </el-button>
          </div>

          <div class="table-wrap">
            <el-table :data="brokers" v-loading="loading" stripe size="small">
              <el-table-column label="Logo" width="60">
                <template #default="{ row }">
                  <img v-if="row.logo_url" :src="row.logo_url" alt="" class="cat-logo" />
                  <span v-else class="cat-logo cat-logo-fallback">{{ row.name.slice(0, 1) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="名称" min-width="150">
                <template #default="{ row }">
                  <div class="cat-name">{{ row.name }}</div>
                  <div v-if="row.description" class="muted cat-desc">{{ row.description }}</div>
                </template>
              </el-table-column>
              <el-table-column label="编码" width="110">
                <template #default="{ row }"><span class="num">{{ row.code }}</span></template>
              </el-table-column>
              <el-table-column label="对接方式" min-width="160">
                <template #default="{ row }">
                  <div v-if="row.access_modes.length" class="chip-row">
                    <span v-for="m in row.access_modes" :key="m" class="chip is-brand">{{ modeLabel(m) }}</span>
                  </div>
                  <span v-else class="muted">—</span>
                </template>
              </el-table-column>
              <el-table-column label="合作" width="90">
                <template #default="{ row }">
                  <span class="chip" :class="row.is_partner ? 'is-ok' : 'is-info'">{{ row.is_partner ? '合作券商' : '仅采集' }}</span>
                </template>
              </el-table-column>
              <el-table-column label="官网" min-width="140">
                <template #default="{ row }">
                  <a
                    v-if="row.website"
                    :href="row.website"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="site-link"
                    :title="row.website"
                  >
                    <AppIcon name="link" :size="14" />
                    <span class="site-link-text">{{ row.website }}</span>
                  </a>
                  <span v-else class="muted">—</span>
                </template>
              </el-table-column>
              <el-table-column label="排序" width="64">
                <template #default="{ row }"><span class="num">{{ row.sort_order }}</span></template>
              </el-table-column>
              <el-table-column label="状态" width="78">
                <template #default="{ row }">
                  <span class="chip" :class="row.status === 'enabled' ? 'is-ok' : 'is-info'">
                    {{ row.status === 'enabled' ? '启用' : '停用' }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="186" fixed="right">
                <template #default="{ row }">
                  <el-button size="small" link type="primary" @click="openBroker(row)">编辑</el-button>
                  <el-button size="small" link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggleBroker(row)">
                    {{ row.status === 'enabled' ? '停用' : '启用' }}
                  </el-button>
                  <el-button size="small" link type="danger" @click="removeBroker(row)">删除</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <EmptyState
                  v-if="!loading"
                  title="还没有券商"
                  desc="先新增一家券商目录，才能在「接入实例」里绑定券商，并让 connector 拉取券商与费率配置。"
                >
                  <el-button type="primary" @click="openBroker()">
                    <AppIcon name="plus" :size="16" />
                    <span class="btn-label">新增券商</span>
                  </el-button>
                </EmptyState>
              </template>
            </el-table>
          </div>
        </SectionCard>
      </el-tab-pane>

      <!-- ============ 交易所 ============ -->
      <el-tab-pane label="交易所" name="exchanges">
        <div class="stack">
          <SectionCard>
            <div class="bar">
              <span class="muted">已接入 {{ exchanges.length }} 家交易所 · 停用后对三端隐藏</span>
              <el-button type="primary" @click="openExchange()">
                <AppIcon name="plus" :size="16" />
                <span class="btn-label">新增交易所</span>
              </el-button>
            </div>

            <div class="table-wrap">
              <el-table :data="exchanges" v-loading="loading" stripe size="small">
                <el-table-column label="Logo" width="60">
                  <template #default="{ row }">
                    <img v-if="row.logo_url" :src="row.logo_url" alt="" class="cat-logo" />
                    <span v-else class="cat-logo cat-logo-fallback">{{ row.name.slice(0, 1) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="名称" min-width="150">
                  <template #default="{ row }">
                    <div class="cat-name">{{ row.name }}</div>
                    <div v-if="row.description" class="muted cat-desc">{{ row.description }}</div>
                  </template>
                </el-table-column>
                <el-table-column label="编码" width="110">
                  <template #default="{ row }"><span class="num">{{ row.code }}</span></template>
                </el-table-column>
                <el-table-column label="支持打款链" min-width="160">
                  <template #default="{ row }">
                    <div v-if="row.payout_chains.length" class="chip-row">
                      <span v-for="c in row.payout_chains" :key="c" class="chip is-warn">{{ c }}</span>
                    </div>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <el-table-column label="官网" min-width="140">
                  <template #default="{ row }">
                    <a
                      v-if="row.website"
                      :href="row.website"
                      target="_blank"
                      rel="noopener noreferrer"
                      class="site-link"
                      :title="row.website"
                    >
                      <AppIcon name="link" :size="14" />
                      <span class="site-link-text">{{ row.website }}</span>
                    </a>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <el-table-column label="排序" width="64">
                  <template #default="{ row }"><span class="num">{{ row.sort_order }}</span></template>
                </el-table-column>
                <el-table-column label="状态" width="78">
                  <template #default="{ row }">
                    <span class="chip" :class="row.status === 'enabled' ? 'is-ok' : 'is-info'">
                      {{ row.status === 'enabled' ? '启用' : '停用' }}
                    </span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="186" fixed="right">
                  <template #default="{ row }">
                    <el-button size="small" link type="primary" @click="openExchange(row)">编辑</el-button>
                    <el-button size="small" link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggleExchange(row)">
                      {{ row.status === 'enabled' ? '停用' : '启用' }}
                    </el-button>
                    <el-button size="small" link type="danger" @click="removeExchange(row)">删除</el-button>
                  </template>
                </el-table-column>
                <template #empty>
                  <EmptyState
                    v-if="!loading"
                    title="还没有交易所"
                    desc="先新增一家交易所目录，团队成员才能在子端看到可用的交易所与打款链。"
                  >
                    <el-button type="primary" @click="openExchange()">
                      <AppIcon name="plus" :size="16" />
                      <span class="btn-label">新增交易所</span>
                    </el-button>
                  </EmptyState>
                </template>
              </el-table>
            </div>
          </SectionCard>

          <SectionCard title="租户交易所配置" desc="只读，团队长在子端配置，API Key 只显示掩码">
            <div class="table-wrap">
              <el-table :data="exchangeCfgs" v-loading="loading" size="small" stripe>
                <el-table-column label="租户" min-width="180">
                  <template #default="{ row }">{{ row.tenant_name }}（{{ row.tenant_code }}）</template>
                </el-table-column>
                <el-table-column prop="exchange" label="交易所" width="110" />
                <el-table-column prop="network" label="网络" width="96" />
                <el-table-column label="API Key" min-width="170">
                  <template #default="{ row }"><span class="num key-mask">{{ row.api_key_masked }}</span></template>
                </el-table-column>
                <el-table-column label="启用" width="88">
                  <template #default="{ row }">
                    <span class="chip" :class="row.enabled ? 'is-ok' : 'is-info'">{{ row.enabled ? '启用' : '停用' }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="更新时间" width="164">
                  <template #default="{ row }"><span class="num">{{ fmtTime(row.updated_at) }}</span></template>
                </el-table-column>
                <template #empty>
                  <EmptyState
                    v-if="!loading"
                    title="暂无租户配置"
                    desc="暂无租户配置交易所提币密钥：团队长在子端配置提币 API Key 后，这里会出现只读记录。"
                  />
                </template>
              </el-table>
            </div>
          </SectionCard>
        </div>
      </el-tab-pane>

      <!-- ============ 接入实例 ============ -->
      <el-tab-pane label="接入实例" name="connections">
        <SectionCard>
          <div class="bar">
            <span class="muted">已登记 {{ connections.length }} 个接入实例 · connector 只需 API Key 即可从后台拉取券商 / master / 费率 / 正则配置</span>
            <el-button type="primary" @click="openConn()">
              <AppIcon name="plus" :size="16" />
              <span class="btn-label">新增接入实例</span>
            </el-button>
          </div>

          <div class="table-wrap">
            <el-table :data="connections" v-loading="loading" stripe size="small">
              <el-table-column label="名称" min-width="150">
                <template #default="{ row }">
                  <div class="cat-name">{{ row.name }}</div>
                  <div class="muted cat-desc">{{ row.note || '—' }}</div>
                </template>
              </el-table-column>
              <el-table-column label="类型" width="96">
                <template #default="{ row }">
                  <span class="chip" :class="row.kind === 'mt5' ? 'is-brand' : 'is-warn'">{{ KIND_LABEL[row.kind] || row.kind }}</span>
                </template>
              </el-table-column>
              <el-table-column label="租户 / 券商 / master" min-width="190">
                <template #default="{ row }">
                  <div>{{ row.tenant_code }} · {{ row.broker_name }}</div>
                  <div class="muted">master：{{ row.master_account || '—' }}<span v-if="row.mt5_server"> · {{ row.mt5_server }}</span></div>
                </template>
              </el-table-column>
              <el-table-column label="健康状态" min-width="190">
                <template #default="{ row }">
                  <span class="chip" :class="healthChip(row)">{{ connHealth(row).label }}</span>
                  <div v-if="row.last_seen_at" class="muted chip-meta">最近连接 {{ fmtTime(row.last_seen_at) }}</div>
                  <div v-if="row.last_push_at" class="muted chip-meta">最近推送 {{ fmtTime(row.last_push_at) }}（{{ row.last_push_period }}）</div>
                </template>
              </el-table-column>
              <el-table-column label="凭证" width="140">
                <template #default="{ row }">
                  <template v-if="row.key_prefix">
                    <div class="num key-prefix">{{ row.key_prefix }}…</div>
                    <span class="chip" :class="row.credential_status === 'active' ? 'is-ok' : 'is-danger'">
                      {{ row.credential_status === 'active' ? '有效' : '已吊销' }}
                    </span>
                  </template>
                  <span v-else class="muted">未绑定凭证</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="260" fixed="right">
                <template #default="{ row }">
                  <el-button size="small" link type="primary" @click="openConn(row)">编辑</el-button>
                  <el-button size="small" link type="warning" @click="rotateKey(row)">轮换密钥</el-button>
                  <el-button size="small" link :type="row.enabled ? 'warning' : 'success'" @click="toggleConn(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
                  <el-button size="small" link type="danger" @click="removeConn(row)">删除</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <EmptyState
                  v-if="!loading"
                  title="还没有接入实例"
                  desc="先新增接入实例并签发 API Key，再在 connector 本机用该 Key 拉取券商 / master / 费率 / 正则配置。"
                >
                  <el-button type="primary" @click="openConn()">
                    <AppIcon name="plus" :size="16" />
                    <span class="btn-label">新增接入实例</span>
                  </el-button>
                </EmptyState>
              </template>
            </el-table>
          </div>
        </SectionCard>
      </el-tab-pane>
    </el-tabs>

    <!-- ============ 券商编辑弹窗 ============ -->
    <el-dialog v-model="bDlg" :title="bForm.id ? '编辑券商' : '新增券商'" width="580px">
      <el-form :model="bForm" label-position="top" class="cat-form">
        <div class="dlg-scroll">
          <div class="form-group">
            <div class="form-group-title">基础信息</div>
            <div class="form-grid">
              <el-form-item label="名称" required>
                <el-input v-model="bForm.name" maxlength="80" placeholder="如 EC Markets" />
              </el-form-item>
              <el-form-item label="编码" required>
                <el-input v-model="bForm.code" maxlength="40" placeholder="小写字母/数字/_/-，如 ecmarkets" />
              </el-form-item>
            </div>
            <el-form-item label="Logo 地址">
              <el-input v-model="bForm.logo_url" maxlength="500" placeholder="https://…（可留空）" />
            </el-form-item>
            <el-form-item label="官网">
              <el-input v-model="bForm.website" maxlength="300" placeholder="https://…（可留空）" />
            </el-form-item>
          </div>

          <div class="form-group">
            <div class="form-group-title">接入参数</div>
            <el-form-item label="对接方式">
              <el-checkbox-group v-model="bForm.access_modes">
                <el-checkbox v-for="(label, key) in MODE_LABEL" :key="key" :value="key">{{ label }}</el-checkbox>
              </el-checkbox-group>
            </el-form-item>
            <el-form-item label="合作券商">
              <el-radio-group v-model="bForm.is_partner">
                <el-radio :value="true">合作券商</el-radio>
                <el-radio :value="false">仅业绩采集</el-radio>
              </el-radio-group>
              <div class="muted" style="font-size: 12px; line-height: 1.5; margin-top: 4px">
                仅合作券商的流水参与跟单分成；非合作券商信号只做业绩采集展示（采集开放、跟单收口）。
              </div>
            </el-form-item>
            <div class="form-grid">
              <el-form-item label="排序">
                <el-input-number v-model="bForm.sort_order" :min="-9999" :max="9999" controls-position="right" />
              </el-form-item>
              <el-form-item label="状态">
                <el-radio-group v-model="bForm.status">
                  <el-radio value="enabled">启用</el-radio>
                  <el-radio value="disabled">停用</el-radio>
                </el-radio-group>
              </el-form-item>
            </div>
          </div>

          <div class="form-group">
            <div class="form-group-title">说明</div>
            <el-form-item label="简介">
              <el-input v-model="bForm.description" type="textarea" :rows="3" maxlength="2000" />
            </el-form-item>
          </div>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="bDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveBroker">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 交易所编辑弹窗 ============ -->
    <el-dialog v-model="eDlg" :title="eForm.id ? '编辑交易所' : '新增交易所'" width="580px">
      <el-form :model="eForm" label-position="top" class="cat-form">
        <div class="dlg-scroll">
          <div class="form-group">
            <div class="form-group-title">基础信息</div>
            <div class="form-grid">
              <el-form-item label="名称" required>
                <el-input v-model="eForm.name" maxlength="80" placeholder="如 Binance 币安" />
              </el-form-item>
              <el-form-item label="编码" required>
                <el-input v-model="eForm.code" maxlength="40" placeholder="小写字母/数字/_/-，如 binance" />
              </el-form-item>
            </div>
            <el-form-item label="Logo 地址">
              <el-input v-model="eForm.logo_url" maxlength="500" placeholder="https://…（可留空）" />
            </el-form-item>
            <el-form-item label="官网">
              <el-input v-model="eForm.website" maxlength="300" placeholder="https://…（可留空）" />
            </el-form-item>
          </div>

          <div class="form-group">
            <div class="form-group-title">接入参数</div>
            <el-form-item label="支持打款链">
              <el-checkbox-group v-model="eForm.payout_chains">
                <el-checkbox v-for="c in CHAINS" :key="c" :value="c">{{ c }}</el-checkbox>
              </el-checkbox-group>
            </el-form-item>
            <div class="form-grid">
              <el-form-item label="排序">
                <el-input-number v-model="eForm.sort_order" :min="-9999" :max="9999" controls-position="right" />
              </el-form-item>
              <el-form-item label="状态">
                <el-radio-group v-model="eForm.status">
                  <el-radio value="enabled">启用</el-radio>
                  <el-radio value="disabled">停用</el-radio>
                </el-radio-group>
              </el-form-item>
            </div>
          </div>

          <div class="form-group">
            <div class="form-group-title">说明</div>
            <el-form-item label="简介">
              <el-input v-model="eForm.description" type="textarea" :rows="3" maxlength="2000" />
            </el-form-item>
          </div>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="eDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveExchange">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 接入实例编辑弹窗 ============ -->
    <el-dialog v-model="connDlg" :title="connForm.id ? '编辑接入实例' : '新增接入实例'" width="680px" top="4vh">
      <el-form :model="connForm" label-position="top" class="cat-form">
        <div class="dlg-scroll is-tall">
          <div class="form-group">
            <div class="form-group-title">基础信息</div>
            <div class="form-grid">
              <el-form-item label="名称" required>
                <el-input v-model="connForm.name" maxlength="80" placeholder="如 EC Markets 主账户 1" />
              </el-form-item>
              <el-form-item label="对接类型">
                <el-radio-group v-model="connForm.kind">
                  <el-radio value="mt5">MT5 只读 connector</el-radio>
                  <el-radio value="pamm_api">PAMM API 推送</el-radio>
                </el-radio-group>
              </el-form-item>
            </div>
            <div class="form-grid">
              <el-form-item label="租户" required>
                <el-select v-model="connForm.tenant_id" filterable placeholder="选择租户">
                  <el-option v-for="t in tenants" :key="t.id" :label="`${t.name}（${t.code}）`" :value="t.id" />
                </el-select>
              </el-form-item>
              <el-form-item label="券商" required>
                <el-select v-model="connForm.broker_id" filterable placeholder="选择券商（接入目录）">
                  <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.id" />
                </el-select>
              </el-form-item>
            </div>
            <div class="form-grid">
              <el-form-item label="master 账户" required>
                <el-input v-model="connForm.master_account" maxlength="64" placeholder="MT5 master 账号 / PAMM master 标识" />
              </el-form-item>
              <el-form-item label="MT5 服务器">
                <el-input v-model="connForm.mt5_server" maxlength="80" placeholder="如 ECMarkets-Live（MT5 只读时下发）" />
              </el-form-item>
            </div>
          </div>

          <div class="form-group">
            <div class="form-group-title">接入参数</div>
            <div class="form-grid">
              <el-form-item label="业绩费率">
                <div class="field-row">
                  <el-input v-model="connForm.fee_rate" class="w-fee" placeholder="0.20" />
                  <span class="muted">(0, 1]，净利润 = 业绩费 ÷ 费率</span>
                </div>
              </el-form-item>
              <el-form-item label="deal_types">
                <div class="field-row">
                  <el-input v-model="connForm.deal_types_text" class="w-fee" placeholder="2" />
                  <span class="muted">逗号分隔；2 = MT5 余额类入账</span>
                </div>
              </el-form-item>
            </div>
            <el-form-item label="业绩费注释正则">
              <el-input v-model="connForm.comment_regex" maxlength="200" placeholder="(?i)(performance|profit\s*fee|pamm|业绩费)" />
            </el-form-item>
            <el-form-item label="投资者账号正则">
              <el-input v-model="connForm.investor_login_regex" maxlength="120" placeholder="(\d{5,})" />
            </el-form-item>
            <div class="form-grid">
              <div class="switch-row">
                <span class="switch-label">HWM 标记</span>
                <el-switch v-model="connForm.hwm_flag" />
              </div>
              <div class="switch-row">
                <span class="switch-label">启用</span>
                <el-switch v-model="connForm.enabled" />
              </div>
            </div>
          </div>

          <div class="form-group">
            <div class="form-group-title">说明</div>
            <el-form-item label="备注">
              <el-input v-model="connForm.note" maxlength="300" />
            </el-form-item>
            <el-form-item v-if="!connForm.id" label="签发 API 凭证">
              <div class="issue-box">
                <el-checkbox v-model="connForm.issue_key">同时签发绑定该实例的 API Key（明文只显示一次）</el-checkbox>
                <p class="issue-hint">创建成功后会弹出一次明文，关闭即不可再查；泄露后可在「接入实例」里点「轮换密钥」立即吊销旧 Key。</p>
              </div>
            </el-form-item>
          </div>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="connDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveConn">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ API Key 明文弹窗 ============ -->
    <el-dialog v-model="keyDlg" :title="keyInfo.title" width="640px">
      <el-alert type="warning" :closable="false" class="key-alert">
        <template #title>API Key 明文只显示这一次，请立即保存；泄露后可在「接入实例」里点「轮换密钥」。</template>
      </el-alert>

      <div class="key-block">
        <div class="key-block-head">
          <AppIcon name="key" :size="16" />
          <span class="key-block-title">API Key 明文</span>
          <span class="chip is-gold">只显示一次</span>
        </div>
        <code class="key-value">{{ keyInfo.key }}</code>
        <div class="key-actions">
          <el-button @click="copyKey">
            <AppIcon name="copy" :size="15" />
            <span class="btn-label">复制 Key</span>
          </el-button>
          <span class="muted">关闭弹窗后无法再次查看</span>
        </div>
      </div>

      <div class="key-snippet">
        <div class="muted">connector 本机只需保留 API Key（环境变量）与 MT5 终端路径，券商 / master / 费率 / 正则等由后台下发：</div>
        <pre class="snippet">[mt5]
terminal_path = 'C:\Program Files\MetaTrader 5\terminal64.exe'
password_env = 'MT5_MASTER_PASSWORD'

[push]
api_base_url = 'https://updusk.com'
api_key_env = 'FOREX_CONNECTOR_API_KEY'
use_server_config = true</pre>
      </div>
      <template #footer>
        <el-button type="primary" @click="keyDlg = false">我已保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const MODE_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API', csv: 'CSV 导入', manual: '手动录入' }
const KIND_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API' }
const CHAINS = ['TRC20', 'ERC20', 'BEP20']

const tab = ref('brokers')
const loading = ref(false)
const saving = ref(false)
const brokers = ref([])
const exchanges = ref([])
const connections = ref([])
const exchangeCfgs = ref([])
const tenants = ref([])
const bDlg = ref(false)
const eDlg = ref(false)
const connDlg = ref(false)
const keyDlg = ref(false)
const keyInfo = reactive({ title: '', key: '' })

const connForm = reactive({
  id: null, name: '', kind: 'mt5', tenant_id: null, broker_id: null, master_account: '', mt5_server: '',
  fee_rate: '0.20', comment_regex: '(?i)(performance|profit\\s*fee|pamm|业绩费)', investor_login_regex: '(\\d{5,})',
  deal_types_text: '2', hwm_flag: true, enabled: true, note: '', issue_key: true,
})

const bForm = reactive({
  id: null, name: '', code: '', logo_url: '', website: '', access_modes: [], is_partner: false, status: 'enabled', description: '', sort_order: 0,
})
const eForm = reactive({
  id: null, name: '', code: '', logo_url: '', website: '', payout_chains: [], status: 'enabled', description: '', sort_order: 0,
})

function modeLabel(m) {
  return MODE_LABEL[m] || m
}

// 纯展示：把健康状态的语义色映射成 .chip 修饰类
function healthChip(row) {
  const t = connHealth(row).type
  if (t === 'success') return 'is-ok'
  if (t === 'warning') return 'is-warn'
  return 'is-info'
}

// 纯 UI：复制一次性 API Key 明文（不涉及任何接口调用）
async function copyKey() {
  const text = keyInfo.key || ''
  if (!text) return
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      const ta = document.createElement('textarea')
      ta.value = text
      ta.setAttribute('readonly', '')
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    ElMessage.success('API Key 已复制到剪贴板')
  } catch (err) {
    ElMessage.warning('复制失败，请手动选中 Key 复制')
  }
}

async function load() {
  loading.value = true
  try {
    const [b, e, c, x, t] = await Promise.all([
      api.get('/platform/brokers'),
      api.get('/platform/exchanges'),
      api.get('/platform/connections'),
      api.get('/platform/exchange-configs'),
      api.get('/tenants'),
    ])
    brokers.value = b.data
    exchanges.value = e.data
    connections.value = c.data
    exchangeCfgs.value = x.data
    tenants.value = t.data
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

function connHealth(row) {
  if (!row.enabled) return { label: '已停用', type: 'info' }
  if (!row.last_seen_at) return { label: '未连接', type: 'info' }
  const ts = new Date(row.last_seen_at).getTime()
  if (Number.isFinite(ts) && Date.now() - ts <= 24 * 3600 * 1000) return { label: '在线', type: 'success' }
  return { label: '离线（超过 24h 未连接）', type: 'warning' }
}

function showKey(title, key) {
  keyInfo.title = title
  keyInfo.key = key
  keyDlg.value = true
}

function openConn(row) {
  Object.assign(connForm, {
    id: row ? row.id : null,
    name: row ? row.name : '',
    kind: row ? row.kind : 'mt5',
    tenant_id: row ? row.tenant_id : (tenants.value[0] ? tenants.value[0].id : null),
    broker_id: row ? row.broker_id : (brokers.value[0] ? brokers.value[0].id : null),
    master_account: row ? row.master_account : '',
    mt5_server: row ? row.mt5_server : '',
    fee_rate: row ? row.fee_rate : '0.20',
    comment_regex: row ? row.comment_regex : '(?i)(performance|profit\\s*fee|pamm|业绩费)',
    investor_login_regex: row ? row.investor_login_regex : '(\\d{5,})',
    deal_types_text: row ? (row.deal_types || []).join(',') : '2',
    hwm_flag: row ? row.hwm_flag : true,
    enabled: row ? row.enabled : true,
    note: row ? row.note : '',
    issue_key: !row,
  })
  connDlg.value = true
}

async function saveConn() {
  if (!connForm.name.trim() || !connForm.tenant_id || !connForm.broker_id || !connForm.master_account.trim()) {
    ElMessage.warning('请填写名称、租户、券商与 master 账户')
    return
  }
  const dealTypes = String(connForm.deal_types_text || '2').split(/[,，\s]+/).filter(Boolean).map((x) => parseInt(x, 10)).filter((n) => Number.isInteger(n))
  const payload = {
    name: connForm.name.trim(), kind: connForm.kind, tenant_id: connForm.tenant_id, broker_id: connForm.broker_id,
    master_account: connForm.master_account.trim(), mt5_server: connForm.mt5_server.trim(), fee_rate: String(connForm.fee_rate || '0.20').trim(),
    comment_regex: connForm.comment_regex, investor_login_regex: connForm.investor_login_regex,
    deal_types: dealTypes.length ? dealTypes : [2], hwm_flag: connForm.hwm_flag, enabled: connForm.enabled, note: connForm.note,
  }
  saving.value = true
  try {
    if (connForm.id) {
      await api.patch(`/platform/connections/${connForm.id}`, payload)
      ElMessage.success('接入实例已保存（connector 下次拉取配置即生效）')
    } else {
      const r = await api.post('/platform/connections', { ...payload, issue_key: connForm.issue_key })
      if (r.data.api_key) showKey('接入实例已创建 · API Key 明文只显示一次', r.data.api_key)
      else ElMessage.success('接入实例已创建（未签发凭证）')
    }
    connDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function rotateKey(row) {
  try {
    await ElMessageBox.confirm(`轮换「${row.name}」的 API Key？旧 Key 会立即吊销，使用旧 Key 的 connector 将无法连接。`, '确认轮换密钥', { type: 'warning' })
  } catch (e) { return }
  try {
    const r = await api.post(`/platform/connections/${row.id}/rotate-key`)
    showKey('新 API Key 明文只显示一次（旧 Key 已吊销）', r.data.key)
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function toggleConn(row) {
  try {
    await api.patch(`/platform/connections/${row.id}`, { enabled: !row.enabled })
    ElMessage.success(row.enabled ? '已停用（connector 拉取配置将返回 403）' : '已启用')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeConn(row) {
  try {
    await ElMessageBox.confirm(`删除接入实例「${row.name}」？绑定的 API 凭证会同时吊销。`, '确认删除', { type: 'warning' })
  } catch (e) { return }
  try {
    await api.delete(`/platform/connections/${row.id}`)
    ElMessage.success('已删除，绑定凭证已吊销')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

function openBroker(row) {
  Object.assign(bForm, row
    ? { id: row.id, name: row.name, code: row.code, logo_url: row.logo_url, website: row.website, access_modes: [...row.access_modes], is_partner: !!row.is_partner, status: row.status, description: row.description, sort_order: row.sort_order }
    : { id: null, name: '', code: '', logo_url: '', website: '', access_modes: ['mt5'], is_partner: false, status: 'enabled', description: '', sort_order: 0 })
  bDlg.value = true
}

async function saveBroker() {
  if (!bForm.name.trim() || !bForm.code.trim()) {
    ElMessage.warning('请填写名称和编码')
    return
  }
  const payload = {
    name: bForm.name.trim(), code: bForm.code.trim(), logo_url: bForm.logo_url.trim(), website: bForm.website.trim(),
    access_modes: bForm.access_modes, is_partner: !!bForm.is_partner, status: bForm.status, description: bForm.description, sort_order: bForm.sort_order || 0,
  }
  saving.value = true
  try {
    if (bForm.id) await api.patch(`/platform/brokers/${bForm.id}`, payload)
    else await api.post('/platform/brokers', payload)
    ElMessage.success('券商已保存')
    bDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function toggleBroker(row) {
  try {
    await api.patch(`/platform/brokers/${row.id}`, { status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    ElMessage.success(row.status === 'enabled' ? '已停用（三端隐藏）' : '已启用（三端可见）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeBroker(row) {
  try {
    await ElMessageBox.confirm(`删除券商「${row.name}」？删除后不可恢复（历史结算单里的券商文本不受影响）。`, '确认删除', { type: 'warning' })
  } catch (e) {
    return
  }
  try {
    await api.delete(`/platform/brokers/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

function openExchange(row) {
  Object.assign(eForm, row
    ? { id: row.id, name: row.name, code: row.code, logo_url: row.logo_url, website: row.website, payout_chains: [...row.payout_chains], status: row.status, description: row.description, sort_order: row.sort_order }
    : { id: null, name: '', code: '', logo_url: '', website: '', payout_chains: ['TRC20', 'ERC20', 'BEP20'], status: 'enabled', description: '', sort_order: 0 })
  eDlg.value = true
}

async function saveExchange() {
  if (!eForm.name.trim() || !eForm.code.trim()) {
    ElMessage.warning('请填写名称和编码')
    return
  }
  const payload = {
    name: eForm.name.trim(), code: eForm.code.trim(), logo_url: eForm.logo_url.trim(), website: eForm.website.trim(),
    payout_chains: eForm.payout_chains, status: eForm.status, description: eForm.description, sort_order: eForm.sort_order || 0,
  }
  saving.value = true
  try {
    if (eForm.id) await api.patch(`/platform/exchanges/${eForm.id}`, payload)
    else await api.post('/platform/exchanges', payload)
    ElMessage.success('交易所已保存')
    eDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function toggleExchange(row) {
  try {
    await api.patch(`/platform/exchanges/${row.id}`, { status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    ElMessage.success(row.status === 'enabled' ? '已停用（三端隐藏）' : '已启用（三端可见）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeExchange(row) {
  try {
    await ElMessageBox.confirm(`删除交易所「${row.name}」？删除后不可恢复。`, '确认删除', { type: 'warning' })
  } catch (e) {
    return
  }
  try {
    await api.delete(`/platform/exchanges/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

onMounted(load)
</script>

<style scoped>
.page-heading {
  min-width: 0;
}

.btn-label {
  margin-left: 6px;
}

/* ---------- 表格内元素 ---------- */
.cat-logo {
  width: 34px;
  height: 34px;
  border-radius: var(--r-sm);
  background: var(--surface);
  border: 1px solid var(--line);
  object-fit: contain;
  object-position: center;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  vertical-align: middle;
  overflow: hidden;
}

.cat-logo-fallback {
  background: var(--brand-050);
  color: var(--brand-700);
  font-size: var(--fs-md);
  font-weight: 600;
  line-height: 1;
}

.cat-name {
  font-weight: 500;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.cat-desc {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-1);
}

.site-link {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  max-width: 100%;
  vertical-align: bottom;
}

.site-link-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.key-mask,
.key-prefix {
  white-space: nowrap;
}

.chip-meta {
  margin-top: var(--sp-1);
  line-height: 1.45;
}

/* 表格空态撑满（Element Plus 默认把空态文字块限到 50% 宽） */
:deep(.el-table__empty-block) {
  padding: var(--sp-2) 0;
}

:deep(.el-table__empty-text) {
  width: 100%;
  min-width: 0;
  padding: 0;
  line-height: normal;
}

/* ---------- 弹窗表单 ---------- */
.dlg-scroll {
  max-height: 56vh;
  overflow-y: auto;
  padding-right: var(--sp-1);
}

.dlg-scroll.is-tall {
  max-height: 62vh;
}

.form-group + .form-group {
  margin-top: var(--sp-4);
  padding-top: var(--sp-4);
  border-top: 1px solid var(--line);
}

.form-group-title {
  margin-bottom: var(--sp-2);
  font-size: var(--fs-xs);
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--text-3);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 var(--sp-4);
}

.form-grid > * {
  min-width: 0;
}

.field-row {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.w-fee {
  width: 120px;
}

.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  min-height: 44px;
  margin-bottom: var(--sp-4);
  padding: 0 var(--sp-3);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
}

.switch-label {
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--text-2);
}

/* 资金安全：签发凭证 */
.issue-box {
  width: 100%;
  padding: var(--sp-3);
  border: 1px solid var(--gold-600);
  border-radius: var(--r-sm);
  background: var(--gold-050);
}

.issue-hint {
  margin-top: var(--sp-2);
  font-size: var(--fs-xs);
  line-height: 1.5;
  color: var(--text-2);
}

/* ---------- 一次性 API Key ---------- */
.key-alert {
  margin-bottom: var(--sp-3);
}

.key-block {
  padding: var(--sp-3) var(--sp-4);
  border: 1px solid var(--gold-600);
  border-radius: var(--r-md);
  background: var(--gold-050);
}

.key-block-head {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  margin-bottom: var(--sp-2);
  color: var(--gold-600);
}

.key-block-title {
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-1);
}

.key-value {
  display: block;
  width: 100%;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--text-1);
  word-break: break-all;
  user-select: all;
}

.key-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
  margin-top: var(--sp-3);
}

.key-snippet {
  margin-top: var(--sp-4);
}

.snippet {
  margin: var(--sp-2) 0 0;
  padding: var(--sp-3);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
  font-family: var(--font-mono);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* ---------- 窄屏 ---------- */
@media (max-width: 640px) {
  .form-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }

  .dlg-scroll,
  .dlg-scroll.is-tall {
    max-height: 66vh;
  }
}
</style>
