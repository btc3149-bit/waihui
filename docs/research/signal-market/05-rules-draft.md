# 05 · 《信号方（策略提供者）规则》条款稿 — DRAFT v0.5

**起草**：research-trust ｜ **依据**：`02-trust-compliance.md` §5.5 清单 A24–A37（每条均可回溯到 MQL5 / cTrader / FCA / ESMA / NFA / 最高法 的一手原文）
**修订**：v0.2（对齐 `06-params-appendix.md`）—— ①§6.3/§6.4/§6.5 嵌入 **P14 / P15 / P16 逐字原文**；②§6.5 新增 (c) **equity-to-equity 是双向的** 披露项（**P35**，我方新增）；③附录 C 扩写 **P18**、补 **P27–P34**；④新增 **附录 D**（D1–D5 caveat 与抓取局限）。v0.1 的条款编号与措辞未变。
**修订**：v0.3 —— 06 已回填 **P35**（含尾句完整引文）、并表 **D5** 并补 **D6（C2 Score 无官方定义页）**；本文同步 附录 C P35 标注、附录 D 补 D6、§6.5(c) 引文补全 `to avoid any unplanned volume corrections`。**条款正文无实质变化。**
**修订**：v0.4 —— 与 `07-onboarding-sop.md` 对表后补三处（均为「SOP 已假设、05 没写」的缺口，不改结论）：①**§3.5 快照缺失即有后果**（暂停当日计费与结算 + 记入断档）；②**§7.6 交叉引用修正**（改费路径是 §6.4，原误指 §7.3）；③**§2.4 全历史授权以勾选框留证**。
**修订**：v0.5 —— 修 **§2.5 与 §4.6 的内部矛盾**（research-leaders 在 07 对表时发现）：原 §2.5 把"风险指纹命中"列为拒绝情形，而 §4.6 的处置只是"打标 + 限曝光"，**同一件事轻重不一**。裁定取 **§2.5 改窄**：**风险指纹不单独构成拒绝理由**（改为 4 条可拒情形 + 明示排除）；§4.6 加"不单独构成拒绝、也不构成违规"；§8.2 增两行（拒不展示警示条 → 下架；仅命中指纹 → 不处罚）。**同时**：把 §2.5 的"验证未达标"明确为"未达 L2 / 归属验证未通过"。
**状态**：**草案**。可直接作为用户协议附件/规则页底稿；**定稿前须过律师复核**（尤其 §2.6、§5.1–§5.6、§8 的处罚与移送条款）。
**配套**：`06-params-appendix.md`《参数与出处附录》（research-leaders 出，现为 **P1–P35 + §C-2「P18 逐字复核补丁」+ §D 的 D1–D6**，含「原文句 + URL + 生效日 + 抓取状态 + 冲突」）—— 本文用 **【P#】** 指向该附录；正文里已先写明数值，附录负责二次核验。**统一约定：`▲`（律师定性）与 `※`（产品须同步实现）不在 06 字段内；06 只负责「数字与原文」。**
**冲突处理**：§6 费用与 §7 退出条款若与我们的《用户协议》《跟单者协议》不一致，**以本文为准并反向修协议**（见 A35：三方一致性核对）。

> 写作约定：`【P#】`＝参数/出处占位；`▲`＝需律师定性后再定稿的条款；`※`＝产品必须同步实现的 UI/系统能力。

---

## 0. 使用说明（给产品与法务，不是对外文本）

| 本文条款 | 对应清单 | 落在哪里 |
|---|---|---|
| §2 上架资格 | A1、A25、A24、A2 | 规则页 + 上架流程硬门（后台校验） |
| §3 数据与验证 | A1–A7、A26 | 协议附件（授权条款）+ 同步服务 |
| §4 业绩呈现 | A8–A12、A13–A15、A32 | 产品 UI 口径 + 规则页 |
| §5 行为红线 | A15、A17、A21、A34 | 规则页（可处罚条款） |
| §6 费用 | A28、A31、A34、A37 | 协议（收费/结算）+ 页面披露 |
| §7 退出与下架 | A29、A30、A36 | 规则页 + 后台机制 |
| §8 处罚 | A22、A28 | 规则页（处罚阶梯） |
| §9 举证与争议 | A20、A22、A35 | 协议（证据条款） |
| §10 平台角色 | A16、A18、A23 | 协议首部（角色声明） |

---

# 《信号方（策略提供者）规则》

**版本**：v1.0 ｜ **生效日**：____ ｜ **适用**：在本平台发布交易信号、并向其他会员提供可跟单/可订阅策略的会员（以下称"**信号方**"）

---

## 1. 定义

1.1 **平台**：指本网站及配套客户端/API 的运营方 ____（以下简称"我们"）。
1.2 **信号方**：经平台审核、在平台发布交易信号的会员。
1.3 **信号账户**：信号方用于产生信号、且已被平台验证的交易账户（**仅限在持牌/受监管券商开立的真实账户**）。
1.4 **跟单者**：经平台开通、对某信号选择"跟单/订阅"的会员。
1.5 **验证等级**：平台对信号账户数据的可信度评级（L0 自报 / L1 报表上传 / L2 只读密码直连 / L3 券商会话对账 / L4 L3+归属挑战），见 §3。
1.6 **业绩口径**：平台统一使用的计算口径（去资金流收益率、净值口径最大回撤、最大入金负载等），见 §4。

---

## 2. 上架资格（谁能发信号）

**2.1 主体资格**：信号方须为通过平台实名/身份核验的会员；接受付费订阅的信号方须另行完成主体核验（法人则核验营业执照与授权代表）。`▲`

