# 海外「信号源 / 跟单」平台机制调研（截至 2027-01 的公开页面）

> 调研人：research-leaders ｜ 调研方式：WebSearch + WebFetch 抓取官方页面、官方帮助中心、官方条款/披露文件与少量第三方评测
> 检索时间：2027-01-01（搜索工具回传日期）
> 口径约定：
> - 每条关键事实后附来源 URL；官方页面优先，第三方评测仅用于"官方不披露"的部分并明确标注。
> - 查不到/自相矛盾的写 **待核**，不猜数字。
> - 涉及"平台给供给方结算的分成比例"时，若只找到投资人侧费率与供给方侧费率两个数字，我会写清推算过程并标"推算"。

---

## 0. 先给结论：成熟平台在「会员自助上架信号」这件事上到底在管什么

把 8 家平台拆开看，成熟做法不是"开个表单让人填"，而是**六道闸门 + 一条利益链**：

1. **身份闸门**：卖家/Provider 主体资格（MQL5 要求先过 Seller 审核并上传身份证件；cTrader 要求对冲型实盘账户 + 券商给的会员类型 FM；C2 不要求，代价是业绩全是 hypothetical）。
2. **实盘闸门**：信号必须来自真实资金账户，且**只读凭据**（investor password / 只读 API / 券商内网对接）。MQL5 明确禁 demo/contest/cent；Darwinex 明确 demo 不能建 DARWIN；Myfxbook 只上 verified 实盘系统；cTrader/CopyFX 也要求 live。
3. **时间/样本闸门**：防"一周封神"。Darwinex：≥25 笔代表交易 + ≥15 天 + 权益 ≥1,000；ZuluTrade EU 榜：≥8 周 + 回撤 <30%；MQL5 用"Weeks"作为公开主指标并由算法惩罚短历史；eToro：≥2 个月交易史。
4. **风控闸门**：不是劝告，而是硬参数。eToro 上架前就卡"日风险分 ≤7、周回撤不劣于 -25%、单仓位 <50%、盈利月份 ≥30%"；cTrader 纳入列表要 ROI > -90% + 72h 内有成交；Darwinex 由平台风险引擎强制把投资人侧压到 **月 VaR(95%) ≤6.5%**；C2Star 有 5%/8 档硬阈值。
5. **反造假闸门**：数据不经人手（券商侧抓取 + 对账）、禁止事后清洗历史（C2 的 test-system / rescale-only-down / reset 收费）、禁止复制他人信号（MQL5 明文）、禁止"给自己开小灶止损"（C2 TOS 要求"不得有私人止损"）。
6. **处置闸门**：停更/无交易自动下架（cTrader 30 天自动删除且 provider 不能自己删）、违规封号并退款（MQL5：造假则封号并退款给买家）、扣发（eToro 可因违反杠杆/风险分/权益/社区规范扣发；ZuluTrade 可限制被跟单）。

**利益链上最关键的观察（对做会员制平台最重要的结论）**：

- **"谁付钱给供给方"决定了风控设计。** 由**跟单者**直接付费（MQL5 订阅费、cTrader 三种费、C2 订阅费、CopyFX）时，平台必然要处理**退款/退订/高水位线**（HWM）与"业绩不好凭什么收费"的争议；由**平台/券商**付费（eToro 付 1.5% AUC、ZuluTrade 付每日跟单活动奖励 + 经典点差佣金、Myfxbook 由券商侧付佣金、Darwinex 从投资人业绩费里分 15%）时，平台就能把"准入与持续合规"当成硬门槛，因为付钱的是平台自己。
- **"只做信号传输、平台当非裁量角色"是一种合规捷径，但有天花板。** eToro 的美国披露文件反复强调 CopyTrader 是"按用户指令复制"、eToro "对账户没有自由裁量权"、"不预审被复制者交易"；而欧盟 ESMA/FCA 的口径相反：**全自动复制 = 组合管理（portfolio management），需要 MiFID 授权**。这就是为什么 Darwinex 明写"provider 不碰钱、由 Darwinex 作为受监管资产管理人管投资人资金"，而 MQL5/EAs 只能停在"信号分发、交易在客户自己券商账户里执行"。
- **监管与合规成本正在被"平台化吸收"**：Darwinex 的"监管伞（regulatory umbrella）"、eToro 的受监管实体承销、ZuluTrade 的多牌照架构。个人交易员不再自己举牌，而是挂在平台牌照下拿分成。

---

## 1. MQL5 Signals（MetaQuotes）

来源：官方规则 <https://www.mql5.com/en/signals/rules>；官方帮助 <https://www.metatrader5.com/zh/terminal/help/signals/signal_provider>、<https://www.metatrader5.com/en/terminal/help/signals/signal_subscriber>、<https://www.metatrader5.com/en/terminal/help/signals/signal_monitoring>；卖家资质流程 <https://www.metatrader5.com/en/terminal/help/market/market_sell>；论坛实况 <https://www.mql5.com/en/forum/485595>

### ① 供给方入驻门槛与审核
- 发布**收费**信号的前提是在 MQL5.community 通过 **Seller** 审核；注册时要提交个人资料并**上传身份证件照片**，审核结果在同一页面显示。 <https://www.metatrader5.com/en/terminal/help/market/market_sell>（信号侧同文见中文帮助页）
- 官方规则：只有被批准为 Seller 的用户才能设置付费订阅；每个 Provider 可建多个 Signal，但**一个交易账户只能对应一个 Signal**。 <https://www.mql5.com/en/signals/rules>（§I.10、§III.04）
- **免费信号已不存在**：规则写明"Subscription to the Signals can be offered for a fee only"（§I.12）；第三方（Admirals）也记录"已不能再创建免费信号，只有获得官方 seller 身份的用户才能分享信号，且 demo 账户无法访问 Signals"。 <https://www.mql5.com/en/signals/rules>、<https://admiralmarkets.com/education/articles/automated-trading/forex-scalping-signals>
- 审核是**纯自动化**且**不给拒因**：论坛中 2025-04 的官方回复模板为"未通过自动检查，因安全与服务透明原因无法授予 Verified User 状态，请勿重复注册，所有检查自动完成，不提供具体原因"。 <https://www.mql5.com/en/forum/485595>
- 硬性技术门槛：**只有真实账户**能建信号，demo / 竞赛 / cent 账户禁止（会被自动删除，cent 账户自动识别）；**杠杆 >1:500 的信号不可被订阅**。 <https://www.mql5.com/en/signals/rules>（§III.03、§III.12、§III.13、§IV.02）

### ② 业绩数据来源与防作弊
- 数据源是**只读（investor）密码**：注册 Signal 时必须填交易账户的 investor password、交易服务器；**该密码在整个生命周期不得修改**，一改即自动断传并构成违规。 <https://www.mql5.com/en/signals/rules>（§III.09、§III.11）；<https://www.metatrader5.com/zh/terminal/help/signals/signal_provider>
- 自动公开：**余额、净值、入金/出金金额、已实现与浮动盈亏**（§III.06）。注册成功后系统会**回拉整个交易历史**（不只是注册后的）来生成统计（§III.05），但 "Weeks" 指标按账户第一笔交易起算而非信号注册起算 <https://www.metatrader5.com/en/terminal/help/signals/signal_monitoring>。
- 反作弊规则：
  - 禁止**基于任何已有 Signal 再建新 Signal**（无论该 Signal 是免费还是收费）；违规将删除信号并封禁 MQL5 账号（§III.07）—— 直接堵掉"抄别人历史当自己业绩"。
  - **曾订阅过他人 Signal 的账户**，须在订阅到期**至少 1 周后**才能用于创建自己的 Signal（§IV.13）；售/免费转发他人信号被禁（§IV.13）。
  - 订阅侧同样受限：**每个交易账户只能订阅一个 Signal**（§IV.06 / §I.13）—— 也堵掉了"多信号叠加放大杠杆"的路径。
  - 描述里禁止第三方广告，违规封禁（§I.17）。
  - **欺诈和/或伪造历史交易结果**：Provider 账号封禁、所有资金交易中止，**并把订阅费退还买家**（§V.09、§V.10）。
- 平台主动做"美化警示"：信号页会自动生成警告条，例如 "80% of growth achieved within 5 days. This comprises 0.83% of days out of 600 days"，以及 "No trading activity detected for the last 22 days"、"Signal account leverage was changed 1 times within the range 1:500-1:3000"、长期未交易/低活跃度提示。 <https://www.mql5.com/en/signals/2307990>、<https://www.mql5.com/en/signals/2376948>

### ③ 收费模式
- 单一模型：**按月订阅费（固定价，以 USD 标价）**，由 Provider 自己定价；订阅费经 MQL5 社区支付系统支付。 <https://www.mql5.com/en/signals/rules>（§I.12、§III.09）
- **平台抽成 20%**："The Signals Provider shall receive the payment less 20% commission retained by the "Signals" service"（§V.06）。→ Provider 净得 80%。
- 订阅者侧：无其他佣金（"Fixed subscription price, no additional commissions for subscription"）。 <https://www.metatrader5.com/en/terminal/help/signals>
- 另有 Market 生态的通用规定（可作参照）：Market 服务佣金 **20%**、最低产品价 30 USD。 <https://www.metatrader5.com/en/terminal/help/market/market_sell>

### ④ 跟单方资金如何托管与隔离
- **信号账户从不接触订阅者资金**。信号时交易执行发生在订阅者自己的券商账户里：订阅者在自己 MT4/MT5 终端里授权"允许实时信号订阅"，平台按余额/杠杆比例换算手数并在订阅者账户下单。 <https://www.metatrader5.com/en/terminal/help/signals/signal_subscriber>
- 一个交易账户只能订阅**一个** Signal；MT4 与 MT5 信号不互通（§IV.05、§IV.06）。
- 资金只在 MQL5 支付系统内流转订阅费（充值渠道 Alipay/UnionPay/PayPal/ePayments/银行卡，提现只能 PayPal/ePayments/银行卡）。 <https://www.mql5.com/en/signals/rules>（§V.03）

### ⑤ 排名 / 评级机制
- 公开指标族（官方帮助页）：Growth（剔除出入金后的入金增长 %）、Balance、Profit、**Reliability（以 % 表示，衡量该信号相对其他信号的风险，越高越可靠）**、Weeks、Subscribers、**"订阅者资金"（由该信号管理的订阅者资金总额，仅统计真实账户在风险设定范围内的资金）**、Max DD（从本地最大值起的最大余额/净值回撤 %）、Max deposit load、Sharpe Ratio、Recovery Factor、Profit Factor、Expected Payoff、Annual Forecast、Algo trading 占比等。 <https://www.metatrader5.com/en/terminal/help/signals/signal_monitoring>
- **Reliability 的实际算法官方未公布**。官方口径只讲"是一个聚合值，衡量多项参数以简化可靠性比较；例如入金负载过大或月增长突然暴涨会降低该值；温和的月增长与入金负载通常意味着更高可靠性"。 <https://www.mql5.com/en/forum/445587>、<https://mql5.com/zh/forum/217766>（MetaQuotes 2017 年改版公告）
- **待核**：官方从未发布 Reliability / Rating 的白皮书或权重表。网上流传的"5 项各 20 分（杠杆、增长率、最大回撤、ROI、存续期）"来自**用户投稿文章** <https://www.mql5.com/en/articles/3398>；"R = Kt × Kp × Kd" 来自**2018 年论坛用户提案** <https://www.mql5.com/en/forum/413109/page12> —— 两者均**不是**官方公式，不可当官方口径引用。
- 排序维度存在两套并存：较早的 "Rating"，以及 2017 年后主推的 "Reliability"；官方论坛里也承认"rating 与 reliability 的相关性并非线性，低 rating 不一定低 reliability"。 <https://www.mql5.com/en/forum/464300>

### ⑥ 风控与处置（爆仓 / 持续亏损 / 停更）
- **订阅者侧硬止损**：终端设置里可设 "Stop if equity is less than [B]" —— 净值跌破该值即**自动停止复制并平掉所有持仓**（0 = 不限制）；另可设"最多用账户 A% 参与跟单"（改这个参数会触发持仓量重算/部分平仓）、允许滑点（以点差倍数计）。 <https://www.metatrader5.com/en/terminal/help/signals/signal_subscriber>
- 平台侧：杠杆 >1:500 的信号直接不可订阅（§III.03）；管理员可**无需理由**下架任何 Signal（§I.15）；不保证任何信号盈利（§I.16）。
- 停更/终止：Provider 停播需提前**至少一周**通知；若该信号已无订阅者，可立即下架（§III.14）。**提前终止 → 当期已收订阅费不结算给 Provider**（§III.15、§V.08）。
- 订阅者是自动续费（可关）；续费时若价格上调则自动取消续费并邮件通知；续费失败会邮件通知。 <https://www.metatrader5.com/en/terminal/help/signals/signal_subscriber>
- 订阅被订阅者取消**不退款**（§V.07）；"冻结（suspend）"期间费用不退（§IV.12）。

### ⑦ 对信号提供者的结算方式
- 订阅费**整期预付**，先进入 MQL5 支付系统（§V.04）。
- Provider 在**订阅周期到期后的一周**自动拿到该订阅者的费用（§V.05），扣 20% 平台佣金（§V.06）。
- 提现仅限 PayPal / ePayments / 银行卡（§V.03）。
- 违规时账号封锁、所有资金交易暂停；造假则退款给买家（§V.09、§V.10）。

---

## 2. ZuluTrade

