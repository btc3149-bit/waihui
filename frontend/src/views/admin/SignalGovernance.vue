<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">信号治理</h1>
        <p class="page-desc">
          会员上架审核、举报处置、实名审核、历史导入核验、平台参数与风险揭示留痕（合规留证）。所有动作写审计日志。
        </p>
      </div>
      <div class="page-actions">
        <el-button :loading="appsLoading" @click="loadApps">
          <AppIcon name="refresh" :size="15" /><span class="btn-label">刷新</span>
        </el-button>
      </div>
    </div>

    <el-tabs v-model="tab" @tab-change="onTab">
      <!-- ============ 上架审核 ============ -->
      <el-tab-pane label="上架审核" name="apps">
        <div class="period-bar">
          <el-radio-group v-model="appStatus" @change="loadApps">
            <el-radio-button value="pending">待审核</el-radio-button>
            <el-radio-button value="approved">已通过</el-radio-button>
            <el-radio-button value="rejected">已退回</el-radio-button>
            <el-radio-button value="none">未提交</el-radio-button>
            <el-radio-button value="all">全部</el-radio-button>
          </el-radio-group>
        </div>

        <div class="table-wrap">
          <el-table :data="apps" v-loading="appsLoading" size="small" stripe>
            <el-table-column label="信号" min-width="190">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="strong">{{ row.name }}</span>
                  <span class="num muted">{{ row.code }} · v{{ row.version }}</span>
                  <div class="chip-row">
                    <span class="chip" :class="statusChip(row.status)">{{ STATUS_LABEL[row.status] || row.status }}</span>
                    <span class="chip" :class="reviewChip(row.review_status)">
                      {{ REVIEW_LABEL[row.review_status] || row.review_status }}
                    </span>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="绑定" min-width="150">
              <template #default="{ row }">
                <div class="cell-col">
                  <span>{{ row.broker ? row.broker.name : '未选券商' }}</span>
                  <span class="num muted">{{ row.master_account || '—' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="作者" width="120">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="num">租户 {{ row.tenant_id ?? '—' }}</span>
                  <span class="num muted">用户 {{ row.owner_user_id ?? '—' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="简介" min-width="180">
              <template #default="{ row }">
                <span class="wrap-any">{{ row.summary || '—' }}</span>
                <div v-if="row.reject_reason" class="reject">退回：{{ row.reject_reason }}</div>
              </template>
            </el-table-column>
            <el-table-column label="提交 / 审核" width="170">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="muted">{{ row.submitted_at ? fmtTime(row.submitted_at) : '未提交' }}</span>
                  <span v-if="row.reviewed_at" class="muted">审 {{ fmtTime(row.reviewed_at) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" min-width="200">
              <template #default="{ row }">
                <div class="act-row">
                  <el-button
                    v-if="row.review_status === 'pending'"
                    size="small"
                    type="primary"
                    @click="approveApp(row)"
                  >通过</el-button>
                  <el-button
                    v-if="row.review_status === 'pending'"
                    size="small"
                    type="danger"
                    plain
                    @click="rejectApp(row)"
                  >退回</el-button>
                  <el-button size="small" text @click="openRevisions(row)">修订</el-button>
                  <el-button
                    v-if="row.status !== 'offline'"
                    size="small"
                    text
                    @click="forceOffline(row)"
                  >下架</el-button>
                  <el-button v-else size="small" text @click="restoreSig(row)">恢复</el-button>
                </div>
              </template>
            </el-table-column>
            <template #empty>
              <EmptyState v-if="!appsLoading" title="队列为空" desc="当前筛选条件下没有会员信号。" />
            </template>
          </el-table>
        </div>
      </el-tab-pane>

      <!-- ============ 举报处置 ============ -->
      <el-tab-pane label="举报处置" name="reports">
        <div class="period-bar">
          <el-radio-group v-model="rptStatus" @change="loadReports">
            <el-radio-button value="open">待处置</el-radio-button>
            <el-radio-button value="actioned">已处置</el-radio-button>
            <el-radio-button value="dismissed">已忽略</el-radio-button>
            <el-radio-button value="all">全部</el-radio-button>
          </el-radio-group>
        </div>

        <div class="table-wrap">
          <el-table :data="reports" v-loading="rptLoading" size="small" stripe>
            <el-table-column label="信号" min-width="160">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="strong">{{ row.signal_name || '—' }}</span>
                  <span class="num muted">{{ row.signal_code }} · {{ STATUS_LABEL[row.signal_status] || row.signal_status }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="举报人" width="140">
              <template #default="{ row }">
                <div class="cell-col">
                  <span>{{ row.reporter_username || '—' }}</span>
                  <span class="num muted">租户 {{ row.tenant_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="110">
              <template #default="{ row }">
                <span class="chip is-warn">{{ KIND_LABEL[row.kind] || row.kind }}</span>
              </template>
            </el-table-column>
            <el-table-column label="说明" min-width="200">
              <template #default="{ row }"><span class="wrap-any">{{ row.detail || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="chip" :class="reportChip(row.status)">{{ RPT_STATUS[row.status] || row.status }}</span>
                  <span v-if="row.note" class="muted wrap-any">{{ row.note }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="220">
              <template #default="{ row }">
                <div v-if="row.status === 'open'" class="act-row">
                  <el-button size="small" @click="handleReport(row, 'dismiss')">忽略</el-button>
                  <el-button size="small" type="warning" plain @click="handleReport(row, 'warn')">警告</el-button>
                  <el-button size="small" type="danger" plain @click="handleReport(row, 'offline')">下架</el-button>
                </div>
                <span v-else class="muted">已处置</span>
              </template>
            </el-table-column>
            <template #empty>
              <EmptyState v-if="!rptLoading" title="没有举报" desc="当前筛选条件下没有举报记录。" />
            </template>
          </el-table>
        </div>
      </el-tab-pane>

      <!-- ============ 实名审核 ============ -->
      <el-tab-pane label="实名审核" name="verify">
        <div class="period-bar">
          <el-radio-group v-model="verStatus" @change="loadVers">
            <el-radio-button value="pending">待审核</el-radio-button>
            <el-radio-button value="verified">已通过</el-radio-button>
            <el-radio-button value="rejected">已驳回</el-radio-button>
            <el-radio-button value="all">全部</el-radio-button>
          </el-radio-group>
        </div>

        <div class="table-wrap">
          <el-table :data="vers" v-loading="verLoading" size="small" stripe>
            <el-table-column label="用户" min-width="150">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="strong">{{ row.username || '—' }}</span>
                  <span class="muted">{{ row.display_name || '—' }} · 租户 {{ row.tenant_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="姓名（掩码）" width="120">
              <template #default="{ row }">{{ row.real_name_masked || '—' }}</template>
            </el-table-column>
            <el-table-column label="证件号（掩码）" min-width="180">
              <template #default="{ row }"><span class="num">{{ row.id_no_masked || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="状态" width="140">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="chip" :class="verChip(row.status)">{{ VER_LABEL[row.status] || row.status }}</span>
                  <span v-if="row.reject_reason" class="muted wrap-any">{{ row.reject_reason }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="提交时间" width="150">
              <template #default="{ row }"><span class="muted">{{ fmtTime(row.submitted_at) }}</span></template>
            </el-table-column>
            <el-table-column label="操作" width="180">
              <template #default="{ row }">
                <div v-if="row.status === 'pending'" class="act-row">
                  <el-button size="small" type="primary" @click="reviewVer(row, 'approve')">通过</el-button>
                  <el-button size="small" type="danger" plain @click="reviewVer(row, 'reject')">驳回</el-button>
                </div>
                <span v-else class="muted">已处理</span>
              </template>
            </el-table-column>
            <template #empty>
              <EmptyState v-if="!verLoading" title="队列为空" desc="当前筛选条件下没有实名申请。" />
            </template>
          </el-table>
        </div>
      </el-tab-pane>

      <!-- ============ 平台参数 ============ -->
      <el-tab-pane label="平台参数" name="settings">
        <div class="table-wrap">
          <el-table :data="settings" v-loading="setLoading" size="small" stripe>
            <el-table-column label="参数" min-width="200">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="num strong">{{ row.key }}</span>
                  <span class="muted wrap-any">{{ row.description }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="当前值" min-width="220">
              <template #default="{ row }">
                <el-switch v-if="row.type === 'bool'" v-model="editVal[row.key]" />
                <el-input-number v-else-if="row.type === 'number'" v-model="editVal[row.key]" :min="0" :max="100" />
                <el-input
                  v-else
                  v-model="editVal[row.key]"
                  type="textarea"
                  :rows="2"
                  placeholder="多个词用逗号或换行分隔"
                />
              </template>
            </el-table-column>
            <el-table-column label="默认值" width="120">
              <template #default="{ row }">
                <span class="num muted">{{ fmtSetting(row.default) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <div class="act-row">
                  <el-button size="small" type="primary" :loading="savingKey === row.key" @click="saveSetting(row)">
                    保存
                  </el-button>
                  <span v-if="!row.is_default" class="chip is-warn">已改</span>
                </div>
              </template>
            </el-table-column>
          </el-table>
        </div>
        <p class="form-tip">
          `member_signal.enabled` = 会员自助上架总开关（关掉即熔断，会员写接口全部 403）；`member_signal.require_risk_ack` = 未签风险揭示书只给目录级信息；`member_signal.max_share_pct` = 会员信号分成比例上限；`signal_guard.extra_terms` = 机审追加违禁词。
        </p>
      </el-tab-pane>

      <!-- ============ 历史导入核验 ============ -->
      <el-tab-pane label="历史导入核验" name="imports">
        <div class="period-bar">
          <el-radio-group v-model="impStatus" @change="loadImports">
            <el-radio-button value="pending">待核验</el-radio-button>
            <el-radio-button value="verified">已核验</el-radio-button>
            <el-radio-button value="rejected">已驳回</el-radio-button>
            <el-radio-button value="all">全部</el-radio-button>
          </el-radio-group>
        </div>
        <p class="form-tip tab-tip">
          会员上传的历史对账单 CSV 留证（SHA256 + 交叉比对）。核验通过后信号源亮「历史导入 · 已核验」徽章并可豁免新秀榜周期/天数门槛；
          驳回需给理由（作者可见）。导入业绩不参与分成。
        </p>

        <div class="table-wrap">
          <el-table :data="imports" v-loading="impLoading" size="small" stripe>
            <el-table-column label="信号" min-width="170">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="strong">{{ row.signal_name || `#${row.signal_source_id}` }}</span>
                  <span class="num muted">{{ row.signal_code || '' }} · 租户 {{ row.tenant_id }} · 作者 {{ row.uploader_user_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="文件" min-width="140">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="wrap-any">{{ row.file_name }}</span>
                  <span class="num muted">{{ (row.file_size / 1024).toFixed(1) }} KB · {{ (row.file_hash || '').slice(0, 12) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="周期" width="150">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="num">{{ row.period_start }} ~ {{ row.period_end }}</span>
                  <span class="num muted">{{ row.month_count }} 个月 · 胜率 {{ row.win_ratio == null ? '—' : row.win_ratio + '%' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="累计净利" width="100" align="right">
              <template #default="{ row }"><span class="num">{{ row.total_profit }}</span></template>
            </el-table-column>
            <el-table-column label="防伪检测" min-width="190">
              <template #default="{ row }">
                <div class="chip-row">
                  <span v-for="(a, i) in row.anomalies || []" :key="i" class="chip" :class="importAnomalyClass(a)">
                    {{ importAnomalyLabel(a) }}
                  </span>
                  <span v-if="!(row.anomalies || []).length" class="muted">—</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <span class="chip" :class="row.status === 'verified' ? 'is-ok' : row.status === 'rejected' ? 'is-danger' : 'is-warn'">
                  {{ IMPORT_STATUS[row.status] || row.status }}
                </span>
                <div v-if="row.reject_reason" class="reject">{{ row.reject_reason }}</div>
              </template>
            </el-table-column>
            <el-table-column label="时间" width="150">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="muted">传 {{ fmtTime(row.created_at) }}</span>
                  <span v-if="row.verified_at" class="muted">核 {{ fmtTime(row.verified_at) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" min-width="150">
              <template #default="{ row }">
                <div class="act-row">
                  <template v-if="row.status === 'pending'">
                    <el-button size="small" type="primary" @click="verifyImport(row, 'verified')">核验通过</el-button>
                    <el-button size="small" type="danger" plain @click="verifyImport(row, 'rejected')">驳回</el-button>
                  </template>
                  <span v-else class="muted">已处置</span>
                </div>
              </template>
            </el-table-column>
            <template #empty>
              <EmptyState v-if="!impLoading" title="队列为空" desc="当前筛选条件下没有历史导入留证。" />
            </template>
          </el-table>
        </div>
      </el-tab-pane>

      <!-- ============ 风险揭示留痕 ============ -->
      <el-tab-pane label="风险揭示留痕" name="acks">
        <div class="period-bar">
          <el-input v-model="ackTenant" placeholder="租户 ID" style="width: 110px" clearable @keyup.enter="loadAcks" />
          <el-input v-model="ackUser" placeholder="用户 ID" style="width: 110px" clearable @keyup.enter="loadAcks" />
          <el-input v-model="ackVersion" placeholder="版本，如 v1" style="width: 120px" clearable @keyup.enter="loadAcks" />
          <el-button :loading="ackLoading" @click="loadAcks">查询</el-button>
        </div>

        <div class="table-wrap">
          <el-table :data="acks" v-loading="ackLoading" size="small" stripe>
            <el-table-column prop="id" label="ID" width="80" align="right">
              <template #default="{ row }"><span class="num">{{ row.id }}</span></template>
            </el-table-column>
            <el-table-column label="用户" min-width="150">
              <template #default="{ row }">
                <div class="cell-col">
                  <span class="strong">{{ row.username || '—' }}</span>
                  <span class="num muted">用户 {{ row.user_id }} · 租户 {{ row.tenant_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="version" label="版本" width="90" />
            <el-table-column label="IP" min-width="140">
              <template #default="{ row }"><span class="num">{{ row.ip || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="确认时间" width="160">
              <template #default="{ row }"><span class="muted">{{ fmtTime(row.created_at) }}</span></template>
            </el-table-column>
            <template #empty>
              <EmptyState v-if="!ackLoading" title="暂无留痕" desc="调整筛选条件后重试。" />
            </template>
          </el-table>
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 修订历史 -->
    <el-dialog v-model="revDlg" :title="`修订历史 · ${revName}`" width="640px">
      <div v-loading="revLoading">
        <EmptyState v-if="!revLoading && !revisions.length" title="暂无修订" desc="草稿修改后会记录字段变更。" />
        <div v-else class="rev-list">
          <div v-for="r in revisions" :key="r.id" class="rev-item">
            <div class="rev-head">
              <span class="chip">v{{ r.version }}</span>
              <span class="muted">{{ fmtTime(r.created_at) }}</span>
            </div>
            <ul class="rev-diff">
              <li v-for="(d, k) in r.diff" :key="k">
                <b>{{ k }}</b>：{{ showVal(d.old) }} → {{ showVal(d.new) }}
              </li>
            </ul>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import EmptyState from '../../components/EmptyState.vue'

const STATUS_LABEL = { draft: '草稿', raising: '募集中', running: '运行中', paused: '已暂停', offline: '已下线' }
const REVIEW_LABEL = { none: '未提交', pending: '待审核', approved: '已通过', rejected: '已退回' }
const KIND_LABEL = { spam: '垃圾广告', fraud: '欺诈嫌疑', misleading: '误导表述', other: '其他' }
const RPT_STATUS = { open: '待处置', dismissed: '已忽略', actioned: '已处置' }
const VER_LABEL = { none: '未提交', pending: '待审核', verified: '已认证', rejected: '已驳回' }
const IMPORT_STATUS = { pending: '待核验', verified: '已核验', rejected: '已驳回' }
const IMPORT_ANOMALY = {
  single_period_return_above_15: '单月收益异常（>15%）',
  month_gaps: '月份断档',
  withdrawal_present: '含出金记录',
  cross_check_ok: '与平台流水一致',
  cross_check_no_overlap: '无重叠月（未交叉比对）',
  cross_check_skipped: '未绑券商（跳过比对）',
}
function importAnomalyLabel(a) {
  if (a.startsWith('cross_check_mismatch')) return '与平台流水不符'
  return IMPORT_ANOMALY[a] || a
}
function importAnomalyClass(a) {
  if (a.startsWith('cross_check_mismatch')) return 'is-danger'
  if (a === 'cross_check_ok') return 'is-ok'
  return 'is-warn'
}

function statusChip(st) {
  return { draft: 'is-info', raising: 'is-warn', running: 'is-ok', paused: 'is-info', offline: 'is-danger' }[st] || ''
}
function reviewChip(rs) {
  return { none: '', pending: 'is-warn', approved: 'is-ok', rejected: 'is-danger' }[rs] || ''
}
function reportChip(st) {
  return { open: 'is-warn', dismissed: 'is-info', actioned: 'is-danger' }[st] || ''
}
function verChip(st) {
  return { pending: 'is-warn', verified: 'is-ok', rejected: 'is-danger' }[st] || ''
}
function showVal(v) {
  if (v === null || v === undefined || v === '') return '（空）'
  if (Array.isArray(v)) return v.length ? v.join(', ') : '（空）'
  return String(v)
}
function fmtSetting(v) {
  if (Array.isArray(v)) return v.length ? v.join(', ') : '（空）'
  if (typeof v === 'boolean') return v ? 'true' : 'false'
  return String(v)
}

const tab = ref('apps')
const loaded = reactive({ apps: false, reports: false, verify: false, settings: false, acks: false, imports: false })

// ---------- 上架审核 ----------
const apps = ref([])
const appsLoading = ref(false)
const appStatus = ref('pending')

async function loadApps() {
  appsLoading.value = true
  try {
    apps.value = (await api.get('/platform/signal-applications', { params: { review_status: appStatus.value } })).data
    loaded.apps = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    appsLoading.value = false
  }
}

async function approveApp(row) {
  try {
    await ElMessageBox.confirm(`通过审核后「${row.name}」将上架到信号源广场（状态转为运行中）。确认通过？`, '通过审核', {
      type: 'warning',
      confirmButtonText: '通过',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }
  try {
    await api.post(`/platform/signals/${row.id}/review`, { action: 'approve' })
    ElMessage.success('已通过并上架')
    await loadApps()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function rejectApp(row) {
  let reason = ''
  try {
    const r = await ElMessageBox.prompt(`退回「${row.name}」，请填写退回原因（必填，作者可见）：`, '退回修改', {
      inputPlaceholder: '例如：简介含收益承诺表述，请改写',
      inputValidator: (v) => (v && v.trim() ? true : '请填写退回原因'),
      confirmButtonText: '确认退回',
      cancelButtonText: '取消',
    })
    reason = r.value
  } catch (e) {
    return
  }
  try {
    await api.post(`/platform/signals/${row.id}/review`, { action: 'reject', reason })
    ElMessage.success('已退回')
    await loadApps()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function forceOffline(row) {
  try {
    await ElMessageBox.confirm(`强制下架「${row.name}」？下架后不进广场，作者不能自行恢复。`, '强制下架', {
      type: 'warning',
      confirmButtonText: '下架',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }
  try {
    await api.post(`/platform/signals/${row.id}/offline`)
    ElMessage.success('已强制下架')
    await loadApps()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function restoreSig(row) {
  try {
    await api.post(`/platform/signals/${row.id}/restore`)
    ElMessage.success('已恢复上架')
    await loadApps()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

// ---------- 修订 ----------
const revDlg = ref(false)
const revLoading = ref(false)
const revisions = ref([])
const revName = ref('')

async function openRevisions(row) {
  revName.value = row.name
  revDlg.value = true
  revLoading.value = true
  revisions.value = []
  try {
    revisions.value = (await api.get(`/platform/signals/${row.id}/revisions`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    revLoading.value = false
  }
}

// ---------- 举报 ----------
const reports = ref([])
const rptLoading = ref(false)
const rptStatus = ref('open')

async function loadReports() {
  rptLoading.value = true
  try {
    reports.value = (await api.get('/platform/signal-reports', { params: { status: rptStatus.value } })).data
    loaded.reports = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    rptLoading.value = false
  }
}

async function handleReport(row, action) {
  const label = { dismiss: '忽略', warn: '警告', offline: '下架' }[action]
  let note = ''
  try {
    const r = await ElMessageBox.prompt(
      `对「${row.signal_name}」的举报执行「${label}」${action === 'offline' ? '（将下架该信号）' : action === 'warn' ? '（给信号打「举报警告」标记）' : ''}，可填备注：`,
      `举报处置 · ${label}`,
      { inputPlaceholder: '备注（可选）', confirmButtonText: '确认', cancelButtonText: '取消' },
    )
    note = r.value || ''
  } catch (e) {
    return
  }
  try {
    await api.post(`/platform/signal-reports/${row.id}/handle`, { action, note })
    ElMessage.success(`已${label}`)
    await loadReports()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

// ---------- 实名审核 ----------
const vers = ref([])
const verLoading = ref(false)
const verStatus = ref('pending')

async function loadVers() {
  verLoading.value = true
  try {
    vers.value = (await api.get('/platform/verifications', { params: { status: verStatus.value } })).data
    loaded.verify = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    verLoading.value = false
  }
}

async function reviewVer(row, action) {
  let reason = ''
  if (action === 'reject') {
    try {
      const r = await ElMessageBox.prompt(`驳回 ${row.username} 的实名申请，请填写原因（必填）：`, '驳回实名', {
        inputValidator: (v) => (v && v.trim() ? true : '请填写驳回原因'),
        confirmButtonText: '确认驳回',
        cancelButtonText: '取消',
      })
      reason = r.value
    } catch (e) {
      return
    }
  } else {
    try {
      await ElMessageBox.confirm(`通过 ${row.username} 的实名认证？通过后该作者可提交信号审核。`, '通过实名', {
        type: 'warning',
        confirmButtonText: '通过',
        cancelButtonText: '取消',
      })
    } catch (e) {
      return
    }
  }
  try {
    await api.post(`/platform/verifications/${row.id}/review`, { action, reason })
    ElMessage.success(action === 'approve' ? '已通过' : '已驳回')
    await loadVers()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

// ---------- 平台参数 ----------
const settings = ref([])
const setLoading = ref(false)
const editVal = reactive({})
const savingKey = ref('')

async function loadSettings() {
  setLoading.value = true
  try {
    settings.value = (await api.get('/platform/settings')).data
    for (const s of settings.value) {
      if (s.type === 'list') editVal[s.key] = (s.value || []).join(', ')
      else if (s.type === 'bool') editVal[s.key] = !!s.value
      else editVal[s.key] = Number(s.value)
    }
    loaded.settings = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    setLoading.value = false
  }
}

async function saveSetting(row) {
  let value
  if (row.type === 'bool') value = !!editVal[row.key]
  else if (row.type === 'number') value = Number(editVal[row.key])
  else {
    value = String(editVal[row.key] || '')
      .split(/[,，\n]/)
      .map((x) => x.trim())
      .filter(Boolean)
  }
  savingKey.value = row.key
  try {
    await api.put(`/platform/settings/${row.key}`, { value })
    ElMessage.success(`已保存 ${row.key}`)
    await loadSettings()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    savingKey.value = ''
  }
}

// ---------- 留痕 ----------
const acks = ref([])
const ackLoading = ref(false)
const ackTenant = ref('')
const ackUser = ref('')
const ackVersion = ref('')

async function loadAcks() {
  ackLoading.value = true
  try {
    const params = {}
    if (String(ackTenant.value).trim()) params.tenant_id = Number(ackTenant.value)
    if (String(ackUser.value).trim()) params.user_id = Number(ackUser.value)
    if (String(ackVersion.value).trim()) params.version = String(ackVersion.value).trim()
    acks.value = (await api.get('/platform/risk-disclosure-acks', { params })).data
    loaded.acks = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    ackLoading.value = false
  }
}

// ---------- 历史导入核验 ----------
const imports = ref([])
const impLoading = ref(false)
const impStatus = ref('pending')

async function loadImports() {
  impLoading.value = true
  try {
    imports.value = (await api.get('/platform/import-statements', { params: { status: impStatus.value } })).data
    loaded.imports = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    impLoading.value = false
  }
}

async function verifyImport(row, decision) {
  let reason = ''
  if (decision === 'rejected') {
    try {
      const r = await ElMessageBox.prompt(
        `驳回「${row.signal_name || `#${row.signal_source_id}`}」的历史导入（${row.file_name}），请填写理由（必填，作者可见）：`,
        '驳回导入',
        { inputValidator: (v) => (v && v.trim() ? true : '请填写驳回理由'), confirmButtonText: '确认驳回', cancelButtonText: '取消' },
      )
      reason = r.value
    } catch (e) {
      return
    }
  } else {
    try {
      await ElMessageBox.confirm(
        `核验通过「${row.signal_name || `#${row.signal_source_id}`}」的历史导入（${row.file_name}，${row.period_start} ~ ${row.period_end}）？通过后信号源亮「历史导入 · 已核验」徽章。`,
        '核验通过',
        { type: 'warning', confirmButtonText: '通过', cancelButtonText: '取消' },
      )
    } catch (e) {
      return
    }
  }
  try {
    await api.post(`/platform/import-statements/${row.id}/verify`, { decision, reject_reason: reason })
    ElMessage.success(decision === 'verified' ? '已核验通过' : '已驳回')
    await loadImports()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

function onTab(name) {
  if (name === 'reports' && !loaded.reports) loadReports()
  if (name === 'verify' && !loaded.verify) loadVers()
  if (name === 'settings' && !loaded.settings) loadSettings()
  if (name === 'acks' && !loaded.acks) loadAcks()
  if (name === 'imports' && !loaded.imports) loadImports()
}

onMounted(loadApps)
</script>

<style scoped>
.cell-col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.strong {
  font-weight: 600;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.chip-row {
  display: flex;
  gap: var(--sp-1);
  flex-wrap: wrap;
  margin-top: 2px;
}

.reject {
  margin-top: 4px;
  font-size: var(--fs-xs);
  line-height: 1.5;
  color: var(--danger);
}

.wrap-any {
  overflow-wrap: anywhere;
}

.act-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
}

.form-tip {
  margin-top: var(--sp-3);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}

.tab-tip {
  margin: 0 0 var(--sp-3);
}

.rev-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.rev-item {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
}

.rev-head {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-xs);
}

.rev-diff {
  margin: var(--sp-2) 0 0;
  padding-left: 18px;
  font-size: var(--fs-xs);
  line-height: 1.7;
  color: var(--text-2);
  overflow-wrap: anywhere;
}
</style>