**2.2 账户资格（硬门）**
- (a) 信号账户**必须是真实（live）账户**，不接受模拟、比赛、以及以美分/微型单位计价的账户；**平台可自动识别并清理**该类账户。【P3：MQL5 §III.12/§III.13 —— 仅真实账户方可建信号；demo/contest/cent 账户不允许且自动删除】
- (b) **一个交易账户只能对应一个信号**；同一信号方可以运营多个信号，但必须各自绑定**互不相同**的账户。【P1：MQL5 §I.10/§III.04】
- (c) 账户杠杆 **不得超过 1:500**；超过者不可上架（跟单侧订阅门槛亦同）。【P9：MQL5 §III.03/§IV.02】
- (d) 账户须处于正常状态（无冻结、无争议中的出入金异常）。

**2.3 禁止"信号套娃"（反马甲矩阵）**
- (a) **禁止基于任何已有信号（无论是否为本人所有、无论免费或付费）新建信号**。【P1：MQL5 §III.07 —— 违规删除复制出的信号并封禁账号】
- (b) 曾订阅他人信号的账户，须在**该订阅到期满 1 周后**方可创建自有信号；禁止转售、转发、二次分发他人信号。【P2：MQL5 §IV.13】
- (c) 同一跟单账户**同一时间只能跟一个信号**（平台多账户/多订阅除外）。【P2：MQL5 §IV.06/§I.13】

**2.4 历史与数据授权（前置条件）**
- 信号方确认：创建信号即**授权平台向券商索取该账户的全部交易历史**，并同意平台**实时公开**该账户的余额、净值、出入金、浮动与固定盈亏。【P5：MQL5 §III.05/§III.06】该授权在上架申请时**以勾选框方式取得并留证**（勾选记录进证据链）。
- 信号方确认：不得以任何方式（含更换券商服务器、改名、拆分账户、删除交易记录）规避历史完整性要求。

**2.5 前置复核（谁能被拒）**：平台有权拒绝上架，**无需说明理由**（对外不逐项举证）。拒绝情形包括但不限于：
- ① **数据未达 L2 验证等级**（§3.1：L1 自报只能作草稿），或经 §3.3 归属验证未通过；
- ② 存在**疑似代客操盘、资金归集、募资**迹象（§5.1）；
- ③ 存在虚假宣传、伪造业绩、冒用他人业绩（§5.4、§5.5）；
- ④ 拒不配合 §3.4 的异常同步复核，或**拒不按 §4.5 展示警示条**；
- **明确排除：风险指纹命中（§4.6）不单独构成拒绝理由。** 命中指纹的处置是「§4.6 打标 + 限制曝光 + §4.5 警示条」；只有在**叠加上述①–④或 §8.2 事由**时，才可拒绝或下架。

> **为什么这么定（内部注，不对外）**：指纹阈值是平台自定的统计判据（`02` §2.5 明写"阈值为本人建议，需用真实数据回测校准（待核）"）。拿一个**未校准、还会调整**的阈值当拒绝理由，申诉和诉讼时站不住；更要紧的是——"命中即拒"会把马丁/网格类样本整批逐出平台，留下的全是"命不中"的，**平台自己制造了幸存者偏差**，这与 §4.2「不得只展示子集、必须全量并列」的价值观直接相反。正解是**展示 + 打标 + 警示 + 限流**，让跟单者自己看见风险。

**2.6 分区分层**：平台按用户所在司法辖区与校验要求分层提供服务（如 EU/UK 客户仅可由持牌主体承接）；**信号方不得跨层承揽**。`▲`（须由律师确认每层主体的牌照/角色边界后再启用）

---

## 3. 数据接入、验证与授权（平台怎么证明你的业绩是真的）

**3.1 唯一可排名数据源**：只有经平台验证的数据（≥L2）可进入排名、推荐位与订阅页；**自行上传的报表（L1）仅作草稿，不得对外展示为业绩**。【对应的行业做法：FX Blue 三级验证中"FTP 上传报表/回测"为 Unverified】

**3.2 只读密码（投资者密码）**
- (a) 信号方须提供投资者密码，并保证平台在**信号存续期间**可正常读取；
- (b) **信号存续期间不得修改投资者密码**；**修改即视为自动终止信号传输，并构成对本规则的违反**（平台将同步冻结结算款项）。【P4：MQL5 §III.09/§III.11】
- (c) 平台**永不索取、也不得使用**主密码；信号方误交主密码的，应立即在券商侧更换并通知平台。`▲`

**3.3 归属验证（防"别人的账户"）**
- 平台发放一次性**授权码**；信号方须以最小手数开一笔订单，并将授权码写入订单注释（或按平台指定方式），由平台连上账户后核实。
- 归属验证**至少每 90 天复验一次**；未通过者降级至 L1 并退出排名。【Myfxbook 自 2009 年公开的双维度验证做法：只读密码直连 + 授权码验证交易权限】

**3.4 断档与降级**
- 连续 **>24h** 未成功同步：黄标；**>48h**：红标；**>7 天**：自动退出排名与推荐位，仅保留直链访问。
- 平台可对"仅盈利日有数据、亏损日无数据"的异常同步模式启动人工复核；拒不配合者按 §8 处理。

**3.5 每日留痕（不可变）**：平台每日生成净值/余额/浮亏/保证金/持仓快照并计算哈希留档，作为争议证据；信号方同意该等记录可作证据使用。【对应清单 A5/A20】※
- **快照缺失即有后果**：某日快照缺失或哈希校验失败的，**平台暂停该信号当日的费用计收与结算**，直至补齐并校验通过；同时按 §3.4 记入断档（黄标起算）。→ 若"日志可以为空"而没有后果，§9.1 的证据条款就是空话。

**3.6 反作弊技术条款**：信号方不得使用第三方软件拦截/篡改信号数据、不得使用非官方修改版客户端、不得与经纪商/第三方合谋修改成交记录。【P1 同类：MQL5 §VII 系列（拦截协议、第三方修改界面、作弊工具等可永久封禁）】`▲`

---

