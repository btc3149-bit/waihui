# 02 · 信任体系 / 业绩验证 / 风险指标 / 合规要求

**调研人**：research-trust ｜ **时间基准**：2027-01（信息检索时间 2027-01-01）
**用途**：为自建 SaaS 跟单信号平台（会员自助上架外汇 EA 信号，跟单者在券商 PAMM 侧操作）提供设计输入
**方法**：公开来源联网核实。**"已核实"= 有官方/一手来源 URL**；**"待核"= 无权威来源或需律师意见**；**"判断"= 本人基于已核实事实的推理，不等于法律意见**。

> 阅读顺序建议：先看 §0 结论，再按需查 §1–§5，最后照 §6 清单排期。

---

## 0. 结论摘要（先看这段）

**A. 业绩验证（工程上可完全解决，属于"能建就建"的护城河）**

1. 行业已经从"上传 statement"进化到"**券商侧只读拉取 + 交易权限密钥**"二段验证。Myfxbook 早在 2009 年就实现：用 **investor password（只读密码）** 直连券商抓原始历史 + 让你用**唯一 key 作为下单注释**下一笔单来证明主密码在你手上（[来源](http://blog.myfxbook.com/2009/11/30/verification-system-is-finally-here)）。
2. 只读密码不是信任的终点：Myfxbook 官方论坛 2010 年自曝，当年"自定义日期区间上传"可被用来**逐日挑选盈利日上传**，把回撤抹平（[来源](https://www.myfxbook.com/community/suggestion-box/fatal-flaw-track-record-verification/33132,1)）。**"账户页必须展示全量起止日期 + 是否自定义起始日"是硬要求**。
3. FX Blue 的**三级验证**是可直接照抄的产品模型：`Verified`（券商直连，用户改不了数据）／`Semi-verified`（EA 发布插件带防篡改，理论上仍可伪造）／`Unverified`（FTP 上传报表或**回测**，无法分辨真假）（[来源](http://api.fxblue.com/AboutVerification.aspx)）。FX Blue 条款还直白写了"我们不检查、不保证"（[来源](https://fxblue.com/about/terms)）。
4. 因此**平台必须自己成为"权威源"**，不要只做"Myfxbook 嵌入"。护城河 = 券商 API/只读拉取 + 逐笔成交对账 + 每日定时快照 + 快照哈希留痕 + 强制全历史。

**B. 指标口径（行业惯例已稳定，可直接采用）**

- 增长率必须**剔除出入金**（MQL5 官方公式为分段增长系数连乘，[来源](https://mql5.com/zh/forum/13341)）；简单用 (末-初)/初 会被大额入金/出金直接污染，**这是被造假最常见的技术漏洞**。
- 最大回撤定义：**净值/余额的峰谷最大跌幅**（cTrader Copy 明确"largest peak-to-trough decline in equity"，[来源](https://ctrader.com/de/faq/copy-trading)）。
- "入金负载/保证金占用" = 预付款 ÷ 净值 × 100（MQL5 终端官方定义，[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）——**这是最被忽视、却最能一眼看穿马丁的指标**。
- NFA 对"收益率"的硬口径：**扣净所有佣金费用、按月度复利计算、净收益 ÷ 期初净值**；不足 12 个月的业绩只许展示**累计**收益，不许年化（[来源](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)）；Collective2 页面正是照此执行（[来源](https://collective2.com/press/best-trading-strategies/2026-10)）。**建议直接采纳这条，它同时解决"新手信号年化后虚假繁荣"的问题。**

**C. 评级实践：可借鉴的三个"反造假"设计**

| 机制 | 出处 | 为什么有效 |
|---|---|---|
| **风险归一化（把不同人的风险拉到同一标尺）** | Darwinex Risk Engine 把每个策略的月度 VaR 统一压到 **3.25%–6.5%**（**异常档 1.375%–5.5%**，触发条件 La<3.5，见 §3.3），用两层机制（下单时算手数 + 持仓中动态减仓/部分平仓）（[来源](https://help.darwinex.com/risk-manager)、[来源](https://help.darwinex.com/es/target-var-adjustment?hsLang=es)） | 不看绝对收益，只看"同风险下的收益"，把"重仓赌一把"直接归零 |
| **归一化排名（百分位列 × 10）** | Collective2 的 C2 Score = 百分位排名 × 10，原始公式 proprietary（[来源](https://collective2.com/press/best-trading-strategies/2026-09)） | 强制分布，防止分数通胀；且不逐项透明反而减少刷分套利 |
| **平台自投 + 真金跟单量 + 手续费惩罚** | cTrader Copy 排名因子显式包含"自有资金越多越前、实盘投资者资金越多越前、收管理费/跟单量的策略**降权**"（[来源](https://help.ctrader.com/ctrader-mac/copy/strategy-list)） | 用真金白银当信号，且惩罚"靠高频刷量赚佣金"的利益冲突 |

**D. 合规（最重的部分，结论很硬）**

5. **EU/UK：自动跟单 = 组合管理（portfolio management），不是"社交工具"。** FCA 官方页面明确："copy trading 归为 portfolio or investment management where no manual input is clear from the account holder"，且**"客户自己设交易参数（想投多少、能亏多少）不改变定性"**，需组合管理牌照（[FCA 原文](https://www.fca.org.uk/firms/copy-trading)）。ESMA 2023 年 supervision briefing（ESMA35-42-1428）把三种定性路线（组合管理 / 投资建议 / 仅接单转单）的分野写成判例式问答：**逐笔需客户确认才不构成组合管理；设置时限内不确认就执行、或只允许"预设杠杆上限/止损"这类参数调整，仍属组合管理**（[ESMA 原文](https://www.esma.europa.eu/sites/default/files/2023-03/ESMA35-42-1428_Supervisory_Briefing_on_Copy_Trading.pdf)，段 27–33）。
6. **业绩展示在 EU 有硬杠**：过去业绩必须覆盖**最近 5 年**（不足 5 年则至少完整 12 个月），**不得作为沟通中最突出的元素**，须说明计算方法（ESMA 同上，段 41 的问句清单）。**未来业绩不得基于或引用模拟业绩**，且毛收益必须披露费用影响。
7. **零售 CFD 产品干预（EU，2018 起）**：杠杆上限 30:1（主要货币对）/20:1（非主要、黄金、主要指数）/10:1/5:1/2:1；**50% 保证金强平**；**负余额保护**；**禁止交易激励**；**标准化风险警告必须包含该券商零售账户亏损比例**（[ESMA 新闻稿](https://www.esma.europa.eu/mt/node/85445)）。ESMA 当时统计 **74–89% 零售账户亏损**（[来源](https://www.esma.europa.eu/node/84933)）。→ 平台上"风险提示"要写自己算出来的亏损比例，别写空话。
8. **US**：对客户账户有交易裁量权者必须注册 **CTA**（[NFA 官方](https://www.nfa.futures.org/members/member-resources/files/forex-regulatory-guide.html)）；CFTC 4.14 豁免中，"过去 12 个月客户 ≤15 人且不向公众自称 CTA"、"建议非针对特定客户账户定制"是口子（[NFA CTA 页](https://www.nfa.futures.org/registration-membership/who-has-to-register/cta.html)）。**NFA Rule 2-29 把"cherry picking"和"extracted performance"写成明文禁止项**（见 §1.3、§2）。
9. **AU**：自动跟单落在 **MDA（managed discretionary account）** 范畴 → 需 AFSL 授权 + 遵守 ASIC Instrument 2026/720 与 RG 179（[ASIC RG 179](https://download.asic.gov.au/media/rzkhdfs3/v2rg179-published-30-september-2026.pdf)、[ASIC 新闻](https://asic.gov.au/about-asic/news-centre/news-items/asic-updates-relief-for-managed-discretionary-account-service-providers)）。
10. **中国大陆：这是全篇最硬的一条。**
    - 外汇局 2026-07 官方宣传文："**目前，国家金融管理部门未批准任何机构在境内开展或代理开展外汇按金业务。一切网络炒汇平台在我国均不合法。组织者被追究法律责任，参与者不受法律保护。**"（[国家外汇管理局天津市分局](https://www.safe.gov.cn/tianjin/2026/0715/3089.html)）
    - 最高法**指导性案例 286 号（2026-12-28 发布，廖某强非法经营案）**：**未经许可"针对市场走势、投资可行性向客户有偿提供分析、预测或建议，以辅助、影响客户作出投资决策"就属于证券期货投资咨询业务**；连**出售"具有推荐购买功能的软件"**也被认定为非法投资咨询，按刑法 225 条第 3 项非法经营罪论处（[最高法原文](https://www.court.gov.cn/shenpan/xiangqing/521311.html)）。
    - 具体到外汇/期货"带单"：期货居间人直播喊单收费被判非法经营罪（[最高检](https://www.spp.gov.cn/spp/zdgz/202303/t20230328_609630.shtml)）；2026-10 余姚法院判"直播引流 + 付费会员群 + 群内推入场点位/止盈止损 + 晒盈利截图"构成非法经营罪（[检察日报 2026-12-22](https://szb.jcrb.com/html5/2026-12/22/content_151965_20127916.htm)）；2025-08 徐汇法院判"境外实盘 + 境内代理 + 直播间喊单"构成非法经营罪（[澎湃/徐汇检察](https://thepaper.cn/newsDetail_forward_34588602)）。
    - **判断（非法律意见）**：只要**面向中国大陆居民、以人民币/境内支付收费、提供可执行的交易信号**，这个业务在中国境内**没有合规路径**——不碰资金也照样可能同时踩"非法经营（非法期货/外汇保证金业务）+ 非法投资咨询"，若涉资金归集再加"非吸"。**唯一相对安全的形态是：主体与客群均在境外、平台不碰资金、平台不做"投资建议"只做工具/数据、券商自行承担 PAMM 侧适当性与合规。**（细节见 §4.4）
11. **平台连带责任有两把锁**：中国《民法典》1197 条"网络服务提供者知道或应当知道网络用户利用其网络服务侵害他人民事权益，未采取必要措施的，与该网络用户承担连带责任"（[最高检全文](https://www.spp.gov.cn/spp/ssmfdyflvdtpgz/202008/t20200831_478419.shtml)）；NFA 的"Responsibility for Promotional Material Produced by Others"（含**你链接/转载的第三方排名、超链接站点、用户评论**）。**→ 平台对信号方的宣传材料、昵称用语、"稳赚"话术必须事前机审 + 事后留痕 + 可举证已处置。**
12. **资金流是最大的风险开关**：平台**不碰跟单资金**（跟单在券商 PAMM 账户内完成）是最强的结构性隔离；一旦平台代收代付、设资金池、"统一入金再由平台分配"，在中国会直接把定性从"信息服务"推向"变相吸收资金/擅自经营金融业务"。**设计上应写成硬约束：平台不经手任何客户资金、不设任何形式的集中账户。**（见 §5.4）

---

## 1. 业绩验证方式：可靠性分级与伪造风险

### 1.1 四种验证方式对比（已核实事实 + 判断）

| 方式 | 机制 | 能防什么 | 防不住什么 | 可靠性 | 来源 |
|---|---|---|---|---|---|
| A. **只读密码（investor password）** | 信号方给只读密码，平台/第三方登录该 MT4/MT5 账户读历史与持仓 | 事后改报表、伪造报表 | ①只读密码也可能被改（换密码中断同步→隐藏当前亏损）②信号方只报"想让你看的那个账户"③只读密码泄露可被他人冒名顶替 | 中 | [FX Blue 条款 6.1–6.3](https://fxblue.com/about/terms)；[Myfxbook](http://blog.myfxbook.com/2009/11/30/verification-system-is-finally-here) |
| B. **statement 导入（htm/CSV/PDF）** | 用户自己导出报表上传 | 几乎没有 | 全部：可编辑、可只导有利区间、可导 demo、可导回测 | 低（≈不可信） | FX Blue 明确把"FTP 上传报表/回测"列为 **Unverified**（[来源](http://api.fxblue.com/AboutVerification.aspx)） |
| C. **券商直连（broker pull / API）** | 平台用只读凭据定时从券商服务器拉原始成交 | 伪造、选择性上传、篡改 | ①券商配合造假（FX Blue 自己承认"不能保证券商不操纵数据"）②换账户/换密码中途断开③入金"续命"型马丁 | 高（需持续性与断档检测） | [FX Blue Verified 定义](http://api.fxblue.com/AboutVerification.aspx) |
| D. **第三方验证（Myfxbook / FXBlue / Darwinex）** | 用第三方已验结果做背书 | 部分伪造 | 第三方本身也有等级差异（Myfxbook 有 verified/unverified；FXBlue 三级）；**外部平台数据不等同券商原始数据** | 中～高 | 同上；[niubang 对比（二手，2026-12 核对）](https://www.niubang.ai/learn/niubang-vs-myfxbook-fxblue-mql5-signals) |

**已核实的关键事实：验证必须"两段"**——光证明"这个账户的历史是真的"不够，还要证明"**这个账户确实是你的**"。Myfxbook 的解法：给用户一串唯一 key，让他用**最小手数开一笔单，把 key 写在订单注释里**，平台用只读密码连上去找到这条注释，才给"trading privileges verified"（[来源](http://blog.myfxbook.com/2009/11/30/verification-system-is-finally-here)）。**这个"挑战-应答"式打标成本极低，建议直接抄，且必须做成周期性（每 90 天复验一次）。**

MQL5 Signals 侧的对应机制：信号方需交出**投资者密码且在挂信号期间不能修改**，支持 MT4/MT5；终端统计里明确标注**模拟/真实**（"提供商在模拟账户上可以承受比在真实账户上更大的风险"）（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）。

### 1.2 可用作"验证等级"的设计（建议）

```
L0 自报        : 用户手填数字 / 上传图片。不可出现在排行与筛选。仅"草稿"。
L1 报表上传     : 上传券商 statement(htm/pdf/csv)。需与 L2 交叉核对后降级保留。
L2 只读密码直连 : 平台每日定时拉取，要求 ≥1 次/24h 成功，断档 >48h 打黄标、>7d 打红标并退出排名。
L3 券商 API 对账: 券商侧签名数据/API，逐笔 deal 与 platform 库比对，哈希落库（快照 + 每日账本）。
L4 L3 + 所有权   : 追加"key-in-order-comment"挑战通过 + 每 90 天复验 + 资金来源证明。
```
- **必须强制全历史**：起始日 = 账户首笔交易，**不允许自定义区间**；若要支持"分段展示"，必须同时并列显示全期数值，并显著标注"自定义起始日"（对照 Myfxbook 后来的做法：自定义起始日会在公开页顶部加 disclaimer，[来源](https://blog.myfxbook.com/author/admin/page/20/)）。
- **断档与"选择性在线"检测**：记录每日首次拉取时间戳；统计"仅在盈利日有数据"的异常（连续 30 天中，盈利日同步率 > 95% 而亏损日 < 50% 即预警）。
- **demo/real 强制绑定**：demo 信号可以用，但**禁止进真实排名与收订阅费**（MQL5/Collective2 均区分，见 §3）。

### 1.3 伪造与选择性展示手法清单（对手册 + 检测器）

| 手法 | 定义/出处 | 检测思路（建议实现） |
|---|---|---|
| **Cherry picking（选择性展示）** | NFA 明文定义："highlighting the performance of isolated accounts or isolated trades within an account"，"单一账户（如 model account）业绩不得展示，除非能代表所有合理可比的账户"（[NFA 指南 p.22](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)） | 强制全历史 + 强制"该信号方名下所有账户汇总"字段；页面禁止"仅展示最佳账户" |
| **Extracted performance（抽取某组件的业绩）** | NFA：只允许在披露文件写明该组件资金占比、且**整体业绩以同等显著度同时展示**的前提下使用，且必须明确标注"extracted"（[NFA 指南 p.18](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)） | 禁止"只算黄金那 3 个月的盈亏"；任何子集统计必须并列全量 |
| **逐日挑单上传 / 自定义起始日** | Myfxbook 论坛案例：只上传当日盈利，反复操作可得 2000% 虚假年化（[来源](https://www.myfxbook.com/community/suggestion-box/fatal-flaw-track-record-verification/33132,1)） | 只认券商直连；直连后校验首笔成交时间 = 开户时间 |
| **隐藏持仓/隐藏当前浮亏** | Myfxbook 社区复盘：该 EA 卖家"隐藏未平仓单 + 改密码降低 myfxbook 更新频率"，表面胜率极高，实际每笔先浮亏 90+ pips 再回本平仓（[来源](https://www.myfxbook.com/community/general/beware-ea-scam/523499,1)） | **必须展示 MAE 分布（每笔最大不利偏移）与当前未平仓浮亏**；弹出"未平仓持仓明细"必看项 |
| **入金续命型马丁** | 同一案例："赚 12k 就出金，下一单被砸再入金避免爆仓，所以绝对盈利很低但百分比收益 850%"（[来源](https://www.myfxbook.com/community/general/beware-ea-scam/523499,1)） | 算 **净入金 / 净值 / 累计出金** 三列；"累计出入金 vs 收益"必须同显示；标记"收益高但净入金<收益"异常 |
| **马丁/网格/爆仓风险隐藏** | 行业共识（无法给出单一权威定义，**待核**具体阈值）：手数递增、单方向多单堆叠、无止损、亏损单平均持仓时间远长于盈利单 | 见 §2.5 五项指纹 |
| **幸存者偏差** | 信号方只挂跑得好的那个账户/EA，烂的下架 | 平台侧保留"下架信号历史档案"，排行页展示"该信号方历史下架信号 N 个 / 平均寿命 X 天"（**这是差异化优势，需产品化**） |
| **曲线平滑** | 用大网格+小止盈制造类直线上升净值和 90%+ 胜率（详见 §2.5） | 胜率 >95% + 平均亏损/平均盈利比 >3 + 回撤极浅 → 强提示"疑似网格/马丁" |
| **模拟盘冒充实盘** | MQL5 明确标注模拟/真实并提示模拟风险更大（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)） | 由券商侧返回 account type，不采信用户自报 |
| **美分账户/极小资金放杠杆** | 同一 Myfxbook 案例提到"用 cent account"（[来源](https://www.myfxbook.com/community/general/beware-ea-scam/523499,1)） | 记录账户货币/最小单位；用"相对净值手数"而非绝对手数 |
| **只选有利的"月份区间"做年化** | NFA 禁止不足 12 个月年化（[来源](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)）；Collective2 页面按此执行（[来源](https://collective2.com/details/154300693)） | 所有年化字段强制带"已满 12 个月"门槛，否则显示"累计" |

### 1.4 平台侧"对账"设计要点（可直接进排期）

1. **双源对账**：只读拉取（近实时）+ 券商日终对账（T+1），差异率 > 0.1% 自动降级验证等级并通知运营。
2. **快照不可变**：每日 UTC 00:00 存 (equity, balance, open positions, floating P/L, margin) 的 JSON + sha256 上链/落日志，用于事后举证与争议处理。
3. **逐笔字段最低集**：deal ticket、开平时间（精确到秒）、品种、方向、手数、开平仓价、隔夜利息、手续费、magic number、comment、MAE/MFE。
4. **滑点与执行差**：MQL5 会公开"信号方价格 vs 订阅方成交价"的平均滑点（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）。**自建平台需要自己算这个，否则 subscriber 会替 signal provider 背执行风险**（ZuluTrade 直接在条款里写明"leader 与 copier 结果可能不同，ZuluTrade 对此亏损不负责"，[来源](https://www.zulutrade.com/leader-guide)）。
5. **"反悔期"技术留痕**：允许信号方改策略说明、改风险披露，但**修改历史必须留版本**（防止"先吹后改"）。

---

## 2. 核心指标：口径、公式、行业惯例

> 原则：**每个指标必须一屏内可解释**。ESMA 明确要求提供"清晰易懂的计算与展示方法说明"（[ESMA 文件，段 41](https://www.esma.europa.eu/sites/default/files/2023-03/ESMA35-42-1428_Supervisory_Briefing_on_Copy_Trading.pdf)）；NFA 要求 ROR 口径一致并可向监管举证（[NFA 指南](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)）。

### 2.1 收益类

| 指标 | 口径（建议） | 公式 | 来源/依据 |
|---|---|---|---|
| **时间加权收益率（去资金流污染）** | 必须剔除出入金影响 | MQL5 官方做法：按资金操作（入/出金）把历史切成若干段，求各段增长系数连乘 | MQL5 明确："增长率显示余额如何增长，通过计算防止存款/取款影响"，K = Π(各段 期末/期初)，涨幅 = (K−1)×100%（[来源](https://mql5.com/zh/forum/13341)） |
| **YTD / 年化** | 不可简单相加月度收益，必须**复利连乘** | YTD = (Π(1+r_month)) − 1 | MQL5 原文："计算 YTD 时使用复式比率…每个时间段增长被附加在之前累积增长总和之上"（[来源](https://mql5.com/zh/forum/13341)） |
| **年化收益率（展示）** | **仅当业绩 ≥12 个月** | (1+R)^(365/天数) − 1 或按 12 个月年化；**net of fees** | NFA：ROR 须扣净佣金费用、月度复利、净收益/期初净值；Collective2 因 NFA 规定，<1 年只展示"累计收益率"（[来源](https://collective2.com/details/154300693)） |
| **ROI（对投资者口径）** | 投资者视角已实现 ROI，含手续费 net | （权益 − 投入）/ 投入 | cTrader Copy 同时给"equity-based ROI"和"月度 ROI 图"，并声明 net of fees（[来源](https://ctrader.com/de/faq/copy-trading)）；MQL5 则用 ROI 单独计分（[来源](https://mql5.com/en/articles/3398)） |

**坑位提醒**：MQL5 官方就举了例——账户从 10,000 到 15,547（表面 +55%）但真实交易增长只有 10%，因为中间有大额入金（[来源](https://mql5.com/zh/forum/13341)）。**如果只展示"余额增长率"而不展示"去资金流增长率"，就是在帮造假。**

### 2.2 回撤类

| 指标 | 定义 | 公式/口径 | 来源 |
|---|---|---|---|
| **最大回撤 MaxDD** | 净值/余额从历史峰值到其后谷底的最大跌幅（peak-to-trough） | MaxDD = max_t [ (Peak_t − Trough_t) / Peak_t ]；建议**以 equity（净值）口径为主**（含浮动亏损），并同时给 balance 口径 | cTrader Copy："largest peak-to-trough decline in the strategy account's equity"；"Maximum drawdown is the worst such decline over the record; current drawdown is the open one"（[来源](https://ctrader.com/de/faq/copy-trading)）；MQL5 亦区分净值/余额取更劣者（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)） |
| **回撤持续时间（DD duration）** | 峰值到完全回到峰值的时间 | 天/月；同时给"当前处于回撤中的天数" | 行业惯例；cTrader 强调"最大回撤必须与策略年龄、交易笔数配对看"（5% 回撤在 30 天 20 笔 vs 2 年 800 笔意义完全不同，[来源](https://ctrader.com/de/faq/copy-trading)） |
| **回撤区间明细** | 起止日期、跌幅、峰谷绝对金额 | Collective2 直接给"Max peak-to-valley drawdown 2.23%，drawdown period Sept 12 – Sept 20"（[来源](https://www.collective2.com/details-list/141090071)） | → 建议照抄，**回撤不给时间/日期的平台基本没法被信任** |
| **当前浮动回撤** | 从历史最高净值到现在 | MQL5 有"最大净值回撤"；Collective2 有 "Current Slump as Pct Equity"（[来源](https://www.collective2.com/details-list/141090071)） | 用于抓"表面光鲜、当下水下 30%" |

### 2.3 风险调整收益

| 指标 | 公式 | 说明/阈值参考 | 来源 |
|---|---|---|---|
| **Sharpe** | (R_p − R_f) / σ_p | 年化口径需注明；行业常用年化 σ = 日 σ × √252 | 新华网投教："夏普比率 = [E(Rp) − Rf] / σp"（[来源](https://app.xinhuanet.com/news/article.html?articleId=d145aa47-dd99-4951-9064-e7fd805ccb2b)）；量化实践阈值 Sharpe >1 健康、0.5–1 警戒（[参考实现](https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/skills/strategy-dev-manager/references/strategy_metrics.md)，非权威但可作阈值参考） |
| **Sortino** | (R_p − MAR) / σ_downside | 分母只用**下行标准差**（只统计低于 MAR/负收益的样本） | 新华网投教给公式：分母为"收益列中小于无风险收益全部样本"的标准差（同上）；Sortino 是衡量对冲/私募基金的修正指标 |
| **Calmar** | 年化收益 ÷ |最大回撤| | 分子分母必须**同一区间**；建议 ≥3 年样本 | 百度百科（非权威但定义清晰）："卡玛比率=区间年化收益率÷区间最大回撤（取绝对值）"，并指出"区间长短不同会明显改变结果"（[来源](https://baike.baidu.com/item/%E5%8D%A1%E7%8E%9B%E6%AF%94%E7%8E%87/68124111)） |
| **回撤/收益比** | MaxDD ÷ 年化 | 风险收益比；cTrader 排名显式用 "Risk reward" | [cTrader](https://help.ctrader.com/ctrader-mac/copy/strategy-list) |
| **波动率** | σ(日收益) × √252 | 月度收益标准差亦可 | 通用 |
| **相关性** | 与基准（如 S&P500）相关系数 | Collective2 在页面给出 "Correlation to SP500 −0.0189"（[来源](https://www.collective2.com/details-list/141090071)） | **对组合型跟单者极重要（分散度），建议做** |

### 2.4 交易质量类

| 指标 | 公式 | 来源 |
|---|---|---|
| **胜率** | 盈利笔数 / 总平仓笔数 | ZuluTrade 页面直接展示 Win Rate + Profitable/Losing Trades（[来源](https://zulutrade.com/leader/TolGalen)） |
| **盈亏比（Payoff / W:L ratio）** | 平均盈利 ÷ 平均亏损 | Collective2 "W:L ratio 3.59:1"，同时给 Avg win / Avg loss（[来源](https://www.collective2.com/details-list/141090071)） |
| **Profit Factor** | 总盈利 ÷ 总亏损（绝对值） | Collective2 展示 Profit Factor（[来源](https://www.collective2.com/details-list/141090071)） |
| **期望值/笔** | 胜率×均盈 − 败率×均亏（扣手续费） | 通用；建议与"每笔净收益（含隔夜利息）"并列 |
| **平均持仓时间** | 均值；**必须分"盈利单均时/亏损单均时"** | MQL5 提供"平均持有时间"（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）；**分拆后才能抓"截断盈利、放任亏损"**（短盈长亏 = 典型马丁/网格特征） |
| **交易频率** | 周均笔数 | MQL5 "每周交易"（同上） |
| **最大连续盈/亏** | 最长连盈/连亏序列及金额 | MQL5 明确列出"最大连续盈利/最大连续亏损"（同上） |
| **MFE / MAE 分布** | 每笔订单生命周期内的最大有利/最大不利偏移 | MQL5 终端官方统计，并强调 MFE/MAE 分布图（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）；**MAE 尾部分布 = 识别"不设止损硬扛"的最有效工具** |
| **出入金记录** | 累计入金、累计出金、净值 | ZuluTrade 页面给 Deposit/Withdrawal（[来源](https://zulutrade.com/leader/TolGalen)） |
| **入金负载（保证金占用率）** | 预付款 ÷ 净值 × 100 | MQL5 官方定义："最大入金负载 = 预付款/净值*100…它代表交易的风险"（[来源](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）；ZuluTrade 也把 "exposure（最大同时持仓数/最大敞口）" 列为 ZuluRank 主因子之一（[来源](https://www.zulutrade.com/leader-guide)） |
| **管理规模** | 跟单者资金总额（live only） | MQL5 明确"订阅者资金仅反映真实账户资金"（同上）；cTrader 把它当排名因子 |
| **AUM / 正金跟单数** | 实盘投资者数、实盘资金 | cTrader 排名因子（[来源](https://help.ctrader.com/ctrader-mac/copy/strategy-list)）；ZuluTrade 给 AUM/Live Copiers（[来源](https://zulutrade.com/leader/TolGalen)） |

### 2.5 马丁 / 网格 / 爆仓风险的五项指纹（**判断**，建议做成自动标签）

> 依据：MQL5 "入金负载/最大回撤/MFE-MAE/连亏"官方字段 + Myfxbook 社区教训（隐藏浮亏 + 90 pips 逆势 + 入金续命）+ Darwinex"把 VaR 归一化"逻辑。**阈值为本人建议，需用真实数据回测校准（待核）。**
> **指纹③ 现在有行业官方背书**：Darwinex 的 **La（Loss Aversion）** 属性官方定义就是「**低于 3.5 时，你的亏损单被拖得比盈利单久得多**」（原文：`Por debajo de 3,5, tus posiciones perdedoras se prolongan mucho más que las ganadoras.`），并直接点名这**就是摊平、马丁、亏损后加注**（`promediar entradas a la baja, las martingalas o la duplicación de la apuesta tras una pérdida`）；La<3.5 会被降档到中风险区间（见 §3.3）。→ **「亏损单均时 ÷ 盈利单均时」这个比值业界已在用，且被当作可计算的属性（满分 10 分制）。**

1. **敞口/负载异常**：单账户同时持仓数 ≥ N（如 5）或最大入金负载 ≥ 60%（MQL5 官方口径），且胜率 > 90%。
2. **手数递增序列**：同方向连续亏损后手数倍增（检测 order 序列的手数比值 ≥1.5 连续 3 次以上）。
3. **逆势无止损**：亏损单平均持仓时长 / 盈利单平均持仓时长 ≥ 3；MAE 分布长尾（MAE/均盈 > 3 的订单占比 > 30%）。
4. **回撤与收益结构矛盾**：MaxDD < 5% 但 Calmar 高、且**当前浮动亏损 ÷ 净值 > 10%**（"隐藏的亏损在浮亏里"）。
5. **入金续命**：净入金 ≠ 累计收益，且入金时点与净值接近"margin call"的时点高度重合。

**呈现方式建议**：每个信号页固定一栏"**风险指纹**"：马丁倾向(高/中/低)、是否无止损、最大同时敞口、平均 MAE、是否曾入金补仓。**只展示分数不展示证据 = 不可信。**

**⚠ 裁定（2027-01，我方；写进 `05` v0.5 §2.5/§4.6/§8.2）：指纹"命中"不作拒绝上架的理由。**
起因：`05` 旧 §2.5 曾把"风险指纹命中"列进"可拒绝"情形，而 §4.6 的处置只是"打标 + 限制推荐位/低风险类目"，同一件事两条条款轻重不一（由 research-leaders 在 `07` 对表时发现）。**裁定：取"§2.5 改窄"，指纹只打标、只限流、只加警示条，不单独构成拒绝、也不构成"违规"。** 三条理由：
1. **阈值不是法定标准**。本文 §2.5 自己就写着"阈值为本人建议，需真实数据回测校准（待核）"。拿未校准、还会随公示版本调整的线当拒绝依据，对方问一句"为什么 60% 不是 61%"就答不上来。
2. **"命中即拒"= 平台自己制造幸存者偏差**——马丁/网格类被整批逐出，跟单者看到的样本被清洗过。这与本报告反复强调的"必须全量展示、不得只展示子集（§4.2、NFA cherry picking / extracted performance）"是**同一条底线**。我们没有资格一边要求信号方全量展示、一边自己清洗样本。
3. **风险高不是错，隐瞒风险才是。** 拒绝是对**欺诈/违规**（代客操盘、伪造历史、虚假宣传、拒不整改）的处置，不是对**风险高**的处置。行业亦如此：MQL5 给信号加事实型警示条（`80% of growth achieved within 5 days…`），**不删信号**。
→ 落地：`05` §2.5 改为「4 条可拒 + 1 条明确排除（指纹）」；§4.6 加"不单独构成拒绝、也不构成违规"；§8.2 增"拒不展示警示条 → 下架"；`07-onboarding-sop.md` §6.1 相应给出 **`D-01` 降级码（非拒绝码）** 并在审核 SOP 里写死「**拒信/通知模板里不得出现"命中指纹"**」。

---

## 3. 行业评级/排名实践：权重因子拆解

### 3.1 MQL5 Signals（MetaQuotes 官方）

- **官方字段**（[终端帮助](https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring)）：增长率（去出入金）、余额、盈亏、**可靠性（%"与其他信号相比的风险评估"，越高越可靠 → 本质是相对排名而非绝对风险值）**、周数（账户生命周期，非注册起算）、订阅者数、最大净值/余额回撤、最大入金负载、每周交易、平均持有时间、交易模式（模拟/真实）、杠杆、预期滑点、雷达图（算法交易占比=EA/脚本执行份额；最大入金负载；最大回撤）。
- **MQL5 社区流传的评分模型**（非官方，仅作参考）：五因子各 20 分：杠杆（1:1→20 分，500→0）、周增速（1%→20，15%→0）、MaxDD（≤20%→20，≥40%→0）、ROI（100%→0，200%→20）、存活周数（4 周→0，25 周→20），≤30 红/31–66 橙/>66 绿（[来源：MQL5 文章 3398](https://mql5.com/en/articles/3398)）。
- **可借鉴点**：①**"周数"按账户全生命周期计、不按注册计**（防"注册即巅峰"）②把"最大入金负载"放进主雷达（很多平台缺）③把"模拟/真实"、"预期滑点"作为一等字段 ④"可靠性"用**百分位相对排名**（比绝对值更难刷）。

### 3.2 ZuluTrade

- **ZuluRank 主因子**：成熟度（交易周数）、敞口（同时最多持仓）、回撤（从峰值跌幅）、表现（回报率/增长率等）（[官方 leader guide](https://www.zulutrade.com/leader-guide)）。
- **上榜门槛（欧洲表现页 top2000）**：≥8 周交易记录、**回撤 <30%（点数或净值口径）**、平均点数 >3 **或**平均回报 >0.015%（[来源](https://www.zulutrade.com/leader-guide)）。
- **Risk Score 1–5**："shown on a scale of 1 to 5, where 1 is lower risk and 5 is higher risk"，**计算依据为 Sharpe Ratio**（[leaders 页面](https://zulutrade.com/leader/Golden-Time-Zone-Trading)）。
- 其它：ZuluGuard（自动保护，监控持仓/撤跟）、Simulation（先用模拟跑）——见 [IC Markets 的白标说明](https://icmarkets.com/en/zulutrade?camp=68858)（二手，但为平台方描述）。**ZuluRank 原始公式不公开（待核进一步文档）。**
- **可借鉴点**：①**"平均点数/平均回报"双门槛**（防止靠极少大单撑收益）②硬性回撤熔断门槛（>30% 不许进榜）③风险分数用 Sharpe 单因子简化成 1–5（对散户友好）④**跟单者侧的保护机制（ZuluGuard 类）必须存在**。

### 3.3 Darwinex（最值得抄的架构）

- **DARWIN = 策略 × 独立风控层**；所有 DARWIN 的月度 VaR 目标区间统一为 **3.25%–6.5%**，投资人天然知道"买的是同一量级风险"（[官方](https://www.darwinexzero.com/docs/what-is-a-darwin)）。
- **Risk Engine 两层**：①下单时按当时市场状况算 DARWIN 应开手数；②持仓期间持续调整，必要时**部分平仓**以保证不超过目标 VaR（[官方](https://www.darwinexzero.com/docs/risk-engine)）。
- 公开的例子很震撼：某策略 2017 年 2–5 月 VaR 在 **40%–65%** 之间，而其 DARWIN 同期被压在 **3.25%–6.5%**（[官方](https://help.darwinex.com/darwin-vs-its-underlying-trading-strategy)）→ 平台明确写"Risk Engine 管理并标准化风险，但**不会消除风险**"。
- 商业与合规逻辑：Darwinex 自己给 DARWIN 分配 seed capital，并代为收取业绩费，因为"散户不能独立管理他人资金、也不能合法收业绩费"（[官方](https://www.darwinexzero.com/docs/en/what-is-a-darwin)）。
- **Risk Engine 的数学骨架**（[help.darwinex.com/risk-manager](https://help.darwinex.com/risk-manager)，2027-01 逐字核）：
  - 公式 `Lev(investor) = Lev(trader) × (target VaR / strategy VaR) × f`（Lev = leverage；`f` 官方未展开解释 → **待核**）；
  - **strategy VaR**：取「**交易者有市场敞口的最后 45 天**」为参考期；
  - **target VaR =（当前 VaR ÷ 近 6 个月最大 VaR）× 6.5%**；回溯窗口**最长 6 个月**，且以「**最大/最小 VaR 之比达到 2:1**」为停止条件（做不到 2:1 就直接取满 6 个月）；
  - **VaR Ratio = target VaR ÷ strategy VaR**（即 DARWIN 对策略的杠杆倍数），**每小时更新一次**；
  - 官方两个算例可直接抄来做规则自测：`(8%/12%)×6.5% = 4.33%`、`(9%/14%)×6.5% = 4.17%`；
  - 官方原句：「The minimum VaR may be lower than 3.25% in some exceptional cases at Darwinex's discretion.」
- **第二层是硬杠杆上限（D-Leverage）**：持仓 **<15 分钟 → 16.25**；**30–60 分钟 → 13**；**>60 分钟 → 9.75**（原文只给这三档，15–30 分钟档缺失 → 待核；已并表 06 附录 §D 的 **D5**，与"`f` 未解释"同条）。这层是「持仓中」的持续约束，不是下单时的一次性计算。
- **异常档 = 用「损失厌恶」做降档触发器（P18 扩展，2026 版原文）**：若策略的 **La（Loss Aversion，损失厌恶，满分 10）在过去 6 个月内任一时点 <3.5**，目标 VaR 区间由 **3.25%–6.5%** 改为 **1.375%–5.5%**（上限 6.5%→5.5%、下限 3.25%→1.375%，**区间由 2:1 放大到 4:1**）；**La 连续 6 个月 ≥3.5 后回到标准档**（[西语原文页](https://help.darwinex.com/es/target-var-adjustment?hsLang=es)，逐字核）。
  - **官方给的理由本身就是反马丁逻辑**：La<3.5 的策略会「**在资金下跌时反而加大敞口**」，其 VaR 可能在最坏时点冲破 6.5%，所以上限先压到 5.5% 给它留吸收尖峰的空间；下限同步降到 1.375% 是为了「**回撤后给它更大的恢复余量**（减少恢复期的被动平仓）」，并在回撤时「**复制更小的亏损**」。
  - **官方原文直接点名这个属性就是马丁/网格识别器**：「Por debajo de 3,5, tus posiciones perdedoras se prolongan mucho más que las ganadoras. Es una operativa típica de promediar entradas a la baja, las martingalas o la duplicación de la apuesta tras una pérdida.」→ **即「亏损单持有时长远长于盈利单」= 摊平/马丁/亏损后加注**。**这是行业用「持仓时长不对称」做马丁指纹的直接权威背书，对应本文 §2.5 指纹③。**
  - 历史沿革：**2019 年由固定 VaR 改为可变 VaR**；**2020 年设定 6.5% 月度 VaR 上限**（risk-manager 页底部 Past changes 两行原文）。
  - 商业侧对照（停靠 06 附录 P32）：投资人付 **1.2%/年管理费 + 20% 业绩费（季度、HWM）**，**provider 拿 15% 业绩费**；官方对分工的原话是「provider 决定买什么、什么时候买，**Darwinex 决定买多少**」。
- **可借鉴点**：①**风险归一化**（不是排名，是工程化地调仓）②把"标的指数化 + 起价 100"当产品语言（DARWIN quote = 从 100 起的累计收益，[官方](https://help.darwinex.com/what-is-a-darwin)）③明确"我们规范风险不等于替你做风控"④**把行为金融指标（La）做成"降档触发器"而不只是展示字段**——这是 5 家里唯一一家把"人的操作习惯"接进风控参数的（我们没法调手数，但可以**用同类指标决定 `是否进推荐位 / 是否给低风险标签`**，实现上等价）。

### 3.4 Collective2

- **C2 Score = 百分位排名 × 10**；原始分公式 proprietary 不公开；只统计"active + 公开可见 + 有当前 C2 Score"的策略（[来源](https://collective2.com/press/best-trading-strategies/2026-09)）。
  - **口径注（06 附录 P21，抓取状态 ◐）：官方未发布「C2 Score 公式」的定义页**。上式是**字段读数吻合推出的机制**：某策略详情页同时显示 `C2 Score 980` 与 `Popularity (7 days, Percentile 1000 scale) 980`（[示例页](https://collective2.com/details-list/151158312)）→ 与"百分位 × 10、满分 1000"一致。**对外引用时必须写成"推断"而不是"官方定义"**；**并且不得引用 2011 年论坛的旧口径**（06 附录 §D **D6** 同款口径）。
- 页面披露字段（可直接当"仪表盘字段清单"）：Sharpe / Sortino / **Calmar** / Max Drawdown（带日期区间）/ Win Rate / Profit Factor / W:L ratio / 平均持仓天数 / Correlation to S&P500 / 月度收益热力表 / 系统费与佣金是否计入 / **Monte-Carlo Risk of Ruin** / 自动化比例 / 策略年龄（天）/ 交易数（[来源](https://www.collective2.com/details-list/141090071)）。
- C2Star 认证 = 额外风控与低回撤，但平台明说"**C2Star 认证不等于低风险**"（[来源](https://collective2.com/details/154300693)）。
- **可借鉴点**：①**风险收益比指标组合拳**（Sharpe+Sortino+Calmar 同时给）②**业绩必须 net of system fee + 佣金**③**Monte-Carlo Risk of Ruin**（"亏 20/50% 的概率"）——散户最懂的表述 ④"<12 个月只许累计收益"的 NFA 纪律。

### 3.5 cTrader Copy（Spotware）

排名因子清单（官方帮助文档，[来源](https://help.ctrader.com/ctrader-mac/copy/strategy-list) + [中文版](https://help.ctrader.com/ctrader-copy/zh/account-and-strategy-page)）：
1. 交易时长；2. 交易活跃度；3. **盈利月数（正收益月数 − 负收益月数）**；4. Risk（风险评估）；5. **资金回撤（越低越前）**；6. 风险回报比（越高越前）；7. 投入的实盘投资者资金；8. 实盘投资者数量；9. **自有资金（provider 自己投的钱越多越前）**；10. **Fees（收管理费/跟单手续费的策略被降权，原文：`strategies that apply management fees and volume fees are downgraded in the rank calculation`）**；11. ROI（按选定区间排序）。
- **该页 Sorting→Rank 段的三个额外细节（2026 版原文，可借鉴）**：① **ROI 近期权重 > 历史权重**（"It is much more important for an investor to see strategies that are performing well now, not those that performed well previously"）→ **防"吃老本"**；② **equity-based ROI**："考虑策略方用了多少资金换来该 ROI"（如"每 1% ROI 用了多少自有资金"），取均值 → 这是"资金效率"而非单纯收益率；③ 排序为 **proprietary method**（不公开公式）。
- 其它产品化设计：跨券商跟单、每个策略独立跟单账户（资金隔离，一个策略回撤不影响另一个）、**止损跟单（stop copying）**、demo 可免费先跟（[FAQ](https://ctrader.com/de/faq/copy-trading)）。
- **可借鉴点**：①**"自有资金"作为排名因子**（把 skin-in-the-game 量化）②**手续费越高越降权**（"strategies that apply management fees and volume fees are downgraded in the rank calculation"——**原文已核，见 [Sorting → Rank 段](https://help.ctrader.com/ctrader-mac/copy/strategy-list)**：cTrader 明说"many traders consider the performance fee to be the fairest for investors"，故收管理费/量费者降权）③"盈利月数 − 亏损月数"（比胜率更稳健的持续性指标）④每策略独立资金账户。

### 3.6 评级设计的 5 条建议（**判断**）

1. **一个主分（百分位）+ 四个硬门（门槛）**：主分做排序，硬门做准入（如：≥8 周 / ≥100 笔 / MaxDD ≤30% / 验证 ≥L3）。ZuluTrade 的"双门槛 + 排名"是最省的解释成本方案。
2. **分数与"证据"必须同屏**：分数旁给"最大回撤 + 回撤区间 + 最大入金负载 + 平均 MAE"。
3. **不允许"付费置顶"**（或置顶必须标注并单独区块），否则违反 EU "fair, clear and not misleading" 与"ranking 不得被认为经监管批准"的惯例（NFA 对第三方排名的要求可类推：须披露排名基础与局限）。
4. **对"重仓赌一把"做负向惩罚**，而不是线性给分（MQL5 文章里"周增速 >15% → 0 分"就是这个思路，[来源](https://mql5.com/en/articles/3398)）。
5. **口径公开页**（公式 + 数据来源 + 更新频率 + 免责）。

---

## 4. 监管与合规

### 4.1 EU / UK

**（a）定性：自动跟单 = 组合管理**

FCA 官方页面（[https://www.fca.org.uk/firms/copy-trading](https://www.fca.org.uk/firms/copy-trading)）要点（原文）：

- "We classify copy trading as portfolio or investment management where no manual input is clear from the account holder."
- "Where the client sets trading parameters, such as the sum they wish to invest or are prepared to lose, **this will not affect the characterisation of the service as portfolio management**."
- 例外："Where no automatic order execution occurs because client action is required before executing each transaction, the activity performed will not amount to portfolio management. However… other investment services may still be relevant, **eg investment advice with personal recommendations, and reception and transmission of orders**."
- → 换言之：**平台/信号方**自动把信号变成客户账户的订单 = 组合管理；客户逐笔确认 = 可能是投资建议或仅接单转单。

ESMA 2023 年 copy trading supervisory briefing（ESMA35-42-1428，[PDF](https://www.esma.europa.eu/sites/default/files/2023-03/ESMA35-42-1428_Supervisory_Briefing_on_Copy_Trading.pdf)）的关键问答级要点：

- 段 27–29：组合管理 = MiFID II Art 4(1)(8) 的"按客户逐户授权以全权方式管理组合"；若客户在**每笔交易前**需动作，则该行为不应定性为组合管理；ESMA 2012 Q&A 9 已确立"自动执行信号 → 需组合管理授权"。
- 段 33：**给了时限让客户确认/修改/取消，超时自动执行 → 仍属组合管理**；**交易自动执行、客户只能给杠杆上限/止损之类具体指示 → 也可能属组合管理**。
- 段 35–36：信号本质上是"含上一笔交易特征的消息"，是否构成投资建议需**逐案判断**；若平台把信号转为"个人化推荐"→ 投资建议；若自动转成订单 → **组合管理**。
- 段 39–40：所有信息含营销必须 "fair, clear and not misleading"；提收益必须**同等显著度提示风险**。
- 段 41（问句清单，即成文的期望）：
  - 过去业绩"**不应是最突出的元素**"，应覆盖**最近 5 年**（不足 5 年则至少完整 12 个月周期内）；
  - 必须给出**计算方法说明**；
  - 未来业绩须基于合理假设 + 客观数据，**不得基于或引用模拟的过去业绩**；
  - 若为毛收益，须披露佣金、费用影响；须加"预测不是未来业绩可靠指标"的显著警示。
- 段 42–44：费用与收费须**事前**披露（ex-ante），符合条件时事后（ex-post）。
- 段 64–68：**信号方（copied trader）的报酬**可能落入 MiFID II 薪酬规则（若属 Art 2(1)(c)/(d) 的人员）；即便不落入，"避免/管理/披露利益冲突的一般义务"仍然适用；**若按交易量给信号方佣金，可能构成 inducement**，须按 Art 24(9)（及 24(8)）审查。
- 段 60 附近：产品治理要求 → **必须定义 target market**，并验证分销策略与目标市场一致。
- 段 670–754 区间： appropriateness 要求适用时，须有政策流程、留痕（记录适当性测试已完成、客户已被警告）。

**（b）零售 CFD 产品干预（EU 层面，2018 起，各国 NCA 已永久化）**

- 杠杆上限：**30:1 主要货币对 / 20:1 非主要货币对、黄金、主要股指 / 10:1 其他商品及非主要股指 / 5:1 个股及其他 / 2:1 加密**；
- **按账户的保证金强平规则：保证金达最低要求 50% 时强平**；
- **按账户的负余额保护**；
- **禁止提供交易激励（incentives）**；
- **标准化风险警告**，且须包含"该券商零售账户的亏损比例"。
  来源：[ESMA 最终措施新闻稿](https://www.esma.europa.eu/mt/node/85445)、[ESMA FAQ PDF](https://www.esma.europa.eu/sites/default/files/library/esma71-98-125_faq_esmas_product_intervention_measures.pdf)。背景数据："74–89% of retail accounts typically lose money…average losses €1,600–€29,000"（[ESMA](https://www.esma.europa.eu/node/84933)）。
- FCA 侧：2019 年起永久限制零售 CFD，并 2025 年点名 finfluencer 推广"copy trades / managed accounts / daily trading tips"导致"90,000+ 人在 4 年内亏约 £75m（仅一家公司）"（[FCA 新闻稿](http://www.the-fca.org.uk/news/press-releases/fca-warns-investors-cfds-risk-losing-out-protections)）。→ **平台上"每天带你做单"这类营销素材在 EU/UK 就属于高风险靶点。**

**（c）待核**：某些二手来源把"CySEC Circular C504"称为 copy trading 相关通函（例：[lexyomlaw 汇总](https://lexyomlaw.com/blog/compliant-copy-trading-product-design)）。但 C504 的一手描述是"ESMA Guidelines on certain aspects of the MiFID II appropriateness and execution-only requirements（ESMA35-43-3006）"（[二手转述](https://fivecomply.com/?p=2905/)）。**结论：C504 应视为"适当性/仅执行"指引的塞浦路斯落地，不是 copy-trading 专门通函 —— 引用时不要写错来源，具体编号归属待核。**

### 4.2 美国

| 事项 | 规则 | 来源 |
|---|---|---|
| 谁算 CTA | "for compensation or profit, advises others, directly or indirectly, as to the value of or the advisability of trading futures, options on futures, **retail off-exchange forex**, or swaps" | [NFA CTA 注册页](https://www.nfa.futures.org/registration-membership/who-has-to-register/cta.html) |
| 账户裁量者必须注册 | "**a person or entity exercising trading authority over a customer's forex account must register as a CTA**"；且管理/有裁量的 CTA 必须是 NFA 会员 | [NFA Forexm Regulatory Guide](https://www.nfa.futures.org/members/member-resources/files/forex-regulatory-guide.html) |
| 豁免（CFTC 4.14） | ①过去 12 个月给 **≤15 人**建议且**不以 CTA 身份对公众宣传**；②建议**不是基于/不针对**特定客户账户或客户情况；③注册机构且建议仅附带其业务（如法律、会计）；④提供的是常规/标准化建议（**待核**：第①项"≤15 人"与"不公开宣传"是**同时**满足的条件） | [NFA CTA 页](https://www.nfa.futures.org/registration-membership/who-has-to-register/cta.html) |
| 广告/业绩真实 | **Cherry picking**：单一账户或单笔交易业绩不得展示，除非代表所有合理可比账户；**Extracted performance**：仅限披露文件已写明该组件资金占比、且整体业绩同等显著展示，并须标注；**Testimonial**：须"不具未来指示性"、付费须标注、须代表全部可比账户；**第三方排名**：须披露排名基础与局限（如"仅提交数据者被评级"）、须以同等显著度讨论亏损风险、须声明"过往非未来必然"、**不得暗示排名经行业官方认可** | [NFA 宣传材料指南 PDF（2025-12 版）](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf) |
| 假设/模拟业绩 | Rule 2-29(c) + Interpretive Notice 9025：须带 4.41 式免责声明、**免责须与业绩同等显著（字号不小于）**、须说明假设（初始资金、利润再投、佣金、管理/激励费、计算方法）；**已有 3 个月真实业绩的策略，原则上不得展示假设业绩**（除 (c)(6) 例外）；**不足 12 个月真实业绩时，免责声明须紧接在假设业绩之前** | [NFA 指南](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)、[9025](https://www.nfa.futures.org/rulebooksql/rules.aspx?RuleID=9025&Section=9) |
| ROR 口径 | 扣净所有佣金费用；**按月度复利**；净收益 ÷ 期初净值；不得使用使收益率"显著高于 Part 4 方法"的算法；链条一致可核 | [NFA 指南](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf) |
| 记录与举证 | 用假设业绩者须能向 NFA 证明其计算依据（"be prepared to demonstrate the basis"），须保存文档 | [NFA 9025](https://www.nfa.futures.org/rulebooksql/rules.aspx?RuleID=9025&Section=9) |

**US 结论（判断）**：如果平台让客户账户跟随信号自动下单，且对客户收取订阅/业绩/管理费，在美国很可能被认定为 **CTA（对 forex 有裁量 / 间接建议）** → 需 NFA 会员与注册。走 4.14 豁免极不稳（"≤15 人"+"不公开宣传"不可兼得于公开 SaaS 平台）。

### 4.3 澳大利亚

- **MDA 定义与监管**：MDA 是"客户组合资产由 MDA 服务提供者**以全权方式**逐户管理"的服务；提供 MDA 须持 **AFSL，且授权范围须包含"MDA services 的特定产品授权"**，并遵守 **ASIC Instrument 2026/720** 与 RG 179 的条件（如客户资产所有权、外部 MDA 管理人/托管人安排、投资方案 bounds 与授权书、定期报告）（[RG 179（2026-09-30 发布）](https://download.asic.gov.au/media/rzkhdfs3/v2rg179-published-30-september-2026.pdf)）。
- **2026 年的最新变化（对平台有信息价值）**：ASIC 以 Instrument 2026/720 替换 2016/968，不实质改变豁免条款，但①部分 FSG 内容要求移入 investment program ②不合规通知 ASIC 的时限**从 10 天放宽到 30 天**（内容改为"重大细节"）③**取消季度报告、改为电子访问账户信息**（[ASIC 新闻](https://asic.gov.au/about-asic/news-centre/news-items/asic-updates-relief-for-managed-discretionary-account-service-providers)）。
- **判断**：自动跟单在 AU 落入 MDA 框架 → 需 AFSL。**"信号只是建议、每个信号要客户确认"** 才可能避开 MDA（与 FCA/ESMA 同构）。

### 4.4 中国大陆（重点，也是硬约束）

**（1）事实：外汇保证金业务在境内无获批主体**

- 国家外汇管理局天津市分局 2026-07-15 官方宣传："**目前，国家金融管理部门未批准任何机构在境内开展或代理开展外汇按金业务。一切网络炒汇平台在我国均不合法。组织者被追究法律责任，参与者不受法律保护。**"并列出常见骗术："**取得境外金融监管机构许可**""投资专家/大V操盘""**人拉人发展下线**""以投资公司/外汇平台为名""资金安全存取便捷（收款人往往不是平台公司）""使用正规交易软件（实为对赌虚盘）""门槛低收益高"（[来源](https://www.safe.gov.cn/tianjin/2026/0715/3089.html)）。
- 官方披露的两类典型案例：①以个人本外币兑换特许资质搭平台做"内盘"，重庆高院终审**诈骗罪无期**；②承诺返本 + 20%–300% 收益，非法集资 19.2 亿，**集资诈骗罪/非法吸收公众存款罪**（同上，[12309 同案通报](https://www.12309.gov.cn/12309/C015/1967470252732362753.html)）。

**（2）法律依据（只写我能核到原文的）**

| 规范 | 要点 | 来源 |
|---|---|---|
| 《外汇管理条例》第 45 条 | 私自买卖外汇、**变相买卖外汇**、倒买倒卖外汇或非法介绍买卖外汇数额较大的：警告、没收违法所得、罚违法金额 30% 以下；情节严重 30% 以上等值以下；构成犯罪追刑责 | [外汇局陕西分局公开全文](https://www.safe.gov.cn/shaanxi/file/file/20170728/57e4e1e9bb4b441bb22a3449672aa661.doc) |
| 同条例第 46 条 | **未经批准擅自经营结汇、售汇业务**（含"经营结汇、售汇业务以外的其他外汇业务"按同款处罚）：没收违法所得、罚 1–5 倍或 50 万–200 万，情节严重停业整顿/吊证，构成犯罪追刑责 | 同上 |
| 《刑法》225 条 | (三) 未经批准非法经营证券、期货、保险业务，或非法从事资金支付结算业务；(四) 其他严重扰乱市场秩序行为 | 同上文引用（[外汇局江西分局普法文](https://mp.weixin.qq.com/s?__biz=MzI1MDMzMzkwMQ==&mid=2247579206&idx=2&sn=b8e06e36b8d1a8546f104b5bdaf8d728)） |
| 两高《关于办理非法从事资金支付结算业务、非法买卖外汇刑事案件适用法律若干问题的解释》第 2 条 | 违反国家规定，实施**倒买倒卖或变相买卖外汇**等，扰乱金融市场秩序，情节严重，依 225 条**第（四）项**以非法经营罪定罪 | 同上（外汇局江西分局普法文引用） |
| 最高法《关于审理骗购外汇、非法买卖外汇刑事案件具体应用法律若干问题的解释》第 3 条 | 在外汇指定银行与中国外汇交易中心及其分中心**以外**买卖外汇，扰乱秩序，具有①**非法买卖外汇 20 万美元以上**②**违法所得 5 万元以上**，按 225 条（三）项定罪 | 同上（同上引用，二手转述，**原文待核**） |
| 《期货交易管理条例》相关禁止 | 法院在 孙某阳案 中援引："《外汇管理条例》《期货交易管理条例》等均规定，禁止任何机构和个人未经批准擅自组织境外期货、外汇保证金交易" | [乌鲁木齐中院案例](http://wlmqzy.xjcourt.gov.cn/article/detail/2024/08/id/8059362.shtml) |
| 非法集资司法解释（2010 通过，2021-12-30 修正，**2022-03-01 施行**） | 第 1 条"四性"（非法性/公开性/利诱性/社会性）；第 2 条列举 12 类行为，其中**第（九）项"以委托理财、融资租赁等方式非法吸收资金"** | [最高法官网](https://www.court.gov.cn/fabu/xiangqing/346901.html) |
| 《民法典》1197 条 | 网络服务提供者知道或应当知道网络用户利用其网络服务侵害他人民事权益，未采取必要措施，**与之承担连带责任** | [最高检全文](https://www.spp.gov.cn/spp/ssmfdyflvdtpgz/202008/t20200831_478419.shtml) |
| 《证券、期货投资咨询管理暂行办法》第 2、3 条 + 《证券法》160 条 | 从事证券、期货投资咨询须取得许可；未经许可任何机构和个人不得从事该办法第 2 条所列各种形式 | [最高法 指导性案例 286 号](https://www.court.gov.cn/shenpan/xiangqing/521311.html) |
| 《证券期货投资者适当性管理办法》（**证监会令第 130 号**，2016-12-12 公布；2020-10-30 经证监会令第 177 号修订） | 见下方（3） | [证监会](https://www.csrc.gov.cn/csrc/c106256/c1653849/content.shtml) |

**（3）最高法 指导性案例 286 号（2026-12-28 发布）—— 对本项目最关键的一份裁判文件**

> 裁判要点（原文摘录）：
> 1. 从事证券、期货投资咨询业务，依法应当经国家证券监督管理机构许可。未经许可擅自从事的，属于**刑法 225 条第 3 项**规定的"未经国家有关主管部门批准非法经营证券、期货业务"，情节严重构成**非法经营罪**。
> 2. 讲授基础概念、交易规则、风险知识、法律法规（**不涉及走势/投资可行性的分析、预测或建议**）→ 属"知识培训"，无需许可；**针对市场或特定产品的走势、投资可行性等，向客户有偿提供分析、预测或建议，以辅助、影响客户作出投资决策的 → 属证券、期货投资咨询业务**。
> 3. 以知识培训之名行无许可咨询之实，情节严重的，以非法经营罪论处。
>
> 本案中，"**制作、出售具有股票购买推荐功能的软件**"也被认定为"有偿经营证券、期货投资咨询业务"（个人违法所得 9100 万余元，判 8 年、罚金 1 亿）（[原文](https://www.court.gov.cn/shenpan/xiangqing/521311.html)）。

**（4）"带单/喊单"类已判案例（说明执法尺度，全部为不涉及外汇保证金实体盘的"纯信息服务"形态）**

- **2023-02-07 上海奉贤法院**：期货居间人网络"喊单"诱导交易 → **非法经营罪**（有期徒刑 1 年/8 个月 + 罚金 + **3 年禁业**，全国首个入刑的期货居间人非法经营期货交易咨询案）（[最高检](https://www.spp.gov.cn/spp/zdgz/202303/t20230328_609630.shtml)）。
- **2026-10-27 浙江余姚法院**：短视频打造"期货大佬"人设 → 直播引流 → 付费会员群（月费 598→998 元）→ 群内推"具体交易品种、入场点位、止盈止损、持仓比例" → 定期晒盈利持仓截图 → "拜师费 5 万元"（签"自愿赠予"）→ **非法经营罪**（2 年 2 个月 + 罚金 100 万，与前罪并罚执行 3 年 2 个月）（[检察日报 2026-12-22](https://szb.jcrb.com/html5/2026-12/22/content_151965_20127916.htm)）。
- **2025-08-22 上海徐汇法院**：未获境内期货经营资质，充当境外平台境内代理，直播间喊单、分发开户链接、对接出入金、结算跨境佣金 → **非法经营罪**（2 年 6 个月 + 罚金 80 万）。（判决时明确"交易是真的、客户盈亏自担"仍构罪）（[澎湃/徐汇检察](https://thepaper.cn/newsDetail_forward_34588602)）。
- **2025-10 北京朝阳法院**（CSRC 典型案例）：百万粉网红租豪车打造"富二代"人设，付费入群"精准荐股"，涉案 1000 万+ → **非法经营罪** 2 年 6 个月 + 罚金 1500 万（[证监会重庆局](https://www.csrc.gov.cn/chongqing/c106400/c7655024/content.shtml)）。
- **境外黄金/外汇保证金非法经营**：乌鲁木齐案（境外黄金合约 + 杠杆 + 高额佣金，2016–2020 期间 3820 万）→ 主犯**非法经营罪 7 年**，二审维持（[乌鲁木齐中院](http://wlmqzy.xjcourt.gov.cn/article/detail/2024/08/id/8059362.shtml)）。

**（5）判断：三条法律红线与"边界"**

- **红线 1（业务本身）**：面向境内居民提供外汇保证金交易的"组织/代理/通道"→ 违反外汇管理条例 + 期货交易管理条例，实务按非法经营罪处理（孙某阳案、徐汇案）。
- **红线 2（有偿投资建议）**：**只要"有偿"+"针对具体交易的点位/方向/止损建议"**（无论人工还是软件生成的推荐功能），就落入 286 号确立的投资咨询范畴——**"卖带推荐功能的软件"本身都算**。平台若对信号订阅抽成/收会员费，则"有偿"成立时点很危险。
- **红线 3（资金与人数）**：若形成"资金归集/代客理财/承诺收益/发展下线分成"→ 触发非法吸收公众存款（四性 + 委托理财项）甚至集资诈骗；"人拉人发展下线"被外汇局列为典型骗术之一。
- **"纯信息服务"的界线**：286 号划的线不是"是否给人建议"，而是"**是否针对市场走势/投资可行性有偿给出分析、预测、建议以影响投资决策**"。→ **平台若要贴近红线内，必须做到：不推荐具体品种/点位、不给"跟单建议"、不做收益预测、不承诺、不收与交易决策挂钩的费用、不发展下线分成。** 但**这又与"跟单信号平台"的商业本质直接冲突**（信号就是可执行的交易建议）。
- **因此：面向中国大陆居民的"外汇保证金 + 跟单信号"业务，本报告认为当前不存在合规路径。**（判断，非法律意见；具体定性请以律师出具的正式意见为准，**待核**）

**（6）关于 PAMM 的额外风险点（**待核**）**

- PAMM 结构本身在境内无对应持牌形态；"在券商 PAMM 侧操作"意味着资金进入境外券商账户、由信号方（或其关联）以 PAMM 管理人身份获得交易授权。境内居民跨境投资外汇保证金 + 授权他人管理 → 同时涉及：外汇管理（个人年度便利化额度不得用于境外证券/衍生产品投资，**具体条款待核**）、境外券商境内展业的非法经营风险、"代客理财"定性。
- 若平台"撮合"会员与 PAMM 管理人（介绍、审核、排名、收费、结算），平台可能被视为"非法介绍买卖外汇"（外汇管理条例 45 条原文包含"**非法介绍买卖外汇**"）——**这是平台角色在境内最容易被命中的条文之一**（判断）。

### 4.5 用户适当性：典型做法对照

| 做法 | 中国（证监会令 130 号，2022 修正） | EU/UK | 平台可落地设计 |
|---|---|---|---|
| 分类 + 分级 | 投资者分专业/普通；**普通投资者在信息告知、风险警示、适当性匹配方面享有特别保护**（第 7 条）；产品/服务须分级（第 15、16 条；分级考虑**杠杆情况**、结构复杂性、最低金额、跨境因素等） | MiFID II  appropriateness（非建议类服务）/ suitability（建议与组合管理）；ESMA 要求 policy+留痕 | 跟单者必须有 **风险等级标签**；信号必须有 **风险等级**；两者做匹配，不匹配不给开通 |
| 主动要求买高风险 | 第 19 条：告知不适合后客户主动要求 → 须确认其**不属于风险承受能力最低类别** + **特别书面风险警示** + 客户坚持 | 需执行 appropriateness，可为 execution-only（但若组合管理则须 suitability） | "**二次确认 + 录音/时间戳 + 不可跳过**"；最低等级禁止开通 |
| 高风险产品的特别注意义务 | 第 20 条：面向普通投资者销售高风险产品，应"**制定专门工作程序**、追加了解信息、告知特别风险点、**给予更多的考虑时间**、增加回访频次" | 适当性 + 产品治理 + 目标市场 | → **这就是"冷静期"的法规依据**：可设 T+N 冷静期（如开通跟单后 24–72h 生效或可撤回）。**处罚：第 22 条六项禁止性行为（含"就不确定事项提供确定性判断"）** |
| 告知事项 | 第 23 条：可致本金亏损事项、**可能超过原始本金损失**的事项、机构自身状况变化、限制解除权期限、适当性匹配意见 | 风险警告标准化（EU CFD 须含"亏损账户比例"） | 首次开通前的"**风险确认清单**"：逐项打勾（不是一键同意） |
| 书面留痕 | 第 24 条：告知警示内容真实准确完整、**书面送达并由投资者确认已充分理解和接受**；发生纠纷时**机构举证**（问答部分明确："要求其在与普通投资者发生纠纷时提供相关资料，证明其已履行相应义务"） | ESMA 要求记录适当性评估 | **所有同意动作必须可导出为证据包**（时间、IP、版本号、文案快照、设备指纹） |
| 杠杆/亏损限制 | 无统一上限（境内无合法外汇保证金业务） | EU：30:1–2:1；50% 强平；NBP | 平台侧：跟单者级 **杠杆上限、最大单笔亏损、最大总回撤自动停止跟单（stop-copy）、负余额保护须由券商提供** |
| 撤销/退出 | 第 20 条"更多考虑时间" | MiFID 撤回权不适用 CFD（**待核**） | 随时"停止跟单"并平掉波动头寸（cTrader Copy 的产品行为可参考） |

---

## 5. 平台自身风控处置机制

### 5.1 违规类型 → 发现手段 → 处置阶梯（**判断+行业实践**）

| 违规 | 发现手段 | 处置 |
|---|---|---|
| **刷单/对冲洗手续费**（自己账户间对敲、开对倒单刷量） | 同一 IP/设备/银行账户关联；同品种多账户对向开单；成交量/点值异常；佣金流向分析 | 佣金取消、封禁、扣保证金；若涉返佣套利移交风控与法务 |
| **对赌/带单反向操作**（自己先开再喊单反手、抢跑） | 信号方自有实盘与发布信号的时间序列比对；成交时间差 < 数百毫秒异常；平台侧与 broker 侧对同一账户下单的前后留存 | 立即停信号、冻结分成、追溯赔付、永久拉黑（**"抢跑/running ahead"在 ESMA 语境下属利益冲突违法行为，见 §4.1 段 64–68 的 conflict of interest 义务**） |
| **虚假宣传/收益夸大** | 关键词机审（"稳赚""保本""无风险""月收益 x%""翻倍"）；截图 OCR 与平台真实数据比对；NFA cherry-picking 规则做审核 checklist | 下架内容 + 扣分 + 强制整改；重复 → 摘除排名/取消资格 |
| **拉人头/多级分成** | 邀请码树状深度分析；"推荐奖励"层级 >2 级即黄灯；资金/奖励是否与实际交易脱钩 | 禁止多级返佣（在中国这是非吸/传销的关键认定要素之一） |
| **马丁/爆仓风险未披露** | §2.5 五项指纹自动打标 | 强制加风险标签、限制排名、限制"新客可跟"；严重者下架 |
| **选择性展示** | 起始日 ≠ 首笔成交；断档；只挂某子账户 | 强制全量展示或下架；标注"custom start date" |
| **信号方募资/代客操盘**（私自收钱、开"福利群"） | 站外引流关键词、收款信息检测、举报通道 | 立即封号 + 保全证据 + 移交法务（**这是把平台拖入刑事风险的首要来源**） |

### 5.2 平台是否承担连带责任

- **中国**：《民法典》1197 条（知道或应当知道 → 未采取必要措施 → 连带责任）（[最高检全文](https://www.spp.gov.cn/spp/ssmfdyflvdtpgz/202008/t20200831_478419.shtml)）。"应当知道"意味着**平台有主动审核义务**：不能以"用户自行发布、我们不知情"作为免责。→ 必须有：**审核动作留痕、举报响应时限、处置记录、公示规则**（可举证"已采取必要措施"）。
- **US**：NFA 有专章"**Responsibility for Promotional Material Produced by Others**"（含会员对由他人制作、购买线索、文章转载、社交媒体用户评论的合规责任），并明确"会员对超链接站点内容在特定情形下负责"（[NFA 指南](https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf)）。
- **EU/UK**：若平台本身构成投资公司，signals 来自第三方（out sourcing / agency / 雇佣 / 商业合同 四类关系，ESMA 段 22），外包并不转移责任，须履行**外包（critical or important functions）**要求并对第三方授权/适当性负责（ESMA 段 20、22 及脚注 21）。FCA 侧受 authorisation + 合同自由度影响（**若平台为非持牌主体，则根本不能做**）。

### 5.3 免责声明与用户协议要点（可直接做成模板的清单）

**必做（12 条）**
1. 平台角色声明：仅提供技术与信息服务，**不代客理财、不代客下单、不接受资金、不做全权委托**（须与实际资金流一致，否则是虚假免责）。
2. 风险揭示：外汇/CFD/杠杆交易可致**本金全部或超过本金的损失**（对应证监会令 130 号第 23 条"可能超过原始本金损失"，[证监会](https://www.csrc.gov.cn/csrc/c106256/c1653849/content.shtml)）；含"过去业绩不代表未来"（NFA/ESMA 惯用表述）。
3. **亏损账户比例披露**（EU CFD 硬要求）：平台自己统计并展示"跟单用户中 X% 处于亏损"（[ESMA 措施](https://www.esma.europa.eu/mt/node/85445)）。
4. 业绩口径说明：计算方法、是否扣费、是否复利、是否含佣金/滑点、样本区间、不足 12 个月不得年化（NFA + Collective2 做法）。
5. **无荐股/不构成投资建议**：但注意——在境内写这句话不能改变 286 号下的定性（判断）；在 EU 也不能改变"自动执行 = 组合管理"的定性（FCA 明确"客户设参数不改变定性"）。
6. **第三方数据来源声明**：若接 Myfxbook/FXBlue，须声明其为第三方、平台不保证其准确性、并披露验证等级差异（FXBlue 自己都写"不检查、不保证"）。
7. 信号方（发布者）**义务清单**：真实身份、真实业绩、不得代客操盘、不得站外收款、不得承诺收益、不得删改已发布历史。
8. 平台免责与限责范围（**但不能用于规避监管义务**；NFA 明确："试图免除对宣传内容责任的免责声明"属典型违规）。
9. 处置权条款：平台有权在违规时无预警下架/封禁/冻结分成，规则须**事前公示**。
10. 纠纷解决与举证：用户同意平台导出同步日志/快照作为证据（对应证监会 130 号"机构举证"要求）。
11. 未成年人/受制裁地域/受限国家列表与开户地区合法性声明（**但"我们不做英国客户"是合规政策，不能替代牌照**）。
12. 明确与其他主体（券商/PAMM 管理人）的关系：**平台不是券商、不是 PAMM 管理人**，投资者与券商之间是独立法律关系（ZuluTrade 的做法："Trades generated through ZuluTrade system are not the responsibility of Raw Trading Ltd and do not constitute general or personal advice"，[来源](https://icmarkets.com/en/zulutrade?camp=68858)）。

**避免**
- "跟单必赚""老师稳赚""保本""零风险""日收益 X%""内部消息"（外汇局列出的骗术语、286 号/余姚案的事实要件）。
- 用"历史回测"当"实盘"（NFA 把回测与报表上传并列为 Unverified；[FXBlue](http://api.fxblue.com/AboutVerification.aspx)）。
- 把第三方排名表述为"经监管机构认可"（NFA 明确不得暗示）。

### 5.4 资金流向：碰钱 vs 不碰钱（合规影响，**判断**）

| 设计 | 法律与业务影响 |
|---|---|
| **平台不碰资金**：跟单在券商 PAMM/跟单账户内完成，平台只做展示、验证、统计、撮合"信息"、收取 SaaS 订阅费（向信号方或跟单者收，且与交易量解耦） | 最接近"纯信息服务"。①规避"变相吸收资金"（非法集资四性中的"未经许可吸收资金"）②规避"资金池/挪用"③第 45 条仍可能命中"**非法介绍买卖外汇**"（若被认定为撮合交易）④EU/US/AU 仍面临"自动执行 = 组合管理 / CTA / MDA"定性 |
| **平台碰资金**（代收代付、统一入金、内部划转、代持、与信号分成） | 在中国几乎必然被认定为"以委托理财方式非法吸收资金"（2022 解释第 2 条第（九）项）→ 刑法 176 条；若涉承诺收益/资金去向不明 → 192 条集资诈骗（两地官方案例均为这一类） |
| **平台设"平台内余额"** | 一旦可充值、可提现、可互转，即使只是"记账"，仍会被认定为**资金池**（风险等级≈碰钱） |
| **平台收业绩分成（performance fee）** | 与交易盈亏挂钩的收费 → 强化"代客理财/分润"外观，且 EU 侧触发 inducement/conflict 审查（ESMA 段 68）；建议平台只收**固定订阅费**，且**与收益/交易量脱钩** |

**推荐架构（合规最优）**：`信号方 → 平台（验证/展示/统计/订阅）→ 券商 PAMM（签约、开户、适当性、执行、资金托管由券商完成）`；平台**不签资金合同、不代收代付、不接触账户密码以外的任何凭据、不收分润**。

### 5.5 平台规则层的反造假硬条款（已核实一手，可直接抄成平台规则）

> 本节与 `01-overseas-platforms.md`（research-leaders）交叉核对后补入；两条规则页我都已亲自抓原文核对。

**（a）MQL5 Signals 规则（[原文](https://www.mql5.com/en/signals/rules)，条款号已核）** —— 这套条款几乎就是"防套娃/防换马甲/防隐藏"的完整答案：

| 条款 | 内容 | 对我们的价值 |
|---|---|---|
| **III.07** | **禁止基于任何已有信号新建信号**（不论归属、不论免费付费）；违规 → 删除复制出的信号 + 封号 | 直接掐死"抄榜/马甲矩阵"——这是排行榜被刷的头号手段 |
| I.10 / III.04 | **一个交易账户 = 一个信号**（provider 可跑多个信号，但必须各绑不同账户） | 防止"一账户多马甲霸榜" |
| IV.13 | 曾订阅过别人信号的账户，须在**订阅到期 1 周后**才能创建自己的信号；禁止转售/免费转发 | 防"先白嫖/先跟单再反向自称策略提供者" |
| IV.06 / I.13 | 一个订阅账户只能订阅一个信号 | 降低跟单者自身杠杆叠加风险 |
| **III.12 / III.13** | 信号**只能建在真实账户**；**demo / 比赛 / 美分账户不允许**且**自动删除**（连 cent 账户都会自动识别） | 比"demo 标记为不可排名"更狠——直接不许上架 |
| **III.09 / III.11** | 挂信号期间**不得改投资者密码**；**改密码即自动终止信号传输并构成违约** | 我们方案里改为"改密码=立即停播+冻结分成"，别只做黄标 |
| **III.05 / III.06** | 建信号时平台向券商**索取全部交易历史**；provider 同意**余额、净值、出入金、浮动/固定盈亏实时公开** | 这就是"禁止选择性展示"的合同化写法（法规层见 NFA cherry picking） |
| **V.10** | **造假/伪造历史 → 封号 + 订阅费退还给买家** | 把处罚与"受害者赔付"绑定，比单纯封号有威慑力 |
| V.07 / V.08 / III.15 | 订阅者主动取消**不退款**；provider 自行终止传输，预留订阅费**不转给 provider**；提前终止，当期已收款项**不结算** | 防止"收一波钱就跑/停" |
| V.05 / V.06 | provider 在订阅期满 1 周后结算，平台**抽 20% 佣金** | 结算周期与账期设计的参照 |
| III.03 / IV.02 | 杠杆 >1:500 的账户不能参与订阅 | **杠杆门槛可直接作为准入硬门**（和 EU 30:1 的干预思路同向但宽松，我们可自行收紧） |

**（b）cTrader Copy（[原文](https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider)）** —— 亮点在"**退出的强制行为**"与"**不可自删**"：

- **上榜/入列门槛（三条，极简且有效）**：①账户余额为正 ②**最近 72 小时内至少有一笔成交** ③**全期 ROI > −90%**；不达标不是删除，而是**不进列表、不进搜索，只能靠直链访问**（软降级，产品上比"直接下架"更柔和）。
- **provider 不能自己删策略**（"Strategy providers cannot delete their strategies themselves. Strategies can only be auto-deleted."）；自动删除条件：策略 >30 天 **且**（近 30 天无成交 **或** 状态为 stopped）。→ 这就是"**下架信号档案**"的落地机制：烂历史删不掉，只能归档，平台留着做证据。
- **停止提供策略的强制后果**："all the investors will automatically stop copying it, and **all the open positions within your strategy will be automatically closed for the investors**"。→ 信号方无法"跑路留存持仓让跟单者扛"。
- **费用上限（可作我们的封顶设计）**：业绩费 **高水位法（HWM）最高 40%**；管理费 **最高 10%（按投资人权益，按年化比例、按日计提）**；交易量费 **最高 USD 10 / 每百万 USD 量（按单边计，开平各收一次）**；费用必须收到**独立于策略账户的另一个实盘账户**。
- **平台自己的抽成（已核实，注意生效日）**：cTrader "charges a **30% commission** on all fees earned by the strategy provider **from 4 July 2026 onward**"，自动从 provider 收入扣，投资者不多付（[fees-calculation](https://help.ctrader.com/ctrader-copy/fees-calculation/)）。→ 我们若做"平台抽成"，须**在协议与页面明确是向 provider 抽还是向投资者收**，并计入"费用透明"披露（EU 事前披露要求）。
- **改费约束（比"先停播"更严）**："Any of the fees can be adjusted by the strategy provider **only after the strategy is stopped and no investors are copying it**. New fees will be applied to the investors only after they restart copying the strategy."（同上）→ 建议照抄，防止"跟单者被单方面涨价"。
- **收费时点**：所有类型费用**每月 1 日**从投资者跟单账户计收；另在"provider 停播 / 投资者自行停止 / 投资者从跟单账户提款"三种事件时立即计收（提款时"all fees will be charged at once and in full"）（同上）。
- 其他强约束：策略名**创建后不能改**；**开始后不能对投资者隐身**（只能选"所有人/仅投资者/都不看"来看持仓）；**停止→可重启，但改费率/可见性必须先停止**（改费率不能偷偷进行）；**provider 在持仓中出入金会导致投资人亏损**（equity-to-equity 模型按余额变动重算手数）→ 这一条要在协议里明确披露。
  - **机制已逐字核到（2027-01）**：`When the provider adds their own funds to the strategy account, the platform automatically decreases the investor's positions; and when the provider withdraws funds decreasing their balance, the platform automatically increases the investor's positions.` → **方向容易搞反：信号方「入金」→ 自动减小跟单者持仓；信号方「出金」→ 自动放大跟单者持仓。** 对跟单者的风险提示应写成："你所跟随的仓位规模取决于信号方的权益变动，不由你选择；信号方在持仓期间出金会放大你的仓位。" 另：`Depositing the investor's fees to the provider's account does not trigger the recalculation of the investor's volume`（收费用入账本身不触发手数重算）。
- 会员分层：**full membership**（可提供免费+付费策略，跨券商可跟）／**demo membership**（只能提供免费）→ 与我们"demo 不许收费"的思路一致。

**（c）MQL5 的"UI 级警告条"（最省成本、最有效的一招，[示例页面](https://www.mql5.com/en/signals/2307990)）**

MQL5 会在信号页自动打**事实型警示条**，例如：

- `"80% of growth achieved within 5 days…"`（收益高度集中在极短时间 → 一次性赌博型）；
- `"No trading activity detected … last 22 days"`（已停摆，但榜单上还在赚口碑）。

→ **建议做成自动生成的事实句，而不是打分数**：可举证、可解释、不给自己惹"评级误导"的麻烦。可用句式：`收益的 X% 集中在 N 天内`、`最近 N 天无交易`、`胜率 ≥95% 但平均亏损是平均盈利的 N 倍`、`当前浮亏占净值 X%`、`近 30 天内出现 N 次入金补保证金`。

**（d）可补入待核清单（来自 01 报告，二手，需原文）**

- 巴西 **CVM 第 3/2025 号通告（2025-07）**：把收取月/年/入会费的跟单视为证券分析、须 APIMEC 认证分析师（二手：fxbrokertrust，**待核**）。
- **DFSA（迪拜）2026-06 首期 Conduct Supervisory Pulse**：18% 机构无"员工个人账户交易政策"、32% 无员工交易登记簿（二手，**待核**）。→ 若我们要做中东市场，"员工/关联人交易登记簿"是会被问到的项目。
- **ESMA 2025-04 MiCA Q&A** 把 copy trading 同一框架延伸到加密资产跟单（二手线索：Skadden 2025-05 备忘录，[PDF](https://www.skadden.com/-/media/files/publications/2025/05/update_on_mica_implementation_implications_for_copy_trading_services.pdf)）→ 若产品未来扩到加密，定性逻辑不变。

**（e）平台合规姿态只有三种（与 §4 一致，此处给决策用的一句话版）**

| 姿态 | 代表 | 代价 |
|---|---|---|
| ①自己持牌当资产管理人 | Darwinex（FCA/CNMV 双牌照；provider 不碰钱，Darwinex 作为授权资产管理人管理投资人资金，provider 拿约 15% 业绩费） | 资本金、监管报告、适当性、审计；最贵但最稳 |
| ②自己当券商，把复制包装为"用户指令" | eToro（美国 2025-10 披露文件反复强调 no discretion、不预审被复制者、不构成投资建议） | 需要券商牌照 + 极强的披露纪律；**监管可能不认这种"包装"**（FCA 明说客户设参数不改变定性） |
| ③只做信号分发，交易在客户自己的券商 | MQL5、Myfxbook、FX Blue | 最轻；但**信号本身可能就是投资建议**（见 286 号）→ 只能做"数据/统计"不做"建议" |

**（f）"平台是否碰钱"的行业对照（与 §5.4 呼应，来自 01 报告交叉核对，一手未全核的标注见 C13）**

- **ZuluTrade 模式为 broker-agnostic**：跟单在**跟单者自己的券商账户**里执行，平台不集中客户资金（官方对客户资金隔离/报告无公开披露，仅公示 3 个主体牌照：FSC 毛里求斯 / CMA 阿联酋第五类 / CySEC Charlgate）→ **这是"平台不碰钱也能把规模做到 10 万+ leader"的现实证据**，可直接用于反驳"必须做资金池才能撮合"的内部意见。
- **ZuluTrade 的高水位（HWM）是"Leader–Copier 配对级"**：净值跌破 HWM 则暂停计业绩费，**已付不追回**，且**排除**该 Copier 的其他交易与其他 Leader 的盈亏（[leader-guide](https://www.zulutrade.com/leader-guide)，二手转述，见 C13）→ 若我们采用业绩费，**"配对级 HWM" 比"账户级 HWM"更公平、争议更少**，建议采纳其逻辑。
- **ZuluTrade 同时存在两套 Leader 报酬**：新制 "Copier Activity Rewards"（**按跟单者活跃度每日 $1.00/$0.50/$0.30**）与旧制 "Classic"（0.5 pip/手 或 $5/$100K），官方未说明是替换还是并行（C13）。→ **"按跟单者活跃度付费"正是 ESMA 段 68 指出的"按交易量给信号方佣金 → 构成 inducement"的典型形态**；我们若设拉新/活跃度奖励，必须与"该信号方实际业绩"脱钩且明示（**必做 A34**）。
- **CopyFX 对照**：官方条款写明"平台不额外抽佣"（投资者付的佣金按 Trader + Affiliate 费率全额转出，§5.21）；但**未见"长期亏损/爆仓"的强制下架条款**，且结算日在其招募页（周期结束周一 00:00 服务器时间、可即时取消）与条款 §5.2（Saturday）**相互冲突**（C13）→ 反例：**规则页与条款页不一致 = 解释权风险 + 争议证据不利**，我们上线前必须做"规则-协议-页面文案一致性核对"（**必做 A35**）。

---

## 6. 可落地的风控/合规清单

> 合计 **37 必做（A1–A37）/ 12 建议（B1–B12）/ 13 待定（C1–C13）**。A 区第 3 块（A24–A37）为"平台规则层"，可直接抄成用户协议与规则页条款（§5.5 已核原文）；与 `05-rules-draft.md`（条款稿）互为镜像。

### A. 必做（缺一项则不建议上线/不建议收钱）

**验证与数据**
- [ ] A1 只读密码 + 券商侧拉取作为**唯一**可进排名的数据源；statement 上传仅作草稿（照 FXBlue 三级）。
- [ ] A2 "所有权挑战"：唯一 key 写在最小手数订单的 comment 里，验证该账户归属；**每 90 天复验**。
- [ ] A3 全历史强制：起始日 = 账户首笔成交；**禁止自定义起始日**；若支持分段必须并列全期并显著标注。
- [ ] A4 同步新鲜度：>24h 未更新黄标、>48h 红标、>7d 自动退出排名（可参考"48 小时未同步不进排名"的行业做法，[niubang 对比](https://www.niubang.ai/learn/niubang-vs-myfxbook-fxblue-mql5-signals)，二手）。
- [ ] A5 每日快照哈希留存（equity/balance/浮亏/保证金/持仓明细），可导出证据包。
- [ ] A6 demo/real 由券商返回，不采信自报；demo 不得进真实排名与收费。
- [ ] A7 逐笔字段（含 magic、comment、隔夜利息、MAE/MFE）落库并公开可查。

**指标口径**
- [ ] A8 收益按**去资金流**口径（MQL5 分段连乘）；同时展示"净入金/累计出金/净值"。
- [ ] A9 MaxDD 用 **equity** 口径 + 回撤起止日期 + 当前浮动回撤。
- [ ] A10 **最大入金负载 = margin/equity×100** + 最大同时持仓数。
- [ ] A11 **<12 个月不得年化**，只显示"累计"；所有展示收益 **net of fees**（对齐 NFA/Collective2）。
- [ ] A12 分拆"盈利单平均持仓时长 / 亏损单平均持仓时长" + MAE 分布图。

**风险识别**
- [ ] A13 马丁/网格五指纹自动标签（§2.5），高标签者不得上"推荐位"、不得显示"低风险"。**指纹只打标/限流/加警示条，不得作为拒绝上架的理由**（裁定见 §2.5 末；`05` v0.5 §2.5 已改窄；`07` 用 `D-01` 降级码而非拒绝码）。
- [ ] A14 断档/选择性同步检测（盈利日同步率 vs 亏损日同步率）。
- [ ] A15 入金"续命"检测（净入金时点与 margin 逼近时点重合）。

**合规（境内视角，硬约束）**
- [ ] A16 **平台不经手任何客户资金、不设平台余额、不收业绩分成**（只做订阅费，收费与交易量/盈亏解耦）。
- [ ] A17 面向中国大陆居民的部分，先取得**正式中国法律意见书**（非法经营/投资咨询/外汇管理三条线）再决定是否开放；未取得前**不得对境内用户开放**。
- [ ] A18 用户开通前"风险确认清单"逐项打勾 + 冷静期（T+24~72h 生效/可撤回，落到证监会令130号第 20 条"更多考虑时间"的思路）。
- [ ] A19 首次开通**必须完成风险承受能力评估**；最低风险等级不得开通；不匹配时二次书面警示 + 不可跳过确认。
- [ ] A20 所有同意、警示、费用披露，**留痕可导出**（时间、IP、设备、文案版本）。
- [ ] A21 营销文案机审词库 + 人工复核留痕；禁用"稳赚/保本/无风险/翻倍/带单必赚"。
- [ ] A22 举报入口 + 处置时限（SLA）+ 处置记录公开。
- [ ] A23 平台**不承诺收益、不代客操盘、不推荐具体点位**（在境内这决定是否构成 286 号的"投资咨询"）。

**平台规则层（抄 MQL5 / cTrader 的成文条款，§5.5 已核实原文）**
- [ ] A24 **禁止基于任何已有信号新建信号**；一账户一信号；曾订阅他人信号的账户须到期后满 1 周才可建信号（MQL5 III.07 / I.10 / IV.13）。
- [ ] A25 **demo / 比赛 / 美分账户一律不许上架**（不是"不可排名"，是不许上架）；信号只许建在真实账户（MQL5 III.12 / III.13）。
- [ ] A26 **挂信号期间不得改投资者密码**，改密码 = 自动终止 + 违约 + 冻结分成（MQL5 III.09 / III.11）；不要只做黄标。
- [ ] A27 建信号即授权平台向券商**索取全部历史**，且**余额/净值/出入金/浮盈亏实时公开**写进协议（MQL5 III.05 / III.06）。
- [ ] A28 **造假/伪造历史 → 封号 + 订阅费退还买家**（MQL5 V.10）；停播/提前终止不结算当期款（V.07 / V.08 / III.15）。
- [ ] A29 **provider 不得自行删除信号**，只能自动归档（cTrader：>30 天且（30 天无成交 或 已停止）才自动删）；退出时**自动停止所有跟单并强制平掉投资人持仓**。
- [ ] A30 入榜门槛用三条硬指标（余额为正 / 72h 内有成交 / 全期 ROI > −90%），不达标走"不进列表、只可直链"的**软降级**。
- [ ] A31 费率封顶并强制披露：业绩费 HWM ≤40%、管理费 ≤10%（按权益）、量费 ≤10USD/百万；费用进**独立于策略账户**的账户；改费率必须先停播（不可静默调整）。
- [ ] A32 上"**事实型警示条**"而非扣分：`收益 X% 集中在 N 天内`、`最近 N 天无交易`、`胜率≥95% 但平均亏损是平均盈利 N 倍`、`当前浮亏占净值 X%`、`近 30 天入金补保证金 N 次`。
- [ ] A33 信号名与展示名一经创建不可修改（防"改名洗白"）；策略不可对投资者隐身。
- [ ] A34 **任何"拉新奖/活跃度奖/榜位奖"必须与业绩脱钩**，并在页面明示计费逻辑（ESMA 认为按交易量/活跃度付信号方报酬可能构成 inducement；ZuluTrade 的 "Copier Activity Rewards" 正是此形态，见 §5.5(f)）。
- [ ] A35 上线前做**"规则页 / 用户协议 / 产品页面文案"三方一致性核对**（反例：CopyFX 结算日在招募页与条款 §5.2 冲突，见 §5.5(f)）。
- [ ] A36 增设"**长期亏损 / 爆仓 / 停摆**"的强制复审与下架路径（CopyFX 未见此类条款 = 我们的差异化；对照 cTrader 的 72h 无成交不进退榜）。
- [ ] A37 **披露"信号方自己入金/出金会改变跟单者仓位"**：cTrader 原文 —— provider 入金 → 平台自动**减小**跟单者持仓；provider 出金 → 自动**放大**跟单者持仓（方向易搞反）。跟单者协议的风险提示须写明"你的仓位规模取决于信号方的权益变动，不由你决定"；并注明"费用入账不触发手数重算"。

### B. 建议（显著提升信任度与抗投诉能力）

- [ ] B1 主分（百分位×10 式）+ 4 个硬门（≥8 周 / ≥100 笔 / MaxDD≤30% / 验证≥L3）（ZuluTrade 模式）。
- [ ] B2 排名里加分项：**自有资金**（skin-in-the-game）、实盘跟单资金、实盘跟单人数；**减分项：收管理费/跟单量费、收业绩提成**（cTrader 模式）。
- [ ] B3 风险归一化展示：把"月度 VaR"或类似风险度量拉到统一标尺（Darwinex 3.25–6.5% 思路），让不同风险水平可比；同时写明"规范风险 ≠ 消除风险"。
- [ ] B4 展示 Monte-Carlo Risk of Ruin（"亏损 20%/50% 概率"）（Collective2 做法，散户最易懂）。
- [ ] B5 "策略年龄 + 交易数 + 回撤"三件套必须一起给（cTrader 明确 5% 回撤在 20 笔 vs 800 笔意义完全不同）。
- [ ] B6 相关性/重叠度（用户同时跟 3 个信号是否其实是同一策略的复制）；平台侧做"策略相似度"检测（防"同一策略多马甲霸榜"）。
- [ ] B7 跟单者侧保护：最大单笔亏损上限、最大总回撤自动停止跟单、每策略独立资金账户、demo 先行验证、可随时停止。
- [ ] B8 亏损账户比例披露（平台自算，EU 硬要求）。
- [ ] B9 第三方验证状态展示（Myfxbook/FXBlue 的 verified 级别须原样展示并说明差异），**不要用第三方数据替代自有对账**。
- [ ] B10 口径公开页（公式 + 数据来源 + 更新频率 + 变更日志）。
- [ ] B11 不允许付费置顶（或置顶单独区块、明确标注）。
- [ ] B12 "下架信号档案"：展示该信号方历史上跑废的下架信号数（对抗幸存者偏差，竞品普遍不做 → 差异化）。

### C. 待定（需法律意见或数据校准，不要拍脑袋）

- [ ] C1 境内业务是否可做（**核心待定项**）：需律师就"非法经营罪（225 条第 3/4 项）"、"外汇管理条例 45/46 条"、"非法吸收公众存款（2022 解释第 2 条（九）委托理财）"三点出正式意见；同时确认"境外主体 + 境外客群 + 境外券商"结构下的境内行为边界（含境内支付通道、境内营销、境内客服）。
- [ ] C2 PAMM 结构在境内定性：PAMM 管理人是否属"代客理财"；平台"介绍"是否即"非法介绍买卖外汇"（条例 45 条原文含此表述）。
- [ ] C3 信号生成方式（EA 自动信号 vs 人工分析）是否影响"投资咨询"认定：286 号把"出售具有推荐购买功能的软件"也认定为例，**不利**；但"完全由用户自建算法、平台仅展示客观成交统计"是否不同——**待核**。
- [ ] C4 "纯工具不涉建议"的边界：若平台只做"账户统计与同步"（类似 Myfxbook 本身）是否落入投资咨询——**待核**（Myfxbook/FXBlue 在境内的展业状态也可作为事实参考）。
- [ ] C5 马丁/网格五指纹阈值的数值校准（需真实数据集回测）。
- [ ] C6 CySEC Circular C504 是否确与 copy trading 相关（一手文件未核；二手来源有误引可能，§4.1(c)）。
- [ ] C7 MiFID 下 CFD 是否有法定"撤销权/冷静期"（未见明确规定，**待核**）。
- [ ] C8 若在 EU 落地：自动跟单定为组合管理后，是否必须由**持牌投资公司**做（平台自身若为纯 SaaS 供应商，则券商侧必须是持牌主体并承担该义务）——**待核**具体架构归属（信号方/平台/券商谁负授权责任）。
- [ ] C9 个人年度便利化额度是否完全禁止用于境外衍生产品投资（需核对最新外汇管理具体要求）。
- [ ] C10 "≤15 人"豁免与"不公开宣传"的叠加适用（CFTC 4.14 第（三）项之外的其他豁免路径，需核对原文）。
- [ ] C11 巴西 CVM 第 3/2025 号通告（2025-07，收费跟单=证券分析/须 APIMEC 分析师）与 DFSA 2026-06 Conduct Supervisory Pulse（18% 无员工个人账户交易政策 / 32% 无员工交易登记簿）——**均为二手线索，原文待核**（线索来源：`01-overseas-platforms.md`）。
- [ ] C12 ESMA 2025-04 MiCA Q&A 是否已把 copy trading 框架正式延伸至加密资产（线索：Skadden 2025-05 备忘录 PDF），若我们要扩到加密须先核。
- [ ] C13 交叉核对遗留项（来源：`01-overseas-platforms.md`，我未独立核到原文）：① ZuluTrade 客户资金隔离/客户资金报告（官方零披露，只有三个主体牌照）② ZuluTrade 两套 Leader 报酬（Copier Activity Rewards 每日 $1/$0.5/$0.3 vs Classic 0.5pip/手 或 $5/$100K）是替换还是并行 ③ ZuluTrade 配对级 HWM 的具体条款原文 ④ CopyFX 结算日冲突（招募页周一 00:00 vs 条款 §5.2 Saturday）与 §5.21 不抽佣原文 ⑤ Myfxbook 给 provider 的佣金口径与账期（官方原话仅"通过券商开户才付佣金"）。**均已按"二手待核"记，未写入结论。**

---

## 7. 来源清单

**业绩验证**
1. Myfxbook 验证系统上线公告（2009-11-30）：http://blog.myfxbook.com/2009/11/30/verification-system-is-finally-here
2. Myfxbook 论坛"Fatal flaw with track record verification"（2010-05）：https://www.myfxbook.com/community/suggestion-box/fatal-flaw-track-record-verification/33132,1
3. Myfxbook 博客"custom period publish"（自定义起始日须带 disclaimer）：https://blog.myfxbook.com/author/admin/page/20/
4. Myfxbook 博客"Performance – Is it real?"（MT4 htm 报表原件易伪造）：https://www.myfxbook.com/blog/2009/10/
5. FX Blue 验证分级说明：http://api.fxblue.com/AboutVerification.aspx
6. FX Blue 条款（只读密码、免责）：https://fxblue.com/about/terms
7. Myfxbook 社区"Beware of the EA scam"（隐藏浮亏/90 pips 逆势/入金续命/美分账户）：https://www.myfxbook.com/community/general/beware-ea-scam/523499,1
8. 平台对比（二手，2026-12 核对）：https://www.niubang.ai/learn/niubang-vs-myfxbook-fxblue-mql5-signals

**指标与平台实践**
9. MQL5 信号常见问题（增长率公式、去出入金、YTD 复利）：https://mql5.com/zh/forum/13341
10. MetaTrader 5 终端帮助"如何选择信号"（最大回撤、入金负载预付款/净值、MFE/MAE、连续盈亏、模拟/真实、滑点）：https://www.metatrader5.com/zh/terminal/help/signals/signal_monitoring
11. MQL5 文章 3398（社区五因子 20 分制评分模型）：https://mql5.com/en/articles/3398
12. ZuluTrade Leader Guide（ZuluRank 四因子、top2000 门槛、AUM/回撤/敞口）：https://www.zulutrade.com/leader-guide
13. ZuluTrade leader 页面（Risk Score 由 Sharpe 计算，1–5；Win Rate/Deposit/Withdrawal）：https://zulutrade.com/leader/TolGalen
14. ZuluTrade 另一 leader 页面（数据字段示例）：https://zulutrade.com/leader/Golden-Time-Zone-Trading
15. Darwinex：DARWIN 定义 / 风险引擎：https://www.darwinexzero.com/docs/what-is-a-darwin ｜ https://www.darwinexzero.com/docs/risk-engine
16. Darwinex：策略 vs DARWIN 差异（VaR 40–65% → 3.25–6.5%）：https://help.darwinex.com/darwin-vs-its-underlying-trading-strategy
17. Collective2 方法论（C2 Score = 百分位×10；未满 1 年年化限制）：https://collective2.com/press/best-trading-strategies/2026-09 ｜ https://collective2.com/press/best-trading-strategies/2026-10
18. Collective2 策略页字段示例（Sharpe/Sortino/Calmar/MaxDD/Risk of Ruin/相关性）：https://www.collective2.com/details-list/141090071 ｜ https://collective2.com/details/154300693
19. cTrader Copy 排名因子清单：https://help.ctrader.com/ctrader-mac/copy/strategy-list （中文：https://help.ctrader.com/ctrader-copy/zh/account-and-strategy-page ）
20. cTrader Copy FAQ（回撤/ROI 定义、独立跟单账户、stop copying）：https://ctrader.com/de/faq/copy-trading

**监管（EU/UK）**
21. FCA "Copy trading"（官方定性）：https://www.fca.org.uk/firms/copy-trading
22. ESMA 2023 copy trading supervisory briefing (ESMA35-42-1428) PDF：https://www.esma.europa.eu/sites/default/files/2023-03/ESMA35-42-1428_Supervisory_Briefing_on_Copy_Trading.pdf
23. ESMA 零售 CFD 产品干预最终措施：https://www.esma.europa.eu/mt/node/85445 ｜ FAQ：https://www.esma.europa.eu/sites/default/files/library/esma71-98-125_faq_esmas_product_intervention_measures.pdf
24. ESMA 2018 同意措施（74–89% 零售账户亏损）：https://www.esma.europa.eu/node/84933
25. FCA 2025 新闻稿（finfluencer / 复制交易承诺收益骗局）：http://www.the-fca.org.uk/news/press-releases/fca-warns-investors-cfds-risk-losing-out-protections
26. CySEC Circular C504（适当性/仅执行指引转述，二手）：https://fivecomply.com/?p=2905/

**监管（US）**
27. NFA CTA 注册页（定义 + CFTC 4.14 豁免 + 注册要求）：https://www.nfa.futures.org/registration-membership/who-has-to-register/cta.html
28. NFA Forex Transactions Regulatory Guide（账户裁量者须注册 CTA）：https://www.nfa.futures.org/members/member-resources/files/forex-regulatory-guide.html
29. NFA 宣传材料指南 PDF（2025-12 版；cherry picking / extracted performance / testimonial / 第三方排名 / ROR 口径 / 假设业绩免责 / 他人制作材料的责任）：https://www.nfa.futures.org/members/member-resources/files/promo-material-guide.pdf
30. NFA Interpretive Notice 9025（假设业绩）：https://www.nfa.futures.org/rulebooksql/rules.aspx?RuleID=9025&Section=9
31. NFA Rule 2-29(b)(6) 等条文页：https://www.nfa.futures.org/rulebooksql/rules.aspx/about/registration-membership/electronic-filing-systems/investors/rules.aspx?Section=9

**监管（AU）**
32. ASIC RG 179（2026-09-30）：https://download.asic.gov.au/media/rzkhdfs3/v2rg179-published-30-september-2026.pdf
33. ASIC 新闻（Instrument 2026/720 替换 2016/968；通知期 10→30 天；取消季度报告）：https://asic.gov.au/about-asic/news-centre/news-items/asic-updates-relief-for-managed-discretionary-account-service-providers

**监管（CN）**
34. 国家外汇管理局天津市分局《拒绝网络炒汇》（2026-07-15）：https://www.safe.gov.cn/tianjin/2026/0715/3089.html
35. 最高法 指导性案例 286 号 廖某强非法经营案（2026-12-28 发布）：https://www.court.gov.cn/shenpan/xiangqing/521311.html
36. 最高法《关于修改〈关于审理非法集资刑事案件具体应用法律若干问题的解释〉的决定》/解释全文：https://www.court.gov.cn/fabu/xiangqing/346901.html
37. 《中华人民共和国外汇管理条例》全文（外汇局陕西分局）：https://www.safe.gov.cn/shaanxi/file/file/20170728/57e4e1e9bb4b441bb22a3449672aa661.doc
38. 《民法典》第七编 侵权责任（最高检全文）：https://www.spp.gov.cn/spp/ssmfdyflvdtpgz/202008/t20200831_478419.shtml
39. 《证券期货投资者适当性管理办法》（证监会）：https://www.csrc.gov.cn/csrc/c106256/c1653849/content.shtml
40. 最高检：期货居间人"喊单"获刑（2023-03）：https://www.spp.gov.cn/spp/zdgz/202303/t20230328_609630.shtml
41. 检察日报：无证直播"喊单"炒期货（余姚，2026-12-22）：https://szb.jcrb.com/html5/2026-12/22/content_151965_20127916.htm
42. 澎湃：直播间"恒指大师"跨境非法期货（徐汇，2025-08 判决）：https://thepaper.cn/newsDetail_forward_34588602
43. 证监会重庆局：非法证券投资咨询典型案例（北京朝阳，2025-10 判决）：https://www.csrc.gov.cn/chongqing/c106400/c7655024/content.shtml
44. 乌鲁木齐中院：孙某阳等非法经营案（境外黄金/期货，2023-04 终审）：http://wlmqzy.xjcourt.gov.cn/article/detail/2024/08/id/8059362.shtml
45. 12309 检察网：虚假炒汇平台集资诈骗案通报：https://www.12309.gov.cn/12309/C015/1967470252732362753.html
46. 外汇局江西分局普法文（引入刑法 225 条、骗购外汇解释第 3 条、2019 两高解释第 2 条）：https://mp.weixin.qq.com/s?__biz=MzI1MDMzMzkwMQ==&mid=2247579206&idx=2&sn=b8e06e36b8d1a8546f104b5bdaf8d728
47. 外汇局吉林分局：地下钱庄与条例 45 条：https://www.safe.gov.cn/jilin/2021/1014/1528.html

**其他**
48. 新华网投教：夏普/索提诺/信息比率/詹森指数公式：https://app.xinhuanet.com/news/article.html?articleId=d145aa47-dd99-4951-9064-e7fd805ccb2b
49. 卡玛比率定义与局限（百度百科）：https://baike.baidu.com/item/%E5%8D%A1%E7%8E%9B%E6%AF%94%E7%8E%87/68124111
50. 策略指标阈值参考（开源实现，非权威）：https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/skills/strategy-dev-manager/references/strategy_metrics.md
51. 合规产品设计清单（律所博客，二手）：https://lexyomlaw.com/blog/compliant-copy-trading-product-design
52. **MQL5 Signals 规则页**（III.07 禁基于已有信号新建、I.10 一账户一信号、III.09/III.11 密码、III.12/III.13 真实账户与 demo/cent 删除、III.05/III.06 全历史与实时公开、V.10 造假退款、V.05–V.08 结算）：https://www.mql5.com/en/signals/rules
53. **cTrader Copy：成为策略提供者**（入榜三条件、provider 不可自删、自动删除条件、停止即强平投资人持仓、业绩费 HWM≤40%/管理费≤10%/量费≤10USD 每百万、FM/DM 会员、策略名不可改、不可隐身）：https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider
54. MQL5 信号页"事实型警示条"示例（"80% of growth achieved within 5 days"、"No trading activity detected … last 22 days"）：https://www.mql5.com/en/signals/2307990
55. Skadden 2025-05 备忘录（copy trading / MiCA 延伸，二手线索）：https://www.skadden.com/-/media/files/publications/2025/05/update_on_mica_implementation_implications_for_copy_trading_services.pdf
56. cTrader Copy 费用计算（业绩费 HWM≤40%／管理费≤10%／量费≤USD10 每百万；**平台 30% 抽成自 2026-07-04 起**；改费须"停播且无投资人"；每月 1 日计收与三种触发事件）：https://help.ctrader.com/ctrader-copy/fees-calculation/
57. **Darwinex Risk Engine 官方全文**（公式 `Lev(inv)=Lev(trader)×(target VaR/strategy VaR)×f`、strategy VaR 取最后 45 个有敞口日、target VaR=(当前VaR/近6月最大VaR)×6.5%、VaR Ratio 每小时更新、**D-Leverage 硬上限 16.25/<15min、13/30–60min、9.75/>60min**、2020 定 6.5%、2019 固定→可变）：https://help.darwinex.com/risk-manager
58. **Darwinex 异常 VaR 档原文（西语，逐字核）**（La<3.5 于近 6 个月任一时点 → 区间 1.375%–5.5%、2:1 变 4:1；La 连续 6 个月 ≥3.5 后恢复；La 的定义="亏损单拖得比盈利单久得多"，官方点名指摊平/马丁/亏损后加注）：https://help.darwinex.com/es/target-var-adjustment?hsLang=es

> 本地留档：`esma_copy_trading.pdf/.txt`、`nfa_promo_guide.pdf/.txt`（与本文同目录）。

---

## 8. 三条最该被记住的话（给产品/法务各一句）

1. **给产品**：行业把"验证"做成三级（券商直连 > 插件防篡改 > 上传报表），把"风险"做成归一化（Darwinex 的 VaR 标尺），把"排名"做成百分位 + 硬门（C2 / ZuluRank / cTrader）。**这三件事都不需要牌照，但决定了平台有没有人信。**
2. **给法务**：**自动执行 = 组合管理**（FCA 明文，客户设参数不改变定性）；**有偿给具体交易建议 = 投资咨询**（最高法 286 号，连"带推荐功能的软件"都算）；**碰钱 = 变相吸收资金**（2022 解释第 2 条（九）委托理财）。平台的三条生路只有：逐笔人工确认、零收费建议、零资金接触。
3. **给老板**：**在境内对境内居民做外汇保证金跟单，没有合规路径。** 外汇局的原话是"一切网络炒汇平台在我国均不合法"。要做就做境外主体 + 境外客群 + 券商持牌承接；境内的部分只能停在"信息与技术服务"且不针对境内居民提供交易决策。这条不解决，其他所有风控投入都是给一个不能上线的产品做装修。
