"""Bilingual UI support (English / 简体中文).

How it works
------------
Every user-visible string is wrapped in ``t()``. English text is the source of
truth and the dictionary key; the Chinese table maps that exact English string to
its translation. An unmapped string falls back to English rather than showing a
raw key, and ``tests/test_i18n.py`` fails if any ``t()`` literal is missing from
the table -- so a forgotten string is caught by CI, not by a user.

Domain names (strategies, divisions, bet types) are localised through helpers so
the database keeps storing stable identifiers, never translated labels.
"""

from __future__ import annotations

import streamlit as st

from config import STRATEGIES

LANGUAGES: dict[str, str] = {"en": "English", "zh": "简体中文"}
DEFAULT_LANG = "en"

# --------------------------------------------------------------------------- #
# Translation table: English source string -> 简体中文
# --------------------------------------------------------------------------- #
ZH: dict[str, str] = {
    # ---- shared / navigation -------------------------------------------------
    "Workbench": "工作台",
    "Data": "数据",
    "Research": "研究",
    "Dashboard": "仪表盘",
    "Number Generator": "号码生成器",
    "Probability & EV": "概率与期望值",
    "Probability & Expected Value": "概率与期望值",
    "Historical Draws": "历史开奖",
    "Prediction Sources": "预测来源",
    "Experiment Tracker": "实验追踪",
    "Backtesting": "历史回测",
    "Powerball Analytics Workbench": "Powerball 分析工作台",
    "Powerball Workbench": "Powerball 工作台",
    "Australian Powerball · local SQLite": "澳大利亚 Powerball · 本地 SQLite",
    "Australian Powerball · 7/35 + Powerball 1/20": "澳大利亚 Powerball · 7/35 + Powerball 1/20",
    "Australian Powerball Analytics Workbench · local SQLite workbench · every draw is an independent random event · not affiliated with The Lott or any lottery operator.": "澳大利亚 Powerball 分析工作台 · 本地 SQLite 工作台 · 每期开奖都是独立的随机事件 · 与 The Lott 或任何彩票运营机构无关。",
    "Step 1 · generate": "第 1 步 · 生成",
    "Step 2 · understand the maths": "第 2 步 · 理解数学",
    "Step 3 · recommendations": "第 3 步 · 推荐",
    "Step 4 · data foundation": "第 4 步 · 数据基础",
    "Step 5 · measure, don't promise": "第 5 步 · 只做度量，不作承诺",
    "Step 6 · compare honestly": "第 6 步 · 诚实比较",
    "Refresh official draws": "刷新官方开奖",
    "Refresh predictions": "刷新预测",
    "Refresh draws": "刷新开奖数据",
    "Contacting official sources…": "正在连接官方数据源…",
    "Reading prediction pages…": "正在读取预测网站…",
    "Fetching official results…": "正在获取官方结果…",
    "Database: {name} · {n} draws{latest}": "数据库：{name} · {n} 期{latest}",
    "latest #{n}": "最新第 {n} 期",
    "+{added} new · {updated} refreshed · {skipped} unchanged": "新增 {added} 期 · 刷新 {updated} 期 · {skipped} 期无变化",
    "{n} capture(s) stored": "已保存 {n} 条推荐",
    "{n} source(s) unavailable — see Prediction Sources.": "{n} 个来源不可用 — 详见「预测来源」。",
    "Background refresher: hourly check, 6-hour minimum interval.": "后台刷新：每小时检查一次，最短间隔 6 小时。",
    "Refresher issue: {error}": "刷新进程异常：{error}",
    "Failed: {error}": "失败：{error}",
    "Unavailable": "暂不可用",

    # ---- dashboards ---------------------------------------------------------
    "A running statistical experiment: reproducible ticket generation, exact odds, honest backtesting and a permanent record of every prediction.": "一个持续运行的统计实验：可复现的号码生成、精确赔率、诚实回测，以及每一份预测的永久记录。",
    "No draw history yet. Open Historical Draws (or press Refresh official draws in the sidebar) to load official results before generating experiments.": "尚无开奖历史。请打开「历史开奖」（或点击侧边栏的「刷新官方开奖」）载入官方结果，然后再生成实验。",
    "No draw data yet: prize estimates fall back to typical published amounts. Refresh data on the Historical Draws page for observed dividends.": "尚无开奖数据：奖金估算将回退到常见公布金额。请在「历史开奖」页面刷新，以使用真实派彩数据。",
    "advertised estimate · {host}": "开奖前公布估值 · {host}",
    "live source not reachable — enter an amount on the Probability page": "无法连接实时数据源 — 可在「概率」页面手动输入金额",
    "Next jackpot (advertised)": "下期头奖（公告值）",
    "Next draw": "下期开奖",
    "Latest result": "最近一期结果",
    "Latest official result": "最近官方开奖结果",
    "Experiments recorded": "已记录实验",
    "{games:,} games generated": "已生成 {games:,} 注",
    "no data": "暂无数据",
    "Division 1: {amount} shared by {winners:,} winner(s)": "第 1 奖：{amount}，由 {winners:,} 位中奖者分享",
    "Division 1: no winner": "第 1 奖：无人中奖",
    " — {amount} jackpot offered": " — 当期头奖 {amount}",
    "Jackpot rolled over to Draw {n}. Advertised amounts are estimates; the amount actually won is recorded separately.": "头奖滚存至第 {n} 期。公告金额是估值，实际中奖金额单独记录。",
    "Source: {source} · retrieved {fetched} · checked {checked}": "来源：{source} · 获取于 {fetched} · 检查于 {checked}",
    "Nothing stored yet.": "尚未存储任何数据。",
    "Data freshness": "数据新鲜度",
    "No collection attempts logged yet.": "尚无采集记录。",
    "Last attempt: {ts} · {kind} · {status} · {message}": "最近一次尝试：{ts} · {kind} · {status} · {message}",
    "Lifetime record": "累计记录",
    "Total staked": "累计投注",
    "Total returned": "累计奖金",
    "Net": "净收益",
    "ROI": "回报率 ROI",
    "Expected ROI under exact odds with the latest observed dividends is {roi}. Real results only converge on this after an impractically large number of draws.": "按精确赔率与最近一期真实派彩计算，期望 ROI 为 {roi}。实际结果需要极其大量的期数才会收敛到这个值。",
    "Recently generated tickets": "最近生成的号码",
    "No experiments yet — generate a set on the Number Generator page.": "还没有实验 — 请到「号码生成器」页面生成一组号码。",
    "**{id}** · {strategy} · {bet} · {entries} entries · {games} games · {cost} · target draw {draw}": "**{id}** · {strategy} · {bet} · {entries} 组 · {games} 注 · {cost} · 目标第 {draw} 期",
    "+ {n} more games in the experiment record": "实验记录中还有 {n} 注",
    "Rule set in use: {pick} numbers from 1–{pool} plus 1 Powerball from 1–{pb_pool} · {price} per standard game · PowerHit = {ph_games} games ({ph_price}).": "当前规则：从 1–{pool} 选 {pick} 个号码，另加 1 个 1–{pb_pool} 的 Powerball · 每注标准票 {price} · PowerHit = {ph_games} 注（{ph_price}）。",

    # ---- generator ----------------------------------------------------------
    "Generate a reproducible ticket set. Every run records the seed, the PRNG, the algorithm version and the exact historical data cutoff used.": "生成可复现的号码组合。每次运行都会记录 Seed、PRNG、算法版本以及所使用的精确历史数据截止点。",
    "Ticket setup": "投注设置",
    "Bet type": "投注方式",
    "{pick} numbers + 1 Powerball per game": "每注 {pick} 个号码 + 1 个 Powerball",
    "{pick} numbers × all {pool} Powerballs = {games} games per entry": "{pick} 个号码 × 全部 {pool} 个 Powerball = 每组 {games} 注",
    "Number of entries": "投注组数",
    "Standard: number of games. PowerHit: number of PowerHit entries ({games} games each).": "Standard：注数。PowerHit：PowerHit 组数（每组 {games} 注）。",
    "Number source": "号码来源",
    "Use website recommendations": "使用网站推荐号码",
    "Recommendation mode": "推荐使用方式",
    "Strategy": "策略",
    "Seed": "Seed",
    "Auto seed": "自动 Seed",
    "Seed (integer or text)": "Seed（整数或文本）",
    "Uses OS entropy, not the clock. The seed actually used is always recorded.": "使用操作系统熵源，而非时钟。实际使用的 Seed 始终会被记录。",
    "The same seed only reproduces the same numbers with the same strategy, version, entry count and data cutoff.": "只有在策略、版本、组数和数据截止点都相同的情况下，相同 Seed 才能复现相同号码。",
    "Target draw": "目标期数",
    "Draw number": "期号",
    "Draw date": "开奖日期",
    "Generate numbers": "生成号码",
    "No prediction captures stored yet. Collect them on the Prediction Sources page, or add one manually there.": "尚未保存任何预测推荐。请到「预测来源」页面采集，或在那边手动录入。",
    "Generation failed: {error}": "生成失败：{error}",
    "Generated tickets appear here. Nothing is saved until you press Save as experiment, and a saved record cannot be edited afterwards.": "生成的号码会显示在这里。只有点击「保存为实验」才会写入数据库，且保存后不可再修改。",
    "{bet} · {entries} entries · {games} games": "{bet} · {entries} 组 · {games} 注",
    "Total cost": "总成本",
    "{games} × {price}": "{games} × {price}",
    "normalised: {value}": "归一化后：{value}",
    "Data cutoff": "数据截止点",
    "none": "无",
    "{n} draws visible": "可见 {n} 期数据",
    "Generated tickets": "已生成的号码",
    "Game {n}": "第 {n} 注",
    "Full environment record (what makes this reproducible)": "完整环境记录（可复现的依据）",
    "Seed (as entered)": "Seed（输入值）",
    "Seed (normalised 64-bit)": "Seed（归一化 64 位整数）",
    "PRNG": "PRNG",
    "Algorithm": "算法",
    "Algorithm version": "算法版本",
    "Bet type": "投注方式",
    "Entries / games": "组数 / 注数",
    "Historical data cutoff": "历史数据截止点",
    "Cutoff hash (sha256-16)": "截止点哈希（sha256-16）",
    "Price per game": "单注价格",
    "Generated at (UTC)": "生成时间（UTC）",
    "Field": "字段",
    "Value": "值",
    "Parameters": "参数",
    "Recommendations used": "使用的推荐",
    "Reproducing these numbers also requires the recorded draw history. The cutoff hash lets you detect a different dataset.": "复现这些号码还需要当时的历史数据。截止点哈希可用于检测数据集是否不同。",
    "Export CSV": "导出 CSV",
    "Copy as text": "复制为文本",
    "Save this generation": "保存本次生成",
    "Note (optional)": "备注（可选）",
    "why this set?": "为什么选这组号码？",
    "Save as experiment": "保存为实验",
    "Saved as {id} for draw {draw}. The tickets, seed and environment are now immutable.": "已保存为 {id}，目标第 {draw} 期。号码、Seed 与环境记录现在不可更改。",
    "Could not save: {error}": "保存失败：{error}",
    "Tickets are written before the draw and locked afterwards. That ordering is the entire point of the tracker: a prediction you can edit after the result is worthless.": "号码在开奖前写入，之后即锁定。这个顺序正是追踪模块的全部意义：开奖后还能修改的「预测」毫无价值。",

    # ---- probability engine UI ---------------------------------------------
    "Exact combinatorics for the 7/35 + 1/20 game, the true cost of volume, and a transparent — clearly labelled — expected-value model.": "7/35 + 1/20 玩法的精确组合数学、增加注数的真实代价，以及一个透明且明确标注假设的期望值模型。",
    "Prize structure": "奖级结构",
    "Multiple games & bet types": "多注与投注方式",
    "Expected value": "期望值",
    "Monte Carlo": "蒙特卡洛",
    "Prize divisions and exact odds": "奖级与精确赔率",
    "Division": "奖级",
    "Requires": "中奖条件",
    "Winning combinations": "中奖组合数",
    "Probability": "概率",
    "Odds (1 in)": "赔率（1 / n）",
    "Share of all outcomes": "占全部组合比例",
    "Total outcome space": "总组合空间",
    "Division 1 odds": "第 1 奖赔率",
    "1 in {odds}": "1 / {odds}",
    "Any prize (1 game)": "任意奖（单注）",
    "Cost per game": "单注成本",
    "The Lott advertised price": "The Lott 公布价格",
    "Combinations are counted with C(7,k)·C(28,7−k) for the main numbers (×1 when the Powerball is matched, ×19 when it is not). These are exact counts, not estimates from history.": "主号码按 C(7,k)·C(28,7−k) 计算组合数（命中 Powerball 乘 1，未命中乘 19）。这些是精确计数，而非根据历史频率估计。",
    "Probability of each division (single game, log scale)": "各奖级中奖概率（单注，对数刻度）",
    "Multiple games and bet types": "多注与投注方式",
    "Standard games": "标准注数",
    "{games} games — at least one prize": "{games} 注 — 至少中一个奖",
    "Expected winning games": "期望中奖注数",
    "{games} games — Division 1": "{games} 注 — 第 1 奖",
    "Independent-games approximation: exact when games are drawn with replacement. Saved tickets are distinct, so the any-prize probability is approximate; expected prize counts remain exact by linearity.": "独立注近似：在有放回抽取时为精确值。实际保存的号码互不相同，因此「至少中一个奖」的概率是近似值；由期望线性性，期望中奖注数仍然精确。",
    "Same budget: Standard vs PowerHit": "相同预算：Standard 与 PowerHit 对比",
    "Budget (A$)": "预算（澳元）",
    "Games": "注数",
    "Cost": "成本",
    "Chance of any prize": "至少中一个奖的概率",
    "Chance of Division 1": "中第 1 奖概率",
    "A PowerHit is simply 20 games sharing one set of 7 main numbers, one per possible Powerball, so the Powerball is guaranteed. Division 1 odds per entry are exactly 20× a single game because 20 combinations are covered — and it costs 20× as much. All 20 games match the same main numbers, so one entry can win several divisions at once: at 5 matches it takes Div 5 (the Powerball game) plus 19× Div 7; at 7 matches Div 1 plus 19× Div 2.": "PowerHit 就是 20 注共享同一组 7 个主号码，分别搭配全部 20 个 Powerball，因此必然命中 Powerball。由于覆盖 20 个组合，每组中第 1 奖的概率正好是单注的 20 倍 — 但价格也是 20 倍。20 注主号码完全相同，所以一组号码可能同时中多个奖级：命中 5 个号码时中第 5 奖（Powerball 那一注）外加 19 个第 7 奖；命中 7 个号码时中第 1 奖外加 19 个第 2 奖。",
    "Pattern": "形态",
    "Chance per entry": "每组中奖概率",
    "**PowerHit per entry** — chance of winning in a division, and how many of the 20 games pay on average:": "**每组 PowerHit** — 各奖级的中奖概率，以及 20 注平均有多少注中奖：",
    "Any-prize chance per PowerHit entry: {chance} (1 in {odds}) — it needs at least two matching main numbers. The 20 games still win {prizes} prizes on average, the same expected prize count as 20 independent games.": "每组 PowerHit 至少中一个奖的概率：{chance}（1 / {odds}）— 需要至少命中两个主号码。20 注平均仍中奖 {prizes} 次，与 20 注独立号码的期望中奖次数相同。",
    "Jackpot assumed (A$)": "假设头奖金额（澳元）",
    "Defaults to the next advertised jackpot when available; otherwise the latest observed Division 1 prize.": "默认使用下一次公布的公告头奖（如可用）；否则使用最近一期实际第 1 奖金额。",
    "Enter a dollar amount, for example 20,000,000.": "请输入金额，例如 20,000,000。",
    "Amount must be at least {amount}.": "金额不能低于 {amount}。",
    "Amount must be at most {amount}.": "金额不能高于 {amount}。",
    "Winners sharing Division 1": "分享第 1 奖的人数",
    "Modelling Division 1 as split between this many winners.": "按此人数分摊第 1 奖来建模。",
    "Use latest observed dividends for Divisions 2–9": "第 2–9 奖使用最近一期真实派彩",
    "PowerHit entries": "PowerHit 组数",
    "Override any division prize": "手动覆盖各奖级奖金",
    "Division {d} prize": "第 {d} 奖奖金",
    "Expected return": "期望收益",
    "Expected ROI": "期望 ROI",
    "Prize model: {model}": "奖金模型：{model}",
    "dividends from {label}": "派彩来自 {label}",
    "Expected return contributed by each division": "各奖级贡献的期望收益",
    "A$": "澳元",
    "Prize (estimate)": "奖金（估算）",
    "Expected hits": "期望命中",
    "Jackpot sensitivity": "头奖敏感性分析",
    "Jackpot range (A$ millions)": "头奖区间（百万澳元）",
    "Expected ROI vs jackpot (before prize-sharing effects beyond the slider)": "期望 ROI 与头奖金额的关系（不含滑杆之外的分配影响）",
    "Jackpot (A$ millions)": "头奖（百万澳元）",
    "Expected ROI (%)": "期望 ROI（%）",
    "Modelled break-even jackpot: **{amount}** — and even then, EV is only zero on average. It says nothing about what will happen to any actual ticket.": "模型盈亏平衡头奖：**{amount}** — 而且即便到那时，期望值也只是平均为零。它对任何一张实际彩票的结果没有任何说明。",
    "Monte Carlo simulation": "蒙特卡洛模拟",
    "Simulates many independent draws for a fixed ticket set. Useful for the shape of outcomes — how often you lose, how lumpy returns are — not for estimating odds, which are exact and shown above.": "对固定号码组进行大量独立开奖模拟。它适合观察结果分布形态 — 亏损频率、收益有多不均匀 — 而不是用来「估计」概率，概率是精确的，见上文。",
    "Games per simulation": "每次模拟的注数",
    "Simulations": "模拟次数",
    "Jackpot (A$)": "头奖（澳元）",
    "Simulation seed": "模拟 Seed",
    "Run simulation": "开始模拟",
    "Simulating {n:,} draws…": "正在模拟 {n:,} 次开奖…",
    "Run a simulation to see the outcome distribution.": "运行一次模拟即可查看结果分布。",
    "At least one prize": "至少中一个奖",
    "independent-games model: {value}": "独立注模型值：{value}",
    "Lower-division prizes include own-winner dilution: the observed pool is shared with this ticket set's expected winning games. Division 1 uses the jackpot assumption above.": "低奖级奖金已计入本票组自身中奖者带来的稀释：实际奖池将与本票组的期望中奖注数共同分配。第 1 奖仍采用上方的假设头奖金额。",
    "Mean return": "平均收益",
    "cost {amount}": "成本 {amount}",
    "Median return": "中位收益",
    "Chance of losing money": "亏损概率",
    "Worst simulated": "最差结果",
    "Best simulated": "最好结果",
    "Return std. dev.": "收益标准差",
    "Jackpot hits": "中头奖次数",
    "over {games:,} games": "共 {games:,} 注",
    "Return distribution ({sims:,} simulations, {games} games)": "收益分布（{sims:,} 次模拟，{games} 注）",
    "Total return (A$)": "总收益（澳元）",
    "**Cross-check against exact probabilities**": "**与精确概率交叉验证**",
    "Simulated frequency": "模拟频率",
    "Exact probability": "精确概率",
    "Ratio (sim / exact)": "比值（模拟 / 精确）",
    "Ratios near 1.000 confirm the simulator reproduces the closed-form distribution. A deviation here is simulation noise, never evidence about the real game. Percentiles: {percentiles}": "比值接近 1.000 说明模拟器复现了解析分布。这里的偏差只是模拟噪声，绝不是关于真实开奖的证据。分位数：{percentiles}",

    # ---- PART2 ----

    # ---- history / data -----------------------------------------------------
    "Historical Draws": "历史开奖",
    "Official results with provenance, dividend breakdowns and frequency analysis. A failed fetch never overwrites stored data.": "官方结果、来源追溯、派彩明细与频率分析。抓取失败绝不会覆盖已存数据。",
    "Draw": "期号",
    "Date": "日期",
    "Main numbers": "主号码",
    "Main number": "主号码",
    "Numbers": "号码",
    "Number": "号码",
    "Draw number range": "期号范围",
    "Draw dates": "开奖日期",
    "With dividends": "有派彩数据",
    "**{n} draws** in range": "该区间共 **{n} 期**",
    "Download all draws as CSV": "下载全部开奖记录（CSV）",
    "Latest draw": "最近一期",
    "Dividend detail for the most recent filtered draw": "最近一期筛选结果的派彩明细",
    "Division 1: no winner": "第 1 奖：无人中奖",
    "Division 1: {amount} shared by {winners:,} winner(s)": "第 1 奖：{amount}，由 {winners:,} 位中奖者分享",
    "Winners": "中奖人数",
    "Winners sharing Division 1": "分享第 1 奖的人数",
    "Prize per winner": "每位中奖者奖金",
    "Division 1 shows 0 when the jackpot was not won; the advertised jackpot is stored separately because it is an estimate, not a payout.": "头奖无人中出时第 1 奖显示为 0；公告头奖单独存储，因为它是估值而非实际派彩。",
    "No dividends stored for this draw.": "该期没有派彩记录。",
    "Prize divisions and exact odds": "奖级与精确赔率",
    "Frequency analysis": "频率分析",
    "Main-number frequency over {n} draws": "{n} 期内的主号码频率",
    "Powerball frequency": "Powerball 频率",
    "Times drawn": "出现次数",
    "Expected {value}": "期望 {value}",
    "expected {value}": "期望 {value}",
    "Number %{x}: drawn %{y} times": "号码 %{x}：出现 %{y} 次",
    "The dotted line is the expected count if every number were equally likely. Wobble around it is normal; it is not a pattern to bet on.": "虚线是每个号码等概率时的期望次数。围绕它的波动属于正常现象，并不是可以下注的规律。",
    "Low/high": "小号/大号",
    "Low numbers (1–{max}) per draw": "每期小号（1–{max}）个数",
    "Low numbers in draw": "每期小号个数",
    "Odd/even": "奇偶",
    "Odd numbers in draw": "每期奇数个数",
    "How many odd numbers appeared per draw": "每期出现的奇数个数",
    "Sums": "和值分布",
    "Sum": "和值",
    "Sum of the seven main numbers": "7 个主号码之和",
    "**Provenance of the latest draws**": "**最近几期的来源追溯**",
    "**Last collection run**": "**最近一次采集**",
    "**Recent collection log**": "**最近采集日志**",
    "Source": "来源",
    "Source: {source}": "来源：{source}",
    "Retrieved: {ts}": "获取时间：{ts}",
    "Last collection: {ts} · {kind} · {status} · {message}": "最近采集：{ts} · {kind} · {status} · {message}",
    "Page": "页面",
    "Kind": "类型",
    "Note": "备注",
    "Status": "状态",
    "All stored draws pass the integrity checks (count, uniqueness, range, dividends).": "所有已存开奖均通过完整性检查（数量、唯一性、范围、派彩）。",
    "{n} draws fail the number-integrity check.": "{n} 期号码未通过完整性检查。",
    "{n} draws have no prize dividends recorded (returns will read 0).": "{n} 期没有派彩记录（收益将显示为 0）。",
    "Duplicate draw numbers detected.": "检测到期号重复。",
    "Showing the most recent 200 rows; narrow the range to see more.": "仅显示最近 200 行；缩小范围可查看更早数据。",
    "Manual draw entry / correction": "手动录入 / 修正开奖",
    "Manual entry": "手动录入",
    "Manual entries": "手动录入记录",
    "Add / import / export": "新增 / 导入 / 导出",
    "Use this to add a draw an official source could not serve. Existing draws are never overwritten here; deliberate corrections go through the audited panel below.": "用于补录官方来源无法提供的开奖。此处永不覆盖已有开奖；刻意的修正请使用下方带审计的修正面板。",
    "Advertised jackpot (A$)": "公告头奖（澳元）",
    "Save draw": "保存开奖",
    "Draw {n} added.": "第 {n} 期已新增。",
    "Draw {n} was already present.": "第 {n} 期已存在。",
    "Draw {n} updated.": "第 {n} 期已更新。",
    "Update failed: {error}": "更新失败：{error}",
    "Import": "导入",
    "Import CSV": "导入 CSV",
    "CSV with draw_number, draw_date, numbers, powerball": "CSV 包含 draw_number、draw_date、numbers、powerball",
    "Imports never overwrite an existing draw; validation rejects wrong counts, duplicates and out-of-range numbers before anything is written.": "导入永不覆盖已有开奖；在写入任何内容之前，校验会拒绝数量不符、重复和超出范围的号码。",
    "{added} added · {skipped} already present · {errors} rejected": "新增 {added} 期 · {skipped} 期已存在 · {errors} 期被拒绝",
    "Export": "导出",
    "Correct an existing draw": "修正已有开奖",
    "Draw to correct": "要修正的期号",
    "Reason for the correction": "修正原因",
    "no reason given": "未填写原因",
    "I have checked the official result and want to overwrite the stored numbers": "我已核对官方结果，确认覆盖已存号码",
    "Apply correction": "应用修正",
    "Draw {n} corrected. Previous values were: {previous}": "第 {n} 期已修正。原值为：{previous}",
    "A correction is deliberate and audited: the previous values are written into the draw's notes and logged, so nothing is changed silently. Use it for a typo or a wrong import, not to make a result match a prediction.": "修正是刻意且可审计的：原值会写入该期备注并记入日志，不会有任何悄悄变更。仅用于纠正笔误或错误导入，不要用来让结果「符合」某个预测。",
    "Backfill historical draws": "回溯历史开奖",
    "Walks backwards one Thursday at a time and reads each draw's own page, which states its draw number and full dividend table. A missing week is skipped and reported — never inferred.": "每次向前回溯一个周四，读取该期自己的页面，页面中包含期号与完整派彩表。缺失的周会被跳过并报告 — 绝不推测。",
    "Weeks to scan": "扫描周数",
    "Weeks that could not be read": "无法读取的周",
    "Backfill from archive": "从存档回溯",
    "Fetching official results…": "正在获取官方结果…",
    "Reading official per-draw pages…": "正在读取官方逐期页面…",
    "Checking draw date {date} — {i}/{n}": "正在检查开奖日期 {date} — {i}/{n}",
    "{records} draws read · {added} added · {updated} refreshed · {skipped} unchanged": "读取 {records} 期 · 新增 {added} 期 · 刷新 {updated} 期 · {skipped} 期无变化",
    "{added} draws added · {skipped} already present · {errors} unavailable": "新增 {added} 期 · {skipped} 期已存在 · {errors} 期不可获取",
    "Fill {n} missing dividend table(s)": "补全 {n} 期缺失的派彩表",
    "{filled} filled, {failed} unavailable": "已补全 {filled} 期，{failed} 期不可获取",
    "No draws stored. Use Refresh draws below to fetch official results.": "尚无开奖记录。可使用下方的「刷新开奖数据」获取官方结果。",
    "Draws stored": "已存开奖期数",
    "Draws": "期数",
    "Entries": "组数",
    "Error": "错误",
    "Starting…": "正在开始…",

    # ---- predictions --------------------------------------------------------
    "What public prediction sites publish, captured with its source, URL and timestamp. Follow, Blend and Reverse are comparison strategies — none of them changes your odds.": "公开预测网站发布的号码，附带来源、URL 与时间戳。Follow、Blend、Reverse 都是比较用策略 — 它们都不会改变你的中奖概率。",
    "Collect from all sources": "从全部来源采集",
    "Reading public prediction pages (robots.txt checked, one request each)…": "正在读取公开预测页面（已检查 robots.txt，每个站点仅一次请求）…",
    "Only sites that publish a machine-readable number list are used. Each fetch checks robots.txt first and makes a single request; nothing is bypassed.": "只使用发布机器可读号码列表的网站。每次抓取先检查 robots.txt，且只发送一次请求；不绕过任何限制。",
    "Add a recommendation manually": "手动添加推荐",
    "Source name": "来源名称",
    "e.g. published in a video description": "例如：发布在视频说明中",
    "Save recommendation": "保存推荐",
    "Recommendation stored.": "推荐已保存。",
    "Captured recommendations": "已采集的推荐",
    "Consensus across sources": "各来源的共识号码",
    "How many sources recommend each number": "每个号码被多少来源推荐",
    "Number %{x}: recommended by %{y} sources": "号码 %{x}：被 %{y} 个来源推荐",
    "Overlap between sources": "来源之间的重合度",
    "Shared main numbers between each pair of sources": "每两个来源之间的共同主号码",
    "High overlap means the sites are measuring the same recent draws, not independently agreeing on what will happen next.": "重合度高说明这些网站在参考同一批近期开奖，而不是独立地对下期结果达成一致。",
    "Some sources could not be read this time. Their previous captures were kept; no numbers were invented to fill the gap. Add a set manually below if a site is unreachable.": "本次有部分来源无法读取。其历史记录已保留，没有为了填补空缺而编造号码。若某站点无法访问，可在下方手动添加一组。",
    "Use this when a site cannot be parsed or is unreachable. Manual entries are stored with manual provenance and an explicit timestamp.": "当网站无法解析或无法访问时使用。手动记录会标为手动来源，并带上明确的时间戳。",
    "Every capture stores the extraction method and a page excerpt, so you can audit exactly what was taken from each site.": "每条采集都会记录提取方式和页面片段，你可以精确审计每个站点取了什么。",
    "Preview seed (same seed for all three, so only the strategy differs)": "预览 Seed（三者共用同一 Seed，因此唯一变量是策略）",
    "Recommended-number weights used by each mode": "各模式使用的推荐号码权重",
    "Follow / Blend / Reverse compared": "Follow / Blend / Reverse 对比",
    "Blend weight": "混合权重",
    "Reverse weight": "反向权重",
    "No recommendations stored yet. Collect them above, or enter one manually.": "尚未保存任何推荐。可在上方采集，或手动录入一条。",

    # ---- experiments --------------------------------------------------------
    "Every generated set, frozen before its draw and settled against the real result. This is the long-run evidence base for the strategy leaderboard.": "每一份生成的号码都在开奖前冻结，并在开奖后按真实结果结算。这是策略排行榜长期证据的来源。",
    "Experiments": "实验数",
    "Net / ROI": "净收益 / ROI",
    "Settle open experiments": "结算未完成实验",
    "Settle experiments": "结算实验",
    "{n} settled.": "已结算 {n} 个。",
    "Nothing to settle yet.": "暂无可结算的实验。",
    "Nothing to settle.": "暂无可结算内容。",
    "{n} experiments settled automatically.": "已自动结算 {n} 个实验。",
    "{n} experiments settled.": "已结算 {n} 个实验。",
    "An experiment settles automatically once its target draw is stored. Until then it stays open — it is never retro-filled.": "目标期开奖入库后，实验会自动结算。在此之前它保持未完成状态 — 绝不会事后补填。",
    "Strategy leaderboard": "策略排行榜",
    "Experiment log": "实验日志",
    "Seeds": "Seed 统计",
    "Inspect one": "查看单个实验",
    "Experiments": "实验数",
    "Tickets": "注数",
    "Staked": "投注",
    "Returned": "奖金",
    "Sample": "样本",
    "Any prize": "中奖率",
    "95% CI": "95% 置信区间",
    "vs baseline": "相对基准",
    "Mean best match": "平均最佳命中",
    "Mean best-ticket main-number match by strategy": "各策略平均最佳号码命中数",
    "Mean best-ticket main-number match": "平均最佳号码命中数",
    "Matches (of 7)": "命中数（共 7 个）",
    "pure-random baseline": "纯随机基准",
    "pure random mean {value}": "纯随机均值 {value}",
    "{n} / 7": "{n} / 7",
    "A leaderboard position is not evidence of skill. With small samples the interval around each strategy overlaps the baseline almost completely; that is the expected result when every combination is equally likely.": "排行榜名次并不能证明能力。样本较小时，各策略的区间几乎完全覆盖基准；当每个组合等概率时，这本就是预期结果。",
    "No settled experiments yet. The leaderboard fills in as draws are recorded.": "尚无已结算的实验。随着开奖入库，排行榜会逐步填充。",
    "No experiments yet.": "还没有实验。",
    "No experiments to inspect.": "没有可查看的实验。",
    "Experiment not found.": "未找到该实验。",
    "Filter by strategy": "按策略筛选",
    "All": "全部",
    "Experiment": "实验",
    "Created": "创建时间",
    "Created (UTC)": "创建时间（UTC）",
    "Best match": "最佳命中",
    "Best division": "最佳奖级",
    "Best ticket matches": "最佳号码命中",
    "Powerball matched": "命中 Powerball",
    "Powerball missed": "未命中 Powerball",
    "Prizes won": "中奖次数",
    "Div {d}": "第 {d} 奖",
    "**Winning numbers**": "**中奖号码**",
    "**Generated tickets**": "**已生成的号码**",
    "+ {n} more tickets": "还有 {n} 注",
    "Full stored record (JSON)": "完整保存记录（JSON）",
    "This record cannot be edited: the database rejects changes to its numbers, seed, strategy or target draw.": "此记录无法修改：数据库会拒绝对其号码、Seed、策略或目标期号的任何更改。",
    "Seed performance appears once experiments settle. A seed is only one part of the reproduction environment.": "实验结算后才会显示 Seed 表现。Seed 只是复现环境的一部分。",
    "Seeds are not lucky or unlucky. Differences between seeds are pure sampling noise, which is exactly why the seed is recorded rather than judged.": "Seed 没有幸运与不幸之分。不同 Seed 之间的差异纯属抽样噪声 —— 这正是我们记录 Seed 而不去评判它的原因。",
    "{id} · draw {draw}": "{id} · 第 {draw} 期",
    "{n} capture(s) stored": "已保存 {n} 条推荐",
    "Export experiment log (CSV)": "导出实验日志（CSV）",
    "ok": "正常",
    "yes": "是",
    "no": "否",
    "unknown": "未知",
    "none": "无",
    "baseline": "基准",
    "Manual": "手动",

    # ---- backtesting --------------------------------------------------------
    "Every strategy, the same draws, the same stake, no look-ahead. Each period's numbers were generated from draws that existed before it.": "所有策略、同一批期数、同样的投注额，不存在前视偏差。每个区间的号码只用该区间之前已存在的开奖生成。",
    "At least a handful of draws is needed. Refresh historical data first.": "至少需要若干期开奖数据。请先刷新历史数据。",
    "Period": "区间",
    "Last N draws": "最近 N 期",
    "Stake": "投注额",
    "Entries per draw": "每期组数",
    "Strategies": "策略",
    "Strategies to compare": "参与比较的策略",
    "Base seed": "基准 Seed",
    "Pure-random replicates (baseline spread)": "纯随机重复次数（基准波动）",
    "How many independent pure-random runs to show the width of 'normal'.": "用多少次独立纯随机运行来展示「正常」的波动范围。",
    "Run backtest": "运行回测",
    "Running walk-forward backtest…": "正在执行滚动回测…",
    "Choose a period and stake, then run. Strategies that need prediction captures (Follow/Blend/Reverse) only cover draws where a capture was stored before the draw; the rest are reported as skipped, never filled in.": "选择区间与投注额后运行。需要预测记录的策略（Follow/Blend/Reverse）只覆盖开奖前已存有采集的期数；其余期数会报告为「跳过」，绝不补填。",
    "Look-ahead protection: for target draw i, the generator only receives draws 1…i−1.": "前视偏差防护：对目标第 i 期，生成器只接收第 1…i−1 期数据。",
    "Results": "回测结果",
    "Tier": "层级",
    "Skipped": "跳过",
    "PB hit rate": "PB 命中率",
    "Best div": "最佳奖级",
    "Δ matches": "Δ 命中数",
    "Δ net": "Δ 净收益",
    "p (matches)": "p 值（命中数）",
    "Significant?": "显著？",
    "ROI (%)": "ROI（%）",
    "ROI by strategy": "各策略 ROI",
    "Draws per strategy": "各策略期数",
    "window of {n} draws": "{n} 期窗口",
    "Pure-random ROI spread": "纯随机 ROI 区间",
    "{n} independent runs, 95% of runs": "{n} 次独立运行，95% 区间",
    "Baseline mean matches": "基准平均命中数",
    "sd {value} across replicates": "重复间标准差 {value}",
    "Stake per strategy": "各策略投注额",
    "{entries} entries × {bet}": "{entries} 组 × {bet}",
    "Δ is the paired per-draw difference against pure random on the same draws, with a 95% bootstrap interval. Significant? requires the interval to exclude zero and p < 0.05; with a few dozen draws it almost never will, which is the honest answer.": "Δ 是同一批期数上与纯随机的逐期配对差值，附 95% bootstrap 区间。「显著？」要求区间不含零且 p < 0.05；在只有几十期的情况下几乎永远不会成立 — 这才是诚实的答案。",
    "The pure-random ROI spread above is the key calibration: any strategy result inside it is indistinguishable from luck. Real Powerball ROI is enormously variable because a single jackpot dominates the total, so even 500 draws would not pin it down.": "上面的纯随机 ROI 区间是关键对照：任何落在其中的策略结果都与运气无法区分。真实 Powerball 的 ROI 波动极大，因为单次头奖就主导了全部收益，即使 500 期也无法确定它。",
    "Per-draw detail": "逐期明细",
    "Cutoff": "截止期",
    "**Divisions won**": "**中奖奖级分布**",
    "Times": "次数",
    "No evaluable draws for this strategy.": "该策略没有可评估的期数。",
    "Errors: {errors}": "错误：{errors}",
    "Statistical framing used here": "此处使用的统计方法",
    "**Paired comparison.** Each draw contributes one difference (strategy − baseline), so draw-to-draw difficulty cancels out.\n\n**Bootstrap interval.** 4,000 resamples of the paired differences; no normality assumed, which matters because prize returns are extremely skewed.\n\n**Why a lottery ROI cannot be learned from 50 draws.** Division 1 carries most of the expected return but arrives roughly once per 134 million games. Until that happens, the observed ROI is dominated by Divisions 5–9, and its variance is huge.\n\n**Sample size is reported everywhere**, and a strategy is never called superior on the strength of a short run.": "**配对比较。** 每期贡献一个差值（策略 − 基准），因此各期难度的差异相互抵消。\n\n**Bootstrap 区间。** 对配对差值做 4,000 次重抽样；不假设正态分布，这很重要，因为奖金收益极度偏态。\n\n**为什么 50 期无法「学到」彩票 ROI。** 绝大部分期望回报集中在第 1 奖，而它平均约 1.34 亿注才出现一次。在此之前，观测到的 ROI 主要由第 5–9 奖决定，方差极大。\n\n**所有地方都报告样本量**，并且绝不会因为一次短期运行就宣称某策略更优。",

    # ---- domain labels (strategies, bets, statuses) -------------------------
    "Pure Random": "纯随机",
    "Balanced Random": "均衡随机",
    "Historical Frequency": "历史频率",
    "Website Follow": "跟随推荐",
    "Website Blend": "混合推荐",
    "Reverse Prediction": "反向预测",
    "Anti-Popularity": "反热门",
    "Baseline": "基准",
    "Experimental": "实验性",
    "Standard": "标准票",
    "PowerHit": "PowerHit",
    "No prize": "未中奖",
    "Div {d} ({pattern})": "第 {d} 奖（{pattern}）",
    "7 + Powerball": "7 + Powerball",
    "7": "7 个号码",
    "6 + Powerball": "6 + Powerball",
    "6": "6 个号码",
    "5 + Powerball": "5 + Powerball",
    "5": "5 个号码",
    "4 + Powerball": "4 + Powerball",
    "4": "4 个号码",
    "3 + Powerball": "3 + Powerball",
    "3": "3 个号码",
    "2 + Powerball": "2 + Powerball",
    "stored": "已保存",
    "skipped": "已跳过",
    "error": "错误",
    "settled": "已结算",
    "pending": "待结算",
    "unchanged": "无变化",
    "frequency": "历史频率",
    "random": "随机",
    "manual": "手动",
    "draws": "开奖",
    "predictions": "预测",

    # ---- long-form copy from config ----------------------------------------
    "Tables below use exact combinatorics. Prize amounts are estimates from the most recent observed dividends and are labeled as such; they are not a promise of future payouts.": "下表使用精确组合数学。奖金金额来自最近一期真实派彩的估算，并已明确标注；它们不是对未来派彩的承诺。",
    "Expected ROI is usually negative. Buying more games scales the same expectation linearly — it does not create an edge.": "期望 ROI 通常为负。增加注数只会线性放大同样的期望 — 并不会创造优势。",

    # ---- strategy descriptions / notes (config.py) --------------------------
    "Uniform random draw: every one of the C(35,7) x 20 outcomes is equally likely.": "均匀随机抽取：C(35,7) × 20 个组合中的每一个都等概率。",
    "Reference implementation. No strategy can beat these odds on a fair draw.": "基准实现。在公平开奖下，没有任何策略能战胜这个赔率。",
    "Rejection sampling for a balanced odd/even split, low/high spread and number sum.": "以拒绝采样方式获得均衡的奇偶比、大小号分布与号码和值。",
    "Cosmetic only: balancing does NOT change a ticket's chance of winning.": "仅影响外观：均衡化不会改变一注号码的中奖概率。",
    "Samples numbers with weights taken from draw history at or before the data cutoff.": "按数据截止点及之前的历史开奖频率作为权重来抽号。",
    "Draws are independent, so past frequency carries no predictive information.": "开奖相互独立，历史频率不携带任何预测信息。",
    "Uses the published recommendation of a prediction site.": "直接使用预测网站公布的推荐号码。",
    "A published recommendation has no effect on the draw.": "公开的推荐对开奖结果没有任何影响。",
    "Combines numbers recommended by several sources, weighted by how often they appear.": "综合多个来源的推荐号码，按出现频率加权。",
    "Combining recommendations does not change the odds.": "综合推荐不会改变中奖概率。",
    "Deliberately avoids numbers that prediction sites recommend.": "刻意避开预测网站推荐的号码。",
    "Avoiding popular numbers can change prize sharing, never the chance of winning.": "避开热门号码可能改变奖金分配，但绝不会改变中奖概率。",
    "Avoids human-favourite patterns: birth dates, runs, arithmetic shapes, all-low sets.": "避开人类偏好的形态：生日日期、连号、等差组合、全小号组合。",
    "Fewer co-winners may raise your share of a pari-mutuel prize. It cannot raise P(win).": "中奖者更少可能提高你在分彩奖中的份额，但不可能提高中奖概率。",

    # ---- honesty copy (config.py) -------------------------------------------
    "Every Powerball draw is an independent random event. No strategy, seed or prediction here can raise your chance of winning; each standard game has the same odds. This workbench measures strategies honestly, it does not beat the game.": "每一次 Powerball 开奖都是独立的随机事件。这里的任何策略、Seed 或预测都无法提高你的中奖概率；每一注标准票的赔率完全相同。本工作台只是诚实地度量策略，并非战胜游戏。",
    "This is a statistical experiment workbench, not a prediction service. Every standard game has the same 1 in 134,490,400 chance of winning Division 1. Choosing numbers by frequency, balance or website recommendation does not change the probability that those numbers are drawn. Avoiding popular numbers can only affect how many people share a pari-mutuel prize; it never improves the chance of winning. Expected value is usually negative, but an exceptionally large advertised jackpot can make the modelled EV positive on paper before sharing, taxes and the risk of a split. That is not an edge.": "这是一个统计实验工作台，不是预测服务。每一注标准票中得第 1 奖的概率都是 1 / 134,490,400。按频率、均衡度或网站推荐选号，不会改变这些号码被抽出的概率。避开热门号码只会影响有多少人分享分彩奖金，绝不会提高中奖概率。期望值通常是负的，但异常高的公告头奖可能使模型在扣除分摊、税费和共享风险之前显示为正 — 这并不是优势。",
    "This is a statistical experiment workbench, not a prediction service.\n\n- Every standard game has the same 1 in 134,490,400 chance of winning Division 1.\n- Choosing numbers by frequency, balance, or website recommendation does not change the probability that those numbers are drawn.\n- Avoiding popular numbers can only affect how many people share a pari-mutuel prize; it never improves the chance of winning.\n- Expected value is usually negative, but an exceptionally large advertised jackpot can make the modelled EV positive on paper before sharing, taxes and the risk of a split. That is not an edge.\n- Historic performance of a strategy is reported with sample size and confidence intervals precisely because short-run results are noise.": "这是一个统计实验工作台，不是预测服务。\n\n- 每一注标准票中得第 1 奖的概率都是 1 / 134,490,400。\n- 按频率、均衡度或网站推荐选号，不会改变这些号码被抽出的概率。\n- 避开热门号码只会影响有多少人分享分彩奖金，绝不会提高中奖概率。\n- 期望值通常是负的，但异常高的公告头奖可能使模型在扣除分摊、税费和共享风险之前显示为正 — 这并不是优势。\n- 策略的历史表现会附带样本量和置信区间，正是因为短期结果只是噪声。",
    "All nine Powerball divisions are pari-mutuel: the per-winner amount is the division's share of the prize pool divided by the number of winners. Figures below default to the most recent observed dividends and are ESTIMATES for a future draw, not guaranteed amounts. When the dividend table records both the pool and the winner count, the model also shares each lower-division pool with the winning games in this ticket set.": "Powerball 的九个奖级全部采用分彩制：每位中奖者所得等于该奖级的奖金总额除以中奖人数。下列数字默认取最近一次真实派彩，属于对未来开奖的「估算值」，并非保证金额。当派彩表同时记录奖池和中奖人数时，模型还会将每个低奖级奖池与本票组的中奖注数共同分配。",

    # ---- lazy label used by the tables --------------------------------------
    "Baseline tier": "基准层级",

    # ---- remaining table labels --------------------------------------------
    "**Target draw:** {n}": "**目标期数：** {n}",
    "7 main numbers": "7 个主号码",
    "All three produce tickets with exactly the same probability of winning, because the draw does not look at what anyone recommended. Reverse can only change how many other winners you might share a pari-mutuel prize with.": "三者的号码中奖概率完全相同，因为开奖根本不会参考任何人的推荐。Reverse 只能改变你可能与多少人分享分彩奖金。",
    "Bet": "投注方式",
    "Cutoff hash": "截止点哈希",
    "Data health": "数据健康度",
    "Div 1 paid": "第 1 奖实际派彩",
    "Draw {n}": "第 {n} 期",
    "Draw {n} ({date})": "第 {n} 期（{date}）",
    "Historical cutoff": "历史截止期",
    "Jackpot (advertised)": "头奖（公告值）",
    "Normalised seed": "归一化 Seed",
    "PB": "PB",
    "PB hit": "PB 命中",
    "PB {n}": "PB {n}",
    "PB —": "PB —",
    "Pool": "号码池",
    "Powerball": "Powerball",
    "Prize": "奖金",
    "Sources": "来源数",
    "Target draw number": "目标期号",
    "Version": "版本",

    # ---- PART2 ----
}