## 4. 业绩呈现规则（平台怎么展示你的数字）

**4.1 唯一口径**：平台按下列口径统一计算并展示，信号方不得另行发布不同口径的"自算业绩"作对外宣传：
- 收益率：**剔除出入金影响**（按出入金切段、分段增长系数连乘）；展示时须同时展示净入金、累计出金、净值。
- 年化：**存续不足 12 个月不得展示年化**，仅展示累计收益率。【P22：NFA —— 未足 12 个月仅显示累计收益率；Collective2 依此执行】
- 收益一律**扣除全部佣金、点差、隔夜利息、系统费**后的净收益。
- 最大回撤：**净值（含浮动）口径**的峰谷最大跌幅，须同时展示**回撤起止日期**与**当前浮动回撤**。
- 风险敞口：须展示**最大入金负载 = 预付款 ÷ 净值 × 100**、最大同时持仓数。
- 交易质量：须展示盈利单与亏损单的**平均持仓时长（分别展示）**、MAE 分布、最大连续亏损。

**4.2 禁止选择性展示**
- (a) **不得只展示某一子账户或某几笔交易的业绩**；任一子集统计须与全量业绩同等显著度并列展示并明确标注"抽取/子集"。【NFA：cherry picking 与 extracted performance 明文禁止】
- (b) 起始日 = **账户首笔成交日**；平台**不接受自定义起始日**；任何分段统计须并列全期数值并显著标注。
- (c) 禁止只展示有利月份区间。

**4.3 模拟/回测的标注**：回测与模拟结果须标注"回测/模拟，非实盘成交"，且**不得与实盘业绩同栏合并**；不得以"live""real-time"等词描述模拟结果。

**4.4 禁止收益承诺**：禁止任何形式的保本、保收益、"稳赚""翻倍""月收益 x%"表述；禁止"带单""跟单必赚""无风险"等话术。

**4.5 事实型警示条（自动生成，信号方不得要求关闭）** ※
平台将自动生成并展示事实型提示，例如：`收益的 X% 集中在 N 天内`、`最近 N 天无交易`、`胜率≥95% 但平均亏损为平均盈利 N 倍`、`当前浮亏占净值 X%`、`近 30 天 N 次入金补保证金`。
> 说明：采用"事实句"而非分数扣分——可举证、可解释，且避免评级误导争议。

**4.6 风险指纹标签** ※
平台将按公开可验证的统计特征自动打标（如"疑似网格/马丁""无止损""高杠杆敞口"），并**限制其进入推荐位与"低风险"类目**。标签算法与阈值以平台公示版本为准。
- **命中指纹不单独构成拒绝理由**（见 §2.5 的"明确排除"）；**也不构成"违规"**——指纹是风险描述，不是处罚。
- 仅当**叠加 §8.2 事由**、或信号方**拒不整改**（如拒绝展示 §4.5 警示条、拒不提供风险披露）时，平台才按 §8 处理。

**4.7 不得修改已发布历史**：信号方不得修改已发布的信号名称/展示名（防"改名洗白"）；描述性文字可更新，但平台保留**版本历史**并展示变更记录。

---

## 5. 行为红线（不可为）

**5.1 代客操盘与资金归集（最重）**
- 禁止：以任何形式**实际管理他人资金**、代客下单、代客开户、代客出入金；
- 禁止：**向他人收取资金并承诺收益/分成**、设立"跟单群/福利群"进行资金集合；
- 禁止：**多级发展下线**、以"拉人头返佣"获利的模式。
> 依据：非法集资司法解释（2022 修正）第 1 条"四性"与第 2 条第（九）项"以委托理财方式非法吸收资金"；国家外汇管理局明确将"人拉人发展下线"列为典型骗术。

**5.2 反向交易/抢跑**：禁止信号方在同一品种上先行建仓再利用信号推动价格（抢先交易），或与跟单者反向操作；平台可将自有账户成交与信号发布时间序列比对。

**5.3 刷单/对倒**：禁止为获取佣金而进行的对倒、刷量、频繁开平；平台可关联设备/IP/银行账户/点值异常识别。

**5.4 虚假宣传**：禁止虚假身份/资质、伪造业绩截图、虚构券商店铺与账号、虚称"经某监管机构批准"。

**5.5 冒充与转售**：禁止冒用他人业绩；禁止将平台信号数据转售、分发、再许可。

**5.6 引导站外交易**：禁止引导跟单者到平台外开户、入金、或使用平台外的跟单通道（平台另有白名单约定者除外）。

---

## 6. 费用、结算与披露

**6.1 费率上限（平台强制）**：
| 费用 | 上限 | 计费口径 |
|---|---|---|
| 业绩费（performance fee） | **≤40%** | 按净盈利，采用**高水位（HWM）模型** |
| 管理费（management fee） | **≤10%** | 按投资人权益的年化百分比、**按日计提** |
| 量费（volume fee） | **≤USD10 / 每百万 USD 成交量** | **按单边计**，开仓与平仓各收一次 |
【P13：cTrader Copy 费用页三项目上限】

**6.2 高水位（HWM）**：业绩费仅在净值超过该跟单关系的**历史高水位**后计收；跌破高水位则**暂停计提**，**已收部分不追回**；HWM **按"信号方—跟单者"配对单独计算**，不与其他交易或其他信号的盈亏混算。`▲`【参考：**P17** cTrader —— 业绩费按 HWM 模型；**P30** ZuluTrade —— 配对级 HWM 才可提现、"已付不追回"（**06 附录 P30 抓取状态 ⛔：leader-guide 整页 JS 渲染、经搜索引擎正文抽取，上线前须浏览器人工复核一次**）。**本条为 `▲` 项：配对级 HWM 是行业做法而非普遍法定要求，最终写法须律师确认。**】

