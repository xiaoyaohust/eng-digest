"""Render the bilingual figures for the Employee Address History design article.

Usage (from site/):  python3 scripts/illustrations/employee-address-history/generate.py

Writes <name>-en.svg and <name>-zh.svg to
public/images/system-design/employee-address-history/. Each figure is drawn
once from a shared layout with English or Chinese labels, so both language
versions keep identical structure. Reuses the measuring SVG toolkit from the
email-system illustrations. Requires Pillow and runs on macOS, where the Arial
and Menlo metrics are found.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("FONT_SCALE", "1.08")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "email-system"))
from svgkit import SITE, STYLE, MUTED, INK, WHITE, Canvas  # noqa: E402

OUT = SITE / "public/images/system-design/employee-address-history"


def legend_row(c, y, items, xs):
    for (kind, dashed, s), x in zip(items, xs):
        c.arrow([(x, y), (x + 34, y)], kind=kind, dashed=dashed, sw=2)
        c.text(x + 44, y + 4.5, s, size=12.5, fill=MUTED)


def bar(c, x1, x2, y, h, label, kind, sub=None, open_end=False, mono_sub=True, lsize=14):
    """A valid-time period drawn as a bar. open_end fades the right edge."""
    st = STYLE[kind]
    if open_end:
        gid = f"fade-{kind}-{int(x1)}-{int(y)}"
        c.body.append(
            f'<defs><linearGradient id="{gid}" x1="0" x2="1" y1="0" y2="0">'
            f'<stop offset="0" stop-color="{st["fill"]}"/><stop offset="0.75" stop-color="{st["fill"]}"/>'
            f'<stop offset="1" stop-color="{st["fill"]}" stop-opacity="0.15"/></linearGradient></defs>')
        c.body.append(
            f'<rect x="{x1}" y="{y}" width="{x2 - x1}" height="{h}" rx="6" fill="url(#{gid})" '
            f'stroke="{st["stroke"]}" stroke-width="1.6" stroke-dasharray="none"/>')
        # dashed right edge marks "no upper bound"
        c.body.append(
            f'<line x1="{x2}" y1="{y + 2}" x2="{x2}" y2="{y + h - 2}" stroke="{WHITE}" stroke-width="3"/>')
        c.body.append(
            f'<line x1="{x2}" y1="{y + 2}" x2="{x2}" y2="{y + h - 2}" stroke="{st["stroke"]}" '
            f'stroke-width="1.6" stroke-dasharray="3 3"/>')
    else:
        c.rect(x1, y, x2 - x1, h, kind, rx=6)
    cx = (x1 + x2) / 2
    maxw = x2 - x1 - 10
    if sub:
        c.text(cx, y + h / 2 - 2, label, size=lsize, weight=700, fill=st["text"], anchor="middle", maxw=maxw)
        c.text(cx, y + h / 2 + 14, sub, size=11.2, fill=INK, anchor="middle", mono=mono_sub, maxw=maxw)
    else:
        c.text(cx, y + h / 2 + 5, label, size=lsize, weight=700, fill=st["text"], anchor="middle", maxw=maxw)


def gap(c, x1, x2, y, h, label, kind="muted"):
    st = STYLE[kind]
    c.body.append(
        f'<rect x="{x1 + 2}" y="{y}" width="{x2 - x1 - 4}" height="{h}" rx="6" fill="none" '
        f'stroke="{st["stroke"]}" stroke-width="1.3" stroke-dasharray="4 4"/>')
    c.text((x1 + x2) / 2, y + h / 2 + 4.5, label, size=12, fill=st["text"], anchor="middle", maxw=x2 - x1 - 8,
           italic=True)


def vline(c, x, y1, y2, color, sw=1.5, dash="5 4"):
    c.line(x, y1, x, y2, color=color, sw=sw, dash=dash)


# --------------------------------------------------------------------------
# Figure 1. High-level architecture
# --------------------------------------------------------------------------
def architecture(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 848,
               L("Employee address history service: high-level architecture", "员工地址历史服务高层架构"),
               L("HR, employee, and admin clients call one stateless Address History Service with auth, query, "
                 "and mutation modules. It reads and writes a PostgreSQL leader that holds the state, periods, "
                 "audit, idempotency, and outbox tables for each employee shard, optionally consults a "
                 "version-keyed Redis cache, and replicates synchronously to standbys in other zones. "
                 "Asynchronously, a relay worker publishes committed outbox rows to Kafka for HR consumers "
                 "and cache cleanup.",
                 "HR、员工和管理员客户端调用一个无状态的地址历史服务，服务内含鉴权、查询和变更模块。它读写 "
                 "PostgreSQL leader，leader 上的员工分片保存 state、periods、审计、幂等和 outbox 表；服务可选地"
                 "查询按版本命名的 Redis 缓存，leader 同步复制到其他可用区的备库。异步路径上，Relay Worker 把"
                 "已提交的 outbox 行发布到 Kafka，供 HR 下游和缓存清理消费。"),
               lang)
    c.header(L("High-level architecture", "高层架构"),
             L("Synchronous main path on one per-employee shard · asynchronous notification after commit",
               "同步主路径落在单员工分片上 · 提交之后才有异步通知"))

    # Clients
    c.box(24, 92, 632, 62, L("HR / employee / admin clients", "HR / 员工 / 管理员客户端"),
          [L("HTTPS · ISO 8601 times · Idempotency-Key + If-Match on writes",
             "HTTPS · ISO 8601 时间 · 写请求带 Idempotency-Key + If-Match")])
    c.arrow([(340, 154), (340, 186)], "sync")

    # Service
    c.zone(24, 186, 632, 148, L("Address History Service · stateless · routes by hash(employee_id)",
                                "地址历史服务 · 无状态 · 按 hash(employee_id) 路由"), kind="sync", size=14)
    c.box(40, 222, 190, 98, L("Auth", "鉴权"),
          [L("employee / role / purpose", "按员工 / 角色 / 用途"), L("403 vs 404 without", "403 / 404 不泄漏"),
           L("leaking existence", "员工是否存在")], kind="sync", lsize=12.2)
    c.box(246, 222, 190, 98, L("Query", "查询"),
          [L("point lookup at t", "时间点 t 查询"), L("timeline pages", "时间线分页"),
           L("strong read on leader", "在 leader 上强读")], kind="sync", lsize=12.2)
    c.box(452, 222, 188, 98, L("Mutation", "变更"),
          [L("three write modes", "三种写入语义"), L("lock · version · split", "加锁 · 版本 · 切割"),
           L("idempotent replay", "幂等重放")], kind="sync", lsize=12.2)

    # Redis
    c.box(680, 186, 296, 148, L("Redis cache (optional)", "Redis 缓存（可选）"),
          ["addr:timeline:{eid}:v{ver}", L("sorted periods of one snapshot", "同一快照的有序区间数组"),
           L("TTL 5–15 min + jitter", "TTL 5–15 分钟 + 随机抖动"), L("never a bare 'latest' key", "从不读未校验的 latest key")],
          kind="violet", lsize=12.2)
    c.arrow([(656, 260), (680, 260)], "violet", dashed=True)

    # PostgreSQL leader
    c.arrow([(341, 334), (341, 370)], "sync")
    c.label(400, 356, L("strong reads", "强一致读"), size=12, fill=STYLE["sync"]["text"])
    c.arrow([(546, 334), (546, 370)], "sync")
    c.label(600, 356, L("one txn", "单事务"), size=12, fill=STYLE["sync"]["text"])
    c.zone(24, 370, 632, 270, L("PostgreSQL leader · one logical shard holds every table for an employee",
                                "PostgreSQL leader · 一个员工的全部表都在同一逻辑分片"), kind="store", size=14)
    c.box(40, 404, 280, 88, "employee_address_state",
          [L("lock anchor: SELECT … FOR UPDATE", "锁锚点：SELECT … FOR UPDATE"),
           L("timeline_version, +1 per change", "timeline_version，每次修改 +1")],
          kind="durable", mono_title=True, tsize=14, lsize=12.2)
    c.box(336, 404, 304, 88, "address_periods",
          [L("[valid_from, valid_to), NULL = open", "[valid_from, valid_to)，NULL = 无上界"),
           L("B-tree (eid, valid_from) + GiST EXCLUDE", "B-tree (eid, valid_from) + GiST EXCLUDE")],
          kind="store", mono_title=True, tsize=14, lsize=12.2)
    c.box(40, 506, 196, 72, "address_outbox", [L("event_id · no address PII", "event_id · 不含地址 PII")],
          kind="async", mono_title=True, tsize=13, lsize=12.2)
    c.box(242, 506, 196, 72, "address_change_log", [L("audit: before / after", "审计：before / after")],
          kind="store", mono_title=True, tsize=13, lsize=12.2)
    c.box(444, 506, 196, 72, "address_idempotency", [L("(eid, key) → response", "(eid, key) → 原响应")],
          kind="store", mono_title=True, tsize=13, lsize=12.2)
    c.text(242, 604, L("One local transaction per mutation (I2).", "每次修改只有一个本地事务（I2）。"),
           size=12.5, weight=700, fill=STYLE["store"]["text"], maxw=398)
    c.text(242, 626, L("GiST EXCLUDE rejects overlap from any path.", "任何写路径的重叠都被 GiST EXCLUDE 拒绝。"),
           size=12.3, fill=MUTED, maxw=398)

    # Standby and access audit
    c.box(680, 390, 296, 92, L("Synchronous standbys", "同步耐久副本"),
          [L("other availability zones", "位于其他可用区"), L("RPO 0 target · fenced failover", "目标 RPO 0 · 带 fencing 切主"),
           L("no safe quorum → fail closed", "无安全 quorum → 拒绝服务")], kind="store", lsize=12.2)
    c.arrow([(656, 436), (680, 436)], "store", dashed=False, sw=1.8)
    c.box(680, 506, 296, 106, L("Access audit pipeline", "访问审计管道"),
          [L("separate security log stream", "独立的安全日志流"), L("~43 GB/day of read metadata", "约 43 GB/天的读取元数据"),
           L("never stored in timeline tables", "绝不写进时间线表"), L("no full addresses in logs", "日志中不出现完整地址")],
          kind="muted", lsize=12.2)

    # Async lane
    c.zone(24, 664, 952, 136, None, kind="async")
    c.text(170, 687, L("Asynchronous notification (off the request path)", "异步通知（不在请求路径上）"),
           size=14, weight=700, fill=STYLE["async"]["text"], maxw=780)
    c.arrow([(138, 578), (138, 700)], "async")
    c.label(200, 652, L("committed rows", "已提交的行"), size=12, fill=STYLE["async"]["text"])
    c.box(40, 700, 230, 72, L("Relay worker", "Relay Worker"),
          [L("SKIP LOCKED claim · lease", "SKIP LOCKED 抢占 · 租约"), L("retry with backoff · DLQ", "退避重试 · DLQ")],
          kind="async", lsize=12.2)
    c.box(300, 700, 200, 72, "Kafka / MQ", [L("key = employee_id", "key = employee_id"),
                                            L("at-least-once", "至少一次投递")], kind="async", lsize=12.2)
    c.box(530, 700, 210, 72, L("HR downstream", "HR 下游系统"),
          [L("dedupe by eventId", "按 eventId 去重"), L("apply newer versions only", "只应用更新的版本")],
          kind="async", lsize=12.2)
    c.box(760, 700, 200, 72, L("Cache cleanup", "缓存清理"),
          [L("best-effort delete", "尽力删除"), L("of old-version keys", "旧版本 key")], kind="async", lsize=12.2)
    c.arrow([(270, 736), (300, 736)], "async")
    c.arrow([(500, 736), (530, 736)], "async")
    c.arrow([(400, 772), (400, 786), (860, 786), (860, 772)], "async")

    legend_row(c, 826, [("sync", False, L("Synchronous main path", "同步主路径")),
                        ("violet", True, L("Optional, version-checked", "可选，按版本校验")),
                        ("async", True, L("Asynchronous after commit", "提交后异步"))],
               [40, 330, 620])
    return c


# --------------------------------------------------------------------------
# Figure 2. Half-open valid time and predecessor lookup
# --------------------------------------------------------------------------
def valid_time_lookup(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 760,
               L("Half-open valid-time periods and the predecessor lookup",
                 "半开有效时间区间与前驱查询"),
               L("One employee's timeline: Austin from 2010 to 2014, a gap until 2016, Minneapolis from 2016 to "
                 "2020, Seattle from 2020 to 2030, and a scheduled move to Denver from 2030 with no upper bound. "
                 "Five query points show the predecessor rule, the largest valid_from at or before t, followed "
                 "by the right-edge check t < valid_to.",
                 "一位员工的时间线：2010 到 2014 年住 Austin，之后空洞到 2016 年，2016 到 2020 年住 "
                 "Minneapolis，2020 到 2030 年住 Seattle，并已排定 2030 年起搬到 Denver 且无上界。五个查询点"
                 "演示前驱规则：先取 valid_from ≤ t 的最大起点，再检查右边界 t < valid_to。"),
               lang)
    c.header(L("Point-in-time lookup: one predecessor, one right-edge check",
               "时间点查询：一个前驱，一次右边界检查"),
             L("Periods are [valid_from, valid_to) · valid_to = NULL means no upper bound, not \"until today\"",
               "区间为 [valid_from, valid_to) · valid_to = NULL 表示无上界，而不是“截至今天”"))

    X = lambda yr: 70 + (yr - 2008) * 36  # noqa: E731
    c.zone(24, 90, 952, 300, L("① One employee, five periods and a gap", "① 一位员工：五段区间与一个空洞"),
           kind="store", size=14)
    queries = [(2009, "1"), (2015, "2"), (2020, "3"), (2026, "4"), (2031, "5")]
    for yr, n in queries:
        col = STYLE["durable"]["stroke"] if n in ("1", "2") else STYLE["ok"]["stroke"]
        vline(c, X(yr), 150, 300, col, sw=1.6)
    # periods
    by, bh = 196, 58
    bar(c, X(2010), X(2014), by, bh, "Austin", "store", "[2010, 2014)")
    gap(c, X(2014), X(2016), by, bh, L("gap", "空洞"))
    bar(c, X(2016), X(2020), by, bh, "Minneapolis", "store", "[2016, 2020)")
    bar(c, X(2020), X(2030), by, bh, "Seattle", "sync", "[2020, 2030)")
    bar(c, X(2030), 962, by, bh, "Denver", "violet", "[2030, +∞)", open_end=True)
    c.label(X(2030) + 4, by - 12, L("scheduled move", "已排定搬家"), size=11.5, weight=700,
            fill=STYLE["violet"]["text"], anchor="start")
    # axis
    c.line(60, 300, 968, 300, color=MUTED, sw=1.4)
    for yr in (2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024, 2026, 2028, 2030):
        c.line(X(yr), 296, X(yr), 304, color=MUTED, sw=1.2)
        c.text(X(yr), 322, str(yr), size=11.5, fill=MUTED, anchor="middle")
    c.text(964, 322, "+∞", size=12, fill=MUTED, anchor="end")
    for yr, n in queries:
        kind = "durable" if n in ("1", "2") else "ok"
        c.badge(X(yr), 140, n, kind=kind)
        c.body.append(f'<circle cx="{X(yr)}" cy="300" r="4.5" fill="{STYLE[kind]["stroke"]}"/>')
    c.label(X(2026), 176, L("now", "现在"), size=11.5, fill=STYLE["ok"]["text"], weight=700)
    c.text(40, 350, L("A boundary instant belongs to the later period: t = 2020 is Seattle, never both.",
                      "边界时刻属于后一段：t = 2020 只返回 Seattle，不会两段都命中。"),
           size=12.5, fill=INK, maxw=920)
    c.text(40, 372, L("The current address is also an as-of query: valid_to = NULL may start in the future.",
                      "“当前地址”同样是 as-of 查询：valid_to = NULL 的那段可能尚未生效。"),
           size=12.5, fill=INK, maxw=920)

    # Panel 2: results table
    c.zone(24, 410, 952, 290, L("② Predecessor, then right edge", "② 先找前驱，再查右边界"), kind="sync", size=14)
    cols = [44, 90, 200, 500, 720]
    heads = ["", "t", L("candidate: max valid_from ≤ t", "候选：valid_from ≤ t 的最大者"),
             L("right edge: t < valid_to ?", "右边界：t < valid_to ？"), L("answer", "结果")]
    for x, h in zip(cols, heads):
        c.text(x, 450, h, size=12.5, weight=700, fill=STYLE["sync"]["text"], maxw=280)
    c.line(40, 460, 960, 460, color=STYLE["sync"]["stroke"], sw=1)
    rows = [
        ("1", "2009", L("none", "无"), "—", L("period: null (unknown)", "period: null（未知）"), "durable"),
        ("2", "2015", "Austin [2010, 2014)", L("2015 < 2014 ? no", "2015 < 2014 ？否"),
         L("null: a gap is never filled", "null：空洞绝不补全"), "durable"),
        ("3", "2020", "Seattle [2020, 2030)", L("2020 < 2030 ? yes", "2020 < 2030 ？是"),
         "Seattle", "ok"),
        ("4", L("2026 now", "2026 现在"), "Seattle [2020, 2030)", L("2026 < 2030 ? yes", "2026 < 2030 ？是"),
         L("Seattle (Denver not yet)", "Seattle（Denver 尚未生效）"), "ok"),
        ("5", "2031", "Denver [2030, +∞)", L("valid_to NULL: open", "valid_to 为 NULL：无上界"), "Denver", "ok"),
    ]
    for i, (n, t, cand, check, ans, kind) in enumerate(rows):
        y = 488 + i * 40
        c.badge(cols[0] + 12, y - 4, n, kind=kind)
        c.text(cols[1], y, t, size=12.8, mono=True, fill=INK, maxw=104)
        c.text(cols[2], y, cand, size=12.8, mono=True, fill=INK, maxw=290)
        c.text(cols[3], y, check, size=12.8, mono=True, fill=INK, maxw=210)
        c.text(cols[4], y, ans, size=12.8, weight=700, fill=STYLE[kind]["text"], maxw=240)
        if i < 4:
            c.line(40, y + 16, 960, y + 16, color="#dbe3ec", sw=1)
    c.text(44, 690, L("Only one candidate is read: an earlier period containing t would overlap the predecessor and break I1.",
                      "只需读一个候选：如果更早的区间也包含 t，它必然与前驱重叠，违反不变量 I1。"),
           size=12.5, weight=700, fill=STYLE["sync"]["text"], maxw=920)

    c.text(40, 730, L("SQL: ORDER BY valid_from DESC LIMIT 1 on the (employee_id, valid_from) B-tree, then test t < valid_to outside the LIMIT.",
                      "SQL：在 (employee_id, valid_from) B-tree 上 ORDER BY valid_from DESC LIMIT 1，再在 LIMIT 之外检查 t < valid_to。"),
           size=12.3, fill=MUTED, maxw=920)
    return c


# --------------------------------------------------------------------------
# Figure 3. Historical correction: interval split and transaction
# --------------------------------------------------------------------------
def correction_split(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 1000,
               L("Historical correction: interval splitting inside one transaction",
                 "历史更正：在一个事务内切割区间"),
               L("A correction covering 2012 to 2018 with address B intersects periods A, D, and C. A keeps a left "
                 "residual from 2011 to 2012, D is swallowed, the gap from 2015 to 2016 inside the cover becomes B, "
                 "C keeps a right residual from 2018, and the gap from 2009 to 2011 outside the cover stays unknown. "
                 "The transaction locks the state row, checks idempotency and If-Match, deletes the overlapping "
                 "rows, inserts residuals and the new period, bumps timeline_version, writes audit, idempotency, "
                 "and outbox rows, and commits under the GiST exclusion constraint.",
                 "一次覆盖 2012 到 2018 年、地址为 B 的更正与 A、D、C 三段相交。A 保留 2011 到 2012 年的左残片，"
                 "D 被完全吞没，覆盖范围内 2015 到 2016 年的空洞变为 B，C 保留从 2018 年开始的右残片，覆盖范围"
                 "之外 2009 到 2011 年的空洞仍为未知。事务先锁 state 行，检查幂等和 If-Match，删除交叠行，插入"
                 "残片和新区间，递增 timeline_version，写入审计、幂等和 outbox 行，最后在 GiST 排斥约束保护下提交。"),
               lang)
    c.header(L("Historical correction: subtract [a, b), keep residuals, commit once",
               "历史更正：减去 [a, b)，保留残片，一次提交"),
             L("CORRECT [2012, 2018) → B, against three overlapping periods and two gaps",
               "CORRECT [2012, 2018) → B，面对三段交叠区间和两个空洞"))

    X = lambda yr: 170 + (yr - 2006) * 58  # noqa: E731
    a, b = X(2012), X(2018)
    c.zone(24, 90, 952, 412, L("① Interval subtraction", "① 区间相减"), kind="store", size=14)
    vline(c, a, 120, 440, STYLE["durable"]["stroke"], sw=1.6)
    vline(c, b, 120, 440, STYLE["durable"]["stroke"], sw=1.6)
    c.label(a, 132, "a = 2012", size=12, fill=STYLE["durable"]["text"], weight=700, mono=True)
    c.label(b, 132, "b = 2018", size=12, fill=STYLE["durable"]["text"], weight=700, mono=True)

    rows_y = {"before": 160, "correct": 236, "after": 312}
    h = 50
    c.text(40, rows_y["before"] + 22, L("Before", "更正前"), size=14, weight=700, fill=INK, maxw=110)
    c.text(40, rows_y["before"] + 40, "v7", size=12.5, mono=True, fill=MUTED)
    c.text(40, rows_y["correct"] + 22, "CORRECT", size=13.5, weight=700, mono=True, fill=STYLE["durable"]["text"])
    c.text(40, rows_y["correct"] + 40, "[a, b) → B", size=12, mono=True, fill=MUTED)
    c.text(40, rows_y["after"] + 22, L("After", "更正后"), size=14, weight=700, fill=INK, maxw=110)
    c.text(40, rows_y["after"] + 40, "v8", size=12.5, mono=True, fill=MUTED)

    y0 = rows_y["before"]
    bar(c, X(2006), X(2009), y0, h, "X", "store")
    gap(c, X(2009), X(2011), y0, h, L("gap", "空洞"))
    bar(c, X(2011), X(2013), y0, h, "A", "store")
    bar(c, X(2013), X(2015), y0, h, "D", "store")
    gap(c, X(2015), X(2016), y0, h, L("gap", "空洞"))
    bar(c, X(2016), 960, y0, h, "C", "store", open_end=True)

    bar(c, a, b, rows_y["correct"], h, "B", "durable", L("new address, reason required", "新地址，必须填写 reason"),
        mono_sub=False)

    y2 = rows_y["after"]
    bar(c, X(2006), X(2009), y2, h, "X", "muted")
    gap(c, X(2009), X(2011), y2, h, L("gap", "空洞"))
    bar(c, X(2011), a, y2, h, "A", "ok")
    bar(c, a, b, y2, h, "B", "durable")
    bar(c, b, 960, y2, h, "C", "ok", open_end=True)

    # annotations under the After row
    ann_y = 392
    notes = [
        (X(2007.5), L("untouched", "未改动"), "muted"),
        (X(2010), L("outside gap", "覆盖外空洞"), "muted"),
        (X(2014), L("D swallowed", "D 被吞没"), "durable"),
        (X(2015.5), L("gap now B", "空洞变 B"), "durable"),
        (X(2019), L("right residual", "右残片"), "ok"),
    ]
    for x, s, kind in notes:
        c.text(x, ann_y, s, size=11.8, weight=700, fill=STYLE[kind]["text"], anchor="middle", maxw=112)
    c.text(X(2010), ann_y + 17, L("stays unknown", "仍是未知"), size=11.3, fill=MUTED, anchor="middle", maxw=112)
    c.text(X(2011) + 6, ann_y, L("left residual", "左残片"), size=11.8, weight=700, fill=STYLE["ok"]["text"],
           maxw=120)
    c.text(X(2011) + 6, ann_y + 17, "[2011, 2012)", size=11, mono=True, fill=MUTED, maxw=120)
    c.text(X(2019), ann_y + 17, "[2018, +∞)", size=11, mono=True, fill=MUTED, anchor="middle", maxw=112)
    # axis
    c.line(150, 440, 968, 440, color=MUTED, sw=1.3)
    for yr in (2006, 2009, 2011, 2012, 2013, 2015, 2016, 2018):
        c.line(X(yr), 436, X(yr), 444, color=MUTED, sw=1.2)
        c.text(X(yr), 460, str(yr), size=11.5, fill=MUTED, anchor="middle")
    c.text(964, 460, "+∞", size=12, fill=MUTED, anchor="end")
    c.text(40, 488, L("For each overlapping [s, e): keep [s, a) if s < a; keep [b, e) if b is finite and e > b; delete the old row.",
                      "对每个交叠的 [s, e)：若 s < a 保留 [s, a)；若 b 有限且 e > b 保留 [b, e)；删除旧行。"),
           size=12.5, fill=INK, maxw=920, mono=False)

    # Panel 2: transaction
    c.zone(24, 522, 952, 458, L("② One transaction under the employee lock", "② 在员工锁下的一个事务"),
           kind="sync", size=14)
    steps = [
        ("durable", L("BEGIN · SELECT … FROM employee_address_state FOR UPDATE",
                      "BEGIN · SELECT … FROM employee_address_state FOR UPDATE")),
        ("sync", L("Idempotency lookup (eid, key): same request → replay original 200",
                   "按 (eid, key) 查幂等：同一请求 → 重放原 200")),
        ("sync", L("If-Match = timeline_version ?  (7 = 7)", "If-Match = timeline_version ？（7 = 7）")),
        ("store", L("GiST overlap query: tstzrange && [a, b) → k = 3 rows (A, D, C)",
                    "GiST 交叠查询：tstzrange && [a, b) → k = 3 行（A、D、C）")),
        ("store", L("DELETE A, D, C · INSERT A [2011, 2012), B [a, b), C [2018, +∞)",
                    "DELETE A、D、C · INSERT A [2011, 2012)、B [a, b)、C [2018, +∞)")),
        ("store", L("UPDATE state SET timeline_version = 8", "UPDATE state SET timeline_version = 8")),
        ("async", L("INSERT change_log (before / after) · idempotency response · outbox",
                    "INSERT change_log（before / after）· 幂等响应 · outbox")),
        ("ok", L("COMMIT · EXCLUDE USING gist checked · then reply 200 v8",
                 "COMMIT · 校验 EXCLUDE USING gist · 之后回复 200 v8")),
    ]
    for i, (kind, s) in enumerate(steps):
        y = 556 + i * 50
        c.rect(70, y, 560, 40, kind, rx=8)
        c.badge(92, y + 20, str(i + 1), kind=kind)
        c.text(114, y + 25, s, size=12.5, fill=INK, maxw=506, mono=(i in (0, 5)))
        if i < len(steps) - 1:
            c.arrow([(350, y + 40), (350, y + 50)], kind="sync", sw=1.6)
    # bracket for "invisible until commit"
    c.body.append(f'<path d="M 50 576 L 40 576 L 40 936 L 50 936" fill="none" stroke="{STYLE["sync"]["stroke"]}" '
                  f'stroke-width="1.6"/>')
    # side outcomes
    side = [
        (606, "async", L("Same key, different payload", "同 key 不同请求"), L("→ 409, nothing changes", "→ 409，不做任何修改")),
        (656, "durable", L("Stale If-Match (B still holds v7)", "If-Match 过期（B 仍持有 v7）"),
         L("→ 412, re-read v8, new key", "→ 412，重读 v8，换新 key")),
        (756, "durable", L("Crash or constraint error", "崩溃或约束冲突"),
         L("→ rollback, no half state", "→ 回滚，没有半完成状态")),
    ]
    for y, kind, t1, t2 in side:
        c.arrow([(630, y + 20), (668, y + 20)], kind=kind, dashed=True, sw=1.6)
        c.box(668, y, 292, 44, t1, [t2], kind=kind, tsize=12.8, lsize=12, align="start")
    c.box(668, 856, 292, 104, L("Why the state row?", "为什么锁 state 行？"),
          [L("Locking existing periods cannot lock a", "只锁已有 periods 无法锁住"),
           L("range that does not exist yet. The state", "尚不存在的区间。state 行在"),
           L("row exists even for an empty timeline.", "空时间线时也存在，可作锁锚点。")],
          kind="muted", tsize=13, lsize=12, align="start")
    c.text(70, 968, L("No reader ever sees rows that are deleted but not yet reinserted.",
                      "读者永远看不到“已删未插”的瞬间：它只存在于事务内部。"),
           size=12.3, fill=MUTED, maxw=580)
    return c


# --------------------------------------------------------------------------
# Figure 4. Versioned cache read-your-writes and outbox relay
# --------------------------------------------------------------------------
def cache_and_outbox(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 930,
               L("Version-keyed cache reads and the outbox relay", "按版本命名的缓存读取与 Outbox Relay"),
               L("After an admin commits version 8, a strong read first fetches timeline_version 8 from the "
                 "leader, then looks up the cache key for version 8. The stale version 7 key is never consulted. "
                 "On a miss the service reads one repeatable-read snapshot and fills the version 8 key. Separately, "
                 "a relay worker claims pending outbox rows with SKIP LOCKED and a lease token, publishes to Kafka "
                 "keyed by employee_id, and marks the row published only if it still holds the lease. Consumers "
                 "deduplicate by eventId.",
                 "管理员提交版本 8 之后，强一致读先从 leader 读到 timeline_version = 8，再查版本 8 的缓存 key，"
                 "旧的版本 7 key 永远不会被查询。未命中时服务读取一个可重复读快照并回填版本 8 的 key。另一条路径"
                 "上，Relay Worker 用 SKIP LOCKED 和租约 token 抢占待发布的 outbox 行，以 employee_id 为 key 发布"
                 "到 Kafka，只有仍持有租约时才标记已发布。消费者按 eventId 去重。"),
               lang)
    c.header(L("Read-your-writes with a version-keyed cache, and at-least-once notification",
               "按版本命名的缓存实现 read-your-writes，以及至少一次的变更通知"),
             L("The leader decides the version; Redis only answers for that exact version",
               "版本由 leader 决定；Redis 只回答这个确切版本"))

    # Panel 1: sequence
    c.zone(24, 90, 952, 432, L("① Strong read right after a correction (employee 42)", "① 刚完成更正后的强一致读（员工 42）"),
           kind="sync", size=14)
    lanes = [(110, L("Client", "客户端")), (330, L("Service", "服务")), (590, L("PG leader", "PG leader")),
             (850, "Redis")]
    for x, name in lanes:
        c.box(x - 80, 120, 160, 38, name, [], kind="neutral" if x == 110 else ("sync" if x == 330 else
              ("store" if x == 590 else "violet")), tsize=14)
        c.line(x, 158, x, 410, color="#9aa7b8", sw=1.2, dash="4 4")
    c.rect(496, 168, 188, 32, "durable", rx=7)
    c.text(590, 189, L("admin COMMIT: v7 → v8", "管理员 COMMIT：v7 → v8"), size=12, weight=700,
           fill=STYLE["durable"]["text"], anchor="middle", maxw=178)
    msgs = [
        (110, 330, 230, "1", L("GET /address?at=t", "GET /address?at=t"), "sync"),
        (330, 590, 266, "2", L("SELECT timeline_version → 8", "SELECT timeline_version → 8"), "sync"),
        (330, 850, 302, "3", L("GET addr:timeline:42:v8 → miss", "GET addr:timeline:42:v8 → 未命中"), "violet"),
        (330, 590, 338, "4", L("RR snapshot: version + periods", "RR 快照：version + periods"), "sync"),
        (330, 850, 374, "5", L("SET …:42:v8 EX 5–15 min", "SET …:42:v8 EX 5–15 分钟"), "violet"),
        (330, 110, 404, "6", L("200 · period · v8", "200 · period · v8"), "ok"),
    ]
    for x1, x2, y, n, s, kind in msgs:
        c.arrow([(x1, y), (x2 + (-6 if x2 > x1 else 6), y)], kind=kind, dashed=(kind == "violet"), sw=1.8)
        mid = (x1 + x2) / 2
        c.label(mid, y - 7, s, size=11.8, fill=STYLE[kind]["text"], mono=True)
        c.badge(min(x1, x2) - 18, y, n, kind=kind, r=9)
    # Redis keyspace
    c.rect(612, 430, 348, 80, "violet", rx=8)
    c.text(626, 452, "addr:timeline:42:v7", size=12.3, mono=True, fill=MUTED, maxw=200)
    c.text(828, 452, L("stale · never read", "过期 · 永不读取"), size=12, fill=STYLE["durable"]["text"], weight=700,
           maxw=126)
    c.text(626, 474, "addr:timeline:42:v8", size=12.3, mono=True, fill=INK, maxw=200)
    c.text(828, 474, L("filled from v8", "由 v8 快照回填"), size=12, fill=STYLE["ok"]["text"], weight=700, maxw=126)
    c.text(626, 496, "addr:timeline:42:latest", size=12.3, mono=True, fill=MUTED, maxw=200)
    c.text(828, 496, L("not a valid key", "不允许的 key"), size=12, fill=STYLE["durable"]["text"], weight=700, maxw=126)
    c.text(40, 440, L("Why it is safe", "为什么安全"), size=13.5, weight=700, fill=STYLE["sync"]["text"])
    notes = [
        L("A read that starts after the write sees v8,", "写之后开始的读必然拿到 v8，"),
        L("so a stale v7 entry can never match.", "旧的 v7 条目不可能被命中。"),
        L("Redis down → read the leader, with limits.", "Redis 不可用 → 回退主库并限流。"),
        L("(employee_id, day) keys break on two edits a day.", "(employee_id, day) key 一天改两次就错。"),
    ]
    for i, s in enumerate(notes):
        c.text(40, 462 + i * 16.5, s, size=11.8, fill=INK, maxw=560)

    # Panel 2: outbox relay
    c.zone(24, 540, 952, 370, L("② Outbox relay: lease, publish, mark", "② Outbox Relay：租约、发布、标记"),
           kind="async", size=14)
    c.box(40, 580, 200, 96, "address_outbox", [L("published_at IS NULL", "published_at IS NULL"),
                                               L("partial index", "部分索引"), "outbox_pending"],
          kind="async", mono_title=True, tsize=13.5, lsize=12)
    c.box(290, 580, 230, 96, L("Relay worker", "Relay Worker"),
          [L("short txn: FOR UPDATE", "短事务：FOR UPDATE"), L("SKIP LOCKED, set", "SKIP LOCKED，写入"),
           "lease_until · lease_token"], kind="async", lsize=12)
    c.box(570, 580, 160, 96, "Kafka / MQ", [L("partition key", "分区 key"), "employee_id", "acks=all"],
          kind="async", lsize=12)
    c.box(770, 572, 190, 54, L("HR downstream", "HR 下游"), [L("dedupe by eventId", "按 eventId 去重")],
          kind="async", tsize=13.5, lsize=12)
    c.box(770, 634, 190, 54, L("Cache cleanup", "缓存清理"), [L("drop old-version keys", "删除旧版本 key")],
          kind="async", tsize=13.5, lsize=12)
    c.arrow([(240, 612), (290, 612)], "async")
    c.badge(265, 600, "1", kind="async", r=9)
    c.arrow([(520, 612), (570, 612)], "async")
    c.badge(545, 600, "2", kind="async", r=9)
    c.arrow([(570, 650), (520, 650)], "ok", dashed=False)
    c.badge(545, 664, "3", kind="ok", r=9)
    c.arrow([(290, 650), (240, 650)], "ok", dashed=False)
    c.badge(265, 664, "4", kind="ok", r=9)
    c.arrow([(730, 600), (770, 600)], "async")
    c.arrow([(730, 660), (770, 660)], "async")
    c.text(40, 704, L("1 claim with a lease · 2 publish · 3 broker ack · 4 mark published_at WHERE lease_token = mine",
                      "1 带租约抢占 · 2 发布 · 3 broker 确认 · 4 仅当 lease_token 仍是自己的才标记 published_at"),
           size=12.3, fill=INK, maxw=920, mono=False)
    fails = [
        (L("Crash after the ack", "ack 之后、标记之前崩溃"),
         [L("lease expires → republish", "租约到期 → 重新发布"), L("the same eventId", "同一个 eventId")]),
        (L("Two workers, one row", "两个 worker 抢同一行"),
         [L("stale token's mark", "过期 token 的标记"), L("updates zero rows", "更新 0 行")]),
        (L("Poison event", "毒消息"),
         [L("DLQ + alert + replay;", "DLQ + 告警 + 回放；"), L("never counted as sent", "绝不算已投递")]),
        (L("Kafka unavailable", "Kafka 不可用"),
         [L("writes still commit;", "写入照常提交；"), L("alert on backlog age", "按积压时长告警")]),
    ]
    for i, (t, ls) in enumerate(fails):
        x = 40 + i * 232
        c.box(x, 724, 220, 84, t, ls, kind="durable" if i < 3 else "muted", tsize=13, lsize=12)
    c.box(40, 826, 920, 64, L("Event payload: {eventId, employeeId, timelineVersion, eventType}",
                              "事件载荷：{eventId, employeeId, timelineVersion, eventType}"),
          [L("No address PII. Consumers that need state re-read the timeline and apply it only if newer.",
             "不含地址 PII。需要完整状态的消费者重新强读时间线，且只应用比本地更新的版本。")],
          kind="neutral", tsize=13.5, lsize=12.3)
    return c


# --------------------------------------------------------------------------
# Figure 5. Bitemporal matrix
# --------------------------------------------------------------------------
def bitemporal(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 800,
               L("Bitemporal model: valid time by system version", "双时态模型：有效时间 × 系统版本"),
               L("At system version 7 the employee lived at A from 2010 to 2020. Version 8 corrects 2015 to 2017 "
                 "to B, so the same valid time 2016 returns A as of version 7 and B as of version 8. The "
                 "address_period_versions table closes the old row at sys_to_version 8 and opens three rows from "
                 "version 8.",
                 "在系统版本 7 时，员工 2010 到 2020 年住在 A。版本 8 把 2015 到 2017 年更正为 B，于是同一个有效"
                 "时间 2016 在版本 7 下返回 A、在版本 8 下返回 B。address_period_versions 表在 sys_to_version = 8 "
                 "处关闭旧行，并从版本 8 起新增三行。"),
               lang)
    c.header(L("Bitemporal reads: valid time × system version", "双时态读取：有效时间 × 系统版本"),
             L("Same t, different answers, both correct for the version asked", "同一个 t，不同答案，各自对所问的版本正确"))

    X = lambda yr: 160 + (yr - 2008) * 52  # noqa: E731
    c.zone(24, 90, 952, 300, L("① What the system believed at each version", "① 系统在每个版本下认定的事实"),
           kind="store", size=14)
    t = X(2016)
    vline(c, t, 128, 330, STYLE["durable"]["stroke"], sw=1.8)
    c.label(t, 136, "t = 2016", size=12.5, fill=STYLE["durable"]["text"], weight=700, mono=True)
    rows = [(156, "v7", L("before correction", "更正前")), (236, "v8", L("after CORRECT", "CORRECT 之后"))]
    for y, v, s in rows:
        c.text(40, y + 22, f"asOfVersion = {v[1:]}", size=12.5, weight=700, mono=True, fill=INK, maxw=140)
        c.text(40, y + 40, s, size=12, fill=MUTED, maxw=140)
    bar(c, X(2010), X(2020), 156, 52, "A", "store", "[2010, 2020)  sys [3, 8)")
    bar(c, X(2010), X(2015), 236, 52, "A", "store", "[2010, 2015)")
    bar(c, X(2015), X(2017), 236, 52, "B", "durable", "[2015, 2017)")
    bar(c, X(2017), X(2020), 236, 52, "A", "store", "[2017, 2020)")
    c.box(X(2020) + 30, 160, 150, 44, L("t = 2016 → A", "t = 2016 → A"), [], kind="store", tsize=13.5)
    c.box(X(2020) + 30, 240, 150, 44, L("t = 2016 → B", "t = 2016 → B"), [], kind="durable", tsize=13.5)
    c.line(150, 330, X(2020) + 10, 330, color=MUTED, sw=1.3)
    for yr in (2008, 2010, 2012, 2014, 2015, 2016, 2017, 2018, 2020):
        c.line(X(yr), 326, X(yr), 334, color=MUTED, sw=1.2)
        if yr in (2015, 2017):
            continue
        c.text(X(yr), 352, str(yr), size=11.5, fill=MUTED, anchor="middle")
    c.text(X(2015) - 2, 352, "2015", size=11.5, fill=MUTED, anchor="end")
    c.text(X(2017) + 2, 352, "2017", size=11.5, fill=MUTED, anchor="start")
    c.text(X(2014), 376, L("valid time →", "有效时间 →"), size=12, weight=700, fill=MUTED, anchor="middle")

    # Panel 2: version table
    c.zone(24, 410, 952, 232, L("② address_period_versions after v8", "② v8 之后的 address_period_versions"),
           kind="sync", size=14)
    cols = [44, 140, 330, 430, 560, 700]
    heads = ["period", "valid range", "address", "sys_from", "sys_to", L("visible at", "可见版本")]
    for x, h in zip(cols, heads):
        c.text(x, 462, h, size=12.5, weight=700, fill=STYLE["sync"]["text"], mono=(h != heads[-1]), maxw=180)
    c.line(40, 472, 960, 472, color=STYLE["sync"]["stroke"], sw=1)
    data = [
        ("p1", "[2010, 2020)", "A", "3", "8", L("v3 … v7 (closed by v8)", "v3 … v7（被 v8 关闭）"), "muted"),
        ("p2", "[2010, 2015)", "A", "8", "NULL", L("v8 onward", "v8 及之后"), "ok"),
        ("p3", "[2015, 2017)", "B", "8", "NULL", L("v8 onward", "v8 及之后"), "ok"),
        ("p4", "[2017, 2020)", "A", "8", "NULL", L("v8 onward", "v8 及之后"), "ok"),
    ]
    for i, (p, rng, addr, sf, st, vis, kind) in enumerate(data):
        y = 498 + i * 30
        for x, s in zip(cols[:5], (p, rng, addr, sf, st)):
            c.text(x, y, s, size=12.8, mono=True, fill=MUTED if kind == "muted" else INK)
        c.text(cols[5], y, vis, size=12.8, weight=700, fill=STYLE[kind]["text"], maxw=250)
    c.text(44, 624, L("Unchanged periods are not copied; only the rows a mutation touches get new system versions.",
                      "未改变的区间不复制；只有被本次修改触及的行才产生新的系统版本。"),
           size=12.3, fill=MUTED, maxw=910)

    # Panel 3: notes
    c.box(24, 662, 466, 116, L("Why P0.1's predecessor trick fails here", "为什么不能照搬 P0.1 的前驱技巧"),
          [L("At t = 2016 the max valid_from across all versions", "在 t = 2016，所有版本中最大的 valid_from"),
           L("is p3 (2015), which does not exist at v7. Filter", "是 p3（2015），而它在 v7 并不存在。需要同时"),
           L("both ranges: GiST on tstzrange × int8range.", "过滤两个维度：GiST 索引 tstzrange × int8range。")],
          kind="durable", tsize=13.5, lsize=12.2, align="start")
    c.box(510, 662, 466, 116, L("asOfVersion now, asKnownAt later", "先做 asOfVersion，再谈 asKnownAt"),
          [L("Wall-clock queries need a trusted commit-time →", "按墙上时间查询需要可信的“提交时间 →"),
           L("version map. now() and updated_at are not commit", "版本”映射。now() 和 updated_at 都不是"),
           L("times; unsupported → explicit error, not ignored.", "提交时间；不支持时显式报错，而不是忽略参数。")],
          kind="violet", tsize=13.5, lsize=12.2, align="start")
    return c


FIGURES = {
    "architecture": architecture,
    "valid-time-lookup": valid_time_lookup,
    "correction-split": correction_split,
    "cache-and-outbox": cache_and_outbox,
    "bitemporal": bitemporal,
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    problems = []
    for name, fn in FIGURES.items():
        for lang in ("en", "zh"):
            canvas = fn(lang)
            problems += [f"{name}: {p}" for p in canvas.problems]
            path = OUT / f"{name}-{lang}.svg"
            path.write_text(canvas.svg(), encoding="utf-8")
            print(f"{path.relative_to(SITE)}  {canvas.w}x{canvas.h}")
    if problems:
        print("\n".join(problems))
        raise SystemExit(f"{len(problems)} text fit problem(s)")


if __name__ == "__main__":
    main()