# --------------------------------------------------------------------------- #
# Language state
# --------------------------------------------------------------------------- #
def get_lang() -> str:
    from database import db

    if "ui_lang" not in st.session_state:
        try:
            stored = db.get_setting("ui_language", DEFAULT_LANG)
        except Exception:  # noqa: BLE001 - never block rendering on a settings read
            stored = DEFAULT_LANG
        st.session_state["ui_lang"] = stored if stored in LANGUAGES else DEFAULT_LANG
    return st.session_state["ui_lang"]


def set_lang(code: str) -> None:
    from database import db

    if code not in LANGUAGES:
        raise ValueError(f"unsupported language: {code}")
    st.session_state["ui_lang"] = code
    db.set_setting("ui_language", code)


def is_zh() -> bool:
    return get_lang() == "zh"


def t(text: str, **kwargs) -> str:
    """Translate one UI string. Unknown strings fall back to the English source."""
    if get_lang() == "zh":
        text = ZH.get(text, text)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text


def lang_selector() -> str:
    """Sidebar language switch. Returns the active code."""
    current = get_lang()
    codes = list(LANGUAGES)
    choice = st.radio(
        "Language / 语言",
        codes,
        index=codes.index(current),
        format_func=lambda c: LANGUAGES[c],
        horizontal=True,
        key="lang_switch",
        label_visibility="collapsed",
    )
    if choice != current:
        set_lang(choice)
        st.rerun()
    return choice