**6.3 平台抽成**：平台可从信号方所得费用中抽取服务费（现行为 **30%**），**自信号方所得中扣除，不向跟单者另行收取**；具体比例、计费基数与调整机制以公示为准，且**调整不追溯**。
> **【P14】原文（cTrader 官方费用页，2026-07-04 起生效）**：`cTrader charges a 30% commission on all fees earned by the strategy provider from 4 July 2026 onward. The commission is automatically deducted from the provider's fees and adds no extra charge for investors.`
> **两个要点必须同时保留**：①**自 2026-07-04 起**；②**只向 provider 扣、对投资者无任何额外收费**——后者是我们对跟单者披露时的核心句（"你付给信号方的费用不会因为平台抽成而增加"）。**06 附录 P14 抓取状态 ✅（逐字）。**

**6.4 改费的唯一合法路径**：信号方**仅可在其信号已停止、且无任何跟单者正在跟单**时调整费率；**新费率仅在跟单者重新开始跟单后生效**。
> **【P15】原文（cTrader 官方费用页）**：`Any of the fees can be adjusted by the strategy provider only after the strategy is stopped and no investors are copying it. New fees will be applied to the investors only after they restart copying the strategy.`
> **注意这是「双条件」**：**停播** 且 **当前无投资人跟单**，二者同时成立才可改费；且**新费率对"已在跟的人"不生效**，必须等他们"重新开始跟单"。**本平台写法必须与之一致——任何"跟单关系存续期内单方调费"的条款都是错的**（见 §7.6 "变更不能静默"）。**06 附录 P15 抓取状态 ✅（逐字）。**

**6.5 计费时点与加速确认（提款即加速确认业绩费 + 立即按 equity-to-equity 重算）** ※
> **【P16】原文（cTrader 官方费用页）**：`All fees regardless of their type are charged to the investor's copy-trading account on the 1st of each month. The payout to the strategy provider's account will be made immediately after the investor is charged.` ／ 提款触发句：`The investor withdraws funds from their copy-trading account (for example, removes funds to their main trading account). In this case, the platform also automatically recalculates the equity and adjusts the current and future trades according to the equity-to-equity model. If the investor removes funds while copying the strategy, all fees will be charged at once and in full.`
> **本条要落成两条配套动作**：①**提款即加速确认业绩费**（不等月末，全额、一次性计收）；②**提款后立即按 equity-to-equity 模型重算权益并调整当前与后续交易的手数规模**——否则"提款后仍按原规模跑"会把费率基数悄悄放大。**06 附录 P16 抓取状态 ✅（逐字，2027-01 复核过）。**
- (a) 各类费用按月计收，计收日为每月 **1 日**；对信号方的支付在向跟单者计收后立即发生；
- (b) 发生下列任一情形，费用**立即计收**：① 信号方停止提供信号（未实现费用在持仓平仓后计收）；② 跟单者自行停止跟单；③ **跟单者从跟单账户提取资金**（此时全额计收，并按 equity-to-equity 模型重算手数与后续交易）。**该加速确认条款必须在跟单者协议中单独提示**。
- (c) **同一页的另一条必须同步披露（equity-to-equity 是双向的）**：`When the provider adds their own funds to the strategy account, the platform automatically decreases the investor's positions; and when the provider withdraws funds decreasing their balance, the platform automatically increases the investor's positions.` → **信号方自己入金/出金会改变跟单者手数**（入金→减小跟单手数；出金→放大跟单手数）。这一条我们之前只写在"披露"里，现在应写进**跟单者协议的风险提示**：跟单者跟随的仓位规模取决于信号方的权益变动，而非其自身选择。**另注**：`Depositing the investor's fees to the provider's account does not trigger the recalculation of the investor's volume to avoid any unplanned volume corrections.`（计费入账本身不触发手数重算）——避免"收费把仓位改小"的混乱。【**P35**：已由 research-leaders 回填 06 C 表并标 ✅；01 §7② 同向写入，口径一致。】

**6.6 披露义务**：信号方须在上架前、以及每次费率变更后，以平台格式向跟单者披露：费率、计费基数、计费时点、结算周期、"提款触发全额计费"的规则、【P14②】**平台抽成不自跟单者另收**、以及【P16 同页】**信号方自身入金/出金会改变跟单者仓位规模**（见 §6.5(c)）。

**6.7 结算与退款**：
- (a) 结算周期：订阅期满后 **1 周**结算；平台佣金按约扣除。【P7：MQL5 §V.05/§V.06 —— 期满一周结算、平台抽 20%】
- (b) **跟单者主动取消订阅，不退款**；【P8：MQL5 §V.07】
- (c) **信号方自行停止传信号，预留款项不结算给信号方**；提前终止的，当期已付款项不结算。【P8：MQL5 §V.08/§III.15】
- (d) 经核实存在**造假/伪造历史**的，平台将**退还订阅费给购买者**，并保留追偿权。【P6：MQL5 §V.10】

**6.8 激励与利益冲突**：平台**不得**向信号方支付与"交易量、跟单者活跃度、拉新人数"挂钩的报酬；任何拉新/活跃度奖励必须与业绩脱钩，并在页面明示计费逻辑。`▲`
> 依据：ESMA copy trading 监督简报（ESMA35-42-1428）段 68 —— 按交易量给信号方佣金可能构成 inducement；信号方报酬与交易活动挂钩会触发利益冲突管理与披露义务。【反面参照 **P30**：ZuluTrade 存在「每活跃 Copier 每日 $1.00 / $0.50 / $0.30」的报酬形式（**06 附录抓取状态 ⛔：leader-guide 整页 JS 渲染，经搜索引擎抽取，上线前须浏览器人工复核**）；正面参照 **P27**：eToro 按「年化 1.5% × 月均 AUC ÷ 12」**由 eToro 自己支付**、不向跟单者收取（✅ 逐字）。】

---

## 7. 退出、下架与归档

