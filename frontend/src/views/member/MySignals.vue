<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">我的信号</h1>
        <p class="page-desc">
          自助上架你的交易策略：先建草稿 → 提交平台审核 → 通过后自动进信号源广场；可随时暂停/下架。
        </p>
      </div>
      <div class="page-actions">
        <el-button @click="$router.push('/member/signals')">
          <AppIcon name="signal" :size="15" /><span class="btn-label">去广场</span>
        </el-button>
        <el-button type="primary" @click="openCreate">
          <AppIcon name="plus" :size="15" /><span class="btn-label">新建信号</span>
        </el-button>
      </div>
    </div>

    <!-- 实名叫醒 -->
    <el-alert
      v-if="ver && ver.status !== 'verified'"
      :type="ver.status === 'rejected' ? 'error' : 'warning'"
      :closable="false"
      show-icon
      class="ver-banner"
    >
      <template #title>
        <span>
          提交审核前需完成实名认证 —— 当前状态：
          <b>{{ VER_LABEL[ver.status] || ver.status }}</b>
          <template v-if="ver.status === 'rejected' && ver.reject_reason">
            （未通过原因：{{ ver.reject_reason }}）
          </template>
        </span>
        <el-button size="small" type="primary" plain class="banner-btn" @click="$router.push('/member/verification')">
          去实名认证
        </el-button>
      </template>
    </el-alert>

    <SectionCard title="我提交的信号" :desc="`共 ${rows.length} 条`">
      <template #actions>
        <el-button size="small" :loading="loading" @click="load">
          <AppIcon name="refresh" :size="14" /><span class="btn-label">刷新</span>
        </el-button>
      </template>

      <div class="table-wrap">
        <el-table :data="rows" v-loading="loading" stripe size="small">
          <el-table-column label="信号" min-width="200">
            <template #default="{ row }">
              <div class="sig-cell">
                <div class="sig-name">{{ row.name }}</div>
                <div class="sig-code num">编号 {{ row.code }}</div>
                <div class="chip-row">
                  <span class="chip" :class="statusChip(row.status)">{{ STATUS_LABEL[row.status] || row.status }}</span>
                  <span class="chip" :class="reviewChip(row.review_status)">
                    {{ REVIEW_LABEL[row.review_status] || row.review_status }}
                  </span>
                  <span v-for="f in row.flags || []" :key="f" class="chip is-danger">{{ f }}</span>
                  <span v-if="row.history_source === 'imported_verified'" class="chip is-ok">历史导入 · 已核验</span>
                  <span v-else-if="row.history_source === 'imported_unverified'" class="chip is-warn">历史导入 · 待核验</span>
                </div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="绑定" min-width="160">
            <template #default="{ row }">
              <div class="bind-cell">
                <div>{{ row.broker ? row.broker.name : '未选择券商' }}</div>
                <div class="num muted">{{ row.master_account || '未填 master 账户' }}</div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="审核/提交" min-width="170">
            <template #default="{ row }">
              <div class="bind-cell">
                <div v-if="row.submitted_at" class="muted">提交 {{ fmtTime(row.submitted_at) }}</div>
                <div v-if="row.reviewed_at" class="muted">审核 {{ fmtTime(row.reviewed_at) }}</div>
                <div v-if="row.review_status === 'rejected' && row.reject_reason" class="reject">
                  退回原因：{{ row.reject_reason }}
                </div>
                <div v-if="!row.submitted_at && row.review_status !== 'rejected'" class="muted">尚未提交</div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="分成比例" width="96" align="right">
            <template #default="{ row }">
              <span class="num">{{ fmt(row.platform_share_pct) }}%</span>
            </template>
          </el-table-column>

          <el-table-column label="操作" min-width="250">
            <template #default="{ row }">
              <div class="act-row">
                <el-button
                  v-if="canEdit(row)"
                  size="small"
                  @click="openEdit(row)"
                >编辑</el-button>
                <el-button
                  v-if="canEdit(row)"
                  size="small"
                  type="primary"
                  @click="submitSignal(row)"
                >提交审核</el-button>
                <el-button
                  v-if="row.review_status === 'approved' && (row.status === 'raising' || row.status === 'running')"
                  size="small"
                  @click="setStatus(row, 'pause')"
                >暂停</el-button>
                <el-button
                  v-if="row.review_status === 'approved' && row.status === 'paused'"
                  size="small"
                  @click="setStatus(row, 'resume')"
                >恢复</el-button>
                <el-button
                  v-if="row.review_status === 'approved' && row.status !== 'offline'"
                  size="small"
                  type="danger"
                  plain
                  @click="setStatus(row, 'offline')"
                >下架</el-button>
                <el-button size="small" text @click="openReviews(row)">审核记录</el-button>
                <el-button size="small" text @click="openShares(row)">分成</el-button>
                <el-button size="small" text @click="openRevisions(row)">修订</el-button>
                <el-button size="small" text @click="openImports(row)">历史业绩</el-button>
              </div>
            </template>
          </el-table-column>

          <template #empty>
            <EmptyState
              v-if="!loading"
              title="还没有自己的信号"
              desc="点击右上角「新建信号」创建草稿；提交审核前需先完成实名认证，并在「接入实例」里开通券商 + master 账户。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <!-- 新建 / 编辑 草稿（分步向导） -->
    <el-dialog
      v-model="dlg"
      :title="form.id ? '编辑信号草稿' : '上架信号（分步向导）'"
      width="760px"
      top="4vh"
      :close-on-click-modal="false"
    >
      <el-steps :active="step" finish-status="success" align-center class="wiz-steps">
        <el-step title="基础与绑定" description="名称 / 券商 / master / 风险" />
        <el-step title="展示与文案" description="简介 / 详情 / 品种标签" />
        <el-step title="规则与确认" description="金额 / 合规承诺" />
      </el-steps>

      <el-form :model="form" label-position="top" class="sig-form">
        <!-- 步骤 1：基础与绑定 -->
        <div v-show="step === 0">
          <div class="grid2">
            <el-form-item label="信号名称" required>
              <el-input v-model="form.name" maxlength="80" placeholder="展示在广场的名称" />
            </el-form-item>
            <el-form-item label="策略类型">
              <el-input v-model="form.strategy_type" maxlength="40" placeholder="如 趋势 / 网格 / 套利" />
            </el-form-item>
          </div>

          <div class="grid2">
            <el-form-item label="所属券商">
              <el-select v-model="form.broker_id" clearable placeholder="选择券商" style="width: 100%">
                <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="master 账户">
              <el-input v-model="form.master_account" maxlength="64" placeholder="需先在接入实例中开通" />
            </el-form-item>
          </div>
          <p class="form-tip">
            券商与 master 账户需成对填写：必须在本租户「接入实例」里已开通、且全局未被其他信号占用；草稿阶段可先留空。
          </p>

          <el-form-item label="PAMM 分享链接">
            <el-input v-model="form.pamm_url" maxlength="500" placeholder="https://..." />
          </el-form-item>

          <div class="grid2">
            <el-form-item label="风险等级">
              <el-select v-model="form.risk_level" style="width: 100%">
                <el-option label="低风险" value="low" />
                <el-option label="中风险" value="medium" />
                <el-option label="高风险" value="high" />
              </el-select>
            </el-form-item>
            <el-form-item label="运行起始日">
              <el-date-picker
                v-model="form.start_date"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="YYYY-MM-DD"
                style="width: 100%"
              />
            </el-form-item>
          </div>
        </div>

        <!-- 步骤 2：展示与文案 -->
        <div v-show="step === 1">
          <el-form-item label="一句话简介" required>
            <el-input v-model="form.summary" maxlength="300" placeholder="广场卡片上的简介（提交审核前必填）" />
          </el-form-item>

          <div class="grid2">
            <el-form-item label="交易品种（逗号分隔）">
              <el-input v-model="form.symbolsText" maxlength="200" placeholder="XAUUSD, EURUSD" />
            </el-form-item>
            <el-form-item label="标签（逗号分隔，最多 10 个）">
              <el-input v-model="form.tagsText" maxlength="200" placeholder="稳健, 低回撤" />
            </el-form-item>
          </div>

          <el-form-item label="费用说明">
            <el-input v-model="form.fee_note" maxlength="300" placeholder="如 业绩费 20% / 高水位" />
          </el-form-item>

          <el-form-item label="详细介绍">
            <el-input v-model="form.description" type="textarea" :rows="4" maxlength="4000" />
          </el-form-item>

          <el-form-item label="公告">
            <el-input v-model="form.notice" type="textarea" :rows="2" maxlength="4000" />
          </el-form-item>
        </div>

        <!-- 步骤 3：规则与确认 -->
        <div v-show="step === 2">
          <div class="grid2">
            <el-form-item label="最低跟随金额（USDT）">
              <el-input v-model="form.min_follow_amount" placeholder="0" />
            </el-form-item>
            <el-form-item label="基准资金（USDT）">
              <el-input v-model="form.base_capital" placeholder="10000" />
            </el-form-item>
          </div>

          <div class="wiz-summary">
            <div class="sm-head">上架信息确认</div>
            <dl class="sm-list">
              <div><dt>信号名称</dt><dd>{{ form.name || '（未填）' }}</dd></div>
              <div>
                <dt>所属券商</dt>
                <dd>{{ brokerName(form.broker_id) || '（未绑定）' }}</dd>
              </div>
              <div><dt>master 账户</dt><dd class="num">{{ form.master_account || '（未填）' }}</dd></div>
              <div><dt>PAMM 链接</dt><dd class="sm-url">{{ form.pamm_url || '（未填）' }}</dd></div>
              <div><dt>策略类型</dt><dd>{{ form.strategy_type || '（未填）' }}</dd></div>
              <div><dt>风险等级</dt><dd>{{ RISK_LABEL[form.risk_level] || form.risk_level }}</dd></div>
              <div><dt>简介</dt><dd>{{ form.summary || '（未填）' }}</dd></div>
              <div>
                <dt>品种 / 标签</dt>
                <dd>{{ parseList(form.symbolsText).join('、') || '（空）' }} ／ {{ parseList(form.tagsText).join('、') || '（空）' }}</dd>
              </div>
              <div>
                <dt>最低跟随 / 基准资金</dt>
                <dd class="num">{{ form.min_follow_amount }} / {{ form.base_capital }} USDT</dd>
              </div>
            </dl>
          </div>

          <el-checkbox v-model="agreed" class="agree-box">
            我确认文案不含收益承诺、保本、稳赚等违规表述；理解分成比例由平台审核时设定、作者不可填；
            上架后须遵守平台规则，可随时暂停或下架。
          </el-checkbox>
          <p class="form-tip">
            保存后仍是草稿；在列表里点「提交审核」才会进入平台审核（需先完成实名认证）。审核通过后自动进入信号源广场。
          </p>
        </div>
      </el-form>

      <template #footer>
        <div class="wiz-foot">
          <el-button @click="dlg = false">取消</el-button>
          <div class="wiz-nav">
            <el-button v-if="step > 0" @click="prevStep">上一步</el-button>
            <el-button v-if="step < 2" type="primary" @click="nextStep">下一步</el-button>
            <el-button v-if="step === 2" type="primary" :loading="saving" @click="save">
              {{ form.id ? '保存修改' : '创建草稿' }}
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <!-- 审核记录 -->
    <el-dialog v-model="revDlg" :title="`审核记录 · ${curName}`" width="560px">
      <div v-loading="revLoading">
        <EmptyState v-if="!revLoading && !reviews.length" title="暂无审核记录" desc="提交审核后这里会显示平台的处理时间轴。" />
        <el-timeline v-else>
          <el-timeline-item
            v-for="r in reviews"
            :key="r.id"
            :timestamp="fmtTime(r.created_at)"
            :type="timelineType(r.action)"
          >
            <div class="tl-title">{{ REVIEW_ACTION[r.action] || r.action }}</div>
            <div v-if="r.reason" class="tl-reason">{{ r.reason }}</div>
          </el-timeline-item>
        </el-timeline>
      </div>
    </el-dialog>

    <!-- 分成汇总（脱敏） -->
    <el-dialog v-model="shareDlg" :title="`分成汇总 · ${curName}`" width="640px">
      <div v-loading="shareLoading">
        <template v-if="share">
          <div class="stat-grid share-stats">
            <StatTile label="客户利润" :value="fmt(share.totals.customer_profit)" />
            <StatTile label="平台服务费" :value="fmt(share.totals.platform_fee)" />
            <StatTile label="分成合计" :value="fmt(share.totals.share_amount)" tone="gold" />
            <StatTile label="已结算" :value="fmt(share.totals.settled_share)" />
            <StatTile label="未结算" :value="fmt(share.totals.accrued_share)" />
          </div>
          <p class="form-tip">
            分成比例 {{ fmt(share.platform_share_pct) }}% · 仅展示你名下信号的周期汇总，不含其他租户明细。
          </p>
          <div class="table-wrap">
            <el-table :data="share.periods" size="small" border>
              <el-table-column prop="period" label="周期" width="100" />
              <el-table-column label="客户利润" align="right">
                <template #default="{ row }"><span class="num">{{ fmt(row.customer_profit) }}</span></template>
              </el-table-column>
              <el-table-column label="分成金额" align="right">
                <template #default="{ row }"><span class="num">{{ fmt(row.share_amount) }}</span></template>
              </el-table-column>
              <el-table-column label="状态" width="110">
                <template #default="{ row }">
                  <span class="chip" :class="row.status === 'settled' ? 'is-ok' : 'is-warn'">
                    {{ row.status === 'settled' ? '已结算' : '未结算' }}
                  </span>
                </template>
              </el-table-column>
              <template #empty>
                <span class="muted">还没有分成记录（信号上架且有客户跟单后才会有）</span>
              </template>
            </el-table>
          </div>
        </template>
      </div>
    </el-dialog>

    <!-- 历史业绩导入 -->
    <el-dialog v-model="impDlg" :title="`历史业绩导入 · ${curName}`" width="720px">
      <el-alert type="info" :closable="false" show-icon class="imp-tip">
        <template #title>
          <span>
            上传券商历史对账单 CSV（表头需含 <code>period,net_profit</code>，可选 <code>deposit,withdrawal</code>；≤2MB）。
            系统自动做 SHA256 留证、与平台已有流水的重叠月交叉比对与异常检测；上传后进入
            <b>待核验</b>，平台核验通过后广场亮「历史导入 · 已核验」徽章并可豁免新秀榜周期/天数门槛。
            导入业绩<b>仅用于展示，不参与分成计算</b>。
          </span>
        </template>
      </el-alert>

      <div class="imp-upload">
        <el-upload
          :auto-upload="false"
          :limit="1"
          :on-change="onFileChange"
          :on-remove="() => (impFile = null)"
          accept=".csv,text/csv"
        >
          <el-button><AppIcon name="plus" :size="14" /><span class="btn-label">选择 CSV 文件</span></el-button>
        </el-upload>
        <el-button type="primary" :disabled="!impFile" :loading="impUploading" @click="doUpload">上传</el-button>
      </div>

      <div class="table-wrap" v-loading="impLoading">
        <el-table :data="impRows" size="small" border>
          <el-table-column prop="file_name" label="文件" min-width="140" show-overflow-tooltip />
          <el-table-column label="周期" width="150">
            <template #default="{ row }"><span class="num">{{ row.period_start }} ~ {{ row.period_end }}</span></template>
          </el-table-column>
          <el-table-column label="月数" width="70" align="right">
            <template #default="{ row }"><span class="num">{{ row.month_count }}</span></template>
          </el-table-column>
          <el-table-column label="累计净利" width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.total_profit) }}</span></template>
          </el-table-column>
          <el-table-column label="状态" width="96">
            <template #default="{ row }">
              <span class="chip" :class="row.status === 'verified' ? 'is-ok' : row.status === 'rejected' ? 'is-danger' : 'is-warn'">
                {{ IMPORT_STATUS[row.status] || row.status }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="防伪检测" min-width="200">
            <template #default="{ row }">
              <div class="chip-row">
                <span v-for="(a, i) in row.anomalies || []" :key="i" class="chip" :class="anomalyClass(a)">
                  {{ anomalyLabel(a) }}
                </span>
                <span v-if="!(row.anomalies || []).length" class="muted">—</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="时间" width="150">
            <template #default="{ row }">
              <div class="bind-cell">
                <div class="muted">上传 {{ fmtTime(row.created_at) }}</div>
                <div v-if="row.verified_at" class="muted">核验 {{ fmtTime(row.verified_at) }}</div>
                <div v-if="row.status === 'rejected' && row.reject_reason" class="reject">{{ row.reject_reason }}</div>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState v-if="!impLoading" title="还没有导入记录" desc="上传券商月度对账单 CSV，核验后可在广场展示历史业绩徽章。" />
          </template>
        </el-table>
      </div>
    </el-dialog>

    <!-- 修订历史 -->
    <el-dialog v-model="vdDlg" :title="`修订历史 · ${curName}`" width="640px">
      <div v-loading="vdLoading">
        <EmptyState v-if="!vdLoading && !revisions.length" title="暂无修订" desc="草稿保存修改后会记录字段变更。" />
        <div v-else class="rev-list">
          <div v-for="r in revisions" :key="r.id" class="rev-item">
            <div class="rev-head">
              <span class="chip">v{{ r.version }}</span>
              <span class="muted">{{ fmtTime(r.created_at) }}</span>
            </div>
            <div class="rev-fields">
              <span v-for="f in r.changed_fields" :key="f" class="chip">{{ FIELD_LABEL[f] || f }}</span>
            </div>
            <ul class="rev-diff">
              <li v-for="(d, k) in r.diff" :key="k">
                <b>{{ FIELD_LABEL[k] || k }}</b>：
                <span class="old">{{ showDiffVal(d.old) }}</span>
                →
                <span class="new">{{ showDiffVal(d.new) }}</span>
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
import { fmt, fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const STATUS_LABEL = { draft: '草稿', raising: '募集中', running: '运行中', paused: '已暂停', offline: '已下线' }
const REVIEW_LABEL = { none: '未提交', pending: '待审核', approved: '已通过', rejected: '已退回' }
const VER_LABEL = { none: '未提交', pending: '审核中', verified: '已认证', rejected: '已驳回' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }
const AMOUNT_RE = /^\d+(\.\d{1,8})?$/
const REVIEW_ACTION = {
  submit: '提交审核',
  approve: '平台通过',
  reject: '平台退回修改',
  pause: '暂停',
  resume: '恢复',
  offline: '下架',
  restore: '平台恢复上架',
}
const FIELD_LABEL = {
  name: '名称',
  broker_id: '券商',
  master_account: 'master 账户',
  pamm_url: 'PAMM 链接',
  logo_url: 'Logo',
  strategy_type: '策略类型',
  symbols: '交易品种',
  risk_level: '风险等级',
  start_date: '起始日',
  min_follow_amount: '最低跟随',
  fee_note: '费用说明',
  summary: '简介',
  description: '详细介绍',
  notice: '公告',
  tags: '标签',
  base_capital: '基准资金',
}

const rows = ref([])
const brokers = ref([])
const ver = ref(null)
const loading = ref(true)
const saving = ref(false)

const dlg = ref(false)
const step = ref(0)
const agreed = ref(false)
const emptyForm = () => ({
  id: null,
  name: '',
  broker_id: null,
  master_account: '',
  pamm_url: '',
  logo_url: '',
  strategy_type: '',
  symbolsText: '',
  risk_level: 'medium',
  start_date: '',
  min_follow_amount: '0',
  base_capital: '10000',
  fee_note: '',
  summary: '',
  description: '',
  notice: '',
  tagsText: '',
  version: 1,
})
const form = reactive(emptyForm())

function statusChip(st) {
  return { draft: 'is-info', raising: 'is-warn', running: 'is-ok', paused: 'is-info', offline: 'is-danger' }[st] || ''
}
function reviewChip(rs) {
  return { none: '', pending: 'is-warn', approved: 'is-ok', rejected: 'is-danger' }[rs] || ''
}
function timelineType(a) {
  return { approve: 'success', reject: 'danger', offline: 'danger', restore: 'success', pause: 'warning' }[a] || 'primary'
}

function canEdit(row) {
  return row.status === 'draft' && row.review_status !== 'pending'
}

function parseList(text) {
  return String(text || '')
    .split(/[,，\n]/)
    .map((x) => x.trim())
    .filter(Boolean)
}

function payload() {
  return {
    name: form.name.trim(),
    broker_id: form.broker_id || null,
    master_account: (form.master_account || '').trim(),
    pamm_url: (form.pamm_url || '').trim(),
    logo_url: (form.logo_url || '').trim(),
    strategy_type: (form.strategy_type || '').trim(),
    symbols: parseList(form.symbolsText),
    risk_level: form.risk_level,
    start_date: (form.start_date || '').trim(),
    min_follow_amount: String(form.min_follow_amount || '0').trim() || '0',
    fee_note: (form.fee_note || '').trim(),
    summary: (form.summary || '').trim(),
    description: (form.description || '').trim(),
    notice: (form.notice || '').trim(),
    tags: parseList(form.tagsText),
    base_capital: String(form.base_capital || '10000').trim() || '10000',
  }
}

function openCreate() {
  Object.assign(form, emptyForm())
  step.value = 0
  agreed.value = false
  dlg.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    name: row.name || '',
    broker_id: row.broker_id ?? null,
    master_account: row.master_account || '',
    pamm_url: row.pamm_url || '',
    logo_url: row.logo_url || '',
    strategy_type: row.strategy_type || '',
    symbolsText: (row.symbols || []).join(', '),
    risk_level: row.risk_level || 'medium',
    start_date: row.start_date || '',
    min_follow_amount: row.min_follow_amount ?? '0',
    base_capital: row.base_capital ?? '10000',
    fee_note: row.fee_note || '',
    summary: row.summary || '',
    description: row.description || '',
    notice: row.notice || '',
    tagsText: (row.tags || []).join(', '),
    version: row.version || 1,
  })
  step.value = 0
  agreed.value = false
  dlg.value = true
}