来源：Leaders 指南 <https://zulutrade.com/leader-guide>；成为 Leader <https://zulutrade.com/become-a-leader>；定价 <https://zulutrade.com/pricing>；订阅费 FAQ <https://www.zulutrade.com/help-center/how-much-is-the-subscription-fee>；ZuluGuard <https://www.zulutrade.com/zuluguard>；复制设置 FAQ <https://www.zulutrade.com/help-center/how-can-i-stop-copying-a-leader>；牌照页 <https://www.zulutrade.com/zh-CN/regulations-licenses>；第三方评测 <https://www.daytrading.com/zulutrade-vs-acy-securities>

> **抓取可信度注**：`zulutrade.com/leader-guide` 整页为 JS 渲染，同伴（research-trust）用 WebFetch 只拿到 title；本报告引用的 **Copier Activity Rewards 费率表（$1.00/$0.50/$0.30）与配对级 HWM 细则**来自搜索引擎对该**同一官方 URL** 的正文抽取（含其中文/韩文/阿语镜像页一致文本），**未逐字抓取全文 → 上线引用前请用浏览器人工复核一次**，其余 ZuluTrade 事实（定价、ZuluGuard、牌照）均为官方页直接抓取或可直接打开。

### ① 供给方（Leader）入驻门槛与审核
- **门槛极低**："Anyone can sign up to become a Leader"（官方 FAQ），可用 **Demo、Real 或 Social（Telegram/Discord 频道）账户**做 Leader；同一邮箱可开**最多 10 个** Leader 账户。 <https://zulutrade.com/become-a-leader>、<https://www.zulutrade.com/ko-KR/affiliate-guide>
- 上架动作是"提交策略名 + 策略描述并完成 Leader 评估"；描述长度 **250–2000 字符**，并有一组内容禁令（禁止广告、攻击性内容、贬低同行、无关内容、留联系方式、无策略描述、与他人的策略重复、承诺收益等）。 <https://www.zulutrade.com/zh-CN/help-center/what-is-aum-assets-under-management>
- **展示门槛是分层的而不是准入制**：出现在 Leaders 页面只需**平掉过至少 1 个头寸**；要进"European Performance"页（列前 2,000 名）还要：**≥8 周交易、回撤 <30%（点数或权益）、平均点数 >3 或平均收益率 >0.015%**；该页每天更新数次。 <https://zulutrade.com/leader-guide>
- 第三方评测明确写 "Leaders are not formally vetted"（Leader 没有正式的背景/资质审查），风控主要靠 ZuluGuard 与排名曝光。 <https://www.daytrading.com/zulutrade-vs-acy-securities>
- 策略类别上平台"不禁止特定风格，但不推荐剥头皮"。 <https://www.zulutrade.com/zh-CN/help-center/what-is-aum-assets-under-management>

### ② 业绩数据来源与防作弊
- 数据由 ZuluTrade 账户或**外部券商只读镜像**产生：官方网站说可把外部 live MT5 / XOH / ActTrader 账户**以只读方式**链接为 Leader 账户，之后这些平台上的交易活动被"复制"到 ZuluTrade 账户；也支持把交易历史 import 进来。 <https://www.zulutrade.com/ko-KR/affiliate-guide>、<https://zulutrade.com/leader-guide>
- 归属与反滥用检查：Leader 奖励要求"通过 reward validation 与 anti-abuse checks"，并遵守 Program Guidelines；平台可**限制违规 Leader 被跟单**。 <https://zulutrade.com/leader-guide>
- 排名的透明性说明：官方 FAQ 明确"Global Ranking 在完成最初几笔交易后自动分配；EU ranking 需满足基础条件后才给"。 <https://zulutrade.com/become-a-leader>
- 平台自己也披露结构性偏差风险：同一条信号在不同券商/平台执行会有差异，Leader 已平仓的单可能在跟单者账户仍开着（"orphan trade"），ZuluTrade 声明对此类亏损不承担责任，并允许 Leader 监控并手动平掉被标记为 orphan 的真实投资者持仓。 <https://www.zulutrade.com/ko-KR/affiliate-guide>

### ③ 收费模式（跟单方 + 供给方两头）
- **跟单方（Copier）**：
  - 用 **ZuluTrade Live 账户**：跟单**免费**，最低入金 **$100**。
  - 用**外部券商账户**：**每名 Leader 每月 $30**；期限 1/3/6/12 个月，最长周期分别省 5%/8%/10%（6 个月 $165.60、12 个月 $324.00）；自动续期，未提前取消即续。 <https://zulutrade.com/pricing>、<https://www.zulutrade.com/help-center/how-much-is-the-subscription-fee>
- **Leader 收益（当前 Leader Guide 的"Copier Activity Rewards"）**：按"每个符合条件的 Copier 每个活跃日"支付固定额，按 Leader 类型与 Copier 交易地点分档：
  | Leader 类型 | ZuluTrade Live Copier | 其它券商 Live Copier |
  |---|---|---|
  | ZuluTrade Live Leader | $1.00 / 天 | $0.50 / 天 |
  | Demo Leader | $0.50 / 天 | $0.30 / 天 |
  | Social Leader（Telegram/Discord） | $0.50 / 天 | $0.30 / 天 |
  - "活跃日"定义：Copier 正在跟单且**至少有一笔跟单持仓开着**；每个 Copier 每天只计一次；**只有实盘 Copier 计费**，demo Copier 不产生任何奖励。 <https://zulutrade.com/leader-guide>
- **另一套并存的经典佣金方案**（同一批官方页面上仍挂出）：Classic Payment Scheme —— **每笔已平仓交易 0.5 pip，或每 $100K 交易量 $5**；实际到手取决于交易品种与投资者所属券商组/联盟层级；Global Leaders 还按其推荐码带来的 ZuluTrade 实盘客户量拿 volume rebate。 <https://zulutrade.com/become-a-leader>
  - **待核**：两套方案是"新旧替换"还是"按账号类型并行"，官方页面未明说；落地时应以后台当前配置为准。
- 结构要点：**ZuluTrade 的收入来源是"跟单订阅费（外部券商场景）+ 与券商的分成"**，而不是向 Leader 抽成；因此 Leader 侧没有"抽成比例"这一项。

### ④ 跟单方资金如何托管与隔离
- 模式是 broker-agnostic：跟单者的资金留在**自己的券商账户**（ZuluTrade Live 账户由 ZuluTrade 合作券商/受监管实体提供，或用户连接自己的 MT4/MT5/ActTrader/X Open Hub 券商账户），ZuluTrade 输出信号并（在欧盟持组合管理牌照的语境下）管理复制参数。 <https://www.zulutrade.com/>、<https://www.daytrading.com/zulutrade-vs-acy-securities>
- Leader 不接触跟单者资金；Leader 只能"广播信号"，跟单者可通过组合设置**覆盖或手动改** Leader 的信号（同一信号在不同券商执行结果可不同）。 <https://www.zulutrade.com/ko-KR/affiliate-guide>
- **待核**：ZuluTrade 官方页面未披露客户资金隔离（client money segregation）/托管银行的细节；如要作为合规依据必须直接索取其客户协议与 CASS/客户资金报告。

### ⑤ 排名 / 评级机制
- **ZuluRank**：官方定义"所有 Leader 数据都计入 ZuluRank，主要因子是 **Maturity（做了多少周）、Exposure（可同时开的最大持仓数 Max Open Trades）、Drawdown（从峰值的跌幅）、Performance（ROI、growth % 等）**"；ZuluTrade 会基于表现、稳定性与交易行为排名。 <https://zulutrade.com/leader-guide>、<https://www.zulutrade.com/>
- **Risk-score（1–5）**：官方 FAQ 写明"用 Sharpe Ratio 公式计算，取反并归一化到 1–5（1 低风险，5 高风险）"。 <https://zulutrade.com/become-a-leader>
- 榜单分区与筛选：官方首页展示 "Rising（有正动量、历史 ≤30 周）"、"Highest AUM"、40+ 过滤器。 <https://www.zulutrade.com/>

### ⑥ 风控与处置
- **ZuluGuard™**（2013 年上线）：**默认开启**，**逐个 Leader 单独管理**；用户为每个 Leader 设"保护等级"（例如设 €2,500，ZuluGuard 就按这个额度监控该 Leader 的敞口），触发后**自动平掉与该 Leader 关联的未平仓头寸并禁用该 Leader**（停止继续复制）。 <https://www.zulutrade.com/zuluguard>、<https://www.zulutrade.com/autoprotect-your-account>
- 也可以按"分配金额 + 条件止损/条件止盈"触发：例如分配 $4,000、止损 $1,200、止盈 $400，谁先到就触发谁；ZuluGuard 启用时按 SL/TP 触发，未启用时按分配金额本身。 <https://www.zulutrade.com/zh-CN/help-center/can-i-change-my-strategy-settings-after-copying-a-leader>
- 跟单参数：固定手数（最低 0.01 手）/ 倍数 / 比例 %、**可反向复制**、可暂停、可手动平仓、可在停止策略时立即平掉该 Leader 全部相关持仓。 <https://www.zulutrade.com/zh-CN/help-center/how-can-i-stop-copying-a-leader>
- 平台侧处置：违反 Program Guidelines 的 Leader 可被**限制被跟单**；第三方评测记载 ZuluGuard 会在检测到策略偏离预期亏损轮廓时自动移除 Leader。 <https://zulutrade.com/leader-guide>、<https://www.daytrading.com/zulutrade-vs-acy-securities>
- 监管架构（用于回答"谁在为这套机制背书"）：官方牌照页列出 **毛里求斯 FSC（Finvasia Capital Ltd，牌照 IK21000018）、阿联酋 CMA（Finvasia Capital Introduction To Financial Services L.L.C，第五类"安排与建议"，20200000253）、塞浦路斯 CySEC（Charlgate Limited，367/18）**，并声明适用 MiFID II。 <https://www.zulutrade.com/zh-CN/regulations-licenses>；第三方补充其在欧盟曾获组合管理牌照（2015）、并持 **FSA 日本 / FSCA 南非**等牌照。 <https://www.daytrading.com/zulutrade-vs-acy-securities>

### ⑦ 对 Leader 的结算方式
- **奖励按月计算并累计**（"calculated and accrued monthly"），按天累计，与当日能否支付无关。
- **提现闸门是"每个 Leader-Copier 配对的高水位线（HWM）"**：该配对累计盈亏达到 HWM，奖励才变为可提现；HWM 只用"该 Copier 复制该 Leader 的那部分盈亏"计算，**排除 Copier 的总账户权益、独立交易、复制其他 Leader 的盈亏**；若之后累计盈亏跌破 HWM，**新累计的奖励挂起直到重新回到 HWM**；已获资格或已支付的奖励**不会被追回（no clawback）**。官方给的理由是简单、公平、透明、"只有跟单者赚钱你才拿到钱"。 <https://zulutrade.com/leader-guide>
- 提现渠道：第三方评测列出 Leader 侧提现方式为银行转账、PayPal、加密货币。 <https://www.daytrading.com/zulutrade-vs-acy-securities>
- 当跟单者取消跟随时，该配对关系终止（奖励按已达成部分结算）。 <https://www.zulutrade.com/leader-guide>

---

## 3. eToro CopyTrader / Pro Investor（原 Popular Investor）

来源：官方项目页（2026 版）<https://www.etoro.com/copytrader/popular-investor>；项目 T&C（2025-06-04）<https://etoro-production.s3.eu-west-1.amazonaws.com/e-marketing/Popular%20Investors%20T%26C%20June%2004%2C%202025.pdf>；中文/亚洲版分档表 <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>；美国 CopyTrader 披露（2025-10）<https://www.etoro.com/wp-content/uploads/2025/10/Lets-Talk-About-CopyTrader-disclosure-October-2025.pdf>；美国上线新闻 <https://investors.etoro.com/news-events/press-releases>；教育要求帖 <https://www.etoro.com/posts/0__entry__70a1b2c0-c8bd-4367-b883-e2d439262800>

### ① 供给方入驻门槛与审核
- **只有项目成员才能被复制**："Only programme members can be copied by others on eToro"。 <https://www.etoro.com/copytrader/popular-investor>
- 申请资格（官方 Eligibility 区，原样搬运）：
  - 账户：**未实现权益 ≥ $2,000**、**交易历史 ≥ 2 个月**、资料显示全名、真人清晰头像、账户无任何封锁原因。
  - 投资行为：**每日风险分 ≤ 7**、**周回撤不劣于 -25%**、**单仓位 < 50% 组合**、**盈利月份 ≥ 30%**、**近 12 个月交易 ≥ 3 个不同品种**。 <https://www.etoro.com/copytrader/popular-investor>
- 满足条件只是"有资格申请"，**不保证通过**："Meeting the criteria makes you eligible to apply. etoro reviews every application." 审核时限 **10 个工作日**。 <https://www.etoro.com/copytrader/popular-investor>
- 分级（官方 + 亚洲版表格）：**Cadet / Champion / Elite / Elite Pro**（2026 版页面改称 Level 1 "Popular Investor" 起，认证后成为 "etoro Pro Investor"）。
  | 项目 | 入门级 Cadet | Champion | Elite | Elite Pro |
  |---|---|---|---|---|
  | 月均 AUC 下限 | $50K | $400K | $10M | —（Elite Pro 表述见备注） |
  | 月均权益下限 | $2K | $10K | $50K | $100K |
  | 最少跟单者 | 5 | 10 | 10 | — |
  | 在该级别最短时间 | 2 个月 | 4 个月 | 2 个月 | — |
  | 教育要求 | — | — | 投资管理资格 | 高级投资管理资格 |
  | 每月信息流帖 | ≥1 篇、≥100 字 | 同 | 同 | 同 |
  <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>、<https://www.etoro.com/zh/copytrader/popular-investor>
  - **待核**：Elite Pro 的 AUC 门槛在该表格中未给数；官方文字为"Elite 至 $10M AUC 固定 1.5%；Elite Pro 至 $20M 固定 1.5%、超 $20M 部分 0.5%；若在平台有 5 年交易史，可至 $30M 固定 1.5%、超 $30M 部分 0.5%"。 <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>