**7.1 信号方不得自行删除信号**：信号方**无权删除**其已发布信号与历史记录；平台仅按 §7.2 规则自动归档。【P11：cTrader —— "Strategy providers cannot delete their strategies themselves. Strategies can only be auto-deleted."】

**7.2 自动归档（保留证据）**：同时满足以下条件时，平台自动归档该信号（**归档≠删除，历史仍可被平台与监管核查**）：
- 信号存续 **>30 天**；且
- 最近 **30 天内无成交**，或信号处于"已停止"状态满 30 天。【P11：cTrader 自动删除条件】

**7.3 停止的信号对跟单者的处理**：信号方停止提供信号（或被平台停播）时：
- (a) 所有跟单者**自动停止跟单**；
- (b) 跟单者的**未平仓持仓由平台/券商侧自动平掉**（不得由信号方留存让跟单者承担）；
- (c) 未实现费用在平仓后计收。【P12：cTrader —— stop providing → investors auto-stop + all open positions auto-closed for investors】

**7.4 三级软降级（不直接删除）**：未达标信号的处置顺序为：`不进策略列表` → `不进搜索/推荐` → `仅可直链访问`；触发条件（三选一）：
- 账户余额为负/归零；
- **最近 72 小时内无任何成交**；
- **全期 ROI ≤ −90%**。【P10：cTrader 入榜三条件：positive balance / ≥1 deal in last 72h / all-time ROI > −90%】

**7.5 长期亏损/爆仓/停摆的强制复审（平台差异化条款）** ※
信号方连续亏损达到平台公示阈值、或发生爆仓（净值归零/强制平仓）、或停摆超过公示期限，平台将**强制转入复审**：复审期间信号不可新增跟单者；复审不通过则降级或下架。阈值与复审流程由平台公示。

**7.6 变更不能"静默"**：费率、可见性、揭示范围等条款变更，**只能通过 §6.4 的停止—重启路径**生效（停播 **且** 无跟单者跟单 → 重启跟单后新费率才生效；§6.5 为时点口径），不得在跟单关系存续中单方面变更。

---

## 8. 违规处理（阶梯）

**8.1 处理措施**（可单独或合并适用）：
1. **提示/整改**：限期整改，书面通知；
2. **降权**：退出推荐位、退出"低风险"类目、排名降权；
3. **软降级**：不进列表/搜索（仍可直链）；
4. **下架**：停止提供信号并归档，跟单者按 §7.3 处理；
5. **封禁**：封禁账号，终止一切信号传输与结算；
6. **退款/追偿**：退还订阅费、冻结并追回已结算款项；
7. **移送**：涉及资金归集、代客操盘、伪造证据、非法荐股等，平台将**保存证据并依法向监管机关/公安机关移送**。

**8.2 对应事由（示例，非穷尽）**
| 事由 | 处理起点 |
|---|---|
| 伪造/篡改交易历史、只读密码造假 | 封禁 + 退还订阅费【P6】 |
| 基于已有信号新建信号、马甲矩阵 | 删除信号 + 封禁【P1】 |
| 挂信号期间修改投资者密码 | 自动终止 + 冻结结算【P4】 |
| 只展示子集业绩、虚构收益 | 下架 + 退款 + 封禁 |
| 代客操盘/收款/发展下线 | 封禁 + 移送 |
| 拉新/活跃度奖励与业绩挂钩 | 撤除奖励 + 降权 |
| 未按 §6.6 披露费率、擅自调费 | 下架 + 退还差额 |
| 自动归档条件已满足但拒不配合复核 | 降级 |
| **拒不展示 §4.5 警示条 / 拒不提供风险披露**（§2.5 ④） | 下架 + 降权 |
| **仅命中风险指纹（§4.6）** | **不处罚、不拒绝**；打标 + 限流 + 警示条（写明防误用） |

**8.3 申诉**：信号方可在收到处理通知后 **7 个自然日**内提交申诉与证据；平台在 **7 个自然日**内答复。涉及封禁与移送的，申诉不中止执行。

---

## 9. 证据与争议

9.1 平台的**每日快照（含哈希）、同步日志、成交明细、通信记录**构成证据，双方均认可其真实性；一方主张不真实的，须举证。
9.2 平台保留记录的期限为 **不少于 5 年**（如当地法律要求更长，从其规定）。`▲`
9.3 规则版本：本文变更以版本号公示；**变更不溯及既往**；跟单关系存续期间的费率与计费方式以"开始跟单时"的公示版本为准。
9.4 争议解决地/仲裁机构：____（待法务确定）。`▲`

---

## 10. 平台角色与免责（一句话版，须与协议一致）

- 平台**仅提供技术、数据与信息服务**；**不接受客户资金、不设资金池、不代客下单、不对任何盈亏作出承诺**。
- **信号方与跟单者之间的交易**在各自治券商账户内完成；平台不是交易对手方、不是券商、不是资产管理人。
- 平台对信号方业绩**不作任何形式的担保或保证**；平台展示的分数/评级/警示条是**基于公开数据的统计描述，不构成投资建议**。
- 平台不作为信号的收益承诺方；历史业绩不代表未来。
> 注：上述措辞不得被用来免除平台的法定审核义务（《民法典》1197 条：知道或应当知道侵权未采取必要措施的，与该网络用户承担连带责任）。

---

## 附录 A · Key Clauses (English, for review only)

> 供境外主体/律师审阅用，**不是**与正文等价的完整译本；完整英文版应由律师出具。

**A.1 Eligibility.** A Signal Account must be a **live** account (no demo, contest or cent accounts; such accounts are automatically removed), **one account per signal**, leverage **not exceeding 1:500**. Creating a signal **on the basis of any existing signal is prohibited**, regardless of ownership or price; a previously subscribing account may only create its own signal **one week after** that subscription expired.

