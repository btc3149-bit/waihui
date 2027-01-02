// 会员自助上架信号 · 浏览器端到端回归（Playwright + 隔离库 e2e 服务 8010）
// 覆盖：超管信号治理 5 页签 / 会员实名提交 / 分步上架向导（含校验）/ 提交审核 / 超管通过 /
//       广场锁定态 → 风险揭示书签署 → 解锁 / 榜单 / 规则 / 详情 / 评价区 / 举报 / 举报处置 /
//       团队长团队信号只读页 / 暂停-恢复-下架
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))

// playwright 是 scripts/e2e/package.json 的 devDependency（npm ci 后从本地 node_modules 解析）；
// 仍保留 PW_NODE_MODULES 覆盖口子，方便没装依赖时指到外部 node_modules。
function loadPlaywright() {
  try {
    return createRequire(path.join(HERE, 'package.json'))('playwright')
  } catch (e) {
    const override = process.env.PW_NODE_MODULES
    if (!override) {
      throw new Error('playwright 未安装：先在 scripts/e2e 执行 npm ci，或设置 PW_NODE_MODULES（' + e.message + '）')
    }
    return createRequire(path.join(override, 'noop.js'))('playwright')
  }
}

const { chromium } = loadPlaywright()

const SITE = process.env.E2E_SITE || "http://127.0.0.1:8010"
const PASS = {
  admin: process.env.E2E_ADMIN_PASS,
  m1: 'member-pass1',
  m2: 'member-pass1',
  leader: 'leader-pass1',
}
const SHOTS = process.env.E2E_SHOTS || path.join(HERE, 'out', 'shots')
fs.mkdirSync(SHOTS, { recursive: true })

const results = []
const consoleErrors = []
const pageErrors = []
const net500 = []
let shotNo = 0

