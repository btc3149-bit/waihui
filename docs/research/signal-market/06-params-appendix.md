# 06 · 参数与出处附录（配合 05-rules-draft.md 的 P 编号）

> 用途：05 正文里每个数字/条款都用 `【P#】` 引用，本文件是它的**二次核验层**（原文句 + URL + 生效日 + 一手/二手 + 我是否逐字抓到）。
> 维护者：research-leaders（P1–P22、P27–P34 为我方 01 报告口径；P23–P26 为 02/03 的中国法条款，**不属我方核查范围**，仅做索引）。
> 检索基准日：2027-01-01（搜索工具回传日期）。凡标 ✅=我本人用 WebFetch 逐字抓到你引用的那句话；◐=官方页面存在但我只拿到结构化/摘要级内容；△=二手或他人提供、我方未独立核；⛔=存在冲突/待人工复核。
> **与 05 的约定**：P 编号以 05 表为准，本文件不改号；若 05 新增编号，追加到文末"未编号新增"区。

---

## A. 抓取状态图例

| 符号 | 含义 |
|---|---|
| ✅ | 我本人 WebFetch 抓到了该 URL，并在返回文本中看到该句（可逐字复核） |
| ◐ | 官方页/官方公告存在且内容一致，但我的抓取只拿到摘要或被搜索摘要抽取（未逐字） |
| △ | 二手来源（博客/评测/同伴整理），未见官方原文 |
| ⛔ | 存在版本冲突 / 页面 JS 渲染抓不到 / 需人工浏览器复核 |

---

## B. 主表（P1–P26，与 05 对齐）