**A.2 Data access & ownership verification.** The Provider authorises the Platform to **retrieve the account's full trading history** from the broker and to **publish, in real time, balance, equity, deposits/withdrawals and floating/realised P/L** for the Signal Account. The investor (read-only) password **must not be changed while the signal is live**; any change **automatically terminates** signal transmission and constitutes a breach. Ownership is verified by an **authorisation code placed in the comment of a minimum-size order**, re-verified **at least every 90 days**. The Platform **never requests the master password**.

**A.3 Performance presentation.** Returns are computed **net of all commissions, spreads, swap and system fees** and **adjusted for deposits and withdrawals**; **annualised figures are shown only where at least 12 months of actual results exist — otherwise cumulative only**. Maximum drawdown is reported on an **equity** basis with its **peak-to-trough dates** and **current floating drawdown**. Subsets of accounts or trades may not be presented more prominently than, or without, the full record (no cherry-picking, no extracted performance without equivalent prominence and labelling).

**A.4 Prohibited conduct.** No discretion over, custody of, or pooling of client funds; no collecting money with promised returns; no multi-level recruitment; no trading ahead of or against copied orders; no wash/volume trading; no misleading advertising; no circumventing the Platform's data-integrity requirements.

**A.5 Fees.** Caps: **performance fee ≤40% (high-water mark model), management fee ≤10% p.a. accrued daily, volume fee ≤USD10 per million notional (per side, charged on open and on close)**. **Fees may be changed only after the signal has been stopped and no investor is copying it; new fees apply only after an investor restarts copying.** Fees are **charged monthly on the 1st** and **immediately** upon (i) the Provider stopping the signal, (ii) the investor stopping the copy, or (iii) **the investor withdrawing funds from the copy account — in which case all fees are charged at once and in full**. The Platform deducts its commission **from the Provider's share only** and charges investors no additional fee.

**A.6 Exit, archival and sanctions.** The Provider **cannot delete a signal**; signals are archived automatically where **older than 30 days AND (no deals in the last 30 days OR stopped for 30 days)**. On stopping, **all investors stop copying automatically and all their open positions are closed automatically**. Signals that fall below the inclusion thresholds (non-positive balance, **no deal within 72 hours**, **all-time ROI ≤ −90%**) are **soft-delisted** (not listed, not searchable, accessible via direct link only). **Fraud or falsification of past trade results results in blocking of the Provider account and refund of subscription funds to buyers.**

---

## 附录 B · 条款 → 清单 → 一手出处 对照

| 本文条款 | 清单编号 | 一手出处（URL 见 02 §7 来源清单第 52–58 条） |
|---|---|---|
| §2.2(a) 真实账户 | A25 | MQL5 Signals Rules §III.12 / §III.13 |
| §2.2(b) 一账户一信号 | A24 | MQL5 §I.10 / §III.04 |
| §2.2(c) 杠杆 1:500 | A24 | MQL5 §III.03 / §IV.02 |
| §2.3(a) 禁套娃 | A24 | MQL5 §III.07 |
| §2.3(b) 一周边界 | A24 | MQL5 §IV.13 |
| §2.4 全历史授权 | A27 | MQL5 §III.05 / §III.06 |
| §3.2 只读密码不可改 | A26 | MQL5 §III.09 / §III.11 |
| §3.3 归属挑战 | A2 | Myfxbook 官方公告（2009-11-30） |
| §3.5 快照留痕（缺失→暂停计费） | A5/A20 | 平台自定（每日哈希）；07 §4 监控表同口径 |
| §4.1 口径 | A8–A12 | MQL5 增长率公式；NFA 促销材料指南；cTrader FAQ |
| §4.1 入金负载 | A10 | Metatrader 5 终端帮助 |
| §4.2 禁 cherry picking | —（法规） | NFA 促销材料指南 p.18 / p.22 |
| §4.5 事实型警示条 | A32 | MQL5 信号页示例 |
| §6.1 费率上限 | A31 | cTrader Copy 费用计算页（**P13**） |
| §6.2 HWM | B（建议） | cTrader HWM 模型页（**P17**）；ZuluTrade 配对级 HWM（**P30**，⛔ 待人工复核） |
| §6.3 平台抽成 30% | A31 | cTrader Copy 费用计算页（**P14**，2026-07-04 起，逐字） |
| §6.4 改费双条件 | A31 | cTrader Copy 费用计算页（**P15**，逐字） |
| §6.5 计费时点/提款加速 | A31 | cTrader Copy 费用计算页（**P16**，逐字）；§6.5(c) reverse equity-to-equity = **P35**（06 已回填 ✅） |
| §6.7 结算与退款 | A28 | MQL5 §V.05–V.08 / §III.15 / §V.10 |
| §7.1 不可自删 | A29 | cTrader 成为 provider 页 |
| §7.2 自动归档 | A29 | cTrader 同一页 |
| §7.3 停播即平仓 | A29 | cTrader 同一页 |
| §7.4 软降级三条件 | A30 | cTrader 同一页 |
| §7.5 强制复审 | A36 | 平台自定（差异化） |
| §10 平台角色 | A16 | 02 §5.4；民法典 1197 条 |

---

## 附录 C · 参数占位索引（与 research-leaders《参数与出处附录》对齐用）