function brokerName(id) {
  if (!id) return ''
  return brokers.value.find((b) => b.id === id)?.name || ''
}

/** 分步校验：返回 false 时停在当前步（save 时用到未通过的步号）。 */
function validateStep(i) {
  if (i === 0) {
    if (!form.name.trim()) {
      ElMessage.warning('请填写信号名称')
      return false
    }
    const url = (form.pamm_url || '').trim()
    if (url && !/^https?:\/\//i.test(url)) {
      ElMessage.warning('PAMM 链接必须以 http:// 或 https:// 开头')
      return false
    }
    const hasBroker = !!form.broker_id
    const hasMaster = !!(form.master_account || '').trim()
    if (hasBroker !== hasMaster) {
      ElMessage.warning('所属券商与 master 账户需成对填写（或都留空，草稿阶段可稍后补）')
      return false
    }
  }
  if (i === 1) {
    if (!form.summary.trim()) {
      ElMessage.warning('请填写一句话简介（广场卡片展示，提交审核前必填）')
      return false
    }
  }
  if (i === 2) {
    if (!AMOUNT_RE.test(String(form.min_follow_amount ?? '').trim())) {
      ElMessage.warning('最低跟随金额需为非负数字，最多 8 位小数')
      return false
    }
    if (!AMOUNT_RE.test(String(form.base_capital ?? '').trim())) {
      ElMessage.warning('基准资金需为非负数字，最多 8 位小数')
      return false
    }
    if (!agreed.value) {
      ElMessage.warning('请先勾选合规承诺（无收益承诺 / 分成由平台定 / 可暂停下架）')
      return false
    }
  }
  return true
}