# --------------------------------------------------------------------------- #
# Domain helpers (database keeps the stable slug / number)
# --------------------------------------------------------------------------- #
def strategy_name(slug: str) -> str:
    meta = STRATEGIES.get(slug)
    return t(meta["label"]) if meta else slug


def strategy_tier(slug: str) -> str:
    meta = STRATEGIES.get(slug)
    return t(meta["tier"]) if meta else ""


def strategy_note(slug: str) -> str:
    meta = STRATEGIES.get(slug)
    return t(meta["note"]) if meta else ""


def strategy_description(slug: str) -> str:
    meta = STRATEGIES.get(slug)
    return t(meta["description"]) if meta else ""


def strategy_option(slug: str) -> str:
    """'Pure Random — Baseline' in the active language."""
    return f"{strategy_name(slug)} — {strategy_tier(slug)}"


def bet_name(bet_type: str) -> str:
    return t("Standard") if bet_type == "standard" else t("PowerHit")


def division_pattern(division: int) -> str:
    labels = {
        1: "7 + Powerball",
        2: "7",
        3: "6 + Powerball",
        4: "6",
        5: "5 + Powerball",
        6: "4 + Powerball",
        7: "5",
        8: "3 + Powerball",
        9: "2 + Powerball",
    }
    return labels.get(int(division), str(division))