| 占位 | 含义 | 数值/规则 | 一手出处 |
|---|---|---|---|
| P1 | MQL5 账户与信号结构 | 一账户一信号；禁基于已有信号；违规删信号封号 | mql5.com/en/signals/rules §I.10 / §III.04 / §III.07 |
| P2 | 订阅边界 | 订阅侧一账户一信号；到期满 1 周才可自建 | 同上 §IV.06 / §I.13 / §IV.13 |
| P3 | 账户类型 | 仅真实账户；demo/contest/cent 自动删除 | 同上 §III.12 / §III.13 |
| P4 | 只读密码 | 存续期不得修改；改即自动终止+违约 | 同上 §III.09 / §III.11 |
| P5 | 数据授权 | 全历史索取 + 余额/净值/出入金/盈亏实时公开 | 同上 §III.05 / §III.06 |
| P6 | 造假处罚 | 封号 + 订阅费退还买家 | 同上 §V.10 |
| P7 | 结算周期 | 期满 1 周结算；平台抽 20% | 同上 §V.05 / §V.06 |
| P8 | 取消与终止 | 订阅者自撤不退款；自行停播不结算；提前终止不结算 | 同上 §V.07 / §V.08 / §III.15 |
| P9 | 杠杆门槛 | >1:500 不可订阅 | 同上 §III.03 / §IV.02 |
| P10 | cTrader 入榜门槛 | 余额>0；72h 内≥1 笔成交；全期 ROI > −90% | help.ctrader.com/ctrader-copy/becoming-a-strategy-provider |
| P11 | cTrader 归档 | provider 不可自删；>30 天 且（30 天无成交 或 stopped）自动删 | 同上 |
| P12 | cTrader 停播 | 投资人自动停止跟单 + 未平仓自动平掉 | 同上 |
| P13 | cTrader 费率上限 | 40% / 10%（年化，按日计） / USD10 每百万（单边） | help.ctrader.com/ctrader-copy/fees-calculation/ |
| P14 | cTrader 平台抽成 | 30%，自 2026-07-04 起，仅向 provider 扣 | 同上 |
| P15 | cTrader 改费 | 已停止 且 无投资人跟单；重启后才生效 | 同上 |
| P16 | cTrader 计费时点 | 每月 1 日；停播/投资者停止/提款三种事件立即计收（提款全额） | 同上 |
| P17 | cTrader HWM | 业绩费按高水位模型 | help.ctrader.com/ctrader-copy/high-water-mark-model/ |
| P18 | Darwinex VaR（**已按 06 附录扩写**） | 标准档 **3.25%–6.5%**；异常档 **1.375%–5.5%**（La<3.5 于近 6 个月任一时点）；`Lev(inv)=Lev(trader)×(target VaR/strategy VaR)×f`；strategy VaR 取最后 **45** 个有敞口日；`target VaR=(当前VaR/近6月最大VaR)×6.5%`；VaR Ratio **每小时更新**；**D-Leverage 硬上限 16.25/<15min、13/30–60min、9.75/>60min**；La 连续 6 个月 ≥3.5 后恢复标准档；2019 固定→可变、2020 定 6.5% | help.darwinex.com/risk-manager；help.darwinex.com/es/target-var-adjustment?hsLang=es |
| P19 | ZuluTrade 门槛 | ≥8 周；回撤<30%；平均点数>3 或 平均回报>0.015% | zulutrade.com/leader-guide（JS 渲染，待人工复核） |
| P20 | ZuluTrade 风险分 | Risk Score 1–5，由 Sharpe 计算 | zulutrade.com leader 页面 |
| P21 | Collective2 评分 | C2 Score = 百分位排名 × 10 | collective2.com/press/best-trading-strategies/2026-09 |
| P22 | NFA 年化门槛 | <12 个月仅显示累计收益率 | NFA 促销材料指南；Collective2 实际执行 |
| P23 | 中国监管口径 | 外汇局：境内一切网络炒汇平台不合法 | safe.gov.cn/tianjin/2026/0715/3089.html |
| P24 | 中国裁判口径 | 最高法指导性案例 286 号（2026-12-28）：有偿给交易建议=投资咨询=非法经营 | court.gov.cn/shenpan/xiangqing/521311.html |
| P25 | 中国适当性 | 证监会令第 130 号：第 19/20/22/23/24 条 | csrc.gov.cn |
| P26 | 中国连带责任 | 民法典 1197 条 | spp.gov.cn |
| **P27** | eToro 付款模型（**正面参照**） | 年化 **1.5% × 月均 AUC ÷ 12**，**第 2 级起**，每月 10 日前，**由 eToro 支付、不向跟单者收取** | etoro.com/copytrader/popular-investor |
| **P28** | eToro PI 准入门槛 | 权益≥$2,000；2 个月交易史；日风险分≤7；周回撤不劣于 −25%；单仓<50%；盈利月≥30%；近 12 月≥3 品种；**人工审 10 个工作日**；达标≠通过 | 同上 |
| **P29** | ZuluTrade 跟单方费用 | Live 账户跟单免费（最低入金 **$100**）；外部券商 **$30/Leader/月**（1/3/6/12 月，省 5%/8%/10%） | zulutrade.com/pricing |
| **P30** | ZuluTrade Leader 报酬（**反面参照 + 配对级 HWM**） | 每活跃 Copier **$1.00/日**（Live Copier+Live Leader）／**$0.50/日**（外部券商）；Demo/Social $0.50–$0.30；**配对级 HWM 才可提现、已付不追回** | zulutrade.com/leader-guide（**⛔ JS 渲染，待人工复核**） |
| **P31** | Collective2 抽成 | 普通 **50%**、TOS **40%**（经理拿 50%／60%） | support.collective2.com |
| **P32** | Darwinex 双费率 | 投资人付 **1.2%/年管理费 + 20% 业绩费（季度 HWM）**；**provider 拿 15%** 业绩费 | darwinex.com/invest/PFW；help.darwinex.com/how-to-create-a-darwin |
| **P33** | CopyFX | 平台抽成 **0**；performance fee **5–50%**；**不追缴**无余额时的未付佣金 | roboforex CopyFX 条款 PDF §5.16/§5.20/§5.21 |
| **P34** | cTrader Rank 因子 | 收管理费/量费者**降权**；近期 ROI 权重 > 历史；equity-based ROI；自有资金/在跟资金/在跟人数加分 | help.ctrader.com/ctrader-mac/copy/strategy-list |
| **P35**（**已回填 06 C 表 ✅**） | cTrader 费用页 equity-to-equity 的**反向调节** | `When the provider adds their own funds to the strategy account, the platform automatically decreases the investor's positions; and when the provider withdraws funds decreasing their balance, the platform automatically increases the investor's positions.` ＋ `Depositing the investor's fees to the provider's account does not trigger the recalculation of the investor's volume to avoid any unplanned volume corrections.` | help.ctrader.com/ctrader-copy/fees-calculation/（**✅ 2027-01 我本人逐字抓取**） |