- 资格是动态的：降级后**可以重新升回**（重新满足当前条件即可）。 <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>

### ② 业绩数据来源与防作弊
- 数据即 eToro 平台内账户的公开交易记录（eToro 是券商，业绩天然由平台侧产生，不存在"上传对账单"环节）；官方描述个人主页要展示 track record 与 performance statistics 供 Copier 审查。 <https://www.etoro.com/copytrader/popular-investor>
- **上架前即用风险参数过滤**（见①的 5 项行为指标），从源头排除高波动/单押型账户；美国披露文件还说明"若账户的风险分达到某个阈值，或已有一定数量的复制者/资产规模，该用户可能不能被复制"。 <https://www.etoro.com/wp-content/uploads/2025/10/Lets-Talk-About-CopyTrader-disclosure-October-2025.pdf>
- 持续合规要求：教育要求（Elite/Elite-Pro 需完成 **CISI Level 3 + Level 4** 课程，由 eToro 赞助并报销，完成 L3 奖 $400、L4 奖 $800）、每月至少 1 篇 ≥100 字的信息流帖。 <https://www.etoro.com/posts/0__entry__70a1b2c0-c8bd-4367-b883-e2d439262800>、<https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>
- 可扣发情形："Payments can be withheld if you breach program guidelines, including **leverage restrictions, risk score limits, equity requirements, or community conduct standards**." <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>

### ③ 收费模式
- **跟单者不向 PI 付费**；PI 的钱由 **eToro 支付**：**年化 1.5% × 月均 AUC，按月发放**（公式：X% × 平均 AUC ÷ 12；平均 AUC = 该月每日收盘 AUC 的均值）；**从第 2 级起才有付款**（"Payment begins at the second level"）；每月 10 日前支付。 <https://www.etoro.com/copytrader/popular-investor>、<https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>
- 上限/递减：Cadet 级为"1.5%（最低 $250，最高 $500）"；Elite 段固定 1.5% 至 $10M AUC；Elite Pro 至 $20M（或 5 年交易史者至 $30M）1.5%，超出部分 0.5%；**支付超过 $100M 的部分费率 0.25%**。 <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>
- 附带：教育补贴每级 $1,000、图书报销最高 $100、优先客服、Club 会员升级、股票/ETF 0 佣金、X（Twitter）蓝标等。 <https://www.etoro.com/copytrader/popular-investor>

### ④ 跟单方资金如何托管与隔离
- Copier 资金留在**自己的 eToro 账户**，PI 的资金同样在自己账户；平台把两者对应起来做"镜像"下单。PI 不接触任何他人资金。
- 合规定调（美国披露文件，2025-10）：**CopyTrader 不是投资建议工具**，eToro "**不预先批准**"你选择复制的用户的投资，eToro "**对账户没有自由裁量权**"，只是"按用户指令复制"、不决定买什么/买多少/何时买；被复制的是"其他 eToro 用户，不是 eToro 员工或投资顾问"。 <https://www.etoro.com/wp-content/uploads/2025/10/Lets-Talk-About-CopyTrader-disclosure-October-2025.pdf>
- 实体与保护：美国股票/ETF 经 **eToro USA Securities Inc.**（SEC 注册券商 / FINRA / SIPC 成员）；加密资产经 **eToro USA LLC**（FinCEN 注册 MSB，**非** FINRA/SIPC 成员、不受 SIPC 保护）。 <https://www.etoro.com/wp-content/uploads/2025/10/Lets-Talk-About-CopyTrader-disclosure-October-2025.pdf>

### ⑤ 排名 / 评级机制
- 可见性机制是"动态过滤器 + 人工内容 + 平台推荐"：官方 FAQ 说 Discover 工具"根据表现与互动指标使用动态过滤器，可见性取决于是否满足这些标准，标准会随时间变化"。 <https://www.etoroasia.com.cn/copytrader/popular-investor?culture=zh-cn>
- 个人主页的核心展示：Return（如 24M 收益率）、Copiers 数、风险分、组合构成；官方首页直接用"Return (24M) + Copiers"双指标展示榜上 PI。 <https://www.etoro.com/copytrader/popular-investor>
- **待核**：eToro 未公开其排序公式；"风险分（risk score）"的具体构成（杠杆、波动、集中度）官方只在披露文件中作为约束项出现，未给公式。

### ⑥ 风控与处置
- 准入端硬门槛即风控（风险分 ≤7 / 周回撤 ≥-25% / 单仓 <50% / 盈利月 ≥30%）；违反则扣发付款。 <https://www.etoro.com/copytrader/popular-investor>
- 跟单者侧的停止/保护参数由平台设置（如停止跟单、手动平仓），PI 不参与。
- 明确声明：Copier 承担全部风险、过往业绩不代表未来；产品含杠杆/反向 ETF 等高风险标的，且"即使被复制者从未买过，若其买入这些标的，你的账户也会买"。 <https://www.etoro.com/wp-content/uploads/2025/10/Lets-Talk-About-CopyTrader-disclosure-October-2025.pdf>

### ⑦ 对供给方的结算方式
- 每月由 eToro 支付（非由 Copier 扣款）；金额 = 1.5% × 月均 AUC ÷ 12；**第 2 级起**；每月 10 日前；付款利率分档见③；付款可能因违反项目规范被扣发。 <https://www.etoro.com/copytrader/popular-investor>
- 官方另注："付款条款可能因司法辖区而异"。 <https://www.etoro.com/copytrader/popular-investor>

---

## 4. Collective2（C2）

来源：经理套餐 <https://collective2.com/choose-plan>；抽成口径 <https://support.collective2.com/hc/en-us/articles/203081490-How-much-do-I-get-paid>；TOS 认证 <https://www.collective2.com/trades-own-system>；C2Star 门槛 <https://collective2.eu/c2star/showRequirements>；FAQ（测试系统/改规模/结算）<https://collective2.com/faq>；榜单 <https://collective2.com/leader-board>

### ① 供给方入驻门槛与审核
- **没有"业绩审核"，只有付费订阅套餐**：Strategy Manager 套餐（按策略/月计）——**$19 Starter**（1 个策略，Futures/Forex，模型权益上限 $10,000，仅 C2 QuickTrade，邮件支持）、**$39 Basic**（1 个策略，Stocks/Options/Futures/Forex，$50,000，可用 QuickTrade + 主流平台连接器）、**$99 Premium**（最多 3 个策略，$100,000，QuickTrade/连接器/BrokerTransmit/Seetu/邮件/API）；年付省 15%；14 天免费试用。 <https://collective2.com/choose-plan>
- **不需要真实券商账户**：FAQ 明说"You do not need a live ("real-money") brokerage account to manage a trading strategy on Collective2"；有则可接 BrokerTransmit 用自己的实盘券商成交来"驱动"模型账户。 <https://collective2.com/choose-plan>
- 监管/身份口径：C2 明确不提供个性化建议（"you never advise anyone individually"），并说明"是否需要注册（CFTC/SEC）取决于你自己的情况，C2 不能提供法律意见"。 <https://collective2.com/choose-plan>
- 可选认证（见②）：**TOS（Trades-Own-Strategy）** 与 **C2Star**。

### ② 业绩数据来源与防作弊
- 业绩来源 = **C2 的"模型账户（Model Account）"**：由经理通过 C2 QuickTrade 手动录单、或 BrokerTransmit、或 MT4/MT5/TradeStation/NinjaTrader 连接器、或 API、或 Seetu 语言提交买卖信号。 <https://collective2.com/choose-plan>
- 因此 C2 在策略详情页**强制标注**："These are hypothetical performance results…""**System trading results are still hypothetical. Even though the system developer is currently trading his own system in a real-life brokerage account, the trading results presented on this Web site must still be regarded as purely hypothetical**"。 <https://longrun.collective2.com/details/150009038>
- 反事后清洗规则（很值得抄）：
  - **测试系统（test system）**：声明为 test 后不公开、可任意清空，但**一旦录入过交易信号就永远不能改回 test**；要把 test 转正必须**先彻底清空历史**（防止"只把成功的系统拿出来卖"）。且改 test 前须先付 listing 费。 <https://collective2.com/faq>
  - **Rescale 只能向下**（可把小资金模型降到更小，不能反向加钱）。 <https://collective2.com/faq>
  - **重置历史要付费**：reset 费 **$30**。 <https://collective2.com/choose-plan>
  - C2Star 层面另有"**No gamesmanship**"条款：跑多个实质相同的策略、只挂单不做有意义交易、或不给出对真实投资者有意义的策略，都会被取消 C2Star 资格。 <https://collective2.eu/c2star/showRequirements>
- **TOS 认证（Trades-Own-Strategy）**：要拿到 TOS，经理必须在自己的真实券商账户里 AutoTrade 自己这个系统（可订阅自己策略自动跟，或通过 BrokerTransmit 驱动）；必须**公开自己交易的 scaling 百分比**；**不得为自己单独设置系统外的"私人止损"**；AutoTrade 设置必须"吃到"约 **90%** 的信号（比例随系统年龄变化）；同意 C2 公开其券商及该系统的成交与交易结果（不公开账号）。C2 的表述很直白："如果你连这个都懒得做，凭什么让订阅者拿自己的钱冒险"。 <https://www.collective2.com/trades-own-system>
  - 详情页会展示认证记录：认证起始/最近批准日期、券商（多为 Interactive Brokers）、scaling %、认证后发出的信号数与实际执行数、**follow 比例（如 336/336 = 100%）**、最后更新时间。 <https://longrun.collective2.com/details/150009038>
- **C2Star 认证**（业绩+风控双阈值，且按滚动窗口考核）：必须**跑赢 SP500 至少 +1%**（策略 ≥60 天时启用，60 日滚动须为正）；≥30 天的策略**最低资金部署 1%**、**最低回报 +2.5%（90 日滚动）**、**已平仓交易的资金部署 ≥1%**；**最大未实现亏损 ≤5% 权益 / $2,000**；**24 小时内模型权益最大回撤 ≤5% / $2,000**；**全期最大权益回撤 ≤$5,000**；**模型权益必须落在 $40,000–$60,000**（超出可申请 rescale）；**订阅价格计入业绩计算，且 ≤$150**；不支持期权，仅股票/期货/外汇单一类别。 <https://collective2.eu/c2star/showRequirements>
- 数据合规披露：C2 详情页写"为遵守 **NFA** 规定，track record < 1 年的策略只显示累积收益率、≥1 年才显示年化（复利）收益率"，且"按 NFA 要求，订阅费用与预估佣金计入市值计算"。 <https://longrun.collective2.com/details/150009038>

### ③ 收费模式
- 经理 ← 订阅者费用：经理**可任意定价**（官方经验区间"sweet spot 在 $49–$199/月"）；C2 官方建议按"跟随该策略所需的资金量"来定价，模型起始资金越大越难吸引订阅者。 <https://collective2.com/choose-plan>
- **平台抽成：普通策略 50%，TOS 认证策略 40%**（即经理分别拿 50% / 60%）；官方说明该费用"包含我们的信用卡成本"；发生退款时另收少量信用卡成本费。 <https://support.collective2.com/hc/en-us/articles/203081490-How-much-do-I-get-paid>
- 另有固定成本：经理侧套餐费（$19/$39/$99 每月每策略）、历史 reset $30、年付省 15%。 <https://collective2.com/choose-plan>
- 奖励方向说明：C2 强调其把 50%/60% 直接分给策略作者（"charge whatever you'd like"），差异化卖点是"经理自主定价 + 高分成"。

### ④ 跟单方资金如何托管与隔离
- C2 **不是券商、不托管客户资金**：订阅者在自己的券商账户执行（支持券商 AutoTrade 或"Simulate/Sim"模拟），C2 只做信号分发与记账。 <https://collective2.com/choose-plan>、<https://collective2.com/leader-board>
- 由于允许纯模型账户，C2 体系内的"业绩"与真实资金完全解耦 —— 这正是它与 MQL5/Darwinex 最大的制度差异（也是 C2 用 TOS + C2Star 来补信用的原因）。
- 订阅者还可"支援自己的策略"（经理订阅自己的策略不收费）。 <https://www.collective2.com/trades-own-system>

### ⑤ 排名 / 评级
- 榜单（Leader Board）以指标排序/筛选：全部时间/1M/3M/6M 收益、策略年龄、平均杠杆、**Heart Attack Index**、W:L Ratio、Sharpe、% Profitable、Trade Speed、Suggested Capital、**Maximum drawdown**、各种"C2Star / New 52-Week High / New 90-Day High / Featured / IRA-friendly / Old-Timers"标签。 <https://collective2.com/leader-board>
- 认证标签是排名权重的来源：**C2Star**（低回撤+风险控制认证）、**TOS**（真金实盘认证）、Featured（平台邀请）。 <https://collective2.com/leader-board>、<https://collective2.eu/details/128265049>
- **C2 Score = 热度百分位（1000 分制）**（v4 核实）：策略详情页同时给出 `C2 Score 980` 与 `Popularity (7 days, Percentile 1000 scale) 980` → 即"7 日热度百分位 × 10"。 <https://collective2.com/details-list/151158312>；C2 工作人员在论坛的旧口径（2011）是"score 是 vendor 级、覆盖你所有系统，且历史越长分越高"——**属早期机制，仅供参考** <https://forums.collective2.com/t/how-is-c2-score-calculated/4275>
- 2026 年榜单已出现 **"AI Agent Leaderboard"** 分类（见趋势部分）。 <https://collective2.com/leader-board>