| P# | 参数 / 规则要点 | 原文句（英，尽量逐字） | URL | 生效/发布日 | 类型 | 抓取 |
|---|---|---|---|---|---|---|
| **P1** | 一账户一 Signal；禁基于已有 Signal 新建（违规删信号+封号） | “One trading account – one Signal.” ／ “It is not allowed to set up a new Signal based on any existing Signal in the ‘Signals’ service… the Signal copy will be deleted and the MQL5.com account of the violating Provider blocked.” | https://www.mql5.com/en/signals/rules （§I.10 / §III.04 / §III.07） | 现行（页面无版本号） | 一手（合同性规则） | ✅ |
| **P2** | 订阅侧亦一账户一 Signal；曾订阅者须到期满 1 周才可自建 | “For every trading account, the Subscription can be made to one Signal only.” ／ “An account previously subscribed to a Signal can be used for creating its own Signal not earlier than a week after the subscription expiration.” | 同上（§I.13 / §IV.06 / §IV.13） | 现行 | 一手 | ✅ |
| **P3** | **仅真实账户**；demo / contest / cent 一律不允许且自动删除 | “Signals can only be created based on a real account.” ／ “Signals based on demo, contest and cent accounts are not allowed. Such signals are deleted automatically. A cent account is defined automatically as well.” | 同上（§III.12 / §III.13） | 现行 | 一手 | ✅ |
| **P4** | 挂单期间不得改只读密码；改=自动断传+违约 | “investor password … This password shall not be changed throughout the entire period of the Signal operation.” ／ “A change in the investor password … leads to the automatic termination of the Trading Signal transmission and constitutes a violation…” | 同上（§III.09 / §III.11） | 现行 | 一手 | ✅ |
| **P5** | 建信号即索取全历史；余额/净值/出入金/固定与浮动盈亏实时公开 | “the entire trading history is requested from the trading account…” ／ “…in real time: the values of balance and equity, the amount of replenishment and withdrawals, as well as fixed and floating profit/loss.” | 同上（§III.05 / §III.06） | 现行 | 一手 | ✅ |
| **P6** | 造假 → 封号 + 订阅费退还买家 | “In case of any fraudulent activities and/or falsification of past trade results, the Provider's account will be blocked and funds received from the subscriptions will be returned to the buyers.” | 同上（§V.10） | 现行 | 一手 | ✅ |
| **P7** | 期满 1 周结算；平台抽 20% | “The Signal Provider automatically receives the Subscriber's fee for using the Signals in a week upon the Subscription period expiration.” ／ “The Signals Provider shall receive the payment less 20% commission retained by the ‘Signals’ service.” | 同上（§V.05 / §V.06） | 现行 | 一手 | ✅ |
| **P8** | 自撤不退款 / 自停不结算 / 提前终止当期不结算 | “Paid subscription canceled by Subscriber is not refunded.” ／ “If the transmission of the Signal is terminated by the Provider, the reserved Subscribers' funds shall not be transferred to the Provider's account.” ／ “In case of early termination of the Signal operation, the payments received from Subscribers for the current Subscription period will not be credited to the Provider's account.” | 同上（§V.07 / §V.08 / §III.15） | 现行 | 一手 | ✅ |
| **P9** | 杠杆 >1:500 的账户不参与订阅 | “A Signal on an account with a leverage exceeding 1:500 is not available for subscription.” | 同上（§III.03 / §IV.02） | 现行 | 一手 | ✅ |
| **P10** | cTrader 入榜三条件：余额>0、72h 内≥1 笔、全期 ROI > −90% | “A positive account balance / At least one deal executed within the last 72 hours / A higher all-time ROI than -90%” | https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider | 现行 | 一手 | ✅ |
| **P11** | 策略不能自删；>30 天 且（30 天无成交 或 stopped）自动删 | “Strategies are auto-deleted after a period of inactivity… The strategy is older than 30 days. The strategy has no deals, or its status is set to ‘stopped’ for the last 30 days.” ／ “Strategy providers cannot delete their strategies themselves.” | 同上 | 现行 | 一手 | ✅ |
| **P12** | 停播 → 投资人自动停跟 + 未平仓自动平掉 | “When you stop providing a strategy, all the investors will automatically stop copying it, and all the open positions within your strategy will be automatically closed for the investors.” | 同上 | 现行 | 一手 | ✅ |
| **P13** | 费率上限 40% / 10% 年化按日 / USD10 每百万单边 | “Performance fee … (HWM model) 40%” ／ “Management … Investor's equity, per year 10%” ／ “Volume … Per million of copied volume USD 10”（“charged only for the strategy provider's trading actions and is not applied for balance operations”） | https://help.ctrader.com/ctrader-copy/fees-calculation/ | 现行 | 一手 | ✅ |
| **P14** | 平台抽 30%，2026-07-04 起，只向 provider 扣 | “cTrader charges a 30% commission on all fees earned by the strategy provider from 4 July 2026 onward. The commission is automatically deducted from the provider's fees and adds no extra charge for investors.” | 同上 | **2026-07-04 起生效** | 一手 | ✅ |
| **P15** | 改费双条件：停播 且 无投资人跟单；重启后吃新费率 | “Any of the fees can be adjusted by the strategy provider only after the strategy is stopped and no investors are copying it. New fees will be applied to the investors only after they restart copying the strategy.” | 同上 | 现行 | 一手 | ✅ |
| **P16** | 每月 1 日计费 + 三触发（停播 / 投资者停止 / 提款→全额） | “All fees regardless of their type are charged to the investor's copy-trading account on the 1st of each month.” ／ “The investor withdraws funds from their copy-trading account… If the investor removes funds while copying the strategy, all fees will be charged at once and in full.” | 同上 | 现行 | 一手 | ✅ ｜**v2 补句（05 §6.5 已引，此处回填）**：“The payout to the strategy provider's account will be made immediately after the investor is charged.” → 计收与付款为同一事件、无账期 |
| **P17** | HWM 模型（业绩费按净利润、高水位线） | “Performance fee (P, max 40%) – … based on the established percentage of their net profit calculated by means of the high-water mark (HWM) model” | 同上 + https://help.ctrader.com/ctrader-copy/high-water-mark-model/ | 现行 | 一手 | ✅（定义句）／HWM 页未逐字抓 △ |
| **P18** | Darwinex 目标月度 VaR 区间 **3.25%–6.5%**（标准档）；异常档 1.375%–5.5% | “All DARWINs have a similar statistical risk level and their risk oscillate in between a monthly 3.25 and 6.5% VaR, equivalent to that of an equity index.” ／ 异常档：“…between 1.375% and 5.5%, instead of the standard range of 3.25% to 6.5%”（触发条件 La<3.5 于近 6 个月任一时点） | https://help.darwinex.com/risk-manager ／ https://help.darwinex.com/es/target-var-adjustment?hsLang=es | 2020 定 6.5% 上限；2019 从固定改可变 | 一手（帮助中心） | ✅ |
| **P19** | ZuluTrade EU 榜门槛：≥8 周 / 回撤<30% / 平均点数>3 或均值回报>0.015% | “At least 8 weeks of trading. Drawdown below 30% (in pips or equity). Average pips above 3, or an average rate of return above 0.015%.” | https://zulutrade.com/leader-guide | 现行 | 一手，但**页面 JS 渲染** | ⛔（经搜索引擎正文抽取，未逐字抓；上线前浏览器复核） |
| **P20** | ZuluTrade Risk-score 1–5 = Sharpe 取反归一化 | “What is Risk-score? Risk-score indicates how risky is the Leader's Strategy. Calculated using Sharpe Ratio formula, inverted and normalised on 1-5 scale (1 Low Risk & 5 High Risk).” | https://zulutrade.com/become-a-leader | 现行 | 一手 | ◐（官方页 FAQ 段，经搜索摘要） |
| **P21** | C2 Score = 热度百分位 ×10（1000 分制） | 详情页字段：“C2 Score 980”“Popularity (7 days, Percentile 1000 scale) 980” | https://collective2.com/details-list/151158312 | 现行 | 一手（字段级证据） | ◐（字段读数一致，未见定义页） |
| **P22** | <12 个月只显示累计收益率（NFA 口径） | “To comply with NFA regulations, we display Cumulative Rate of Return for strategies with a track record of less than one year. For strategies with longer track records, we display Annualized (Compounded) Rate of Return.” | https://longrun.collective2.com/details/150009038 | 现行 | 一手（C2 页面） | ✅ |
| **P23** | 外汇局口径 | （正文见 02/03） | safe.gov.cn | — | 一手（监管原文） | 不由本附录核（owner: research-trust / research-cn） |
| **P24** | 指导性案例 286 号 | （正文见 02/03） | court.gov.cn | — | 一手 | 不由本附录核（同上） |
| **P25** | 证监会令 130 号 §19/20/22/23/24 | （正文见 02/03） | csrc.gov.cn | — | 一手 | 不由本附录核（同上） |
| **P26** | 民法典 §1197 | （正文见 02/03） | spp.gov.cn | — | 一手 | 不由本附录核（同上） |