def division_label(division: int | None) -> str:
    if not division:
        return t("No prize")
    return t("Div {d} ({pattern})", d=int(division), pattern=division_pattern(int(division)))


def disclaimer_short() -> str:
    return t(
        "Every Powerball draw is an independent random event. No strategy, seed or "
        "prediction here can raise your chance of winning; each standard game has the "
        "same odds. This workbench measures strategies honestly, it does not beat the game."
    )


def disclaimer_long() -> str:
    return t(
        "This is a statistical experiment workbench, not a prediction service. Every "
        "standard game has the same 1 in 134,490,400 chance of winning Division 1. "
        "Choosing numbers by frequency, balance or website recommendation does not change "
        "the probability that those numbers are drawn. Avoiding popular numbers can only "
        "affect how many people share a pari-mutuel prize; it never improves the chance of "
        "winning. Expected value is usually negative, but an exceptionally large advertised "
        "jackpot can make the modelled EV positive on paper before sharing, taxes and the "
        "risk of a split. That is not an edge."
    )


def status_text(status: str) -> str:
    return t(status) if status else ""


_WEEKDAYS_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
_MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def human_date(value, weekday: bool = True) -> str:
    """Format a date (or ISO string) for the active language."""
    from datetime import date as _date

    if value is None:
        return "—"
    if isinstance(value, str):
        value = _date.fromisoformat(value[:10])
    if get_lang() == "zh":
        text = f"{value.year}年{value.month}月{value.day}日"
        return f"{text} {_WEEKDAYS_ZH[value.weekday()]}" if weekday else text
    if weekday:
        return f"{_WEEKDAYS_EN[value.weekday()]} {value.day} {_MONTHS_EN[value.month - 1]} {value.year}"
    return f"{value.day} {_MONTHS_EN[value.month - 1]} {value.year}"