### ⑥ 风控与处置
- 策略层面：C2Star 用硬阈值（回撤/未实现亏损/资金部署/跑赢 SP500）持续考核，不满足即失去认证（阈值与"Violated at"触发值均在要求页列出）。 <https://collective2.eu/c2star/showRequirements>
- 经理层面：套餐限制"管理几个策略、可交易哪些品种、模型资金上限"，超限需升级套餐。 <https://collective2.com/choose-plan>
- 订阅者层面：可自行设"最多跟几个策略"、可 Sim 模拟、可关闭订阅，且页面明示"所有策略都有风险，C2Star 不代表低风险"。 <https://collective2.eu/details/128265049>
- 平台不承诺审核经理资质（无 KYC 级上架门槛的公开描述，**待核**其 KYC/税务表单要求，实际需签经理协议并提交 W-8/W-9 类税务资料）。

### ⑦ 对供给方结算
- **每月 20 日**由系统计算应付 remittance（= 已向你的客户收取的金额 − C2 费用 − 已发生的退款）。
- **只汇出"45 天以上"的交易**以控制信用卡退款/chargeback 风险；因此**第一笔回款可能长达 75 天**才到账。 <https://collective2.com/faq>
- 退款发生时另收小额信用卡处理成本费。 <https://support.collective2.com/hc/en-us/articles/203081490-How-much-do-I-get-paid>

---

## 5. Darwinex（DARWIN）

来源：如何创建 DARWIN <https://help.darwinex.com/how-to-create-a-darwin>；投资人侧费用与风控 <https://www.darwinex.com/invest/PFW>、<https://www.darwinex.com/invest/VCH/>；官方站 <https://darwinex.cn/>；Darwinex Zero 定价 <https://www.darwinexzero.com/docs/how-much-does-it-cost>、<https://www.darwinexzero.com/track-record>

### ① 供给方入驻门槛与审核
- **必须开 Darwinex 实盘 MT4/MT5 账户**；demo 明确不能建 DARWIN，官方给了三条理由：（1）demo 不走银行间市场、没有真实滑点；（2）demo 交易员不承担自有资金风险；（3）**在 Darwinex 自己这里交易才能保证低延迟与 IP 保护（"只有在我们这里交易，我们才能保证你的知识产权不被无付费复制"）**。 <https://help.darwinex.com/how-to-create-a-darwin>
- 建 DARWIN 的三条硬指标：**≥25 笔有代表性的交易决策**；**距首笔交易 ≥15 天**；**账户权益 ≥ 1,000 EUR/USD/GBP**（按账户基础货币）。 <https://help.darwinex.com/how-to-create-a-darwin>
- 上市流程有人工环节：DARWIN **在随后的周末生成，并在下周一/周二由团队人工审批**，通过后邮件通知。 <https://help.darwinex.com/how-to-create-a-darwin>
- 另一条路径：**Darwinex Zero**（虚拟账户起步，见⑦）。
- 牌照层面：Darwinex 由英国 **FCA**（Tradeslide Trading Tech Ltd，FRN 586466）与西班牙 **CNMV**（Sapiens Markets EU S.A.，编号 311 / CIF A10537348）双重监管；英国实体客户享 **FSCS £85,000**，西班牙实体客户享 **FOGAIN €100,000**。 <https://www.darwinex.com/invest/PFW>、<https://www.darwinex.com/invest/VCH/>

### ② 业绩数据来源与防作弊
- 业绩是**合规认证（certified）**的券商侧数据：官方口径"当你与我们交易，你把交易明细授权给我们，我们认证你的 track record"；DARWIN 是**实时复制交易员真实 Darwinex 账户的合成金融指数**。 <https://darwinex.cn/>、<https://www.darwinex.com/invest/PFW>
- 防作弊的关键不在"审核历史"，而在**结构隔离**：
  - 交易员不碰投资人资金：**"provider 告诉我们买什么、何时买卖；Darwinex 决定买多少"** —— 交易员只提供信号方向，仓位与风险由平台风险引擎决定。 <https://help.darwinex.com/how-to-create-a-darwin>
  - 平台把不同交易员的**风险标准化**后再比较，官方表述"我们标准化所有 track record 的风险，让你在与其他交易员同等条件下发展策略；我们按 merit 分配资本，不按运气"。 <https://darwinex.cn/>
- 官方也承认 DARWIN 与原生策略存在差异（帮助中心有专条 "What's the difference between a DARWIN and its underlying trading strategy? / Why does my DARWIN have a different target VaR range?"）。 <https://help.darwinex.com/how-to-create-a-darwin>

### ③ 收费模式
- **投资人侧**（官方每只 DARWIN 页面统一披露）：
  - **管理费 1.2% / 年**，按"实际投入的权益"（actively invested equity）计。
  - **业绩费 20%**，按**投资人利润**、**季度结算**、**高水位线（HWM）**计算。 <https://www.darwinex.com/invest/PFW>、<https://www.darwinex.com/invest/VCH/>、<https://www.darwinexchange.cn/invest/ODM?lang=en>
  - 页面展示的收益均为"**gross returns, before deducting 1.2% management fees and 20% performance fees**"。
- **交易员侧**：**从投资人利润中拿 15% 业绩费**（"in exchange for a 15% performance fee on the profits generated by their investors"）。 <https://help.darwinex.com/how-to-create-a-darwin>
- **推算**：投资人付 20% 业绩费、交易员拿 15% → 平台在业绩费里留 **约 5 个百分点**；再加 1.2% 管理费归平台/资管实体。两份数字均来自官方页面，5% 的差额为**推算**，官方未逐字写明"平台保留 5%"。
- 交易员不需要自己持牌："Since they are not regulated to do so, DARWIN Providers do not manage investors' capital themselves… Darwinex, as an asset manager regulated by the FCA, is the entity in charge of managing investor capital." <https://help.darwinex.com/how-to-create-a-darwin>
- Zero 路径的费用见⑦。

### ④ 跟单方资金如何托管与隔离
- 投资人买的是**合成指数（DARWIN）**，资金在受监管主体侧（Darwinex 作为 broker + asset manager 管理），不是把钱转给交易员。 <https://help.darwinex.com/how-to-create-a-darwin>、<https://www.darwinex.com/invest/PFW>
- 隔离的技术表达：**"Darwinex 独立于交易员管理你在 DARWIN 上的风险，从而使你与 provider 的个人风险绝缘，并保证月度目标 VaR(95%) 上限 6.5%"**。 <https://www.darwinex.com/invest/PFW>
- 客户资金保护：FSCS £85,000（英国实体）/ FOGAIN €100,000（西班牙实体）。 <https://www.darwinex.com/invest/PFW>

### ⑤ 排名 / 评级机制
- 官方排名机制是**资金分配赛（DarwinIA）**而非"打分榜"：**每月把种子资本分配给表现最好的策略**；新进入者在 **DarwinIA SILVER 级**，**约 15% 的参与者每月能拿到分配**，第一个月就有可能拿到；**GOLD 级与头部交易员竞争，可累积到最多 €3,000,000 管理规模**；Darwinex Invested Capital 池按月分配，"我们每月把最多 13M 分配给最好的策略"。 <https://darwinex.cn/>、<https://www.darwinexfintech.cn/invest/DYAD?lang=en>
- 另设 **Darwinex Index（INDX）**：把最优秀的 DARWIN 打包成组合卖给投资人，作为"顶级交易员"的荣誉位。 <https://darwinex.cn/>
- 展示指标：Return since inception、Annualized Return、Track Record（年）、**Maximum Drawdown**、Best/Worst Month、AuM、投资者数、交易笔数、平均持仓时长、胜率、月收益表。 <https://www.darwinex.com/invest/PFW>

### ⑥ 风控与处置
- **风险引擎（Risk Engine）**：实时监控 DARWIN 资产交易活动，强制把投资人侧风险压到**月度目标 VaR(95%) ≤6.5%**；平台负责"how much to buy/sell"，交易员只负责"what and when"。 <https://www.darwinex.com/invest/PFW>、<https://help.darwinex.com/how-to-create-a-darwin>
- **Risk Engine 的公开公式与硬阀（v4 补充，官方 help 页）**：<https://help.darwinex.com/risk-manager>
  - `Lev(investor) = Lev(trader) × (target VaR / strategy VaR) × f`；strategy VaR 用**最近 45 个有持仓的交易日**估算（`the last 45 days in which the trader has remained exposed to the market`）。**公式里的 `f` 官方未解释 → 待核**（同伴 02 同标记）。 <https://help.darwinex.com/risk-manager>
  - **target VaR 的算法**：取近 6 个月历史 VaR（回看窗口最长 6 个月，直到"最大/最小 VaR ≤ 2:1"为止），`target VaR =（当前 VaR / 该窗口内最大 VaR）× 6.5%` → 因此落在 **3.25%–6.5%** 区间；官方例子：(8%/12%)×6.5%=4.33%。**极端情况下最低可低于 3.25%（Darwinex 自行裁量）**。
  - **回撤/风控属性触发降档**：若策略的 **La（Loss Aversion，损失厌恶）在近 6 个月内任一时点低于 3.5**（表现为扛亏损仓、马丁、亏损加仓），Risk Engine 改用 **1.375%–5.5%** 的 target 区间（区间从 2:1 扩到 4:1），以给 DARWIN 空间吸收 VaR 尖峰；La 连续 6 个月 ≥3.5 才恢复标准档。官方机理与 La 定义（西语页逐字）：La<3.5 的策略"资金下跌时反而加大敞口"，故上限先压到 5.5% 留缓冲、下限降到 1.375% 以"回撤后留恢复余量、回撤时复制更小的亏损"；La 的判据就是 **`tus posiciones perdedoras se prolongan mucho más que las ganadoras`（亏损单持仓远长于盈利单）**，并点名"向下补仓、马丁、亏后加倍"。 <https://help.darwinex.com/es/target-var-adjustment?hsLang=es>
    - **可借鉴点**：这是本次调研里唯一把"人的操作习惯指标"接进**风控参数**（而非仅作展示字段）的平台 —— 对我们意味着：即使不改手数，也能用同源指标（亏损单/盈利单持仓时长比）决定"是否进推荐位 / 是否给低风险标签 / 是否强制降档展示"。该 La 判据同时是"持仓时长不对称"指纹的行业背书。
  - **VaR Ratio（目标 VaR/策略 VaR）每小时更新一次**；官方注 `The minimum VaR may be lower than 3.25% in some exceptional cases at Darwinex's discretion`。 <https://help.darwinex.com/risk-manager>
  - **D-Leverage 硬上限**（第二层控制，任何情况下不得超过）：持仓 **<15 分钟 → 16.25；30–60 分钟 → 13；>60 分钟 → 9.75**。 <https://help.darwinex.com/risk-manager>（原文只给这三档，**15–30 分钟档缺失 → 待核**；见 §12）
  - 历史沿革（官方自述）：**2020 年定为"月 VaR 上限 6.5%"；2019 年从固定 VaR 改为可变 VaR**。
  - 动机三条：履行 FCA 资产管理人义务（投资人买之前就知道风险）／**把所有 DARWIN 的风险标准化使其可比**（"equivalent to an equity index"）／为交易员提供**合法收 15% 业绩费的"法律覆盖"**。 <https://help.darwinex.com/risk-manager>
  - 配套的"可投资属性（Investable Attributes）"打分：**Ra（Risk Adjustment，风险引擎干预程度，0–10，取近 12 个 D-Period）、Rs（Risk Stability，风险稳定性，0–10）** 等——是本报告见到的"把风控做成对投资人可读的分数"的少数案例。 <https://help.darwinex.com/risk-stability-attribute>、<https://help.darwinex.com/es/ajuste_riesgo/>
- Darwinex Zero 侧明确"**这不是 prop challenge**：没有月度收益目标、没有回撤规则；交易是虚拟的、不动用你自己的资金；没有考核淘汰"。 <https://www.darwinexzero.com/track-record>
- 平台可删除 DARWIN（帮助中心有 "How to delete a DARWIN"），并对宣传口径有 "Do's and don'ts when speaking about the DARWIN we offer to investors based on your trading activity"。 <https://help.darwinex.com/how-to-create-a-darwin>
- 交易员自己账户的出入金会通过 equity-to-equity 机制影响复制（同类机制在 cTrader 有明文，Darwinex 侧未逐字披露，**待核**）。

### ⑦ 对交易员的结算方式
- **两条现金流**：
  1. **投资人资本**：`15% × 投资人利润`，官方："我们对你为他们创造的所有利润支付 15% 的费用"，"你可以从第一天就接入投资人资本"。 <https://darwinex.cn/>
  2. **DarwinIA 种子资本**：`15% × 你在分配资本上产生的利润`；这是 Darwinex 自有资本分配，与其"having a DARWIN type account"绑定。 <https://darwinex.cn/>
- **Darwinex Zero（虚拟账户、订阅制）**：
  - 月订阅 **€45 / $50**（CFD、股票类、加密 CFD）、**€50 / $56**（Futures）；每 30 天扣一次；可用未提现的 performance fees 支付订阅。 <https://www.darwinexzero.com/docs/how-much-does-it-cost>
  - 年包 **€420 / $480**（CFD），3 年包 **€1080 / $1260**（含 €195/$210 的 booster 抵用额度）。 <https://www.darwinexzero.com/docs/en/how-much-does-it-cost>
  - **重启（restart）费用 = 一个月订阅**；多账号允许但每账号只能一个订阅；不付款 7 天内账号取消。 <https://www.darwinexzero.com/docs/how-much-does-it-cost>
  - **待核**：Darwinex Zero 的 `/track-record` 页面宣传语写 "memberships from $29/month"，与帮助中心文档的 €45/$50 不一致（可能为促销/起步档或文案滞后），https://www.darwinexzero.com/track-record ；落地引用请以 sign-up flow 的实时价格为准（官方自己提示"prices are indicative only and may change over time"）。
  - Zero 也能拿 **15% performance fee**（对虚拟 allocation 与投资人资本）："Earn 15% performance fees on virtual allocations and investor capital"；建立的可信 track record 之后可迁移到实盘。 <https://www.darwinexzero.com/track-record>、<https://darwinex.cn/>