> **【P35】已并表**（06 C 表；research-leaders 注明"research-trust 2027-01 逐字抓、01 §7② 已按同向写入"）→ **05 与 01 方向一致，无冲突**。用途：§6.5(c) + 披露（**A37**）。**另【P16】同页还补到一句**：`The payout to the strategy provider's account will be made immediately after the investor is charged.`（计收后立即付给 provider）——已并入 §6.5 引文。
> **06 现结构**：**P1–P35 + §C-2「P18 逐字复核补丁」+ §D 的 D1–D6**（D5、D6 均已在 06 落表）。
> **另补 D5（我方）**：见附录 D —— Darwinex 页 D-Leverage 三档缺 15–30 分钟档、公式中 `f` 未定义，两者均标待核。

> **P 编号以 06 附录为准**（06 = `06-params-appendix.md`，含每条的原句、URL、生效日、抓取状态）。上表仅为本文引用到的条目速查；**正文（§1–§10）实际引用：P1–P16、P22；§6 另引 P17 / P27 / P30 作对照；P18 与 P23–P26、P28–P29、P31–P35 只出现在本附录或 02 正文。**

> **P 编号以 06 附录为准**（06 = `06-params-appendix.md`，含每条的原句、URL、生效日、抓取状态）。上表仅为本文引用到的条目速查；**本文正文只用到 P1–P18、P22、P30、P34**，其余为对照备用。
> **生效日约定（06 §E）**：**只有 P14 有明确生效日（2026-07-04）**；其余均按"现行"处理并注明"页面无版本号，引用日期 2027-01-01"。

---

## 附录 D · 参数出处的冲突与抓取局限（引用时必须带 caveat）

> 对应 `06-params-appendix.md` §D 的 **D1–D6**（D1–D4 为 research-leaders 出；**D5 我方补、已并表**；D6 为 research-leaders 补的 C2 Score 口径）。**凡本文或对外文案引用这些条目，必须连带下列 caveat，不得写成"已逐字核"。**

| # | 冲突 / 局限 | 05 的处置 |
|---|---|---|
| **D1** | **CopyFX 结算日冲突**：招募页写「周期结束时的**周一 00:00（服务器时间）**」+ 投资者取消订阅→几分钟内结算（周期 1/2/4 周）；条款 PDF §5.2 写 `The commission is calculated and transferred on Saturdays if the investment period ends in the same week` | 本文**不引用** CopyFX 结算时点（§6.7 只用 MQL5 的期满 1 周结算 **P7**）。若将来引用，统一写：**「结算时点以用户协议为准；公开页面与协议表述不一致，落地时必须二者统一并在披露页写清」** —— 这正好是 **A35 三方一致性** 的现成反例 |
| **D2** | **Darwinex Zero 订阅价冲突**：帮助中心 **€45 / $50**（年包 €420/$480、3 年 €1080/$1260） vs 宣传语 `memberships from $29/month` | 本文**不作定价引用**。若引用写「官方文档价 €45/$50 起；sign-up flow 为最终价」（官方自注 prices are indicative only） |
| **D3** | **ZuluTrade Leader 两套报酬并存**：每日 Copier Activity Rewards（$1.00/$0.50/$0.30）**与** Classic Payment Scheme（0.5 pip／$5 per $100K）+ volume rebate | §6.8 只引 **P30** 作"反面参照"且**只说"存在按活跃度每日付费的报酬形式"**，不合并两套、不提金额细节；若必须写金额，加「以控制台当前 scheme 为准」 |
| **D4** | **zulutrade.com/leader-guide 整页 JS 渲染**：WebFetch 只得 title；P19/P30 系搜索引擎正文抽取（含中/韩/阿语镜像页一致） | 本文中 **P19、P30 一律标「待人工浏览器复核一次」**（已在 §6.2、§6.8 就地带注）。**上线前必须人工过一遍**；不得引用为"已逐字核对" |
| **D5**（**我方补，已并表 06 §D**） | **Darwinex risk-manager 页 D-Leverage 只给三档**：`<15 分钟 = 16.25`、`30–60 分钟 = 13`、`>60 分钟 = 9.75`；**15–30 分钟档原文缺失**；公式 `Lev(investor)=Lev(trader)×(target VaR/strategy VaR)×f` 里的 **`f` 官方未展开定义** | 02 §3.3 与本文附录 C 的 P18 行**按原文照抄三档，不擅自补第四档**；`f` 的语义标**待核**；不得自己编一个 `f` 的定义。若将来抄 Darwinex 架构做归一化，这两个缺口必须自己定死并公示 |
| **D6**（research-leaders 补） | **C2 Score 没有官方定义页** | 对外只能写「**推断 = 热度百分位 × 10（详情页字段吻合，满分 1000）**」；**不得引用 2011 年论坛旧口径**，也不得写成官方定义。本文正文不引 C2 Score 作论据 |

**另外两条抓取口径（06 §E）**：
- **只有 P14 有生效日（2026-07-04）**；其余一律「现行 / 页面无版本号，引用日期 2027-01-01」——**对外文案里不许给别的数字编生效日**。
- 06 的 ✅/◐/△/⛔ 四级抓取状态**不进对外文案**；对外只写"依据公开规则页/帮助中心（YYYY-MM 查询）"。

---

**END — DRAFT v0.5**