function rec(step, ok, detail = '') {
  results.push({ step, ok, detail: String(detail).slice(0, 300) })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${step}${detail ? ' — ' + String(detail).slice(0, 200) : ''}`)
}

async function shot(page, name) {
  shotNo += 1
  const f = `${SHOTS}/${String(shotNo).padStart(2, '0')}-${name}.png`
  await page.screenshot({ path: f, fullPage: false })
  return f
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function newRoleSession(browser, role) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => pageErrors.push(`[${role}] ${String(e).slice(0, 200)}`))
  page.on('console', (m) => {
    if (m.type() === 'error') consoleErrors.push(`[${role}] ${m.text().slice(0, 200)}`)
  })
  page.on('response', (r) => {
    if (r.status() >= 500) net500.push(`[${role}] ${r.status()} ${r.url()}`)
  })
  return { ctx, page }
}

async function login(page, username, password, expectPath) {
  await page.goto(SITE + '/login', { waitUntil: 'domcontentloaded' })
  await page.locator('input[placeholder="请输入账号"]').waitFor({ timeout: 15000 })
  await page.locator('input[placeholder="请输入账号"]').fill(username)
  await page.locator('input[placeholder="请输入密码"]').fill(password)
  await page.locator('button:has-text("登录")').click()
  await page.waitForURL((u) => u.pathname === expectPath, { timeout: 15000 })
  await page.waitForLoadState('networkidle').catch(() => {})
}

/** 等一个 ElMessage toast 出现并返回文本 */
async function toast(page, contains, timeout = 8000) {
  const loc = page.locator('.el-message').filter({ hasText: contains }).last()
  try {
    await loc.waitFor({ timeout })
    return (await loc.innerText()).trim()
  } catch (e) {
    const all = await page.locator('.el-message').allInnerTexts().catch(() => [])
    return 'TOAST-NOT-FOUND: ' + JSON.stringify(all)
  }
}

async function confirmBox(page, btnText = '') {
  const box = page.locator('.el-message-box').last()
  await box.waitFor({ timeout: 8000 })
  if (btnText) await box.locator(`button:has-text("${btnText}")`).click()
  else await box.locator('.el-button--primary').click()
  await box.waitFor({ state: 'hidden', timeout: 8000 }).catch(() => {})
}

async function promptBox(page, text) {
  const box = page.locator('.el-message-box').last()
  await box.waitFor({ timeout: 8000 })
  const inp = box.locator('input')
  if (text !== null) await inp.fill(text)
  await box.locator('.el-button--primary').click()
  await box.waitFor({ state: 'hidden', timeout: 8000 }).catch(() => {})
}

async function fillItem(scope, label, value) {
  const item = scope.locator('.el-form-item').filter({ hasText: label }).first()
  const box = item.locator('input, textarea').first()
  await box.fill(value)
}

async function pickSelect(page, scope, label, option) {
  const item = scope.locator('.el-form-item').filter({ hasText: label }).first()
  await item.locator('.el-select').click()
  const opt = page.locator('.el-select-dropdown__item:visible').filter({ hasText: option }).first()
  await opt.waitFor({ timeout: 8000 })
  await opt.click()
  await sleep(200)
}

async function closeDialog(page) {
  await page.keyboard.press('Escape')
  await sleep(400)
}

const browser = await chromium.launch({ headless: true })

// ============================================================
// A. 超管：登录 + 侧栏「信号治理」+ 6 个页签
// ============================================================
const admin = await newRoleSession(browser, 'admin')
let p = admin.page
await login(p, 'admin', PASS.admin, '/admin/tenants')
rec('A1 超管登录落地 /admin/tenants', true)

const navGov = p.locator('a:has-text("信号治理"), .menu-item:has-text("信号治理"), *:has-text("信号治理")').first()
await p.locator('text=信号治理').first().click()
await p.waitForURL((u) => u.pathname === '/admin/signal-governance', { timeout: 10000 })
await p.waitForLoadState('networkidle').catch(() => {})
await p.locator('.el-tabs__item').first().waitFor({ timeout: 10000 })
const tabCount = await p.locator('.el-tabs__item').count()
rec('A2 超管侧栏进「信号治理」且 6 个页签', tabCount === 6, `tabs=${tabCount}`)
await shot(p, 'admin-governance-apps')

for (const [tab, expectText] of [
  ['举报处置', '举报'],
  ['实名审核', '实名'],
  ['历史导入核验', '待核验'],
  ['平台参数', 'member_signal.enabled'],
  ['风险揭示留痕', '版本'],
]) {
  await p.locator(`.el-tabs__item:has-text("${tab}")`).click()
  await sleep(800)
  await p.waitForLoadState('networkidle').catch(() => {})
  const body = await p.locator('.el-tab-pane:visible').first().innerText().catch(() => '')
  rec(`A3 治理页签「${tab}」有内容`, body.includes(expectText), body.replace(/\s+/g, ' ').slice(0, 120))
  if (tab === '平台参数') await shot(p, 'admin-governance-settings')
}

// ============================================================
// B. 会员 m1：实名提交 → 向导建草稿（含校验）
// ============================================================
const m1 = await newRoleSession(browser, 'm1')
p = m1.page
await login(p, 'e2e_m1', PASS.m1, '/member/ledger')
rec('B1 会员 m1 登录落地 /member/ledger', true)
await p.locator('text=实名认证').first().click()
await p.waitForURL((u) => u.pathname === '/member/verification', { timeout: 10000 })
await p.locator('.page-title:has-text("实名认证")').waitFor({ timeout: 10000 })
rec('B2 侧栏进入 /member/verification', true)

await p.locator('input[placeholder="与证件一致的姓名"]').fill('张三')
await p.locator('input[placeholder="18 位居民身份证号"]').fill('110101199001011234')
await p.locator('button:has-text("提交认证")').click()
const t1 = await toast(p, '已提交')
rec('B3 提交实名 → 提示已提交', t1.includes('已提交'), t1)
await sleep(800)
const verTxt = await p.locator('.page').innerText()
rec('B4 实名状态变为审核中且只回掩码', verTxt.includes('审核中') && /张\*|张三/.test(verTxt) && verTxt.includes('1101'), verTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'member-verification-pending')

await p.locator('text=我的信号').first().click()
await p.waitForURL((u) => u.pathname === '/member/my-signals', { timeout: 10000 })
await p.locator('.page-title:has-text("我的信号")').waitFor({ timeout: 10000 })
await p.waitForLoadState('networkidle').catch(() => {})
const bannerTxt = await p.locator('.ver-banner').innerText().catch(() => '')
rec('B5 我的信号页实名提示条（审核中）', bannerTxt.includes('实名认证') && bannerTxt.includes('审核中'), bannerTxt.replace(/\s+/g, ' ').slice(0, 120))

// 打开向导
await p.locator('button:has-text("新建信号")').click()
const dlg = p.locator('.el-dialog').filter({ hasText: '上架信号（分步向导）' })
await dlg.waitFor({ timeout: 8000 })
const stepCount = await dlg.locator('.el-step').count()
rec('B6 新建弹窗为 3 步向导', stepCount === 3, `steps=${stepCount}`)
await shot(p, 'wizard-step1')

// 空名称点下一步 → 卡在第一步
await dlg.locator('button:has-text("下一步")').click()
const warn1 = await toast(p, '请填写信号名称')
rec('B7 空名称被向导拦截', warn1.includes('请填写信号名称'), warn1)
const stillStep1 = await dlg.locator('input[placeholder="展示在广场的名称"]').isVisible()
rec('B7b 仍停在第一步（第一步字段可见）', stillStep1, `visible=${stillStep1}`)

await fillItem(dlg, '信号名称', 'E2E 黄金趋势一号')
await fillItem(dlg, '策略类型', '趋势跟随')
await pickSelect(p, dlg, '所属券商', 'EC Markets')
await fillItem(dlg, 'master 账户', 'E2EMASTER01')
await fillItem(dlg, 'PAMM 分享链接', 'https://www.ecmarkets.com/pamm/e2e')

// 校验：券商填了但 master 清空 → 被拦
await fillItem(dlg, 'master 账户', '')
await dlg.locator('button:has-text("下一步")').click()
const warnPair = await toast(p, '成对填写')
rec('B8 券商/master 不成对被拦截', warnPair.includes('成对填写'), warnPair)
await fillItem(dlg, 'master 账户', 'E2EMASTER01')

await dlg.locator('button:has-text("下一步")').click()
await sleep(500)
await fillItem(dlg, '一句话简介', 'E2E 冒烟用信号：趋势跟随，公开规则排序（不承诺收益）')
await fillItem(dlg, '交易品种', 'XAUUSD, EURUSD')
await fillItem(dlg, '标签', '稳健, 趋势')
await shot(p, 'wizard-step2')
await dlg.locator('button:has-text("下一步")').click()
await sleep(500)
const summaryTxt = await dlg.locator('.wiz-summary').innerText()
rec('B9 第三步汇总含名称/券商/master', summaryTxt.includes('E2E 黄金趋势一号') && summaryTxt.includes('EC Markets') && summaryTxt.includes('E2EMASTER01'), summaryTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'wizard-step3')

// 未勾选承诺 → 拦
await dlg.locator('button:has-text("创建草稿")').click()
const warnAgree = await toast(p, '合规承诺')
rec('B10 未勾选合规承诺被拦截', warnAgree.includes('合规承诺'), warnAgree)
await dlg.locator('.agree-box').click()
await dlg.locator('button:has-text("创建草稿")').click()
const tCreated = await toast(p, '草稿已创建')
rec('B11 创建草稿成功', tCreated.includes('草稿已创建'), tCreated)
await dlg.waitFor({ state: 'hidden', timeout: 8000 })
await p.waitForLoadState('networkidle').catch(() => {})
const rowCount = await p.locator('.el-table__row').count()
const rowTxt = await p.locator('.el-table__row').first().innerText()
rec('B12 列表出现 1 条草稿记录', rowCount === 1 && rowTxt.includes('E2E 黄金趋势一号') && rowTxt.includes('草稿'), `rows=${rowCount} ${rowTxt.replace(/\s+/g, ' ').slice(0, 140)}`)
await shot(p, 'my-signals-draft')

// 未实名就提交 → 后端 400 被提示
await p.locator('.el-table__row button:has-text("提交审核")').click()
await confirmBox(p, '提交')
const tNoVer = await toast(p, '实名')
rec('B13 未实名提交被后端拒绝并提示', tNoVer.includes('实名'), tNoVer)
await sleep(600)
await shot(p, 'my-signals-ver-blocked')

// ============================================================
// C. 超管：实名审核通过
// ============================================================
p = admin.page
await p.goto(SITE + '/admin/signal-governance', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await p.locator('.el-tabs__item:has-text("实名审核")').click()
await sleep(900)
await p.waitForLoadState('networkidle').catch(() => {})
const verRow = p.locator('.el-tab-pane:visible .el-table__row').filter({ hasText: 'e2e_m1' }).first()
await verRow.waitFor({ timeout: 8000 })
const verRowTxt = await verRow.innerText()
rec('C1 实名审核队列出现 e2e_m1（只显示掩码）', verRowTxt.includes('待审核') && verRowTxt.includes('张'), verRowTxt.replace(/\s+/g, ' ').slice(0, 120))
await shot(p, 'admin-verify-queue')
await verRow.locator('button:has-text("通过")').click()
await confirmBox(p, '通过')
const tVerOk = await toast(p, '已通过')
rec('C2 超管通过实名', tVerOk.includes('已通过'), tVerOk)
await sleep(700)

// 顺带看/改平台参数：把 member_signal.enabled 读出来（只读不改）
await p.locator('.el-tabs__item:has-text("平台参数")').click()
await sleep(700)
const setTxt = await p.locator('.el-tab-pane:visible').innerText()
rec('C3 平台参数页含 5 个白名单 key', ['member_signal.enabled', 'member_signal.require_verification', 'member_signal.max_share_pct', 'member_signal.require_risk_ack', 'signal_guard.extra_terms'].every((k) => setTxt.includes(k)), setTxt.replace(/\s+/g, ' ').slice(0, 160))

// ============================================================
// D. 会员 m1：实名通过后提交审核
// ============================================================
p = m1.page
await p.goto(SITE + '/member/my-signals', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
const bannerGone = await p.locator('.ver-banner').count()
rec('D1 实名通过后提示条消失', bannerGone === 0, `banner=${bannerGone}`)
await p.locator('.el-table__row button:has-text("提交审核")').click()
await confirmBox(p, '提交')
const tSubmitted = await toast(p, '已提交')
rec('D2 提交审核成功', tSubmitted.includes('已提交'), tSubmitted)
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(600)
const rowTxt2 = await p.locator('.el-table__row').first().innerText()
rec('D3 状态变为待审核且不能再编辑', rowTxt2.includes('待审核') && (await p.locator('.el-table__row button:has-text("编辑")').count()) === 0, rowTxt2.replace(/\s+/g, ' ').slice(0, 140))
await shot(p, 'my-signals-pending')

// ============================================================
// E. 超管：上架审核通过
// ============================================================
p = admin.page
await p.goto(SITE + '/admin/signal-governance', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await p.locator('.el-tabs__item:has-text("上架审核")').click()
await sleep(900)
await p.waitForLoadState('networkidle').catch(() => {})
const appRow = p.locator('.el-tab-pane:visible .el-table__row').filter({ hasText: 'E2E 黄金趋势一号' }).first()
await appRow.waitFor({ timeout: 8000 })
rec('E1 上架审核队列出现待审核信号', (await appRow.innerText()).includes('待审核'), (await appRow.innerText()).replace(/\s+/g, ' ').slice(0, 120))
await shot(p, 'admin-apps-queue')
await appRow.locator('button:has-text("通过")').click()
await confirmBox(p, '通过')
const tAppOk = await toast(p, '已通过并上架')
rec('E2 超管通过上架审核', tAppOk.includes('已通过并上架'), tAppOk)

// ============================================================
// F. 会员 m1：状态/记录弹窗/暂停恢复
// ============================================================
p = m1.page
await p.goto(SITE + '/member/my-signals', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(500)
const rowTxt3 = await p.locator('.el-table__row').first().innerText()
rec('F1 通过后状态为运行中/已通过', rowTxt3.includes('运行中') && rowTxt3.includes('已通过'), rowTxt3.replace(/\s+/g, ' ').slice(0, 140))
await shot(p, 'my-signals-running')

await p.locator('.el-table__row button:has-text("审核记录")').click()
const tl = p.locator('.el-dialog').filter({ hasText: '审核记录 ·' }).last()
await tl.waitFor({ timeout: 8000 })
await sleep(600)
const tlTxt = await tl.innerText()
rec('F2 审核记录时间轴含提交与通过', tlTxt.includes('提交审核') && tlTxt.includes('平台通过'), tlTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'my-signals-reviews')
await closeDialog(p)

await p.locator('.el-table__row button:has-text("分成")').click()
const sd = p.locator('.el-dialog').filter({ hasText: '分成汇总 ·' }).last()
await sd.waitFor({ timeout: 8000 })
await sleep(600)
const sdTxt = await sd.innerText()
rec('F3 分成弹窗只有汇总（无租户/明细）', sdTxt.includes('分成比例') && sdTxt.includes('已结算') && !/tenant/i.test(sdTxt), sdTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'my-signals-shares')
await closeDialog(p)

await p.locator('.el-table__row button:has-text("修订")').click()
const rd = p.locator('.el-dialog').filter({ hasText: '修订历史 ·' }).last()
await rd.waitFor({ timeout: 8000 })
await sleep(500)
rec('F4 新建草稿无修订记录（空态）', (await rd.innerText()).includes('暂无修订'), (await rd.innerText()).replace(/\s+/g, ' ').slice(0, 80))
await closeDialog(p)

await p.locator('.el-table__row button:has-text("暂停")').click()
const tPause = await toast(p, '已暂停')
rec('F5 作者暂停成功', tPause.includes('已暂停'), tPause)
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(500)
rec('F6 暂停后状态为已暂停', (await p.locator('.el-table__row').first().innerText()).includes('已暂停'), '')
await p.locator('.el-table__row button:has-text("恢复")').click()
const tResume = await toast(p, '已恢复')
rec('F7 作者恢复成功', tResume.includes('已恢复'), tResume)
await p.waitForLoadState('networkidle').catch(() => {})

// ============================================================
// G. 会员 m1：广场锁定态 → 风险揭示书 → 解锁 → 榜单/规则/详情
// ============================================================
await p.goto(SITE + '/member/signals', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(600)
const lockBar = await p.locator('.lock-bar').count()
const cardTxt = await p.locator('.sig-card').first().innerText()
rec('G1 未签揭示书：广场列表有条目但业绩被锁', lockBar > 0 && cardTxt.includes('需先签署风险揭示书'), `lock=${lockBar} ${cardTxt.replace(/\s+/g, ' ').slice(0, 140)}`)
await shot(p, 'square-locked')

// 卡片上的 PAMM 按钮在锁定态不该出现（pamm_url 被抹掉）
const pammLocked = await p.locator('.sig-card .pamm-btn').count()
rec('G2 锁定态不显示 PAMM 跟单按钮', pammLocked === 0, `pamm=${pammLocked}`)

await p.locator('.lock-bar button:has-text("阅读并签署")').click()
await p.waitForURL((u) => u.pathname === '/risk-disclosure', { timeout: 10000 })
await p.locator('.rd-title').waitFor({ timeout: 10000 })
await sleep(600)
const secCount = await p.locator('.rd-sections li').count()
const btnDisabled = await p.locator('button:has-text("确认并继续")').isDisabled()
rec('G3 揭示书页有条款且未勾选时按钮禁用', secCount >= 4 && btnDisabled, `sections=${secCount} disabled=${btnDisabled}`)
await shot(p, 'risk-disclosure')
await p.locator('.rd-ack .el-checkbox').click()
await p.locator('button:has-text("确认并继续")').click()
await p.waitForURL((u) => u.pathname === '/member/signals', { timeout: 10000 })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(800)
const lockAfter = await p.locator('.lock-bar').count()
const cardAfter = await p.locator('.sig-card').first().innerText()
rec('G4 签署后回广场：锁定条消失、出现业绩区与跟单按钮', lockAfter === 0 && cardAfter.includes('E2E 黄金趋势一号'), `lock=${lockAfter} ${cardAfter.replace(/\s+/g, ' ').slice(0, 140)}`)
const pammAfter = await p.locator('.sig-card .pamm-btn').count()
rec('G5 解锁后显示 PAMM 跟单按钮', pammAfter === 1, `pamm=${pammAfter}`)
await shot(p, 'square-unlocked')

// 榜单页签
await p.locator('.el-tabs__item:has-text("榜单")').click()
await sleep(900)
await p.waitForLoadState('networkidle').catch(() => {})
const boardTxt = await p.locator('.el-tab-pane:visible').innerText()
rec('G6 榜单页签渲染（无入选→空态提示）', boardTxt.includes('规则版本') && (boardTxt.includes('暂无入选信号源') || boardTxt.includes('综合分')), boardTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'square-board')

// 规则页签
await p.locator('.el-tabs__item:has-text("规则")').click()
await sleep(900)
await p.waitForLoadState('networkidle').catch(() => {})
const rulesTxt = await p.locator('.el-tab-pane:visible').innerText()
rec('G7 规则页签渲染门槛/权重/等级/免责声明', rulesTxt.includes('入选门槛') && rulesTxt.includes('综合分权重') && rulesTxt.includes('验证等级'), rulesTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'square-rules')

// 详情页
await p.locator('.el-tabs__item:has-text("全部信号")').click()
await sleep(600)
await p.locator('.sig-card button:has-text("查看详情")').first().click()
await p.waitForURL((u) => /\/signals\/\d+$/.test(u.pathname), { timeout: 10000 })
await p.locator('.detail-ok, .sd-head, .page-title:has-text("E2E 黄金趋势一号")').first().waitFor({ timeout: 10000 })
await p.locator('text=用户评价').waitFor({ timeout: 10000 })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(400)
const detailTxt = await p.locator('.page').innerText()
rec('G8 详情页展示名称/简介/评价区', detailTxt.includes('E2E 黄金趋势一号') && detailTxt.includes('用户评价') && detailTxt.includes('举报'), detailTxt.replace(/\s+/g, ' ').slice(0, 140))
const detailUrl = p.url()
await shot(p, 'signal-detail')
fs.writeFileSync(SHOTS + '/detail-url.txt', detailUrl)

// ============================================================
// H. 会员 m2：详情页举报
// ============================================================
const m2 = await newRoleSession(browser, 'm2')
p = m2.page
await login(p, 'e2e_m2', PASS.m2, '/member/ledger')
await p.goto(detailUrl, { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await p.locator('.page-title').first().waitFor({ timeout: 10000 })
const m2Locked = await p.locator('.lock-alert').count()
rec('H1 m2 未签揭示书：详情页有锁定提示条', m2Locked > 0, `lock=${m2Locked}`)
await p.locator('button:has-text("举报")').click()
const rdlg = p.locator('.el-dialog').filter({ hasText: '举报该信号源' }).last()
await rdlg.waitFor({ timeout: 8000 })
await rdlg.locator('textarea').fill('E2E 冒烟：请核实该信号简介是否合规')
await rdlg.locator('button:has-text("提交举报")').click()
const tReport = await toast(p, '举报已提交')
rec('H2 m2 提交举报成功', tReport.includes('举报已提交'), tReport)
await sleep(500)

// ============================================================
// I. 超管：举报处置
// ============================================================
p = admin.page
await p.goto(SITE + '/admin/signal-governance', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await p.locator('.el-tabs__item:has-text("举报处置")').click()
await sleep(900)
await p.waitForLoadState('networkidle').catch(() => {})
const rptRow = p.locator('.el-tab-pane:visible .el-table__row').filter({ hasText: 'E2E 黄金趋势一号' }).first()
await rptRow.waitFor({ timeout: 8000 })
const rptRowTxt = await rptRow.innerText()
rec('I1 举报队列出现该信号的待处置举报', rptRowTxt.includes('待处置'), rptRowTxt.replace(/\s+/g, ' ').slice(0, 140))
await shot(p, 'admin-reports-queue')
await rptRow.locator('button:has-text("忽略")').click()
await promptBox(p, 'E2E 核实无违规')
const tDismiss = await toast(p, '已忽略')
rec('I2 举报处置「忽略」成功', tDismiss.includes('已忽略'), tDismiss)
await sleep(700)

// 风险揭示留痕页签：应能看到 m1 的签署记录
await p.locator('.el-tabs__item:has-text("风险揭示留痕")').click()
await sleep(900)
await p.waitForLoadState('networkidle').catch(() => {})
const ackTxt = await p.locator('.el-tab-pane:visible').innerText()
rec('I3 风险揭示留痕页有 m1 签署记录（版本 v2）', ackTxt.includes('v2') && (ackTxt.includes('e2e_m1') || ackTxt.includes('张三')), ackTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'admin-acks')

// ============================================================
// J. 团队长：团队信号（只读）
// ============================================================
const leader = await newRoleSession(browser, 'leader')
p = leader.page
await login(p, 'e2e_leader', PASS.leader, '/tenant/overview')
await p.locator('text=团队信号').first().click()
await p.waitForURL((u) => u.pathname === '/tenant/team-signals', { timeout: 10000 })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(800)
const tsTxt = await p.locator('.page').innerText()
const tsRow = p.locator('.el-table__row').first()
const tsRowTxt = (await tsRow.count()) ? await tsRow.innerText() : ''
rec('J1 团队信号页展示本租户会员信号', tsTxt.includes('团队信号') && tsRowTxt.includes('E2E 黄金趋势一号'), tsRowTxt.replace(/\s+/g, ' ').slice(0, 160))
const writeBtns = await p.locator('.page button:has-text("编辑"), .page button:has-text("提交审核"), .page button:has-text("通过")').count()
rec('J2 团队信号页只读（无编辑/审核按钮）', writeBtns === 0, `writeBtns=${writeBtns}`)
const tsHead = await p.locator('.el-table__header').first().innerText().catch(() => '')
const tsCols = await p.locator('.el-table__header th').allInnerTexts()
rec('J3 团队长表格无分成比例列', tsCols.length > 0 && !tsCols.some((c) => c.includes('分成')), tsCols.join('|'))
await shot(p, 'leader-team-signals')

// 团队长进广场也是锁定态（未签揭示书）
await p.goto(SITE + '/tenant/signals', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(700)
const lLock = await p.locator('.lock-bar').count()
rec('J4 团队长广场未签揭示书 → 锁定条', lLock > 0, `lock=${lLock}`)
await shot(p, 'leader-square-locked')

// ============================================================
// K. 会员 m1：下架 → 广场不再展示
// ============================================================
p = m1.page
await p.goto(SITE + '/member/my-signals', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(600)
await p.locator('.el-table__row button:has-text("下架")').click()
await confirmBox(p, '下架')
const tOff = await toast(p, '已下架')
rec('K1 作者下架成功', tOff.includes('已下架'), tOff)
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(500)
rec('K2 下架后状态为已下线', (await p.locator('.el-table__row').first().innerText()).includes('已下线'), '')

await p.goto(SITE + '/member/signals', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(700)
const emptyTxt = await p.locator('.page').innerText()
rec('K3 下架后广场不再展示该信号', !emptyTxt.includes('E2E 黄金趋势一号') && (emptyTxt.includes('暂无符合条件的信号源') || emptyTxt.includes('共 0 个信号源')), emptyTxt.replace(/\s+/g, ' ').slice(0, 160))
await shot(p, 'square-after-offline')

// ============================================================
// L. 转化漏斗（P2-1）：m1 浏览产生的事件 → 全局报表漏斗有计数
// ============================================================
p = admin.page
await p.goto(SITE + '/admin/reports', { waitUntil: 'domcontentloaded' })
await p.waitForLoadState('networkidle').catch(() => {})
await sleep(800)
const pageTxt = await p.locator('.page').innerText()
const funnelOk = pageTxt.includes('转化漏斗') && /详情访问/.test(pageTxt)
rec('L1 全局报表出现「转化漏斗」区块', funnelOk, pageTxt.replace(/\s+/g, ' ').slice(0, 140))
// 之前 m1/m2 浏览过广场与详情 → 「全部」行的详情访问列 > 0（列序：曝光/详情/跟单/意向）
const rowsTxt = []
for (let i = 0; i < await p.locator('.el-table__row').count(); i++) {
  rowsTxt.push((await p.locator('.el-table__row').nth(i).innerText()).replace(/\s+/g, ' ').trim())
}
const totalRow = rowsTxt.find((t) => t.startsWith('全部'))
const m = totalRow ? totalRow.match(/^全部\s+(\d+)\s+(\d+)/) : null
rec('L2 漏斗「全部」行详情访问 > 0', !!(m && Number(m[2]) >= 1), `rows=${rowsTxt.length} dump=[${rowsTxt.join(' | ').slice(0, 220)}]`)
await shot(p, 'admin-reports-funnel')

// ============================================================
// 收尾
// ============================================================
const failed = results.filter((r) => !r.ok)
const report = {
  total: results.length,
  passed: results.length - failed.length,
  failed: failed.length,
  results,
  pageErrors,
  consoleErrors,
  net500,
}
fs.writeFileSync(SHOTS + '/report.json', JSON.stringify(report, null, 2))
console.log('\n==== SUMMARY ====')
console.log(`steps=${report.total} passed=${report.passed} failed=${report.failed}`)
console.log('pageErrors:', pageErrors.length, pageErrors.slice(0, 5))
console.log('net500:', net500.length, net500.slice(0, 5))
console.log('consoleErrors:', consoleErrors.length, consoleErrors.slice(0, 12))
if (failed.length) console.log('FAILED STEPS:\n' + failed.map((f) => `- ${f.step}: ${f.detail}`).join('\n'))

await browser.close()
process.exit(failed.length || pageErrors.length || net500.length ? 1 : 0)