---

## 6. Myfxbook AutoTrade / FX Blue（"验证层 + 分发层"，不是完整市场）

来源：Myfxbook 验证机制 <https://www.myfxbook.com/blog/author/Admin/page/21/>、<https://www.myfxbook.com/zh/community/general/verified-trading-privileges-for-mt5/3043689,1>；AutoTrade 说明 <https://next.dev.pretrade.pepperstone.com/en-af/trading-platforms/social-trading/myfxbook>、<https://www.fpglobalmarkets.com/en-ng/myfxbook/>；AutoTrade FAQ（论坛置顶）<https://www.myfxbook.com/fr/community/trading-systems/mplus1/1468756>；券商侧成本 <http://www.myfxbots.com/blog/tickmill-myfxbook-copy-trading.html>；Myfxbook Strategy AI <https://www.myfxbook.com/strategy-ai>、<https://www.myfxbook.com/blog/2026/04/29/introducing-strategy-ai-create-mt5-trading-strategies-without-coding>；FX Blue 工具 <https://www.fxblue.com/en/tools-for-download/fx-blue-internet-trade-mirror>、<https://www.fxblue.com/>；FX Blue 第三方测评 <https://algoverdict.com/en/software/fx-blue>

### ① 供给方入驻门槛与审核
- **Myfxbook 侧没有"Seller 审核"这道门**，取而代之的是**数据验证**：系统只把**已验证（verified）**的系统放进搜索/列表页 —— "only verified systems will appear on the systems page"（引入于 2009 年验证体系上线时）。 <https://www.myfxbook.com/blog/author/Admin/page/21/>
- AutoTrade 只展示**真金实盘的实时系统，不展示 demo**，且由 Myfxbook **人工筛选（hand-picked / screened）** 后上架。 <https://www.fpglobalmarkets.com/en-ng/myfxbook/>、<https://next.dev.pretrade.pepperstone.com/en-af/trading-platforms/social-trading/myfxbook>
- 复制者侧还要"进组"：券商需把账户加入 AutoTrade 组（部分券商需先申请），账户连接后**"1–2 个工作日审核通过"**。 <https://www.myfxbook.com/fr/community/trading-systems/mplus1/1468756>
- **FX Blue 没有审核，也没有市场**：Trade Mirror 是**点对点**机制 —— sender 在 Sender 页**自己手动把订阅者加进名单**，对方装 Mirror Receiver EA 并填入 sender 用户名即可；官方明说"You are responsible for providing support to your subscribers"。 <https://www.fxblue.com/en/tools-for-download/fx-blue-internet-trade-mirror>

### ② 业绩数据来源与防作弊（本组平台最值得抄的部分）
- **Myfxbook 验证体系（两个独立维度）**：
  1. **业绩真实性（track record verification）**：用户提供 **investor password（只读）**，Myfxbook **每天多次直连券商**拉取原始交易历史，与自己收到的数据比对；一致则自动标记 verified；**有差异则以券商原始数据覆盖并自动重算**。这直接解决"上传假对账单"的问题。 <https://www.myfxbook.com/blog/author/Admin/page/21/>
  2. **交易权属（trading privileges verification）**：防止"拿别人 investor password 冒充自己"。做法是发一个唯一授权码，用户二选一：（a）把 investor password 改为该授权码；或（b）用最小手数开一笔挂单，把授权码写在订单注释里。系统连上后看到授权码即确认归属。 <https://www.myfxbook.com/blog/author/Admin/page/21/>、<https://www.myfxbook.com/zh/community/general/verified-trading-privileges-for-mt5/3043689,1>
  - 官方还鼓励举报："若发现有人用你的 investor password 冒充你，告诉我们，我们会立刻删除。" <https://www.myfxbook.com/blog/author/Admin/page/21/>
- **FX Blue**：靠 **Publisher EA** 实时发布（可设起始日期、控制哪些交易公开、更新频率可至 60 秒一次），或账户同步（需 investor password）；FX Blue 明确"不想要账户的交易权限"，只对支持只读访问的平台做同步。**注意风险点**：AlgoVerdict 记录 FX Blue 的结果**默认公开**（知道/猜到用户名即可看），需 PIN 或白名单才能保护；且"余额与权益不能同时隐藏"。 <https://algoverdict.com/en/software/fx-blue>
- FX Blue 的复制是"客户端执行"，风险由订阅者自担：第三方 Trustpilot 帖记录过 Sender EA 异常放大手数导致 4 个账户亏损（$18 → 每账户 >$200）的案例，说明**无平台侧风控校验的 P2P 镜像风险**。 <https://trustpilot.com/review/www.fxblue.com>

### ③ 收费模式
- **Myfxbook AutoTrade 对复制者**：**不收 performance/management fee**（Pepperstone 官方页："Create your own portfolio without paying any performance or management fees"）；实际成本在券商侧 ——"视券商而定，**有的完全免费，有的有少量点差加价**"；Tickmill 的公开例子是**每边 0.6 pip（往返 1.2 pip）**的 markup，成本与 Pro 账户条款相同。 <https://next.dev.pretrade.pepperstone.com/en-af/trading-platforms/social-trading/myfxbook>、<https://www.myfxbook.com/fr/community/trading-systems/mplus1/1468756>、<http://www.myfxbots.com/blog/tickmill-myfxbook-copy-trading.html>
- **Provider 怎么收钱**：不是向订阅者收费，而是**通过券商流量的佣金**。Myfxbook 的官方问答原话："You must open an account with your broker **through us** (or use an existing one) so we can **pay the AutoTrade providers commissions** for successful trades generated in your account." <https://www.myfxbook.com/fr/community/trading-systems/mplus1/1468756>
  - **待核**：Myfxbook 给 provider 的佣金比例/计算口径（按手数？按点差？）未公开。
- **FX Blue**：分析工具、Trade Mirror、Personal Trade Copier、Trading Simulator 均**免费**（第三方核查："we found no price list for private users; everything we saw is described as free"）；商业模式靠 **FX Blue Labs 向券商/prop firm 卖技术** + 广告/联盟。 <https://algoverdict.com/en/software/fx-blue>

### ④ 跟单方资金如何托管与隔离
- AutoTrade 是"**账户镜像**"：资金在复制者**自己的券商 MT4 账户**，系统在 Myfxbook 的**专用服务器**上运行镜像，**不需要本地装软件/VPS**；复制者可随时增删系统、手动平掉自动开的仓位、可继续手动交易。 <https://next.dev.pretrade.pepperstone.com/en-af/trading-platforms/social-trading/myfxbook>、<https://www.myfxbook.com/fr/community/trading-systems/mplus1/1468756>
- FX Blue Trade Mirror 同理：sender 与 receiver 各自在自己 MT4/MT5 上跑 EA（可任意 MT4/MT5 组合），订阅者对风险参数完全自主（按相对权益调整手数、按品种/魔术号过滤、可反向、可限交易时段、可处理部分平仓）。 <https://www.fxblue.com/en/tools-for-download/fx-blue-internet-trade-mirror>

### ⑤ 排名 / 评级
- Myfxbook 的系统页/列表展示：Gain、Drawdown、Monthly Performance（系统列表页字段），另有 Sharpe、波动、交易时段分析等"进阶统计"。 <https://www.myfxbook.com/systems>；第三方教程指出新手误区是只看 Gain，真正该看 **Drawdown**。 <https://mister.forex/cn?p=60970>
- **待核**：Myfxbook 未公开"系统排名公式"；本次检索到的是列表字段与筛选，而非权重说明。
- FX Blue 的定位是"给你自己的账户做公开分析页 + 可嵌入的图/组件（widgets/portfolios/feeds）"，不提供平台级排名榜。 <https://algoverdict.com/en/software/fx-blue>

### ⑥ 风控与处置
- 复制者侧：**multiplier（风险倍数）** 可调（1 = 与 provider 同风险），平台用 "risk bar"（= 所订阅系统的最大回撤区间 0%–100%）实时显示真实风险；可随时移除系统。 <http://www.myfxbots.com/blog/tickmill-myfxbook-copy-trading.html>
- 平台明确免责：券商"对 AutoTrade 产生的信号与由此产生的交易无控制权，也不承担任何责任"，信号"不构成一般或个性化建议"。 <http://www.myfxbots.com/blog/tickmill-myfxbook-copy-trading.html>
- **FX Blue 无任何平台级风控/强平/下架机制**（无支付、无排名、无处罚）—— 只有 EA 参数级保护。 <https://www.fxblue.com/en/tools-for-download/fx-blue-internet-trade-mirror>

### ⑦ 对供给方的结算方式
- Myfxbook：由**券商侧佣金**结算（见③），因此 provider 的"结算"= 券商按其账户产生的跟单交易量付佣；Myfxbook 未公开账期/频率（**待核**）。
- FX Blue：**没有支付通道**，不存在结算。 <https://www.fxblue.com/en/tools-for-download/fx-blue-internet-trade-mirror>

---

## 7. cTrader Copy（Spotware 生态，按券商部署）

来源：成为策略提供者 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>；费用计算 <https://help.ctrader.com/ctrader-copy/fees-calculation/>；券商侧落地示例 <https://deriv.com/zh-cn/academy/trading-guides/how-to-become-a-ctrader-strategy-provider>、<https://support.tradingmoon.com/hc/en-us/articles/33535274361361-Quick-step-by-step-guide-to-become-Strategy-Provider>

### ① 供给方入驻门槛与审核
- 必须是 **live 实盘账户**，且**只有对冲（hedging）账户能提供策略，净额（netting）账户不能**。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- **券商给账户分配"会员类型"来控制是否可收费**：**Full membership（FM）**可提供免费+付费策略（且可被任意券商的 cTrader 用户复制）；**Demo membership（DM）**只能提供免费策略。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- **进入策略列表（可被发现）的纳入门槛**（3 条，全部要满足）：**账户余额为正；过去 72 小时内至少成交 1 笔；历史总 ROI > -90%**。不满足的仍可通过直接链接分享，但**不出现在列表与搜索里**。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
  - Deriv 的实现另有细化（属券商自选门槛，可作"券商可加严"的证据）：**至少 1 个持仓、72 小时内有成交、累计 ROI > 90%（原文如此）**。 <https://deriv.com/zh-cn/academy/trading-guides/how-to-become-a-ctrader-strategy-provider>
- 上架需填：**策略名（唯一、≤80 字符、不可含特殊字符、创建后不可改）**、**最低投资额**、三类费率、**独立收费用账户（必须与策略账户不同）**、允许复制对象（仅实盘 / 实盘+demo）、**可见范围（所有人 / 仅邀请链接）**、**持仓可见性（所有人 / 仅跟单者 / 无人）**、策略描述。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- **上架后不可对投资者隐身**：官方警告 "You cannot hide your strategy from investors after it has started" —— 持仓可见性必须在开始前配置，之后要改只能先停播。即"公开是单向门"。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>

### ② 业绩数据来源与防作弊
- 数据=V **策略账户在券商侧的真实成交**（cTrader 是券商平台，无外部对账问题）。
- 结构性防作弊：
  - **改费率/可见性/持仓可见必须"先停止提供策略"**，且停止后**所有投资者自动停止复制**；改完再重启，**新费率只对重启后的复制生效**。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
  - **改费门的完整条件（fees 页写得更严）**：`Any of the fees can be adjusted only after the strategy is stopped and no investors are copying it. New fees will be applied to the investors only after they restart copying.` → 即"**停播 且 已无投资人跟单**"双条件（注意：不只是停播，还要等投资人真的都停了；且重启后要投资人**重新点一次跟单**才吃新费率）。抄规则时别漏这层。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
  - **策略不能由提供者自行删除**，只能被系统**自动删除**：策略 >30 天且（无成交 或 处于 "stopped" 状态累计 30 天）触发自动删除。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
  - **计费与仓位会计模型公开（equity-to-equity）**：provider 入金会自动**减**投资人持仓量、出金会自动**增**，因此"刷规模/抽本金"会直接影响跟单者仓位并在页面留痕；官方另直接警告"**provider 在持仓期间出入金可能给投资者的跟单账户造成亏损**"（应写进披露/协议）。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
  - 未通过纳入门槛的策略会"藏"起来（只有直接链接可见），形成软性质量门槛。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>

### ③ 收费模式
- 供给方自定、可任意组合，**三项上限**：
  | 费用 | 计费基数 | 上限 |
  |---|---|---|
  | Performance fee | 投资者**净利润**（HWM 模型） | **≤ 40%** |
  | Management fee | 投资者**权益**（按年化百分比、**每日计提**） | **≤ 10% / 年** |
  | Volume fee | 每百万美元跟单成交量（**按单边、加减仓各收**） | **≤ USD 10 / 百万** |
  <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- 官方算例（可直接抄进自家规则文档）：投入 $1,000、业绩费 10%、管理费 5%、volume fee $5/百万 → 净利 $700 时业绩费 $70；管理费 $1,000×5%/365 = **$0.14/天**；volume fee 1 手 EURUSD ≈ $1.19（开+平双边）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- **平台抽成（重点）**：**"cTrader charges a 30% commission on all fees earned by the strategy provider from 4 July 2026 onward"** —— 对策略提供者赚到的**全部费用**抽 **30%**，**从 provider 的费用里自动扣**，**不额外向投资者收费**。官方算例：业绩费 25% + volume fee $5/百万 → provider 共赚 $30 → 平台抽 $9 → provider 得 **$21**。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>