function nextStep() {
  if (!validateStep(step.value)) return
  step.value += 1
}

function prevStep() {
  if (step.value > 0) step.value -= 1
}

async function load() {
  loading.value = true
  try {
    const [s, b, v] = await Promise.all([
      api.get('/my/signals'),
      api.get('/catalog/brokers'),
      api.get('/my/verification'),
    ])
    rows.value = s.data
    brokers.value = b.data
    ver.value = v.data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function save() {
  // 全量校验（用户可能来回改过前面的步骤）：失败就跳回第一个有问题的步骤
  for (let i = 0; i <= 2; i += 1) {
    if (!validateStep(i)) {
      step.value = i
      return
    }
  }
  const p = payload()
  saving.value = true
  try {
    if (form.id) await api.patch(`/my/signals/${form.id}`, p)
    else await api.post('/my/signals', p)
    ElMessage.success(form.id ? '已保存（生成修订记录）' : '草稿已创建')
    dlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function submitSignal(row) {
  try {
    await ElMessageBox.confirm(
      `提交后进入平台审核，审核期间不能编辑。确认提交「${row.name}」？`,
      '提交审核',
      { type: 'warning', confirmButtonText: '提交', cancelButtonText: '取消' },
    )
  } catch (e) {
    return
  }
  try {
    await api.post(`/my/signals/${row.id}/submit`)
    ElMessage.success('已提交，等待平台审核')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function setStatus(row, action) {
  const label = { pause: '暂停', resume: '恢复', offline: '下架' }[action]
  if (action === 'offline') {
    try {
      await ElMessageBox.confirm(
        `下架后信号不再出现在广场，且不能自行恢复（需重新提交审核）。确认下架「${row.name}」？`,
        '下架信号',
        { type: 'warning', confirmButtonText: '下架', cancelButtonText: '取消' },
      )
    } catch (e) {
      return
    }
  }
  try {
    await api.post(`/my/signals/${row.id}/status`, { action })
    ElMessage.success(`已${label}`)
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

// 审核记录
const revDlg = ref(false)
const revLoading = ref(false)
const reviews = ref([])
const curName = ref('')
const curId = ref(null)

async function openReviews(row) {
  curName.value = row.name
  curId.value = row.id
  revDlg.value = true
  revLoading.value = true
  reviews.value = []
  try {
    reviews.value = (await api.get(`/my/signals/${row.id}/reviews`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    revLoading.value = false
  }
}

// 分成汇总
const shareDlg = ref(false)
const shareLoading = ref(false)
const share = ref(null)

async function openShares(row) {
  curName.value = row.name
  shareDlg.value = true
  shareLoading.value = true
  share.value = null
  try {
    share.value = (await api.get(`/my/signals/${row.id}/shares`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    shareLoading.value = false
  }
}

// 修订历史
const vdDlg = ref(false)
const vdLoading = ref(false)
const revisions = ref([])

async function openRevisions(row) {
  curName.value = row.name
  vdDlg.value = true
  vdLoading.value = true
  revisions.value = []
  try {
    revisions.value = (await api.get(`/my/signals/${row.id}/revisions`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    vdLoading.value = false
  }
}

// 历史业绩导入
const IMPORT_STATUS = { pending: '待核验', verified: '已核验', rejected: '已驳回' }
const ANOMALY_LABELS = {
  single_period_return_above_15: '单月收益异常（>15%）',
  month_gaps: '月份断档',
  withdrawal_present: '含出金记录',
  cross_check_ok: '与平台流水一致',
  cross_check_no_overlap: '无重叠月（未交叉比对）',
  cross_check_skipped: '未绑券商（跳过比对）',
}
function anomalyLabel(a) {
  if (a.startsWith('cross_check_mismatch')) return '与平台流水不符'
  return ANOMALY_LABELS[a] || a
}
function anomalyClass(a) {
  if (a.startsWith('cross_check_mismatch')) return 'is-danger'
  if (a === 'cross_check_ok') return 'is-ok'
  return 'is-warn'
}

const impDlg = ref(false)
const impLoading = ref(false)
const impUploading = ref(false)
const impRows = ref([])
const impFile = ref(null)

function openImports(row) {
  curName.value = row.name
  curId.value = row.id
  impFile.value = null
  impDlg.value = true
  loadImports()
}

async function loadImports() {
  impLoading.value = true
  try {
    impRows.value = (await api.get(`/my/signals/${curId.value}/import-statements`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    impLoading.value = false
  }
}

function onFileChange(file) {
  impFile.value = file
}

async function doUpload() {
  if (!impFile.value) return
  const fd = new FormData()
  fd.append('file', impFile.value.raw)
  impUploading.value = true
  try {
    await api.post(`/my/signals/${curId.value}/import-statements`, fd)
    ElMessage.success('已上传，等待平台核验')
    impFile.value = null
    await loadImports()
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    impUploading.value = false
  }
}

function showDiffVal(v) {
  if (v === null || v === undefined || v === '') return '（空）'
  if (Array.isArray(v)) return v.length ? v.join(', ') : '（空）'
  return String(v)
}

onMounted(load)
</script>

<style scoped>
.ver-banner {
  margin-bottom: var(--sp-3);
}

.imp-tip {
  margin-bottom: var(--sp-3);
}

.imp-upload {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  margin-bottom: var(--sp-3);
}

.banner-btn {
  margin-left: var(--sp-2);
}

.sig-cell,
.bind-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.sig-name {
  font-weight: 600;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.sig-code {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.chip-row {
  display: flex;
  gap: var(--sp-1);
  flex-wrap: wrap;
  margin-top: 2px;
}

.reject {
  font-size: var(--fs-xs);
  line-height: 1.5;
  color: var(--danger);
  overflow-wrap: anywhere;
}

.act-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.grid2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 var(--sp-3);
}

.form-tip {
  margin-top: var(--sp-2);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}

.tl-title {
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-1);
}

.tl-reason {
  margin-top: 2px;
  font-size: var(--fs-xs);
  line-height: 1.5;
  color: var(--text-2);
  overflow-wrap: anywhere;
}

.share-stats {
  margin-bottom: var(--sp-2);
}

.rev-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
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

.rev-fields {
  display: flex;
  gap: var(--sp-1);
  flex-wrap: wrap;
  margin-top: var(--sp-1);
}

.rev-diff {
  margin: var(--sp-2) 0 0;
  padding-left: 18px;
  font-size: var(--fs-xs);
  line-height: 1.7;
  color: var(--text-2);
  overflow-wrap: anywhere;
}

.rev-diff .old {
  color: var(--text-3);
  text-decoration: line-through;
}

.rev-diff .new {
  color: var(--brand-700, var(--brand-600));
  font-weight: 600;
}

.wiz-steps {
  margin-bottom: var(--sp-4);
}

.wiz-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.wiz-nav {
  display: flex;
  gap: var(--sp-2);
}

.wiz-summary {
  padding: 12px 14px;
  margin-bottom: var(--sp-3);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
}

.sm-head {
  margin-bottom: var(--sp-2);
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-1);
}

.sm-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px var(--sp-3);
  margin: 0;
}

.sm-list > div {
  min-width: 0;
}

.sm-list dt {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.sm-list dd {
  margin: 0;
  font-size: var(--fs-sm);
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.sm-url {
  word-break: break-all;
}

.agree-box {
  display: flex;
  align-items: flex-start;
  line-height: 1.6;
  white-space: normal;
}

.agree-box :deep(.el-checkbox__label) {
  white-space: normal;
  line-height: 1.6;
}

@media (max-width: 768px) {
  .grid2 {
    grid-template-columns: minmax(0, 1fr);
  }

  .sm-list {
    grid-template-columns: minmax(0, 1fr);
  }

  .wiz-foot {
    flex-wrap: wrap;
  }
}
</style>