---

## C. 追加编号（我方 01 口径，供 05 需要时引用；不改 05 现有 P 号）

| P# | 参数 / 规则要点 | 原文句（英，尽量逐字） | URL | 生效/发布日 | 类型 | 抓取 |
|---|---|---|---|---|---|---|
| **P27** | eToro 付款 = 年化 **1.5% × 月均 AUC / 12**，**第 2 级起**，每月 10 日前，**由 eToro 支付**（不向跟单者收取） | “1.5% a year on your average monthly AUC, paid monthly by etoro” ／ “Paid by the 10th, from your second level onward” ／ “Only programme members can be copied.” | https://www.etoro.com/copytrader/popular-investor | 现行（T&C 2025-06-04 版） | 一手 | ✅ |
| **P28** | eToro PI 准入门槛：权益≥$2,000、2 个月交易史、日风险分≤7、周回撤不劣于 −25%、单仓<50%、盈利月≥30%、近 12 月≥3 品种；人工审 **10 个工作日**；达标≠通过 | “Unrealised equity: $2,000 min / Trading history: 2 months … Daily risk score: 7 or lower / Weekly drawdown: No worse than -25% / Single position: Under 50% / Profitable months: 30% or more / Instruments traded: 3+ in 12 months” ／ “Review time: 10 business days from submission.” | 同上 | 现行 | 一手 | ✅ |
| **P29** | ZuluTrade 跟单方：Live 账户免费（最低入金 **$100**）；外部券商 **$30/Leader/月**（1/3/6/12 月，省 5%/8%/10%） | “ZuluTrade Live Accounts: Copy trading is free, with no subscription fee. External Broker Accounts: A subscription fee of $30 per Leader per month applies.” | https://www.zulutrade.com/help-center/how-much-is-the-subscription-fee 、https://zulutrade.com/pricing | 现行 | 一手 | ✅ |
| **P30** | ZuluTrade Leader 收益（现制）：每活跃 Copier **$1.00/日**（Live Copier, Live Leader）、**$0.50/日**（外部券商 Copier）；Demo/Social 档 $0.50/$0.30；**每 Copier 每日一次，仅实盘 Copier**；**配对级 HWM** 才可提现、**已付不追回** | “You earn a daily reward for each qualifying Copier.” ／ “Rewards earned from a Copier become withdrawable when that Leader–Copier pairing reaches its High-Water Mark (HWM).” ／ “No clawback” | https://zulutrade.com/leader-guide | 现行 | 一手，**页面 JS 渲染** | ⛔（同 P19） |
| **P31** | Collective2 抽成：普通 **50%**、TOS **40%**（经理拿 50%/60%） | “We charge a flat 50% fee from Regular strategies and 40% from Trades-Own-Strategy (TOS) strategies for any subscriptions you collect through Collective2…” ／ “we pay Trade Leaders 50% … (TOS receive 60% payouts.)” | https://support.collective2.com/hc/en-us/articles/203081490-How-much-do-I-get-paid 、https://collective2.com/choose-plan | 现行 | 一手 | ✅ |
| **P32** | Darwinex 双费率：投资人付 **1.2%/年管理费** + **20% 业绩费（季度、HWM）**；provider 拿 **15%** 业绩费 | “Management fee: we apply 1.2% annual fee on actively invested equity. Performance fee: we apply 20% performance fee on investor profits, settled quarterly and calculated on a high water mark basis.” ／ “DARWIN providers let Darwinex know ‘what and when to buy/sell’ in exchange for a 15% performance fee on the profits generated by their investors, whereas Darwinex decides ‘how much to buy/sell’.” | https://www.darwinex.com/invest/PFW 、https://help.darwinex.com/how-to-create-a-darwin | 现行 | 一手 | ✅ |
| **P33** | CopyFX 平台抽成 **0**；Performance Fee **5–50%**（横幅写 0–50%）；**不追缴**未付佣金 | “The Company charges no additional commission for using the CopyFX system. The total commission amount paid by the Investor is transferred to the Trader and the Affiliate…” ／ “If the Investor's account has no available funds at the moment of the commission transfer operation, the commission will not be paid…” | https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf （§5.21 / §5.16 / §5.20） 、https://roboforex.com/copy-trading/share-your-strategy/ | 现行 | 一手（条款 PDF） | ✅ |
| **P34** | cTrader Rank 因子：**收管理费/量费被降权**；近期 ROI 权重 > 历史；equity-based ROI；自有资金/在跟资金/在跟人数加分 | “strategies that apply management fees and volume fees are downgraded in the rank calculation.” ／ “recent ROI is weighted over historical ROI… strategies that are performing well now, not those that performed well previously.” | https://help.ctrader.com/ctrader-mac/copy/strategy-list | 现行 | 一手 | ✅ |
| **P35** | **信号方出入金会反向改变跟单者仓位**；**收费入账不触发手数重算**（回填自 research-trust，2027-01 重抓） | “When the provider adds their own funds to the strategy account, the platform automatically decreases the investor's positions; and when the provider withdraws funds decreasing their balance, the platform automatically increases the investor's positions.” ／ “Depositing the investor's fees to the provider's account does not trigger the recalculation of the investor's volume to avoid any unplanned volume corrections.” | https://help.ctrader.com/ctrader-copy/fees-calculation/ | 现行 | 一手 | ✅（research-trust 2027-01 逐字抓；我方 01 §7② 已按同向写入） |