### ④ 跟单方资金如何托管与隔离
- 复制发生在**投资者自己在同一券商的 copy-trading 专用账户**里（cTrader 复制是券商内的功能；券商可给不同账户不同 membership）。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- 收费也**不碰本金**：买卖单在投资者账户执行，费率在对投资者开单前即展示（"An investor can instantly see all fees to be paid on the Start copying button"）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- 提供者的费用**打到其单独指定的 fee account**（官方要求必须是另一个实盘账户），即**营收账户与策略账户物理分离**。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>

### ⑤ 排名 / 评级
- 策略摘要页固定展示：**全期 ROI、策略吸引的投资人资金、复制该策略的投资人数、策略年龄**；策略页有 Provider analytics（总佣金、历史投资人总数、日均投资人数、实盘复制总量、日均复制量、复制成交总数、当前实盘复制资金等）。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- 列表可筛选/排序（Strategies 标签页 + strategy finder），并且**不符合纳入门槛的策略不在搜索里**。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- **Rank 是官方公布的因子清单（方法本身 proprietary，权重不公开）**——12 个因子（v4 补充，官方 Sorting→Rank 段）：<https://help.ctrader.com/ctrader-mac/copy/strategy-list>
  1. **ROI（近期加权高于历史）**：原文 "It is much more important for an investor to see strategies that are performing well now, not those that performed well previously."
  2. **Equity-based ROI**：用"每 1% ROI 消耗了多少自有资金"衡量资金效率（取均值）——不是纯收益率。
  3. **Trade duration**（有交易的天数，越活跃越靠前）、4. **Trade activity**（是否积极回应行情）、5. **Number of profitable months**（盈利月数 − 亏损月数）、6. **Risk**、7. **Equity drawdown**（越低越靠前）、8. **Risk reward**、9. **Invested funds**（在跟实时资金越多越靠前）、10. **Number of live investors**、11. **Own funds**（提供者自己投在策略里的钱越多越靠前）。
  12. **Fees —— 官方明确降权**：`strategies that apply management fees and volume fees are downgraded in the rank calculation`（"很多交易者认为业绩费对投资人最公平"）。→ **"只收业绩费"在 cTrader 是排名优势**，这条对我们设计费率结构有直接参考价值。
- 另可在 Rank 之外按 ROI / Investors / Investor funds (live) 直接排序。 <https://help.ctrader.com/ctrader-mac/copy/strategy-list>
- 策略详情页的**最低投资额是硬锁**：复制期间若从跟单账户出金会使 equity 低于最低投资额，则该笔资金**不可提出**。 <https://help.ctrader.com/ctrader-mac/copy/strategy-list>
- **待核**：cTrader 未公开具体排名权重公式。

### ⑥ 风控与处置
- 提供者停播 → 投资者自动停止复制且**持仓被自动平掉**（官方明确 warn）。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- 无成交 30 天 → 自动删除策略；provider 无法自行删除。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>
- 券商侧可限制 membership（DM 只能免费策略），并可给"风险控制/纳入门槛"加严（Deriv 例）。 <https://deriv.com/zh-cn/academy/trading-guides/how-to-become-a-ctrader-strategy-provider>
- 收费触发点明确（**每月 1 日统一扣费**；provider 停播、投资者停止复制、投资者提现 → 立即结算并不再有 unrealised 费）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
  - **"提款即全额加速计费"**值得单独记：投资者从跟单账户**提款**时，"all fees will be charged at once and in full"，同时立即按 equity-to-equity 重算其手数与后续交易 → 等价于"**提款即加速确认业绩费**"。这是收益保护设计，也是必须在协议里明示的条款（否则易成客诉点）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
  - 另：管理费/量费**与业绩无关**（管理费按年化 %、按日计提；量费按单边、开平各收一次），在"只奖业绩"的合规叙事里属于必须单独披露的两类费用。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>

### ⑦ 对供给方的结算方式
- 投资者侧**每月 1 日**统一扣费，扣完**立即**打到 provider 指定的 fee account；**每笔投资者一个独立入账交易**，币种自动换算，并邮件通知明细。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- 券商"**立即**报销"已实现的 performance/management fee 给 provider（volume fee 在执行时扣投资者的、随业绩/管理费一起打给 provider）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- 平台在打款时**直接扣掉 30% commission**（2026-07-04 起）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>

---

## 8. CopyFX（RoboForex）

来源：官方招募页 <https://roboforex.com/copy-trading/share-your-strategy/>；CopyFX 使用条款 PDF <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>；服务说明 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>；支付 FAQ <https://roboforex.com/help/uncategorized/que-pago-debo-realizar-por-la-copia-de-operaciones>

### ① 供给方入驻门槛与审核
- 路径是"券商内开户"：**注册 RoboForex 并开对应实盘账户**（MT4 任意实盘；MT5 需 **Hedge** 系统；R StocksTrader 需 **Hedge**）；**入金 ≥ 100 USD** 后可设置订阅条件并开始分享策略。 <https://roboforex.com/copy-trading/share-your-strategy/>
- 无独立"Seller 审核"环节，实质门槛是券商 KYC + 账户类型 + 最低入金 100 USD（RoboForex Ltd 由伯利兹 **FSC** 监管，牌照 No. 000138/7）。 <https://roboforex.com/copy-trading/share-your-strategy/>、<https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>
- 不支持**跨平台**复制；同一策略要挂在多个平台需分别建 trader 账户。 <https://roboforex.com/copy-trading/share-your-strategy/>
- 上线前可用 **ProCent 账户**（美分账户）做真实市场条件下的低风险测试。 <https://roboforex.com/copy-trading/share-your-strategy/>
- 可设"**仅按请求接受订阅者**"（request-only）模式。 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>

### ② 业绩数据来源与防作弊
- 数据=RoboForex 账户在券商内的真实成交（同 cTrader 逻辑，无外部对账）；复制只能在同一券商、同一平台内发生。 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>
- 条款层面对"计费边界"作了硬规定（原文条款编号）：
  - §5.5 Performance Fee 的"投资者结果"= 自该方案生效起**所有被复制仓位产生的总利润**（含浮动的，见 §5.9）。
  - §5.6 用 **"Delta" 参数**（本次计费周期内、此前未付过佣金的利润之和）乘费率。
  - §5.8 Subscription Fee **只有在 Delta 为正时才收**（Delta ≤ 0 → 收费为 0）。
  - §5.10/5.11 Volume Fee 只统计**在该计费周期内已平仓**的被复制仓位。
  - §5.22 只统计"**当前佣金方案生效之后**复制的仓位"。
  <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>
- **无追缴机制（对投资者友好）**：§5.15 账户可用资金不足 → 只扣可用部分；§5.16 完全无可用资金 → **不付且系统不会补收**；§5.17 不得从**占用保证金**或**促销赠送资金**中扣佣金；§5.18 只能从"被复制订阅所在的同一账户"扣，不得从投资者其他账户调钱；§5.19 公司不补偿被扣不足的差额；§5.20 不做"佣金负债"结转 —— **未付掉的佣金在下一次计算时也不会补收**。 <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>

### ③ 收费模式
- 三种方案（由 Trader 在"Conditions"里选）：**Performance Fee**（官方招募页写 **5%–50%**，首页横幅写 **0–50%** 的订阅者总利润）、**Volume Fee**（按复制手数）、**Subscription Fee**（固定订阅费，需 Delta>0 才触发）。 <https://roboforex.com/copy-trading/share-your-strategy/>、<https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>
- **平台不额外抽成**：§5.21 原文"公司对使用 CopyFX 系统不收取任何额外佣金；投资者支付的全部佣金按 Trader 设定的费率转给 Trader 与 Affiliate"。 <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>
  - 这就解释了为什么 RoboForex 敢写"no additional usage fees"、"no extra commission on top"——**它的收入来自券商点差/交易，不是抽成**。 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>
- Trader 还可以叠加做 RoboForex 联盟（推荐新客户可拿**最高 85% 的点差 + 30% 的隔夜利息**分成）。 <https://roboforex.com/copy-trading/share-your-strategy/>

### ④ 跟单方资金如何托管与隔离
- 资金在投资者**自己 RoboForex 账户**（官方话术："你的投入资金安全地存放于你的账户，只有你能访问"）；复制模式可选，且**可暂停、可对已复制交易设置挂单、可手动平仓**。 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>
- Trader 不会操作投资者资金；Trader 只设"订阅条件（conditions）"。 <https://roboforex.com/copy-trading/share-your-strategy/>
- 佣金直接从投资者**可用资金**扣（见②），不触及保证金。

### ⑤ 排名 / 评级
- 官方公布可筛选/排序的评级因子：**Profit/Loss（策略总盈亏）、Maximum drawdown（权益相对余额的最大跌幅）、Account opened, days（在 CopyFX 分享策略多少天）、Investors（订阅者数量）**；"透明可靠的评级系统"。 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>
- **待核**：权重公式未公开。

### ⑥ 风控与处置
- 投资者侧权限：选复制模式（比例）、暂停复制、手动平仓；投资者可在任意时刻（即使有开仓）**主动终止订阅**，此时系统会把开仓的浮动结果一并计入佣金计算（§5.12）。 <https://roboforex.com/hr/investments/investment-platforms/copyfx-service/>、<https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>
- Trader 侧：可设 request-only 准入、可主动终止某订阅（"by request" 模式，立即结算，§5.4）。 <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>
- **待核**：未见官方公布"策略长期亏损/账户爆仓/停更"的强制下架或扣分条款。

### ⑦ 对供给方的结算方式
- Trader 自定**投资周期 1 / 2 / 4 周**；佣金在**投资周期结束时的周一 00:00（服务器时间）自动入账**；若投资者提前取消订阅，**则在取消后几分钟内**结算入账。 <https://roboforex.com/copy-trading/share-your-strategy/>
- 条款版时间表略有差异表述（"周六"结算 / 立即结算两种触发，§5.2–5.4）→ 以招募页"周期结束周一 00:00 + 取消即时"为主，条款中的"Saturday"标注为**待核**（可能是旧版或不同方案）。
- 跨币种按公司内部汇率换算（§5.13/5.14）。 <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf>

---

## 9. 横向对比表

### 9.1 准入、业绩来源、资金与托管

| 平台 | 供给方准入（KYC/实盘/历史） | 业绩数据来源 | 资金在哪 / 供给方能否碰钱 | 隔离方式 |
|---|---|---|---|---|
| **MQL5 Signals** | 需过 **Seller** 审核（个人资料+身份证件照片）；仅真实账户（禁 demo/contest/cent）；杠杆 >1:500 不可被订阅；1 账户=1 Signal；审核纯自动化、不给拒因 | 只读 investor password，券商侧抓取；**注册时回拉全历史**；禁止基于已有 Signal 新建；造假→封号+退款买家 | 订阅者自己的券商账户；**Provider 完全不碰钱** | 平台只分发信号+收订阅费（MQL5 支付系统内） <https://www.mql5.com/en/signals/rules> |
| **ZuluTrade** | "Anyone can become a Leader"；允许 Demo/Social（Telegram/Discord）；同邮箱最多 10 个；描述 250–2000 字有内容禁令；**无正式背景审查**（第三方） | ZuluTrade 账户或外部券商**只读**镜像/import；reward validation + anti-abuse；不合规可限制被跟单 | 跟单者自己的券商账户（或 ZuluTrade Live 账户）；Leader 只广播信号，跟单者可覆盖 | 官方未披露客户资金隔离细节（**待核**） <https://zulutrade.com/leader-guide> <https://www.daytrading.com/zulutrade-vs-acy-securities> |
| **eToro PI** | **只有项目成员可被复制**；申请门槛：权益≥$2,000、交易史≥2 月、全名/真人头像、无封锁；行为门槛：日风险分≤7、周回撤≥-25%、单仓<50%、盈利月≥30%、12 月内≥3 品种；人工审核 10 个工作日 | eToro 平台内账户（券商自有数据，无需外部对账）；风险分阈值与容量阈值可禁止被复制 | 各自在 eToro 账户内；**PI 不接触 Copier 资金** | eToro 明确"无自由裁量权、按用户指令复制、不预审被复制者"（美国披露） <https://www.etoro.com/copytrader/popular-investor> |
| **Collective2** | 无业绩审核，**买套餐即可上架**（$19/$39/$99 每策略每月）；**不要求真实券商账户** | **模型账户（hypothetical）**；可选 BrokerTransmit/API/MT4/MT5/TS/NinjaTrader；TOS/C2Star 认证补信用 | C2 不是券商、不托管；资金在订阅者自己的券商 | 无托管、无牌照式隔离；靠"hypothetical"强制标注 + TOS 认证 <https://collective2.com/choose-plan> |
| **Darwinex** | 必须 Darwinex 实盘 MT4/MT5（**demo 明确不行**）；≥25 笔代表交易 + ≥15 天 + 权益≥1,000；周末生成、**人工审批** | 券商侧认证 track record + 平台风险引擎实时处理 | 资金由 Darwinex（FCA/CNMV 受监管 broker + asset manager）管理；**provider 不碰钱** | 投资买的是 DARWIN 合成指数；FSCS £85k / FOGAIN €100k；风控与 provider 个人风险"绝缘" <https://help.darwinex.com/how-to-create-a-darwin> |
| **Myfxbook AutoTrade** | 无 Seller 审核；只有 **verified** 系统进列表；仅真金实盘（非 demo），人工筛选 | investor password 每日多次直连券商抓取 + 与上传数据比对（不一致以券商数据覆盖重算）；**交易权属用授权码验证** | 复制者自己的券商 MT4 账户；云端镜像无需 VPS | 券商需把账户加入 AutoTrade 组（1–2 工作日审核） <https://www.myfxbook.com/blog/author/Admin/page/21/> |
| **FX Blue** | **无审核**；sender 自己把 receiver 加进白名单 | Publisher EA 实时发布（可设起始日/筛交易/60 秒更新）或 investor password 同步 | 各自账户，EA 在本地点对点镜像 | **无平台层**；无支付、无排名、无处罚；结果默认公开（可用 PIN/白名单） <https://algoverdict.com/en/software/fx-blue> |
| **cTrader Copy** | 需 live **对冲**账户（netting 不可）；券商分配 **FM**（可付费）/ **DM**（只能免费）；纳入列表：余额>0 + 72h 内有成交 + 全期 ROI>-90% | 券商内真实成交 | 复制发生在投资者自己的 cTrader copy 账户；提供者营收打**独立 fee account**（必须与策略账户不同） | 券商内隔离；停播即强平投资者仓位 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider> |
| **CopyFX（RoboForex）** | 券商内开户即可（MT4 实盘 / MT5-**Hedge** / R StocksTrader-Hedge）+ **入金 ≥100 USD**；无独立上架审核 | 券商内真实成交（同一券商、同平台） | 投资者自己的 RoboForex 账户；Trader 只设 conditions | 佣金只从投资者**可用资金**扣，不得动保证金/促销金（条款 §5.17） <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf> |