_WEEKDAYS_EN = [
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
]


_ERROR_PATTERNS = [
    (r"expected exactly (\d+) numbers, got (\d+)", "需要 {0} 个号码，实际输入了 {1} 个"),
    (r"numbers must not repeat", "号码不能重复"),
    (r"numbers must be between 1 and (\d+)", "号码必须在 1–{0} 之间"),
    (r"numbers must be integers separated by spaces or commas", "请输入整数号码，用空格或逗号分隔"),
    (r"this strategy needs at least one prediction-source recommendation", "该策略至少需要一条预测来源推荐"),
    (r"no recommendations available", "暂无可用的预测推荐"),
    (r"nothing to save: no distinct games were generated", "没有可保存的内容：未生成互不相同的号码"),
    (r"seed must not be empty", "Seed 不能为空"),
    (r"unknown strategy: (\w+)", "未知策略：{0}"),
]


def error_text(message) -> str:
    """Localise engine/library messages that are raised as plain English strings.

    Anything unrecognised is shown verbatim rather than replaced with a vague
    message -- a technical failure must stay diagnosable.
    """
    import re as _re

    text = str(message)
    if get_lang() != "zh":
        return text
    for pattern, template in _ERROR_PATTERNS:
        match = _re.search(pattern, text)
        if match:
            translated = template
            for index, group in enumerate(match.groups()):
                translated = translated.replace(f"{{{index}}}", group)
            return translated
    return text