---

## C-2. P18 逐字复核补丁（research-trust 2027-01 复核 + 我方 01 v4 采纳）

| 项 | 逐字原文 | 备注 |
|---|---|---|
| 公式写法 | `Lev (investor) = Lev (trader) * (target VaR/strategy VaR)*f` | 是 **`Lev`** 不是 `Le`（我此前消息里写错，已改正）；**`f` 官方未解释 → 待核** |
| strategy VaR 窗口 | `the last 45 days in which the trader has remained exposed to the market` | 45 个"有持仓暴露"的交易日 |
| target VaR | `current VaR / maximum VaR × 6.5%`，回看窗口 max 6 个月，停止条件"最大/最小 VaR ≤ 2:1" | 结果落 3.25%–6.5% |
| 极端档 | `The minimum VaR may be lower than 3.25% in some exceptional cases at Darwinex's discretion` | 裁量性下探 |
| VaR Ratio 刷新 | 每小时更新一次 | — |
| 异常档 | 1.375%–5.5%，区间 2:1 → **4:1**；La 连续 6 个月 ≥3.5 恢复；机理=La<3.5 的策略"资金下跌反而加大敞口"，上限先压 5.5% 留缓冲、下限降 1.375% 增恢复余量 | La 定义=`tus posiciones perdedoras se prolongan mucho más que las ganadoras`，并点名"向下补仓 / 马丁 / 亏后加倍" → **已作为"持仓时长不对称"指纹的行业背书** |
| 沿革 | 2019 固定 VaR → 可变 VaR；2020 定 6.5% 月上限 | — |