### 9.2 收费、分成、排名、风控、结算

| 平台 | 跟单方付什么 | 平台抽成 | 供给方实际拿到 | 排名/评级核心 | 硬风控 | 结算节奏 |
|---|---|---|---|---|---|---|
| **MQL5** | **月订阅费**（供给方定价）；无其他佣金 | **20%** | **订阅费 80%** | Reliability %（公式未公开）+ Growth/Weeks/MaxDD/Sharpe/Recovery Factor/订阅者资金等；另有"增长集中在 N 天"警示 | 杠杆 >1:500 不可订阅；订阅者"净值低于 X 自动停止并平仓"；管理员可无理由下架 | 订阅期**结束后一周**入账；提前停播则**当期不结算**；取消订阅**不退款** |
| **ZuluTrade** | ZuluTrade Live：**免费**（最低入金 $100）；外部券商：**$30/Leader/月**（长周期省 5–10%） | 不向 Leader 抽成（收入来自跟单订阅+券商侧） | **每日跟单活动奖励**：Live Copier $1.00/日、外券 Copier $0.50/日；Demo $0.50/$0.30；Social $0.50/$0.30（每 Copier 每日一次）；另有 Classic：0.5 pip/手 or $5/$100K + 引荐量返佣 | **ZuluRank**（成熟度/敞口/回撤/表现）+ Risk-score 1–5（Sharpe 反演归一化）；EU 榜门槛 8 周+DD<30%+均值；前 2,000 名 | **ZuluGuard**（逐 Leader 设额度，触发即平仓+禁用）；可条件止损/止盈；违反指南可限制被跟单 | 按月累计；**每个 Leader–Copier 配对达 HWM 才可提现**；跌破 HWM 挂起；**已付不追回** |
| **eToro PI** | **不向 PI 付费**（只有正常交易成本） | eToro 自掏腰包付 PI | **1.5% × 月均 AUC /12**（第 2 级起，每月 10 日前）；Cadet 级 cap $250–$500/月；>$100M 部分 0.25% | Return(24M)+Copiers 双指标展示；Discover 用动态性能/互动过滤器（权重未公开）；风险分约束 | 准入门槛即风控（风险分/周回撤/单仓/盈利月/品种数）；违反杠杆/风险分/权益/社区规范**可扣发付款** | 月度支付，由 eToro 支付（付款条款按辖区可变） |
| **Collective2** | **订阅费**（经理自定，官方建议 $49–199/月） | **50%**（普通）/ **40%**（TOS 认证） | **50% / 60%** 订阅费 + 自己的定价权 | 榜单多维排序（Heart Attack Index、Sharpe、% Profitable、Max DD、Suggested Capital…）+ **C2Star / TOS / Featured** 标签；2026 新增 **AI Agent Leaderboard** | C2Star 5 档硬阈值（跑赢 SP500 ≥+1%、90 日回报≥+2.5%、24h 回撤≤5%/$2k、全期≤$5k、模型权益 $40k–60k、订阅价≤$150）；禁 gamesmanship；rescale 只能向下；reset $30 | **每月 20 日**结算；**只汇出 45 天以上的交易**（首笔可能 75 天到账） |
| **Darwinex** | 投资人付 **管理费 1.2%/年** + **业绩费 20%**（季度、HWM） | **推算约 5 个百分点业绩费**（20% 收 − 15% 付）+ 1.2% 管理费 | **15% × 投资人利润** + **15% × DarwinIA 种子资本利润**；Zero 路径另付 €45/$50 月费（虚拟） | **DarwinIA 资金分配赛**（SILVER 约 15% 每月获配、GOLD 最高 €3M）+ **INDX** 组合 | **风险引擎强制月 VaR(95%) ≤6.5%**；平台决定仓位规模；Zero 明确"无月度收益目标、无回撤淘汰" | 业绩费季度结算（投资人侧）；DarwinIA 月度分配；Zero 月订阅、restart=1 个月订阅 |
| **Myfxbook** | **不收 performance/management fee**；成本在券商侧（部分免费、部分点差加价，Tickmill 例：0.6 pip/边） | 券商侧（spread markup / 开户关系） | 券商侧佣金（比例**待核**） | 列表字段 Gain/Drawdown/Monthly + 进阶统计；**未公开排序公式（待核）** | 仅 verified 且真金实盘才上架；复制者 multiplier（1=同风险）与 risk bar；券商不就信号负责 | 券商侧佣金结算（账期**待核**） |
| **FX Blue** | **免费** | 无（靠 FX Blue Labs 卖技术给券商/prop + 广告） | **无支付通道** | 无排名榜（只有自制分析页/嵌入组件） | **无平台风控**（只有 receiver EA 参数：风险手数、品种/魔术号过滤、反向、时段、部分平仓） | 无 |
| **cTrader Copy** | 供给方设定：业绩费 ≤40%（HWM）、管理费 ≤10%/年（日计提）、volume fee ≤$10/百万（双边）+ 最低投资额 | **30%**（对 provider 全部费用，**2026-07-04 起**） | 费用总额 −30%；**每月 1 日**统一扣、即刻到账 | **官方公布 12 个 Rank 因子**（近期 ROI 加权 > 历史、equity-based ROI、交易天数/活跃度、盈利月数、风险、回撤、盈亏比、在跟资金、在跟人数、自有资金、**收费方式**）；方法 proprietary、权重不公开；**收管理费/量费被降权** | 停播即强平所有投资者持仓；30 天无成交/停播自动删除（**provider 不能自行删**）；改费须"**停播且已无投资人跟单**"；**上架后不可隐身** | **每月 1 日**；触发点：停播 / 投资者停止 / **投资者提款（all fees charged at once and in full）** |
| **CopyFX** | 供给方设定：业绩费 5–50%（或 0–50%）、volume fee、subscription fee | **0%**（官方："不额外收佣"，佣金全额转给 Trader+Affiliate） | **100% 的订阅/业绩/量费**（可叠加联盟分成：最高 85% spread + 30% swap） | 因子：P/L、Max Drawdown、账户天数、投资者数（权重未公开，**待核**） | 无强制下架公开条款（**待核**）；投资者可随时取消并即时结算；Trader 可 request-only | 周期 1/2/4 周，**周期结束周一 00:00** 入账；投资者取消 → 数分钟内结算；**不追缴未付佣金** |

### 9.3 一张"平台费率"速查（含数字的只有这 6 个是官方明示）

| 平台 | 官方明示的费率/抽成 | 出处 |
|---|---|---|
| MQL5 Signals | **20%**（从 provider 分成里扣） | <https://www.mql5.com/en/signals/rules> §V.06 |
| cTrader Copy | **30%**（2026-07-04 起，对 provider 全部费用） | <https://help.ctrader.com/ctrader-copy/fees-calculation/> |
| Collective2 | **50% / 40%**（TOS 认证者 40%） | <https://support.collective2.com/hc/en-us/articles/203081490-How-much-do-I-get-paid> |
| Darwinex | 投资人付 **20% 业绩费 + 1.2% 管理费**；provider 拿 **15%** 业绩费 | <https://help.darwinex.com/how-to-create-a-darwin>、<https://www.darwinex.com/invest/PFW> |
| ZuluTrade | 跟单方 **$30/Leader/月**（外部券商）；provider 得 **$1.00 / $0.50 / $0.30 每日每 Copier** | <https://zulutrade.com/pricing>、<https://zulutrade.com/leader-guide> |
| CopyFX | 平台抽成 **0**；业绩费上限 **50%** | <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf> §5.21 |

---

## 10. 2024–2026 的新趋势（只写抓得到的实证）

**T1｜监管把"全自动复制"定性为组合管理，个人挂靠牌照成为唯一解**
- ESMA 早在 **2023-03** 就发布《Supervisory Briefing on supervisory expectations in relation to firms offering copy trading services》，2023 年起的口径是：**自动执行第三方信号、客户无需逐笔确认 → 视为组合管理（portfolio management）**；FCA 同样适用 ESMA 2012 年 MiFID Q&A 的口径：允许客户自设金额或最大亏损上限**并不改变**这一定性。 <https://www.skadden.com/-/media/files/publications/2025/05/update_on_mica_implementation_implications_for_copy_trading_services.pdf>、<https://fxtrusts.com/resources/blog/copy-trading-regulations-by-region>
- **2025-04**：ESMA 的 MiCA Q&A 把同一框架延伸到**加密资产的 copy trading**（MiCA 未单列 copy trading，需按具体加密资产服务逐案判断；自动化执行仍"通常构成组合管理"）。Skadden 2025-05 备忘录是这条时间线的可靠二手来源。 <https://www.skadden.com/-/media/files/publications/2025/05/update_on_mica_implementation_implications_for_copy_trading_services.pdf>
- **2025-07**：巴西 CVM 第 3/2025 号通告把**收月费/年费/入会费的跟单服务认定为证券分析（investment advice）**，只有 APIMEC 认证分析师可做（并带来"分析师在禁售期内不得交易其覆盖证券"的连锁问题）。来源为二手整理，**待核**（建议直接查 CVM Circular Letter 3/2025 原文）。 <https://www.fxbrokertrust.com/zh-tw/insights/5250>
- **2026-06**：DFSA 发布首期《Conduct Supervisory Pulse》，DIFC 持牌经纪机构从 2022 年的 49 家增至 2026-03 的 72 家，早期调查显示 **18% 机构没有成文的员工个人账户交易政策、32% 没有员工交易登记簿**——对跟单平台的影响是"主账户"上的行为监管会被跟单人数放大。来源为二手整理，**待核**。 <https://www.fxbrokertrust.com/zh-tw/insights/5250>
- 事实层面可对照的"合规解法"只有三条路：①**平台持牌当资产管理人**（Darwinex）；②**平台当券商、把复制包装成用户指令**（eToro 的美国披露措辞）；③**只做信号分发，交易留在客户自己券商账户**（MQL5、Myfxbook、FX Blue）。
- **但要给姿势②打个折**：ESMA/FCA 原文明确"客户可以自设投资金额或最大亏损上限，**并不因此改变**组合管理定性"（Skadden 备忘录复述 https://www.skadden.com/-/media/files/publications/2025/05/update_on_mica_implementation_implications_for_copy_trading_services.pdf ；业界整理 https://fxtrusts.com/resources/blog/copy-trading-regulations-by-region ）→ eToro 的"no discretion / 按用户指令"论证是建立在**美国 SEC/FINRA 券商框架**下的（见其 2025-10 披露），**不能直接搬到 MiFID 辖区**；在欧盟要落地"平台不持牌"的跟单产品，风险很高。

**T2｜从"业绩分成"转向"订阅 + SaaS 费"：平台开始向两边收费**
- **ZuluTrade**：明确改出 **$30/Leader/月** 的跟单订阅（外部券商场景），同时把 Leader 报酬改成**按天固定额**（Live Copier $1.00/日）＋ must-pass HWM。 <https://zulutrade.com/pricing>、<https://zulutrade.com/leader-guide>
- **cTrader**：**2026-07-04** 起对 provider 赚到的全部费用抽 **30%**（此前 0%）。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- **Darwinex Zero**：**订阅制（€45/$50 月）替代注资**，虚拟账户建 track record、无目标无淘汰、可赚 15% 业绩费、track record 可迁移到实盘。 <https://www.darwinexzero.com/docs/how-much-does-it-cost>、<https://darwinex.cn/>
- **Collective2**：经理侧套餐价格固定（$19/$39/$99 每策略每月）多年未变，等于对供给方收 SaaS 费。 <https://collective2.com/choose-plan>
- **Myfxbook**：**2026-04-29** 上线 **Strategy AI** 订阅（$25 / $50 / $150 月，25k / 60k / 216k credits），生成 MT5 EA + 云回测 + 版本管理。 <https://www.myfxbook.com/blog/2026/04/29/introducing-strategy-ai-create-mt5-trading-strategies-without-coding>、<https://www.myfxbook.com/strategy-ai>

**T3｜"无自有资金的虚拟 track record"变成正经产品线（但不是 prop）**
- Darwinex Zero 明确与 prop 划界："**This isn't a prop challenge** —— no monthly return targets or drawdown rules"，交易是虚拟的、只有会员费成本；并攻击 prop 的"closed model"（"多数 prop 采用封闭模式，没有外部投资人，所以你不成功他们才赚钱"）。 <https://www.darwinexzero.com/track-record>
- **FX Blue 也出了 Trading Challenges**（免费、无券商注册、浏览器/手机下单、可自设期限/目标/最大亏损/单日最大亏损），并自认是"在付 prop 报名费之前先试水"。 <https://www.fxblue.com/>（首页 "Trading Challenges" 区块）
- 含义：**"先用零成本虚拟账户建立可验证记录，再对接真钱"** 已成标准漏斗（Darwinex Zero → DARWIN → DarwinIA/INDX）。

