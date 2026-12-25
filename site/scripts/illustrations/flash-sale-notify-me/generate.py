"""Render the bilingual figures for the Flash Sale Notify Me design article.

Usage (from site/):  python3 scripts/illustrations/flash-sale-notify-me/generate.py

Writes <name>-en.svg and <name>-zh.svg to
public/images/system-design/flash-sale-notify-me/. Each figure is drawn once
from a shared layout with English or Chinese labels, so both language versions
keep identical structure. Reuses the measuring SVG toolkit from the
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

OUT = SITE / "public/images/system-design/flash-sale-notify-me"


def pick(lang):
    return lambda en, zh: en if lang == "en" else zh


def section(c, x, y, s, kind="neutral", maxw=None, size=15.5):
    c.text(x, y, s, size=size, weight=700, fill=STYLE[kind]["text"], maxw=maxw)


def bar(c, x, y, w, h, kind, light=False, rx=3):
    st = STYLE[kind]
    if light:
        c.body.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{rx}" fill="{st["fill"]}" '
                      f'stroke="{st["stroke"]}" stroke-width="1.2" stroke-dasharray="4 3"/>')
    else:
        c.body.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{rx}" fill="{st["stroke"]}"/>')


def queue(c, x, y, w, h, title, lines=(), **kw):
    """Message queue: a box with a double border."""
    c.box(x, y, w, h, title, lines, kind="async", rx=6, **kw)
    c.body.append(f'<rect x="{x + 4}" y="{y + 4}" width="{w - 8}" height="{h - 8}" rx="3" fill="none" '
                  f'stroke="{STYLE["async"]["stroke"]}" stroke-width="1.3"/>')


def dot(c, x, y, kind, r=6):
    c.body.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{STYLE[kind]["stroke"]}" stroke="{WHITE}" stroke-width="1.5"/>')


# --------------------------------------------------------------------------
# Figure 1. High-level architecture
# --------------------------------------------------------------------------
def architecture(lang):
    L = pick(lang)
    c = Canvas(1000, 1250,
               L("High-level Notify Me architecture with the sync and async boundary", "Notify Me 高层架构与同步 / 异步分界"),
               L("Synchronous part: client, API Gateway, Subscription Service, and the DynamoDB tables deliveries, contacts, "
                 "and subscriptions. Asynchronous part: Sale Service, Kafka sale-events, Scheduler with PostgreSQL, Fanout "
                 "Worker, SQS queues for push, email, and SMS, Sender with Redis quota, and the providers APNs, FCM, email, "
                 "and SMS. Webhooks return to the API Gateway. People who subscribe after sending started get a one-user "
                 "message written directly from the Subscription Service to SQS.",
                 "同步部分：客户端、API Gateway、Subscription Service，以及 DynamoDB 的 deliveries、contacts、subscriptions 三张表。"
                 "异步部分：Sale Service、Kafka sale-events、Scheduler 与 PostgreSQL、Fanout Worker、push / email / sms 三个 SQS 队列、"
                 "从 Redis 领额度的 Sender，以及 APNs、FCM、Email、SMS 四个 provider。webhook 回到 API Gateway。发送开始后才订阅的人，"
                 "由 Subscription Service 直接向 SQS 写入一条单用户消息。"),
               lang)
    c.header(L("High-level architecture", "高层架构"),
             L("subscriptions: who should be notified · deliveries: who already was · queues only move work",
               "subscriptions 决定该通知谁 · deliveries 记录通知过谁 · 队列只负责搬运"))

    sync, asy = STYLE["sync"]["text"], STYLE["async"]["text"]
    c.box(380, 88, 380, 44, L("Client (app / web)", "客户端（App / Web）"), kind="neutral")
    c.arrow([(570, 132), (570, 166)], "sync")
    c.label(580, 154, "PUT / DELETE / GET", size=12, fill=sync, anchor="start")
    c.box(380, 166, 380, 60, "API Gateway", [L("auth · rate limit per user", "登录校验 · 按用户限流")], kind="sync")
    c.arrow([(570, 226), (570, 262)], "sync")
    c.box(380, 262, 380, 66, "Subscription Service",
          [L("subscribe, cancel, button state, opt-outs", "订阅、取消、按钮状态、退订")], kind="sync")
    c.arrow([(570, 328), (570, 376)], "sync")
    c.label(580, 356, L("conditional write, then 200", "条件写成功后返回 200"), size=12, fill=sync, anchor="start")

    c.zone(24, 376, 816, 122, "DynamoDB", kind="store", size=14)
    tables = [("deliveries", L("who already was notified", "通知过谁"), "durable"),
              ("contacts", L("tokens, email, phone", "token、邮箱、手机号"), "store"),
              ("subscriptions", L("who should be, 256 buckets", "该通知谁，256 个 bucket"), "store")]
    for i, (t, s, kind) in enumerate(tables):
        c.box(44 + i * 264, 410, 248, 70, t, [s], kind=kind, mono_title=True, tsize=14, lsize=12.4)

    # Boundary
    bc = STYLE["durable"]["stroke"]
    c.line(24, 532, 976, 532, color=bc, sw=2, dash="9 6")
    c.label(330, 523, L("SYNC: the user waits for this", "同步：用户在等结果"), size=12.5, weight=700, fill=STYLE["durable"]["text"])
    c.label(330, 551, L("ASYNC: runs in the background", "异步：全部在后台完成"), size=12.5, weight=700, fill=asy)

    # Column 1: events and scheduling
    c.box(150, 578, 260, 54, "Sale Service", [L("the flash sale system", "秒杀系统")], kind="muted", lsize=12.2)
    c.arrow([(280, 632), (280, 664)], "async")
    queue(c, 150, 664, 260, 66, "Kafka · sale-events", [L("created, moved, canceled", "创建、改期、取消")], tsize=14.5, lsize=12.2)
    c.arrow([(280, 730), (280, 764)], "async")
    c.box(150, 764, 260, 66, "Scheduler", [L("works backwards from start_at", "从 start_at 倒推开始时间")], kind="async", lsize=12.2)
    c.arrow([(280, 830), (280, 858)], "async", both=True)
    c.box(150, 858, 260, 70, "PostgreSQL", ["sale_topics, send_jobs,", "job_shards"], kind="store", mono_lines=True, tsize=14.5, lsize=11.8)

    # Column 2: fanout and queue
    c.arrow([(696, 498), (696, 764)], "async")
    c.label(696, 640, L("scan by bucket,", "按 bucket 扫描，"), size=12, fill=asy)
    c.label(696, 658, L("strong read", "强一致读"), size=12, fill=asy)
    c.arrow([(410, 797), (520, 797)], "async")
    c.label(464, 787, L("due jobs", "到点的任务"), size=12, fill=asy)
    c.box(520, 764, 300, 66, "Fanout Worker", [L("256 buckets in parallel, resumable", "256 个 bucket 并行，可断点续扫")], kind="async", lsize=12.2)
    c.arrow([(670, 830), (670, 886)], "async")
    c.label(670, 862, L("1 message = 100 users", "1 条消息 = 100 人"), size=12, fill=asy)
    queue(c, 520, 886, 300, 74, "SQS", ["push  /  email  /  sms", L("delayed retry, DLQ", "延迟重试，DLQ")], tsize=14.5, lsize=12.2)
    c.arrow([(670, 960), (670, 1022)], "async")
    c.label(670, 996, L("pull after taking quota", "先拿额度，再取消息"), size=12, fill=asy)

    # Redis and sender
    c.box(150, 944, 260, 42, L("Redis · send quota", "Redis · 发送额度"), kind="violet", tsize=14.5)
    c.arrow([(280, 986), (280, 1022)], "async", both=True)
    c.box(44, 1022, 776, 66, "Sender",
          [L("re-check subscription → claim → send → record", "复查订阅 → 抢占 → 发送 → 记录结果")], kind="async", lsize=13)
    c.arrow([(84, 1022), (84, 498)], "async", both=True)
    for i, s in enumerate((L("1. check,", "1. 复查、"), L("claim", "抢占"), L("3. record", "3. 记录"))):
        c.label(84, 640 + i * 18, s, size=12, fill=asy)

    # Providers
    provs = [("APNs", "iOS"), ("FCM", "Android"), ("Email", L("mail provider", "邮件服务商")), ("SMS", L("carriers", "短信运营商"))]
    for i, (t, s) in enumerate(provs):
        x = 44 + i * 197
        c.arrow([(x + 92, 1088), (x + 92, 1124)], "async")
        c.box(x, 1124, 185, 58, t, [s], kind="muted", tsize=14.5, lsize=12.2)
    c.label(334, 1111, L("2. send at the provider's pace", "2. 按 provider 的速度发送"), size=12, fill=asy)

    # Webhook lane
    c.arrow([(820, 1153), (950, 1153), (950, 196), (760, 196)], "async")
    c.label(884, 1143, "webhook", size=12, fill=asy)
    c.label(884, 1172, L("bounce, STOP", "退信、STOP"), size=12, fill=asy)

    # Late subscriber lane
    c.arrow([(760, 295), (890, 295), (890, 923), (820, 923)], "violet", dashed=False, sw=2.4)
    vt = STYLE["violet"]["text"]
    for i, s in enumerate((L("subscribed after", "发送开始后"), L("sending started:", "才订阅："), L("1-user message", "单用户消息"))):
        c.label(882, 590 + i * 18, s, size=12, weight=700, fill=vt, anchor="end")

    # Legend
    y = 1220
    for x, kind, dashed, s in ((32, "sync", False, L("Synchronous call", "同步调用")),
                               (232, "async", True, L("Background work", "后台异步")),
                               (432, "violet", False, L("Late subscriber path", "晚到订阅者路径"))):
        c.arrow([(x, y), (x + 34, y)], kind=kind, dashed=dashed, sw=2)
        c.text(x + 44, y + 4.5, s, size=12.5, fill=MUTED)
    queue(c, 668, y - 12, 38, 24, "")
    c.text(716, y + 4.5, L("Message queue", "消息队列"), size=12.5, fill=MUTED)
    return c


# --------------------------------------------------------------------------
# Figure 2. Working backwards: timeline and quotas
# --------------------------------------------------------------------------
def send_timeline(lang):
    L = pick(lang)
    c = Canvas(1000, 920,
               L("Send windows computed backwards from the opening, with provider quotas", "从开售时间倒推的发送窗口与 provider 配额"),
               L("For a 10:00 sale with 10 million subscribers, email starts at 08:30, SMS at 09:10, and push at 09:46. A "
                 "close-up shows the one minute push ramp, full speed until about 09:56, the sweep at 09:57, and the 10:00 "
                 "deadline. The scan takes less than 20 seconds while sending takes 9.3 to 50 minutes.",
                 "10:00 开售、1000 万人订阅的活动：email 在 08:30 开始，SMS 在 09:10 开始，push 在 09:46 开始。局部放大图展示 push "
                 "第一分钟低速爬坡、约 09:56 发完、09:57 补扫和 10:00 的 deadline。扫描不到 20 秒，发送却要 9.3 到 50 分钟。"),
               lang)
    c.header(L("Work backwards from 10:00, one start time per channel", "从 10:00 倒推，每个渠道各有开始时间"),
             "send_at = start_at - buffer - 1.2 × audience / rate")

    x0, x1 = 150, 940
    X = lambda m: x0 + (x1 - x0) * m / 120
    top, bottom = 120, 392
    for m in range(0, 121, 15):
        c.line(X(m), top, X(m), bottom, color="#dde4ec", sw=1)
        if m % 30 == 0:
            c.text(X(m), top - 10, f"{8 + m // 60:02d}:{m % 60:02d}", size=12.5, weight=700, fill=MUTED, anchor="middle")
    red = STYLE["durable"]["stroke"]
    c.line(X(120), top - 4, X(120), bottom, color=red, sw=2.4)

    c.text(x0 - 14, 150, L("Count", "数人数"), size=13.5, weight=700, anchor="end")
    for m in (0, 90):
        dot(c, X(m), 145, "store", r=7)
    c.text(X(0) + 14, 150, L("08:00 count, set send_at", "08:00 数人数，算出 send_at"), size=12.2, fill=MUTED)
    c.text(X(90) - 14, 150, L("09:30 recount", "09:30 再数一次"), size=12.2, fill=MUTED, anchor="end")

    rows = [
        ("Email", 30, 50, 60, "3M · 1K/s · 50 min", L("3M · 1K/s · 50 min", "300 万封 · 1K/秒 · 50 分钟"), "T-90", "sync", L("30 min buffer", "buffer 30 分钟")),
        ("SMS", 70, 33.3, 40, "", L("200K · 100/s · 33 min", "20 万条 · 100/秒 · 33 分钟"), "T-50", "async", L("10 min", "10 分钟")),
        ("Push", 106, 9.3, 11, "", L("10M devices · 9K/s × 2 · 9.3 min", "1000 万台 · 9K/秒 × 2 · 9.3 分钟"), "T-14", "violet", ""),
    ]
    for i, (name, s, dur, padded, _, detail, lead, kind, buf) in enumerate(rows):
        y = 184 + i * 70
        st = STYLE[kind]
        c.text(x0 - 14, y + 17, name, size=14, weight=700, fill=st["text"], anchor="end")
        c.text(x0 - 14, y + 34, lead + L(" min", " 分钟"), size=12.2, fill=st["text"], anchor="end")
        bar(c, X(s), y, X(120) - X(s), 40, kind, light=True)
        bar(c, X(s), y, X(s + dur) - X(s), 40, kind)
        if name == "Email":
            c.text(X(s) + 12, y + 25, detail, size=12.8, weight=700, fill=WHITE, maxw=X(s + dur) - X(s) - 16)
            c.text(X(s + padded) + 12, y + 25, buf, size=12.2, fill=st["text"])
        elif name == "SMS":
            c.text(X(s) - 12, y + 25, detail, size=12.8, weight=700, fill=st["text"], anchor="end")
            c.text((X(s + padded) + X(120)) / 2, y + 25, buf, size=11.5, fill=st["text"], anchor="middle")
        else:
            c.text(X(s) - 12, y + 25, detail, size=12.8, weight=700, fill=st["text"], anchor="end")
    c.text(x0, 414, L("Solid: sending at the quota. Dashed: 20% headroom plus buffer.", "实心：按配额发送。虚线框：20% 余量加 buffer。"),
           size=12.2, fill=MUTED)

    # Zoom of the last 14 minutes
    c.zone(24, 436, 952, 214, L("Push, the last 14 minutes", "Push 的最后 14 分钟"), kind="violet", size=14)
    zx0, zx1 = 70, 930
    Z = lambda m: zx0 + (zx1 - zx0) * m / 14
    base = 580
    v = STYLE["violet"]
    pts = [(Z(0), base), (Z(0), base - 12), (Z(1), base - 72), (Z(10), base - 72), (Z(10), base)]
    c.body.append('<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) +
                  f'" fill="{v["stroke"]}" fill-opacity="0.85"/>')
    c.text((Z(1) + Z(10)) / 2, base - 40, L("full speed: 9K/s to FCM, 9K/s to APNs", "满速：FCM 9K/秒，APNs 9K/秒"),
           size=14, weight=700, fill=WHITE, anchor="middle")
    c.text((Z(1) + Z(10)) / 2, base - 18, L("30 senders, about 1,800 requests in flight", "30 台 Sender，约 1,800 个在途请求"),
           size=12.4, fill=WHITE, anchor="middle")
    ok = STYLE["ok"]
    c.body.append(f'<rect x="{Z(11):.1f}" y="{base - 72}" width="{Z(13) - Z(11):.1f}" height="72" rx="4" fill="{ok["fill"]}" stroke="{ok["stroke"]}" stroke-width="1.5"/>')
    c.text((Z(11) + Z(13)) / 2, base - 40, L("sweep", "补扫"), size=14, weight=700, fill=ok["text"], anchor="middle")
    c.text((Z(11) + Z(13)) / 2, base - 20, "pass = 2", size=12, fill=ok["text"], anchor="middle", mono=True)
    c.line(zx0, base, zx1, base, color="#7a8799", sw=1.6)
    for m, lab in ((0, "09:46"), (1, "09:47"), (10, "09:56"), (11, "09:57"), (14, "10:00")):
        c.line(Z(m), base, Z(m), base + 7, color="#7a8799", sw=1.6)
        c.text(Z(m), base + 24, lab, size=12.5, weight=700, fill=INK, anchor="middle")
    c.line(Z(14), base - 84, Z(14), base, color=red, sw=2.4)
    c.text(Z(14) - 8, base - 90, "deadline → EXPIRED", size=12.2, weight=700, fill=STYLE["durable"]["text"], anchor="end")
    c.text(zx0, base + 52, L("First minute at a low rate: FCM asks for a ramp of at least 60 s and is busiest within 2 minutes of :45.",
                             "第一分钟低速：FCM 要求至少 60 秒爬坡，而且 45 分前后 2 分钟是流量高峰。"),
           size=12.2, fill=MUTED, maxw=880)

    # Scan versus send
    section(c, 32, 686, L("The provider decides how long it takes (linear scale)", "耗时由 provider 决定（线性刻度）"))
    bx, scale = 290, 520 / 50
    items = [(L("Scan 10M and fill the queue", "扫描 1000 万人并入队"), 1 / 3, L("< 20 seconds", "不到 20 秒"), "ok"),
             (L("Send push", "发送 push"), 9.3, L("9.3 min", "9.3 分钟"), "violet"),
             (L("Send SMS", "发送 SMS"), 33.3, L("33 min", "33 分钟"), "async"),
             (L("Send email", "发送 email"), 50, L("50 min", "50 分钟"), "sync")]
    c.line(bx, 702, bx, 840, color="#9aa7b8")
    for i, (n, m, val, kind) in enumerate(items):
        y = 708 + i * 33
        c.text(bx - 12, y + 17, n, size=12.8, anchor="end", maxw=250)
        bar(c, bx, y, m * scale, 23, kind)
        c.text(bx + m * scale + 10, y + 17, val, size=12.8, weight=700, fill=STYLE[kind]["text"])
    c.box(32, 856, 936, 42, "", [L("Size the sender fleet to the quota. More machines cannot send faster than the provider accepts.",
                                   "Sender 的机器数按配额配。provider 收得多快，就只能发多快，加机器没有用。")], kind="durable", lsize=13)
    return c


# --------------------------------------------------------------------------
# Figure 3. Versioned write and late subscriber handshake
# --------------------------------------------------------------------------
def subscribe_handshake(lang):
    L = pick(lang)
    c = Canvas(1000, 1010,
               L("Versioned subscription writes and the late subscriber handshake", "带版本的订阅条件写与晚到订阅者握手"),
               L("A late retry with expected_version 0 fails because the row is already CANCELED at version 2. In the "
                 "handshake, the Subscription Service writes the row and then reads the job, while the Scheduler commits "
                 "RUNNING and then workers scan. At least one side sees the other. Reading first and writing second can "
                 "lose a user.",
                 "带着 expected_version 0 晚到的重试会失败，因为该行已是 CANCELED、version 2。握手中，Subscription Service 先写订阅再读任务，"
                 "Scheduler 先提交 RUNNING 再扫描，至少有一方能看到另一方。如果先读后写，就可能漏人。"),
               lang)
    c.header(L("Old requests lose, and late subscribers are never lost", "旧请求被拒绝，晚到的人不会漏"),
             L("expected_version guards the row · write your own, then read the other's", "expected_version 保护这一行 · 先写自己的，再读对方的"))

    # Panel A
    c.zone(24, 88, 952, 238, L("Conditional write: a late retry cannot undo a cancel", "条件写：晚到的重试不能推翻取消"), kind="store", size=14)
    steps = [
        ("1", "PUT  expected 0", L("condition: row does not exist", "条件：行不存在"), "ACTIVE · v1", L("200, but the response is lost", "200，但响应丢失"), "ok"),
        ("2", "DELETE  expected 1", L("condition: version = 1", "条件：version = 1"), "CANCELED · v2", L("200, the row is kept", "200，保留这一行"), "ok"),
        ("3", "PUT  expected 0", L("condition: row does not exist", "条件：行不存在"), "CANCELED · v2", L("409, nothing changes", "409，什么都不变"), "durable"),
    ]
    for i, (n, req, cond, row, res, kind) in enumerate(steps):
        x = 42 + i * 312
        c.box(x, 128, 292, 66, req, [cond], kind="sync" if i < 2 else "async", mono_title=True, tsize=13.6, lsize=12.4)
        c.badge(x + 14, 128, n, kind="store")
        c.arrow([(x + 146, 194), (x + 146, 222)], kind, dashed=False)
        c.box(x, 222, 292, 66, row, [res], kind=kind, mono_title=True, tsize=13.6, lsize=12.4)
        if i < 2:
            c.arrow([(x + 292, 255), (x + 312, 255)], "store", dashed=False, sw=1.8)
    c.text(42, 312, L("Request 3 is the network retry of request 1. Deleting the row on cancel would let it succeed.",
                      "第 3 步是第 1 步的网络重试。如果取消时删除这一行，它就会写入成功。"), size=12.4, fill=MUTED, maxw=910)

    # Panel B
    c.zone(24, 346, 952, 398, L("Handshake: both sides write first and read second", "握手：两边都是先写后读"), kind="sync", size=14)
    c.box(42, 384, 400, 40, "Subscription Service", kind="sync", tsize=14.5)
    c.box(558, 384, 400, 40, "Scheduler / Fanout Worker", kind="async", tsize=14.5)
    c.box(42, 440, 400, 58, L("1. Write the subscription row", "1. 写入订阅行"), [L("DynamoDB, status = ACTIVE", "DynamoDB，status = ACTIVE")], kind="neutral", tsize=14, lsize=12.2)
    c.box(558, 440, 400, 58, L("1. Set the job to RUNNING, commit", "1. 任务改为 RUNNING 并提交"), [L("PostgreSQL primary", "PostgreSQL 主库")], kind="neutral", tsize=14, lsize=12.2)
    c.box(42, 536, 400, 58, L("2. Then read the job status", "2. 再读任务状态"), [L("not PLANNED → queue a 1-user message", "不是 PLANNED → 发一条单用户消息")], kind="neutral", tsize=14, lsize=12.2)
    c.box(558, 536, 400, 58, L("2. Then scan the bucket", "2. 再扫描 bucket"), [L("strongly consistent Query", "强一致 Query")], kind="neutral", tsize=14, lsize=12.2)
    c.arrow([(242, 498), (242, 536)], "sync")
    c.arrow([(758, 498), (758, 536)], "async", dashed=False)
    c.arrow([(442, 556), (500, 556), (500, 478), (558, 478)], "sync")
    c.arrow([(558, 576), (480, 576), (480, 460), (442, 460)], "async", dashed=False)
    cases = [
        (L("Row written before the scan", "扫描前写入"), L("the scan finds it", "扫描会读到这一行"), "ok"),
        (L("Row written after the scan", "扫描后写入"), L("the read sees RUNNING", "读任务时一定看到 RUNNING"), "ok"),
        (L("Both see each other", "两边都看到"), L("queued twice, deliveries dedupes", "入队两次，deliveries 去重"), "store"),
    ]
    for i, (t, s, kind) in enumerate(cases):
        c.box(42 + i * 312, 622, 292, 64, t, [s], kind=kind, tsize=14, lsize=12.4)
    c.text(42, 720, L("PostgreSQL is read only when now > send_at - 60 s, using the send_at in the 5-second sale cache.",
                      "只有 now > send_at - 60 秒时才查 PostgreSQL，send_at 来自 5 秒的活动缓存。"), size=12.4, fill=MUTED, maxw=910)

    # Panel C
    c.zone(24, 764, 952, 222, L("Wrong order: read the job first, write the row second", "错误顺序：先读任务，再写订阅"), kind="durable", size=14)
    c.line(70, 880, 940, 880, color="#7a8799", sw=1.8)
    ev = [(150, L("Service reads", "服务读任务"), "PLANNED", "sync", True),
          (370, L("Scheduler commits", "Scheduler 提交"), "RUNNING", "async", False),
          (590, L("Worker scans", "Worker 扫描"), L("row is not there", "这一行还不存在"), "async", False),
          (810, L("Service writes the row", "服务写入订阅行"), "ACTIVE", "sync", True)]
    for x, a, b, kind, up in ev:
        dot(c, x, 880, kind, r=7)
        if up:
            c.text(x, 842, a, size=13, weight=700, fill=STYLE[kind]["text"], anchor="middle")
            c.text(x, 861, b, size=12.2, fill=INK, anchor="middle")
        else:
            c.text(x, 908, a, size=13, weight=700, fill=STYLE[kind]["text"], anchor="middle")
            c.text(x, 927, b, size=12.2, fill=INK, anchor="middle")
    c.text(500, 966, L("Neither side sees the other: 200 was returned, and nobody queues a message for this user.",
                       "两边都没看到对方：已经返回 200，却没有人为这个用户入队。"),
           size=13, weight=700, fill=STYLE["durable"]["text"], anchor="middle", maxw=900)
    return c


# --------------------------------------------------------------------------
# Figure 4. Reliable delivery
# --------------------------------------------------------------------------
def reliable_delivery(lang):
    L = pick(lang)
    c = Canvas(1000, 1060,
               L("Reliable delivery: check, claim, crash window, and sweep", "可靠投递：复查、抢占、崩溃窗口与补扫"),
               L("The sender takes quota, pulls a message, checks the job, reads subscriptions and contacts, claims the "
                 "user in deliveries, calls the provider, and records the result. A crash between the last two steps is "
                 "handled per channel: push and email are sent again, SMS becomes UNKNOWN. The pass 2 sweep compares "
                 "subscriptions with deliveries and queues only the missing users.",
                 "Sender 领取额度、取消息、检查任务、读取 subscriptions 和 contacts、在 deliveries 上抢占、调用 provider 并记录结果。"
                 "在最后两步之间崩溃时按渠道处理：push 和 email 重发，SMS 记为 UNKNOWN。pass 2 补扫对比 subscriptions 和 deliveries，"
                 "只把缺失的人重新入队。"),
               lang)
    c.header(L("Check, claim, send, record, then sweep", "复查、抢占、发送、记录，最后补扫"),
             L("Every duplicate and every gap is removed except one crash window", "除了一个崩溃窗口，重复和遗漏都能消除"))

    c.zone(24, 88, 952, 296, L("Sender: one message, 100 users", "Sender：处理一条消息，100 个用户"), kind="muted", size=14)
    row1 = [(L("Take quota", "领取额度"), [L("Redis, before", "Redis，先于"), L("pulling a message", "取消息")], "violet"),
            (L("Pull message", "取消息"), [L("SQS, hidden", "SQS，"), L("for 90 s", "90 秒内不可见")], "async"),
            (L("Check job", "检查任务"), [L("canceled → drop", "已取消 → 丢弃"), L("late → EXPIRED", "已过期 → EXPIRED")], "neutral"),
            (L("Re-check user", "复查订阅"), [L("strong read; not", "强一致读；"), L("ACTIVE → SKIPPED", "非 ACTIVE → SKIPPED")], "store")]
    row2 = [(L("Read contacts", "读联系方式"), [L("no address", "没有可用地址"), "→ SKIPPED"], "store"),
            (L("Claim", "抢占"), [L("conditional write,", "条件写，"), L("lease 60 s", "lease 60 秒")], "durable"),
            (L("Call provider", "调用 provider"), [L("collapse ID or", "collapse id 或"), L("idempotency key", "幂等键")], "async"),
            (L("Record result", "记录结果"), [L("if attempts still", "attempts 未变时"), L("matches: SENT", "才写入：SENT")], "ok")]
    w, gap = 212, 24
    for r, row in enumerate((row1, row2)):
        y = 126 + r * 124
        for i, (t, lines, kind) in enumerate(row):
            x = 42 + i * (w + gap)
            c.box(x, y, w, 88, t, lines, kind=kind, tsize=14.5, lsize=12.4)
            c.badge(x + 14, y, str(r * 4 + i + 1), kind="neutral" if kind == "neutral" else kind)
            if i < 3:
                c.arrow([(x + w, y + 44), (x + w + gap, y + 44)], "store", dashed=False, sw=1.8)
    c.arrow([(42 + 3 * (w + gap) + w / 2, 214), (42 + 3 * (w + gap) + w / 2, 232), (42 + w / 2, 232), (42 + w / 2, 250)], "store", dashed=False, sw=1.8)
    c.text(42, 364, L("The claim succeeds only if there is no record, or status = RETRY, or a SENDING lease has expired (not for SMS).",
                      "只有没有记录、status = RETRY，或 SENDING 的 lease 已过期（SMS 除外）时，抢占才会成功。"), size=12.4, fill=MUTED, maxw=916)

    # Crash window
    red = STYLE["durable"]
    c.zone(24, 404, 952, 244, L("The crash window: the provider accepted it, and the sender died before step 8",
                                "崩溃窗口：provider 已收下，Sender 在第 8 步之前崩溃"), kind="durable", size=14)
    cols = [("Push", L("Send again after 60 s", "60 秒后重发"),
             [L("same collapse ID, so the", "collapse id 相同，"), L("phone usually shows one", "手机通常只显示一条")],
             L("risk: a rare duplicate", "风险：极少重复"), "violet"),
            ("Email", L("Send again after 60 s", "60 秒后重发"),
             [L("Idempotency-Key = job_user", "provider 支持时传"), L("where supported", "Idempotency-Key = job_user")],
             L("risk: a rare duplicate", "风险：极少重复"), "sync"),
            ("SMS", L("Do not send again", "不重发"),
             [L("record UNKNOWN, wait for", "记为 UNKNOWN，"), L("the status callback", "等状态回调确认")],
             L("risk: a rare miss", "风险：极少漏发"), "async")]
    for i, (ch, t, lines, risk, kind) in enumerate(cols):
        x = 42 + i * 312
        c.box(x, 442, 292, 40, ch, kind=kind, tsize=15)
        c.box(x, 490, 292, 96, t, lines, kind="neutral", tsize=14.5, lsize=12.6)
        c.box(x, 594, 292, 36, "", [risk], kind=kind, lsize=13)

    # Sweep
    c.zone(24, 668, 952, 368, L("The sweep at 09:57: compare two tables, queue only the gaps", "09:57 补扫：对比两张表，只补缺口"), kind="ok", size=14)
    hx = [42, 330, 636]
    hw = [256, 274, 322]
    for x, wd, t, kind in zip(hx, hw, ("subscriptions", "deliveries", L("Sweep decision", "补扫的处理")), ("store", "durable", "ok")):
        c.box(x, 706, wd, 36, t, kind=kind, mono_title=t.isascii() and " " not in t, tsize=13.6)
    rows = [("41 · ACTIVE", "SENT", L("Done, skip", "已完成，跳过"), "muted"),
            ("42 · ACTIVE", L("(no record)", "（没有记录）"), L("Queue again", "重新入队"), "ok"),
            ("43 · ACTIVE", "RETRY", L("Queue again", "重新入队"), "ok"),
            ("44 · ACTIVE", L("SENDING, lease expired", "SENDING，lease 过期"), L("Queue again · SMS → UNKNOWN", "重新入队 · SMS → UNKNOWN"), "async"),
            ("45 · CANCELED", L("not read", "不读取"), L("Filtered out by the scan", "扫描时已过滤"), "muted")]
    for i, (a, b, d, kind) in enumerate(rows):
        y = 750 + i * 44
        c.rect(hx[0], y, hw[0], 36, "neutral", rx=6, sw=1.1)
        c.text(hx[0] + 14, y + 23, a, size=12.8, mono=True, maxw=hw[0] - 24)
        c.rect(hx[1], y, hw[1], 36, "neutral", rx=6, sw=1.1)
        c.text(hx[1] + 14, y + 23, b, size=12.8, mono=True, maxw=hw[1] - 24)
        c.rect(hx[2], y, hw[2], 36, kind, rx=6, sw=1.3)
        c.text(hx[2] + 14, y + 23, d, size=12.8, weight=700, fill=STYLE[kind]["text"], maxw=hw[2] - 24)
        c.arrow([(hx[1] + hw[1], y + 18), (hx[2], y + 18)], "store", dashed=False, sw=1.6)
        c.line(hx[0] + hw[0], y + 18, hx[1], y + 18, color=STYLE["store"]["stroke"], sw=1.6)
    c.text(42, 992, L("Both keys are computed from (sale, user), so there is no join and no extra index.",
                      "两张表的主键都由（活动，用户）算出，不需要 join，也不需要额外索引。"), size=12.6, fill=INK, maxw=916)
    c.text(42, 1014, L("8M people: about 4.5M read units, about two minutes, under $1.", "800 万人：约 450 万个读单位，约两分钟，不到 1 美元。"),
           size=12.6, fill=MUTED, maxw=916)
    return c


# --------------------------------------------------------------------------
# Figure 5. Reschedule transaction
# --------------------------------------------------------------------------
def reschedule(lang):
    L = pick(lang)
    c = Canvas(1000, 980,
               L("What happens to each job when a sale moves", "活动改期时每个任务的处理"),
               L("Version 7 moves a sale from 10:00 to 11:00 in one PostgreSQL transaction. A PLANNED job gets a new time. "
                 "RUNNING and DONE jobs are canceled and replaced by a correction job for people who were sent the old "
                 "reminder and a new reminder job for everyone.",
                 "version 7 把活动从 10:00 改到 11:00，在一个 PostgreSQL 事务里完成。PLANNED 任务直接改时间；RUNNING 和 DONE 任务作废，"
                 "由两个新任务代替：给收过旧提醒的人发更正，以及重新提醒所有人。"),
               lang)
    c.header(L("A sale moves from 10:00 to 11:00", "活动从 10:00 改到 11:00"),
             L("One transaction, three job states, two new jobs", "一个事务，三种任务状态，两个新任务"))

    queue(c, 32, 90, 300, 60, "sale-events", ["version = 7, start_at = 11:00"], mono_title=True, tsize=14, lsize=12)
    c.arrow([(332, 120), (392, 120)], "async")
    c.box(392, 90, 576, 60, "UPDATE sale_topics ... WHERE source_version < 7",
          [L("a stale event changes 0 rows and stops here", "旧事件更新 0 行，到此结束")], kind="store", mono_title=True, tsize=13, lsize=12.4)
    c.badge(406, 90, "1", kind="store")

    c.zone(24, 176, 952, 280, L("Same PostgreSQL transaction, once per channel", "同一个 PostgreSQL 事务，每个渠道执行一次"), kind="store", size=14)
    cols = [("PLANNED", L("not started yet", "还没开始"), "sync"),
            ("RUNNING", L("going out right now", "正在发送"), "async"),
            ("DONE", L("everyone was notified", "已经发完"), "violet")]
    xs = [42, 354, 666]
    for x, (t, s, kind) in zip(xs, cols):
        c.box(x, 214, 292, 62, t, [s], kind=kind, mono_title=True, tsize=15, lsize=12.6)
    c.arrow([(188, 276), (188, 324)], "sync")
    c.arrow([(500, 276), (500, 324)], "durable", dashed=False)
    c.arrow([(812, 276), (812, 324)], "durable", dashed=False)
    c.box(42, 324, 292, 108, L("Change the time", "直接改时间"),
          [L("same job_id", "job_id 不变"), L("send_at ≥ now + 60 s", "send_at ≥ now + 60 秒"), L("new sweep_at, deadline_at", "更新 sweep_at、deadline_at")], kind="ok", tsize=14.5, lsize=12.6)
    c.badge(56, 324, "2", kind="ok")
    c.box(354, 324, 604, 108, "status = CANCELED",
          [L("senders notice within 2 seconds and drop queued messages", "Sender 在 2 秒内发现，丢弃队列里的消息"),
           L("run after statement 2, so a job started in between is still caught", "必须在第 2 步之后，中间被启动的任务也能抓到")],
          kind="durable", mono_title=True, tsize=14.5, lsize=12.6)
    c.badge(368, 324, "3", kind="durable")

    c.arrow([(500, 432), (500, 516)], "async", dashed=False)
    c.arrow([(812, 432), (812, 516)], "async", dashed=False)
    c.label(656, 480, L("4. same transaction: two new jobs", "4. 同一事务内新建两个任务"), size=12.8, weight=700, fill=STYLE["async"]["text"])
    c.box(300, 516, 326, 122, "push:changed:v7",
          [L("correction, sent now", "更正，立即发送"), L("only if the old delivery is SENT", "只发给旧 deliveries 为 SENT 的人"), "only_if_sent_in = push:start"],
          kind="async", mono_title=True, tsize=14, lsize=12.4)
    c.box(642, 516, 326, 122, "push:start:v7",
          [L("new reminder, before 11:00", "新提醒，11:00 之前发出"), L("everyone still subscribed", "所有仍在订阅的人"), L("old deliveries do not block it", "旧的 deliveries 不会挡住它")],
          kind="ok", mono_title=True, tsize=14, lsize=12.4)
    c.box(32, 516, 240, 122, L("Sale canceled?", "活动取消？"),
          [L("same steps, but only", "步骤相同，但只建"), L("the correction job:", "更正任务："), L("no start:v7", "不建 start:v7")], kind="muted", tsize=14, lsize=12.4)

    # What users see
    c.zone(24, 664, 952, 292, L("What two users see on the phone", "两个用户在手机上看到什么"), kind="muted", size=14)
    lanes = [
        (L("Received the old reminder", "收过旧提醒"), [
            (L("“Opens at 10:00”", "“10:00 开抢”"), L("push:start is SENT", "push:start 为 SENT"), "muted"),
            (L("“Moved to 11:00”", "“改到 11:00”"), L("replaces the old notification", "替换掉旧通知"), "async"),
            (L("“Opens at 11:00”", "“11:00 开抢”"), L("from start:v7", "来自 start:v7"), "ok")]),
        (L("Had received nothing", "还没收到过"), [
            None,
            None,
            (L("“Opens at 11:00”", "“11:00 开抢”"), L("the only message they get", "只收到这一条"), "ok")]),
    ]
    for r, (name, cells) in enumerate(lanes):
        y = 704 + r * 92
        c.text(42, y + 42, name, size=13.2, weight=700, maxw=196)
        for i, cell in enumerate(cells):
            x = 246 + i * 242
            if cell:
                t, s, kind = cell
                c.box(x, y, 220, 72, t, [s], kind=kind, tsize=14, lsize=12)
            else:
                c.line(x, y + 36, x + 220, y + 36, color="#b4bfcc", sw=1.6, dash="3 6")
            if i < 2 and cell:
                c.arrow([(x + 220, y + 36), (x + 242, y + 36)], "store", dashed=False, sw=1.8)
    c.text(42, 912, L("The time is read from sale_topics when sending, never copied into the queue message.",
                      "文案里的时间在发送时从 sale_topics 读取，绝不写进队列消息。"), size=12.6, fill=INK, maxw=916)
    c.text(42, 934, L("The collapse ID comes from topic_id, so the correction and the old reminder share one slot on the phone.",
                      "collapse id 由 topic_id 生成，所以更正和旧提醒在手机上占同一个位置。"), size=12.6, fill=MUTED, maxw=916)
    return c


# --------------------------------------------------------------------------
# Figure 6. Restock waves
# --------------------------------------------------------------------------
def restock_waves(lang):
    L = pick(lang)
    c = Canvas(1000, 880,
               L("Restock alerts sent in waves sized to the stock", "按库存分波发送的补货提醒"),
               L("100 released units lead to a first wave of 1,000 people sampled from one of 256 buckets. After two minutes "
                 "the stock is checked: the job ends if sold out, or a second wave of 2,000 people is taken from the next "
                 "bucket. The deadline is 10 minutes.",
                 "释放 100 件库存后，第一波从 256 个 bucket 中的一个抽取 1,000 人。2 分钟后检查库存：卖完就结束，还有货就从下一个 bucket "
                 "抽取 2,000 人作为第二波。deadline 为 10 分钟。"),
               lang)
    c.header(L("Wake 10 people per unit, then look at the stock again", "每件库存叫醒 10 个人，再看一次库存"),
             L("100 units released, 10 million people waiting", "释放 100 件，1000 万人在等"))

    c.box(32, 92, 280, 78, L("Stock released", "库存释放"), [L("unpaid orders expire", "未付款订单过期"), L("one by one", "陆续释放")], kind="muted", lsize=12.6)
    c.arrow([(312, 131), (360, 131)], "async")
    c.box(360, 92, 280, 78, L("Merge for 60 seconds", "合并 60 秒"), [L("sold out → available,", "从售罄变为有货，"), L("one event", "只产生一个事件")], kind="async", lsize=12.6)
    c.arrow([(640, 131), (688, 131)], "async")
    c.box(688, 92, 280, 78, L("Size the wave", "算出人数"), ["100 × 10 = 1,000", "emit_limit = 1000"], kind="async", mono_lines=True, lsize=12.4)

    # Bucket strip
    c.zone(24, 200, 952, 164, L("256 buckets, hashed by user_id: one bucket is close to a random sample",
                                "按 user_id 哈希的 256 个 bucket：取一个 bucket 接近随机抽样"), kind="store", size=14)
    n, bw = 32, 28
    bx0 = 500 - n * bw / 2
    for i in range(n):
        kind = "violet" if i == 13 else ("ok" if i == 14 else None)
        fill = STYLE[kind]["stroke"] if kind else "#d4deeb"
        c.body.append(f'<rect x="{bx0 + i * bw + 2:.1f}" y="242" width="{bw - 4}" height="44" rx="4" fill="{fill}"/>')
    x13, x14 = bx0 + 13.5 * bw, bx0 + 14.5 * bw
    c.text(bx0 + 2, 312, "#0", size=12, fill=MUTED, mono=True)
    c.text(bx0 + n * bw - 2, 312, "#255", size=12, fill=MUTED, anchor="end", mono=True)
    c.text(x13 - 8, 312, L("wave 1: #137", "第 1 波：#137"), size=12.8, weight=700, fill=STYLE["violet"]["text"], anchor="end")
    c.text(x14 + 8, 312, L("wave 2: #138", "第 2 波：#138"), size=12.8, weight=700, fill=STYLE["ok"]["text"])
    c.text(500, 344, L("Not to scale. Each restock starts from a different bucket, at a random position inside it.",
                       "示意图，未按比例。每次补货从不同的 bucket 开始，并从其中的随机位置扫起。"), size=12.2, fill=MUTED, anchor="middle", maxw=900)

    # Loop
    c.arrow([(x13, 364), (x13, 398)], "violet", dashed=False)
    c.box(32, 398, 440, 92, L("Wave 1 · pass = 1 · 1,000 people", "第 1 波 · pass = 1 · 1,000 人"),
          [L("before each send: is there still stock?", "每次发送前：还有货吗？"), L("after a send: ACTIVE → NOTIFIED", "发送成功后：ACTIVE → NOTIFIED")], kind="violet", tsize=14.5, lsize=12.8)
    c.arrow([(252, 490), (252, 540)], "store", dashed=False)
    c.label(262, 520, L("2 minutes later", "2 分钟后"), size=12.4, fill=STYLE["store"]["text"], anchor="start")
    c.box(32, 540, 440, 62, L("Units left?", "还有货吗？"), [L("read the stock from the flash sale system", "向秒杀系统查询库存")], kind="store", tsize=15, lsize=12.6)
    c.arrow([(252, 602), (252, 652)], "durable", dashed=False)
    c.label(262, 632, L("no, sold out", "没有，已卖完"), size=12.4, fill=STYLE["durable"]["text"], anchor="start")
    c.box(32, 652, 440, 52, L("Stop: the job is done", "停止：任务结束"), kind="durable", tsize=14.5)
    c.arrow([(472, 556), (520, 556), (520, 444), (556, 444)], "ok", dashed=False)
    c.label(520, 512, L("yes", "有"), size=12.8, weight=700, fill=STYLE["ok"]["text"])
    c.box(556, 398, 412, 92, L("Wave 2 · pass = 2 · 2,000 people", "第 2 波 · pass = 2 · 2,000 人"),
          [L("next bucket, twice the size", "换下一个 bucket，人数加倍"), L("same checks before each send", "每次发送前同样检查")], kind="ok", tsize=14.5, lsize=12.8)
    c.arrow([(596, 490), (596, 586), (472, 586)], "store", dashed=False)
    c.label(606, 520, L("2 minutes later, check again", "2 分钟后再查一次"), size=12.4, fill=STYLE["store"]["text"], anchor="start")
    c.box(632, 540, 336, 164, L("Limits on the loop", "循环的边界"),
          [L("The whole job has a 10-minute deadline.", "整个任务的 deadline 是 10 分钟。"),
           L("NOTIFIED people are not alerted again", "NOTIFIED 的人不会再次收到，"),
           L("until they tap the button once more.", "除非重新点一次按钮。"),
           L("Sampling is a product choice, not", "抽样是产品选择，"),
           L("first subscribed, first served.", "不保证先订阅先通知。")], kind="neutral", tsize=14.5, lsize=12.8)

    # Comparison
    section(c, 32, 742, L("Why not tell everyone?", "为什么不通知所有人？"))
    c.box(32, 758, 460, 92, L("Notify all 10,000,000", "通知全部 1000 万人"),
          [L("99.99% make a wasted trip, and the flash", "99.99% 的人白跑一趟，"), L("sale system takes another spike", "秒杀系统再挨一次尖峰")], kind="durable", tsize=14.5, lsize=12.8)
    c.box(508, 758, 460, 92, L("Notify 1,000, then check", "先通知 1,000 人，再查库存"),
          [L("about 10 people per unit, and a few", "每件约 10 个人，"), L("thousand messages at most per wave", "每波最多几千条消息")], kind="ok", tsize=14.5, lsize=12.8)
    return c


FIGURES = {
    "architecture": architecture,
    "send-timeline": send_timeline,
    "subscribe-handshake": subscribe_handshake,
    "reliable-delivery": reliable_delivery,
    "reschedule": reschedule,
    "restock-waves": restock_waves,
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