---

## D. 口径冲突 / 需人工复核（D1–D6，05 引用时必须带 caveat 的六条）

| # | 冲突 | 一手证据 A | 一手证据 B | 建议写法 |
|---|---|---|---|---|
| D1 | **CopyFX 结算日** | 招募页："周期结束时的周一 00:00（服务器时间）" + 投资者取消订阅 → 几分钟内结算；周期 1/2/4 周 | 条款 PDF §5.2："The commission is calculated and transferred on **Saturdays** if the investment period ends in the same week" | 05 里写"结算时点以用户协议为准；公开页面与协议表述不一致，落地时必须二者统一并在披露页写清"（正好当 A35 的案例） |
| D2 | **Darwinex Zero 订阅价** | 帮助中心：€45 / $50（CFD），年包 €420/$480，3 年包 €1080/$1260 | `/track-record` 宣传语："memberships from **$29/month**" | 引用时写"官方文档价 €45/$50 起；sign-up flow 为最终价"（官方自己写 prices are indicative only） |
| D3 | **ZuluTrade Leader 报酬两套并存** | 每日 Copier Activity Rewards（$1.00/$0.50/$0.30） | Classic Payment Scheme（0.5 pip／$5 per $100K）+ volume rebate | 05 若引用，写"以控制台当前 scheme 为准"；别把两套混成一条 |
| D4 | **ZuluTrade leader-guide 抓不到全文** | 我通过搜索引擎抽取到该官方 URL 的正文（中/韩/阿语镜像页一致） | 同伴 WebFetch 仅得 title（整页 JS 渲染） | 05 里 P19/P30 后统一标"待人工浏览器复核一次"；不要写成"我已逐字核" |
| D5 | **Darwinex D-Leverage 档位缺口 + 公式 `f` 未解释** | 官方只给三档：`<15min → 16.25`、`30–60min → 13`、`>60min → 9.75`（**15–30 分钟档原文缺失**） | 公式里 `f` 在页面上无任何说明 | 05 附录 C 与 02 §3.3 按原文照抄三档 + `f` 标待核；**不要自行补第四档**（补了就是编） |
| D6 | **C2 Score 定义** | 字段读数 `C2 Score 980` = `Popularity (7 days, Percentile 1000 scale) 980` | 官方无定义页；2011 论坛有 C2 员工旧口径（vendor 级、历史越长分越高） | 05/02 只能写"推断为热度百分位×10（字段吻合）"，勿引旧论坛口径当现行 |

---

## E. 与 05 的对接建议（一句话）
05 正文的 `【P#】` 全部可在本表第 B 节查到；若 05 需要写"生效日"字段，**只有 P14 有**（2026-07-04），其余均按"现行"处理并注明"页面无版本号，引用日期 2027-01-01"。
`▲`（律师定性）与 `※`（产品须同步实现的 UI/系统能力）不在本附录字段内，故不设列——本附录只负责"数字与原文"。

---

*生成：research-leaders，2027-01-01；配套文件 `01-overseas-platforms.md`(v5)、`05-rules-draft.md`(research-trust, v0.3)；`02-trust-compliance.md`(research-trust)；另有 `07-onboarding-sop.md`（审核 SOP，引 P#/§/A#）。若 05 新增 P 编号，请回信，我在本文件"未编号新增"区追加并同步 URL/抓取状态。*