**T4｜AI 从"标签"变成"分类 + 独立榜单 + 工具链"**
- **Collective2** 榜单出现独立分类 **"AI Agent Leaderboard"**（与 AI 相关的策略已能单独成榜）。 <https://collective2.com/leader-board>
- **Myfxbook Strategy AI**（2026-04-29）：自然语言出 MT5 EA、云回测、版本对比/回滚；官方自述 2026-03 在"20 种交易策略实现"基准上通过率 97%。 <https://www.myfxbook.com/blog/2026/04/29/introducing-strategy-ai-create-mt5-trading-strategies-without-coding>
- **eToro**：把"App Store + Builder Programme"作为第二条获客路径——成员可把自己的策略**打包成 app 发布到 eToro App Store**（"A second route to copiers, beyond CopyTrader"），并有独立权限体系。 <https://www.etoro.com/copytrader/popular-investor>
- 存续风险随之出现：AI 生成的策略同质化（C2 的"gamesmanship"条款正是"跑多个实质相同的策略"），说明**"禁止重复/实质相同策略"会变成审核核心**。 <https://collective2.eu/c2star/showRequirements>

**T5｜"教育/资格"成为准入条件（尤其欧洲）**
- eToro：Elite / Elite Pro 必须先完成 **CISI Level 3 + Level 4**，eToro 报销并给 $400/$800 完成奖、每级 $1,000 培训补贴；每月至少 1 篇 ≥100 字更新。 <https://www.etoro.com/posts/0__entry__70a1b2c0-c8bd-4367-b883-e2d439262800>、<https://www.etoro.com/copytrader/popular-investor>
- 与监管口径同源：既然"被复制者发布推荐即以专家身份示人"，就会被市场滥用条例（MAR）盯上（第三方整理，**待核**）。 <https://www.fxbrokertrust.com/zh-tw/insights/5250>

**T6｜区域扩张与新牌照动作（2025–2026）**
- **2025-10-29**：eToro 把 **CopyTrader 带到美国**（此前美国用户没有 CopyTrader）；美国侧由 **eToro USA Securities Inc.**（SEC 注册券商 / FINRA / SIPC）承接股票 ETF，加密由 **eToro USA LLC**（FinCEN MSB，不受 SIPC）承接；披露文件明确"CopyTrader 不是投资建议工具、eToro 无裁量权"。 <https://investors.etoro.com/news-events/press-releases>、<https://www.etoro.com/wp-content/uploads/2025/10/Lets-Talk-About-CopyTrader-disclosure-October-2025.pdf>
- **2025-11-03**：eToro 推出 **Club 订阅**（$4.99/月 或 $49.99/年，7 天试用），把"会员等级+权益"做成独立订阅产品。 <https://investors.etoro.com/news-events/press-releases>
- **2025-10**：eToro 把 Popular Investor 项目改称 **Pro Investor**，并把层级改述为 Level 1–4（"Popular Investor → 完成资格后成为 Pro Investor"）。 <https://www.etoro.com/copytrader/popular-investor>（页面含 2025-06-04 版 T&C 链接）
- ZuluTrade 的牌照结构已从单一欧盟主体扩为 **FSC 毛里求斯 + CMA 阿联酋 + CySEC 塞浦路斯**（官方牌照页）。 <https://www.zulutrade.com/zh-CN/regulations-licenses>

**T7｜"高水位线（HWM）+ 配对级结算"成为事实标准**
- ZuluTrade：**每个 Leader–Copier 配对各算一个 HWM**，跌破就挂起、已付不追回（官方专门解释为什么不用账户级 HWM：简单、公平、透明、与跟单者对齐）。 <https://zulutrade.com/leader-guide>
- cTrader：performance fee 强制用 HWM。 <https://help.ctrader.com/ctrader-copy/fees-calculation/>
- Darwinex：业绩费"每季度结算、按 HWM 计算"。 <https://www.darwinex.com/invest/PFW>
- CopyFX：用 **Delta 参数**（只对未付过佣金的利润增量收费），Subscription Fee 也要求 Delta>0。 <https://my.roboforex.com/files/document/terms_of_use_of_copyfx_en.pdf> §5.6、§5.8
- 结论：**"只为新增盈利付费"已经是行业共同底线**；任何"按 NAV 抽管理费但不设 HWM"的设计都会被拿来比。

**T8｜反美化、反挑历史成为显性规则（不是口号，是功能）**
- 禁止"清洗历史"：C2 的 test-system 不可逆、转正必须清空、rescale-only-down、reset 收 $30。 <https://collective2.com/faq>、<https://collective2.com/choose-plan>
- 禁止"只显示好月份"：MQL5 自动披露"80% 增长集中在 5 天"这类分布警示；MQL5/C2 都要求展示完整历史（C2 按 NFA 要求 <1 年只显示累积）。写法示例：`80% of growth achieved within 5 days. This comprises 0.83% of days out of 600 days`；同页还有 `No trading activity detected on the Signal's account for the last 22 days`。 <https://www.mql5.com/en/signals/2307990>、<https://www.mql5.com/en/signals/2376948>
- 禁止"多号同策略"：C2 明列 gamesmanship。 <https://collective2.eu/c2star/showRequirements>
- 强制标注 hypothetical：C2 即使 TOS 认证了也仍然标注"results are still hypothetical"。 <https://longrun.collective2.com/details/150009038>
- 无交易即消失：cTrader 30 天自动删除；MQL5 页面自动标"No trading activity detected for the last 22 days"。 <https://help.ctrader.com/ctrader-copy/becoming-a-strategy-provider>、<https://www.mql5.com/en/signals/2307990>

---

## 11. 对"会员制自助上架信号"平台的可落地结论（按平台做法反推）

1. **上架之前先定"谁付钱"。** 两种可行模型：
   - A. 跟单者付费（MQL5/cTrader/C2 模型）→ 必须配套：订阅期预付 + 不退 + 停播不退当期 + **HWM 门槛** + 退款规则（MQL5 造假退买家）。平台抽成参考区间：**20%（MQL5）～30%（cTrader 2026）～40–50%（C2）**。
   - B. 平台/券商付费（eToro/ZuluTrade/Darwinex/Myfxbook 模型）→ 你必须自己承担"业绩不好也付钱"的成本，换来的是**你能设硬门槛并随时降级/停发**（eToro 可扣发、ZuluTrade 可限流）。eToro 的定价锚点：**1.5%/年 × 月均 AUC，按月**，且**第 2 级起付**、有 cap（$250–$500/月 起步级）。
2. **准入就写死数字，别写"我们会审核"。** 可抄的现成阈值：eToro（权益≥$2,000、2 个月、风险分≤7、周回撤≥-25%、单仓<50%、盈利月≥30%、≥3 品种）、Darwinex（≥25 笔决策、≥15 天、≥1,000 权益）、cTrader（余额>0、72h 有成交、ROI>-90%）、ZuluTrade EU 榜（8 周、DD<30%）。
3. **业绩数据永远不要让人上传。** Myfxbook 的做法（只读凭据每日多次直连券商 + 与提交数据比对 + 不一致以券商为准覆盖重算 + 授权码验权属）成本最低、最不易被绕过。如果做不到直连，就必须学 C2 —— **强制标注 hypothetical 并且不敢叫"业绩"**。
4. **必须有"看不见的闸门"而不是只有黑名单。** cTrader 的"不满足纳入门槛→不进列表/不进展搜，但仍可用直链分享"是个优雅设计：既不封杀新供给，也不让它占据流量。
5. **停更必须有自动化后果。** cTrader 30 天自动删除（且 provider 不能自行删除）+ 停播强制平掉跟单者仓位；MQL5 提前一周通知 + 提前停播不退当期费。这两条同时解决"僵尸信号"和"提款跑路"。
6. **反造假规则要明写并可执行**：MQL5 的三条最值得抄——①禁止基于已有信号新建（禁抄历史）；②一账户一信号（禁多号同策略）；③造假则封号并退款给买家。
7. **HWM 要做"配对级"而不是"账户级"**（ZuluTrade 已把理由讲清楚：排除跟单者其他交易与其他 Leader 的盈亏），并且**已支付不追回**——这能省掉 90% 的客诉。
8. **跟单方必须有"硬止损 + 逐策略上限"**：MQL5 的"净值低于 X 自动停止并平仓"、ZuluTrade 的 ZuluGuard（逐 Leader 额度、触发即平仓+禁用）、cTrader 的 volume fee/管理费透明展示。
9. **用"事实型警示条"替代打分（与 research-trust 在 02 的结论一致）**：不发明评分，只自动生成可举证的句子——`收益 X% 集中在 N 天内`（MQL5 已有此文案）、`最近 N 天无交易`、`胜率 ≥95% 但平均亏损是平均盈利的 N 倍`、`当前浮亏占净值 X%`、`近 30 天入金补保证金 N 次`。理由：可解释、可举证、不踩"评级误导"的雷；MQL5 的 Reliability 官方不给公式、只能给描述，正是"打分不透明"的反例。
10. **上线前做"规则页 / 协议 / 产品页面"三方一致性核对**：CopyFX 就是现成反面案例——招募页写"周期结束周一 00:00（服务器时间）+ 取消息即结"，条款 §5.2 写 "Saturday"。同一家对上三个月口径不一致，在争议与监管眼里都是把柄（本报告 §8⑦ 已标注该冲突）。
11. **补一条"长期亏损 / 爆仓 / 停摆"的强制复审下架路径**（CopyFX 缺、cTrader 只有 72 小时/30 天活跃度门槛）：建议 = 30 天无成交自动隐藏（不进列表）+ 90 天累积回撤超阈值/爆仓/净值腰斩 → 强制转"仅直链可见"并要求重新提交；否则平台会积累大量"死信号"，把榜单信誉拖垮。

---

## 12. 待核 / 需要一手材料才能落地的清单

| 项 | 状态 | 建议动作 |
|---|---|---|
| MQL5 `Reliability` 公式与权重 | **官方未公开** | 只能引用官方描述性口径；不要引用文章 3398 / 论坛提案的公式当官方 |
| MQL5 Seller 审核的实际通过率、拒因 | 未公开（论坛显示自动拒绝且不解释） | 若要做同类设计，建议**给出拒因码**（MQL5 这点是反面教材） |
| ZuluTrade 客户资金隔离（segration/custody）细节 | **待核** | 索取其客户协议 / 客户资金政策；注意其 FSC、CMA、CySEC 三主体各自条款 |
| ZuluTrade 两套 Leader 报酬（每日活动奖励 vs Classic 0.5 pip）并行机制 | **待核** | 以登录后 Leader 后台实际 scheme 为准 |
| eToro Elite Pro 的 AUC 门槛数字、各档精确付款上限 | **待核**（表格未给） | 以 T&C (2025-06-04) PDF 正文为准 |
| eToro 的 risk score 计算方法 | 未公开 | 只引用"是约束项"，不要编权重 |
| Collective2 的 KYC / 税务表单要求 | **待核** | 需查经理协议与 W-8/W-9；本报告只能说"公开页面无资质审核" |
| Myfxbook 给 provider 的佣金口径 | **待核** | 需 Myfxbook 商务侧条款 |
| Myfxbook 排名公式、FX Blue 列表排序 | **未公开/不存在** | — |
| cTrader 排名权重公式 | **待核** | — |
| CopyFX 结算日表述（Monday 00:00 vs 条款 §5.2 的 Saturday） | **待核** | 需 RoboForex 支持确认；招募页与条款 §5.2 不同 |
| ZuluTrade leader-guide 的 Leader 奖励表 + 配对级 HWM | **半核**（官方 URL 的搜索正文抽取，未逐字抓取；页面 JS 渲染） | 用浏览器人工打开 leader-guide 复核一次即可定论 |
| cTrader 是否对"管理费 / 量费"类策略在榜单降权 | **已核（v4）** 官方 Rank 段原文：`strategies that apply management fees and volume fees are downgraded in the rank calculation` https://help.ctrader.com/ctrader-mac/copy/strategy-list | 已写入 §7⑤ |
| cTrader 改费前置条件 | 已核（`only after the strategy is stopped and no investors are copying it`） | — |
| Darwinex Risk Engine 公式里的 `f` | **官方未解释** | 只能照抄公式并标待核；别自己编"f=平滑因子"之类 |
| Darwinex D-Leverage 档位 **15–30 分钟** | **原文缺失**（只给 <15min 16.25 / 30–60min 13 / >60min 9.75） | 引用时照抄三档并注明缺口 |
| C2 Score 官方定义页 | 未找到（字段读数吻合：`Popularity (7 days, Percentile 1000 scale)`） | 只能写"推断为热度百分位×10"，勿写成官方定义 |
| CopyFX 对长期亏损/爆仓策略的强制下架规则 | **未见公开条款** | 需索取 CopyFX Terms 全文附件 |
| 巴西 CVM Circular 3/2025、DFSA Conduct Pulse 2026-06 细节 | 二手来源 | 需查 CVM / DFSA 原文 |
| ESMA 2023-03 supervisory briefing 原文段落 | 二手引用（Skadden + 业界整理） | 建议直接读 ESMA35 系列文档确认条款号 |

---

*文档生成：2027-01-01 ｜ 所有"平台抽成/费率"数字均标注出处，未标注出处的数字一律视为未核实。*
