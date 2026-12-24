"""Render the bilingual figures for the Flash Sale system design article.

Usage (from site/):  python3 scripts/illustrations/flash-sale-system/generate.py

Writes <name>-en.svg and <name>-zh.svg to
public/images/system-design/flash-sale-system/. Each figure is drawn once from
a shared layout with English or Chinese labels, so both language versions keep
identical structure. Reuses the measuring SVG toolkit from the email-system
illustrations. Requires Pillow and runs on macOS, where the Arial and Menlo
metrics are found.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("FONT_SCALE", "1.08")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "email-system"))
from svgkit import SITE, STYLE, MUTED, INK, WHITE, Canvas  # noqa: E402

OUT = SITE / "public/images/system-design/flash-sale-system"


def pick(lang):
    return lambda en, zh: en if lang == "en" else zh


def legend_row(c, y, items, xs):
    for (kind, dashed, s), x in zip(items, xs):
        c.arrow([(x, y), (x + 34, y)], kind=kind, dashed=dashed, sw=2)
        c.text(x + 44, y + 4.5, s, size=12.5, fill=MUTED)


def section(c, x, y, s, kind="neutral", maxw=None):
    c.text(x, y, s, size=15.5, weight=700, fill=STYLE[kind]["text"], maxw=maxw)


def trapezoid(c, cx, y, h, top, bottom, kind):
    st = STYLE[kind]
    pts = [(cx - top / 2, y), (cx + top / 2, y), (cx + bottom / 2, y + h), (cx - bottom / 2, y + h)]
    d = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    c.body.append(f'<polygon points="{d}" fill="{st["fill"]}" stroke="{st["stroke"]}" '
                  f'stroke-width="1.6" stroke-linejoin="round"/>')


def solid_bar(c, x, y, w, h, kind):
    st = STYLE[kind]
    c.body.append(f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="3" fill="{st["stroke"]}"/>')


def dot(c, x, y, kind, r=6):
    c.body.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{STYLE[kind]["stroke"]}" stroke="{WHITE}" stroke-width="1.5"/>')


# --------------------------------------------------------------------------
# Figure 1. Traffic funnel and hot-row batch commit
# --------------------------------------------------------------------------
def traffic_funnel(lang):
    L = pick(lang)
    c = Canvas(1000, 1010,
               L("Traffic funnel and hot-row batch commit pipeline", "流量漏斗与热点行批量提交流水线"),
               L("1M RPS of clicks narrows to 50K RPS after the waiting room and gateway, about 1M total passes "
                 "through the Redis gate, and 17K to 40K orders per second across 8 database shards. One order per "
                 "transaction reaches 190 to 500 orders per second on one inventory row; 200-order batches are "
                 "planned at 5K and measured at about 14.5K. The order worker transaction has four SQL steps and "
                 "commits before the result key and the Kafka offset.",
                 "1M RPS 的点击经过 waiting room 和 Gateway 后收窄到 50K RPS，全场约 1M 次通过 Redis 闸门，最终以每秒 "
                 "17K 到 40K 单写入 8 个数据库分片。逐单事务在一行库存上只有每秒 190 到 500 单；200 单一批规划为 5K，"
                 "实测约 14.5K。Order Worker 的事务有四步 SQL，先提交数据库，再写结果键，最后提交 Kafka offset。"),
               lang)
    c.header(L("Reject 98% without state, then batch what is left", "先无状态拒绝 98%，再把剩下的批量提交"),
             L("Planning case: 100 SKUs × 10,000 units, 5M users, hottest SKU wanted by 2.5M",
               "规划场景：100 个 SKU × 1 万件，500 万用户，最热 SKU 有 250 万人抢"))

    # Funnel
    section(c, 32, 104, L("The funnel", "流量漏斗"))
    cx = 300
    layers = [
        (540, 420, "muted", "1M RPS", L("purchase clicks, 500K on the hottest SKU", "抢购点击，最热 SKU 占 500K")),
        (420, 320, "sync", "50K RPS", L("after waiting room + Gateway", "通过 waiting room + Gateway")),
        (320, 236, "violet", L("~1M in total", "全场约 1M 次"), L("pass the Redis gate", "通过 Redis 闸门")),
        (236, 190, "store", L("17K–40K/s", "17K–40K 单/秒"), L("orders written, 8 shards", "写入数据库，8 分片")),
    ]
    y = 118
    for top, bottom, kind, big, small in layers:
        trapezoid(c, cx, y, 66, top, bottom, kind)
        c.text(cx, y + 28, big, size=18, weight=700, fill=STYLE[kind]["text"], anchor="middle")
        c.text(cx, y + 50, small, size=12.2, fill=INK, anchor="middle", maxw=bottom - 6)
        y += 72
    notes = [
        (L("CDN", "CDN"), L("page reads (~1M QPS) never reach the origin", "活动页读取（约 1M QPS）不回源")),
        (L("Stateless reject", "无状态拒绝"), L("rank, signature, 10K/s per SKU", "名次、验签、每 SKU 10K/s")),
        (L("Atomic reject", "原子拒绝"), L("admits about as many units as the stock", "放行件数约等于库存")),
        (L("Final decision", "最终判定"), L("row lock + CHECK decide who bought", "行锁 + CHECK 判定谁买到")),
    ]
    for i, (h, s) in enumerate(notes):
        yy = 118 + i * 72
        c.text(610, yy + 28, h, size=14, weight=700, fill=INK)
        c.text(610, yy + 48, s, size=12.2, fill=MUTED, maxw=296)
    # bracket: rejected before stateful components
    c.line(922, 124, 922, 252, color=STYLE["durable"]["stroke"], sw=2.2)
    c.line(914, 124, 922, 124, color=STYLE["durable"]["stroke"], sw=2.2)
    c.line(914, 252, 922, 252, color=STYLE["durable"]["stroke"], sw=2.2)
    c.text(954, 182, "98%", size=16, weight=700, fill=STYLE["durable"]["text"], anchor="middle")
    c.text(954, 200, L("gone", "已拒绝"), size=11.5, fill=STYLE["durable"]["text"], anchor="middle")

    # Hot row bars on a linear scale
    section(c, 32, 450, L("Orders per second on one inventory row (linear scale)",
                          "单行库存每秒能处理的订单数（线性刻度）"))
    bars = [
        (L("1 order per tx, measured", "逐单事务，实测"), 190, L("~190/s", "约 190/秒"), "durable"),
        (L("1 order per tx, by lock time", "逐单事务，按持锁推算"), 500, L("200–500/s (2–5 ms lock)", "200–500/秒（持锁 2–5 ms）"), "durable"),
        (L("200 per tx, planned", "200 单一批，规划值"), 5000, L("5K/s (half of the 10K theory)", "5K/秒（理论 10K 打五折）"), "ok"),
        (L("200 per tx, measured", "200 单一批，实测"), 14500, L("~14.5K/s", "约 14.5K/秒"), "ok"),
    ]
    x0, scale = 270, 560 / 14500
    c.line(x0, 464, x0, 604, color="#9aa7b8", sw=1.2)
    for i, (name, v, val, kind) in enumerate(bars):
        yy = 470 + i * 34
        c.text(x0 - 12, yy + 17, name, size=12.8, fill=INK, anchor="end", maxw=230)
        solid_bar(c, x0, yy, max(v * scale, 3), 24, kind)
        c.text(x0 + max(v * scale, 3) + 10, yy + 17, val, size=12.8, weight=700, fill=STYLE[kind]["text"])
    c.text(32, 626, L("Measured on a 2-core test machine: orders of magnitude only. Re-test with synchronous replication before launch.",
                      "实测来自 2 核测试机，只说明数量级；上线前需在同步复制下重测。"),
           size=12, fill=MUTED, maxw=936)

    # Worker pipeline
    c.zone(24, 652, 952, 208, L("Order Worker · one transaction per 200 orders of the same SKU · READ COMMITTED",
                                "Order Worker · 同一 SKU 每 200 单一个事务 · READ COMMITTED"), kind="store", size=14)
    steps = [
        ("1", L("Lock", "加锁"), [L("inventory row", "inventory 行"), "FOR UPDATE OF i", L("read limit, status", "读限购与状态")], "durable"),
        ("2", L("Dedupe", "去重"), [L("orders by", "按 order_id"), "= ANY(:order_ids)", L("skip redelivered", "跳过重投消息")], "store"),
        ("3", L("Read quota", "读额度"), ["user_quota", "= ANY(:user_ids)", L("held per user", "每人已占件数")], "store"),
        (None, L("Decide", "判定"), [L("in memory,", "在内存中"), L("in offset order:", "按 offset 顺序："), L("accept or reject", "接受或拒绝")], "violet"),
        ("4", L("Write back", "批量写回"), [L("unnest() into", "unnest() 写入"), "orders, quota,", "inventory, outbox"], "store"),
    ]
    w, gapx, x = 168, 18, 40
    for i, (n, t, lines, kind) in enumerate(steps):
        c.box(x, 694, w, 104, t, lines, kind=kind, tsize=15, lsize=12.2)
        if n:
            c.badge(x + 14, 694, n, kind=kind)
        if i < len(steps) - 1:
            c.arrow([(x + w, 746), (x + w + gapx, 746)], "store", dashed=False)
        x += w + gapx
    c.text(500, 834, L("Lock held once, one synchronous commit, about 20 ms for the whole batch",
                       "只加一次锁、只做一次同步提交，整批约 20 ms"),
           size=13, weight=700, fill=STYLE["store"]["text"], anchor="middle", maxw=900)

    c.arrow([(150, 860), (150, 896)], "sync")
    c.box(40, 896, 220, 62, "COMMIT", [L("orders are now decided", "此刻才算判定完成")], kind="durable", lsize=12.2)
    c.arrow([(260, 927), (310, 927)], "sync")
    c.box(310, 896, 250, 62, L("Write result", "写结果"), ["result:{order_id}"], kind="violet", mono_lines=True, lsize=12.2)
    c.arrow([(560, 927), (610, 927)], "sync")
    c.box(610, 896, 350, 62, L("Commit Kafka offset last", "最后提交 Kafka offset"),
          [L("a crash replays the batch; step 2 skips it", "崩溃只会重放整批，由第 2 步跳过")], kind="async", lsize=12.2)
    c.text(40, 986, L("Reversing the last step would lose messages on a crash.", "如果先提交 offset，崩溃时会丢消息。"),
           size=12.2, fill=MUTED)
    return c


# --------------------------------------------------------------------------
# Figure 2. High-level architecture
# --------------------------------------------------------------------------
def architecture(lang):
    L = pick(lang)
    c = Canvas(1000, 1190,
               L("High-level flash sale architecture with the sync and async boundary", "秒杀系统高层架构与同步 / 异步分界"),
               L("Clients read static pages and admission JSON from the CDN; admitted purchases go through the API "
                 "gateway to the Purchase API, the Redis gate, and the Kafka purchase-request topic, where the "
                 "synchronous part ends. An order worker writes 200-order batches to PostgreSQL sharded by sale and "
                 "SKU. CDC publishes the outbox to order-events for slot return, fulfillment, notification, and the "
                 "my-orders view. The Payment Service writes synchronously and the expiry worker releases stock.",
                 "客户端从 CDN 读取静态页和准入 JSON；被放行的抢购请求经 API Gateway 到 Purchase API、Redis 闸门和 Kafka "
                 "purchase-request，同步部分到此结束。Order Worker 以 200 单一批写入按活动和 SKU 分片的 PostgreSQL。CDC 把 "
                 "outbox 发布到 order-events，供归还名额、履约、通知和“我的订单”视图消费。Payment Service 同步写库，"
                 "Expiry Worker 释放库存。"),
               lang)
    c.header(L("High-level architecture", "高层架构"),
             L("Redis rejects quickly · PostgreSQL decides who bought", "Redis 负责快速拒绝 · PostgreSQL 判定谁买到"))

    c.box(24, 86, 952, 44, L("Client (web / app)", "客户端（Web / App）"), kind="neutral")
    c.arrow([(200, 130), (200, 160)], "sync")
    c.box(24, 160, 400, 82, "CDN / Edge",
          [L("static page · item state JSON (TTL 1 s)", "静态页 · 商品状态 JSON（TTL 1 秒）"),
           L("waiting room: admission JSON (seed, threshold)", "waiting room：准入 JSON（seed、threshold）")], kind="muted")
    c.arrow([(700, 130), (700, 160)], "sync")
    c.label(812, 149, L("admitted users only", "只有被放行的用户"), size=12, fill=STYLE["sync"]["text"])
    c.box(464, 160, 512, 82, "API Gateway",
          [L("auth · rate limit per user and per SKU", "鉴权 · 按用户和按 SKU 限流"),
           L("stateless ticket + rank check", "无状态校验 ticket 与名次")], kind="sync")

    # Purchase column
    c.arrow([(530, 242), (530, 290)], "sync")
    c.label(544, 270, L("buy, poll", "抢购、轮询"), size=12, fill=STYLE["sync"]["text"], anchor="start")
    c.box(330, 290, 290, 84, "Purchase API",
          [L("202 after Kafka confirms", "Kafka 确认后返回 202"), L("serves result polling", "提供结果轮询")], kind="sync")
    c.box(24, 290, 226, 150, L("Redis Gate", "Redis 闸门"),
          ["gate:{sale:sku}", "held:{sale:sku}", "seen:{sale:sku}", "result:{order_id}"], kind="violet", mono_lines=True, lsize=12)
    c.arrow([(330, 326), (250, 326)], "sync", both=True)
    c.label(290, 314, "1. Lua", size=12, fill=STYLE["sync"]["text"])
    c.arrow([(475, 374), (475, 432)], "sync")
    c.label(560, 408, "2. produce (acks=all)", size=12, fill=STYLE["sync"]["text"])
    c.box(330, 432, 290, 64, L("Kafka · purchase-request", "Kafka · purchase-request"),
          [L("commands, one partition per SKU", "命令，每个 SKU 一个 partition")], kind="async")

    # Boundary (purchase path only)
    bc = STYLE["durable"]["stroke"]
    c.line(24, 526, 640, 526, color=bc, sw=2, dash="9 6")
    c.label(132, 517, L("SYNC ends here", "同步到此为止"), size=12.5, weight=700, fill=STYLE["durable"]["text"])
    c.label(132, 544, L("ASYNC below", "以下为异步"), size=12.5, weight=700, fill=STYLE["async"]["text"])

    c.arrow([(475, 496), (475, 572)], "async")
    c.label(536, 555, L("batch of 200", "每批 200 单"), size=12, fill=STYLE["async"]["text"])
    c.box(330, 572, 290, 72, "Order Worker",
          [L("one transaction per batch", "一批一个事务"), L("decides who bought", "判定谁买到")], kind="async")
    c.arrow([(330, 608), (200, 608), (200, 440)], "async")
    c.label(264, 600, L("write result", "写结果"), size=12, fill=STYLE["async"]["text"])
    c.arrow([(475, 644), (475, 706)], "async")
    c.label(520, 680, L("3. one tx", "3. 单事务"), size=12, fill=STYLE["async"]["text"])

    # Payment column
    c.arrow([(730, 242), (730, 290)], "sync")
    c.label(744, 270, L("pay", "支付"), size=12, fill=STYLE["sync"]["text"], anchor="start")
    c.box(664, 290, 196, 84, "Payment Service",
          [L("authorize, then", "先授权，抢到"), L("capture after winning", "状态后再扣款")], kind="sync")
    c.box(900, 290, 76, 84, "PSP", [L("webhook", "webhook")], kind="muted", lsize=12)
    c.arrow([(860, 332), (900, 332)], "sync", both=True)
    c.arrow([(704, 374), (704, 706)], "sync")
    c.label(716, 470, L("payment path stays", "支付路径全程同步，"), size=12, fill=STYLE["sync"]["text"], anchor="start")
    c.label(716, 488, L("synchronous to the DB", "直接写数据库"), size=12, fill=STYLE["sync"]["text"], anchor="start")
    c.box(766, 572, 210, 72, "Expiry Worker",
          [L("every second, per SKU", "每秒、每 SKU 一次"), L("releases unpaid stock", "释放超时未付库存")], kind="async")
    c.arrow([(870, 644), (870, 706)], "async")

    # PostgreSQL
    c.zone(110, 706, 866, 168, L("PostgreSQL · sharded by (sale_id, sku_id) · 8 primaries, synchronous replicas",
                                 "PostgreSQL · 按 (sale_id, sku_id) 分片 · 8 个主库，同步副本"), kind="store", size=14)
    tables = [
        ("sale_items", L("config, status", "配置与状态"), "store"),
        ("inventory", L("hot row, CHECK", "热点行，CHECK"), "durable"),
        ("user_quota", L("held_qty", "held_qty"), "store"),
        ("orders", L("PK = order_id", "主键 order_id"), "store"),
        ("payments", L("retry index", "重试索引"), "store"),
        ("outbox", L("event_id", "event_id"), "async"),
    ]
    for i, (t, s, kind) in enumerate(tables):
        c.box(126 + i * 140, 744, 130, 66, t, [s], kind=kind, mono_title=True, tsize=13.2, lsize=12)
    c.text(543, 846, L("The only source of truth: stock, quota, order, and outbox commit in one local transaction",
                       "唯一真相：库存、额度、订单、outbox 在一个本地事务里提交"),
           size=12.8, weight=700, fill=STYLE["store"]["text"], anchor="middle", maxw=840)

    # order-events
    c.arrow([(543, 874), (543, 922)], "async")
    c.label(574, 903, "CDC", size=12, fill=STYLE["async"]["text"])
    c.box(383, 922, 320, 62, "Kafka · order-events",
          [L("facts, many consumers", "事实，多个消费者")], kind="async")
    c.line(543, 984, 543, 1012, color=STYLE["async"]["stroke"], sw=2, dash="7 5")
    c.line(160, 1012, 860, 1012, color=STYLE["async"]["stroke"], sw=2, dash="7 5")
    cons = [
        (24, 236, L("Slot return", "归还闸门名额"), L("return script, idempotent", "归还脚本，幂等")),
        (280, 210, L("Fulfillment", "履约"), L("after capture", "扣款成功后")),
        (510, 210, L("Notification", "通知"), L("won, expired, refunded", "抢到、过期、退款")),
        (740, 236, L("My-orders view", "“我的订单”视图"), L("sharded by user_id", "按 user_id 分片")),
    ]
    for x, w, t, s in cons:
        mx = 160 if x == 24 else (860 if x == 740 else x + w / 2)
        c.arrow([(mx, 1012), (mx, 1042)], "async")
        c.box(x, 1042, w, 66, t, [s], kind="async", lsize=12.2)
    c.arrow([(64, 1042), (64, 440)], "async")
    c.label(64, 676, L("give slot", "归还"), size=12, fill=STYLE["async"]["text"])
    c.label(64, 692, L("back", "名额"), size=12, fill=STYLE["async"]["text"])

    legend_row(c, 1150, [("sync", False, L("Synchronous call", "同步调用")),
                         ("async", True, L("Asynchronous, in the background", "异步，后台完成"))], [40, 330])
    c.line(640, 1150, 674, 1150, color=bc, sw=2, dash="9 6")
    c.text(684, 1154.5, L("Boundary of the purchase path", "抢购路径的同步 / 异步分界"), size=12.5, fill=MUTED)
    return c


# --------------------------------------------------------------------------
# Figure 3. Redis gate, failure recovery, slot return
# --------------------------------------------------------------------------
def redis_gate(lang):
    L = pick(lang)
    c = Canvas(1000, 1090,
               L("Redis gate atomicity, failure recovery, and slot return", "Redis 闸门的原子性、故障恢复与名额归还"),
               L("The gate, held, and seen keys share one hash slot. The Lua script checks duplicate, readiness, limit, "
                 "and stock before deducting. PROCESSING is written with SET NX before the Kafka produce; a failed "
                 "produce is repaired by a DUP retry. Released and rejected orders return slots through an idempotent "
                 "script, and a calibration job resets the gate when consumer lag is zero.",
                 "gate、held、seen 三个 key 位于同一个 hash slot。Lua 脚本先检查重复、预热、限购和库存，再扣减。PROCESSING 用 "
                 "SET NX 在 Kafka produce 之前写入；produce 失败由 DUP 重试修复。释放和被拒的订单通过幂等脚本归还名额，"
                 "consumer lag 为 0 时由校准任务重置闸门。"),
               lang)
    c.header(L("The gate may drift, and every drift has a repair", "闸门允许有偏差，每种偏差都有修复办法"),
             L("Check first, deduct second, and let the database have the last word", "先检查，后扣减，最终以数据库为准"))

    # Panel A
    c.zone(24, 88, 300, 330, L("One hash slot: {sale:sku}", "同一个 hash slot：{sale:sku}"), kind="violet", size=14)
    c.box(42, 126, 264, 78, "gate:{sale:sku}", [L("integer: slots left", "整数：剩余放行名额")], kind="violet", mono_title=True, tsize=14)
    c.box(42, 218, 264, 78, "held:{sale:sku}", [L("hash: user_id → units", "hash：user_id → 已放行件数")], kind="violet", mono_title=True, tsize=14)
    c.box(42, 310, 264, 90, "seen:{sale:sku}", [L("hash: order_id → qty", "hash：order_id → 件数"),
                                               L("'R' once returned", "归还后改为 'R'")], kind="violet", mono_title=True, tsize=14)
    c.arrow([(324, 252), (360, 252)], "violet", dashed=False, both=True)

    c.zone(360, 88, 616, 330, L("Lua gate script · runs atomically, top to bottom", "Lua 闸门脚本 · 从上到下原子执行"), kind="muted", size=14)
    checks = [
        (L("order_id already in seen?", "seen 里已有 order_id？"), "DUP", "async"),
        (L("gate key missing (not prewarmed)?", "gate 不存在（漏了预热）？"), "NOT_READY", "durable"),
        (L("held + qty > limit?", "held + qty > 限购？"), "LIMIT", "durable"),
        (L("slots left < qty?", "剩余名额 < qty？"), "SOLD_OUT", "durable"),
    ]
    for i, (s, out, kind) in enumerate(checks):
        y = 124 + i * 54
        c.box(378, y, 370, 40, "", [s], kind="neutral", lsize=13.2)
        c.arrow([(748, y + 20), (806, y + 20)], kind, dashed=False)
        c.text(774, y + 14, L("yes", "是"), size=11.2, fill=STYLE[kind]["text"], anchor="middle")
        c.box(806, y, 150, 40, out, kind=kind, mono_title=True, tsize=13)
        c.arrow([(563, y + 40), (563, y + 54)], "sync", sw=1.8)
    c.box(378, 340, 370, 62, "DECRBY · HINCRBY · HSET", [L("deduct only after every check passed", "所有检查通过后才扣减")],
          kind="ok", mono_title=True, tsize=13.2, lsize=12.4)
    c.arrow([(748, 371), (806, 371)], "ok", dashed=False)
    c.box(806, 351, 150, 40, "OK", kind="ok", mono_title=True, tsize=13)

    # Panel B
    c.zone(24, 440, 952, 278, L("After OK: result key first, then Kafka, then 202", "返回 OK 之后：先写结果键，再发 Kafka，最后返回 202"),
           kind="sync", size=14)
    xs = [42, 352, 662]
    top = [
        ("SET NX PROCESSING", L("before produce: a fast worker's", "先于 produce：Worker 先写出的"), L("result is never overwritten", "结果不会被覆盖"), "sync"),
        (L("produce, acks=all", "produce，acks=all"), L("key = sku_id", "key = sku_id"), L("same SKU, same partition", "同一 SKU 进同一 partition"), "async"),
        (L("return 202", "返回 202"), L("accepted, not bought:", "只是已受理，"), L("the client polls", "客户端继续轮询"), "sync"),
    ]
    for x, (t, a, b, kind) in zip(xs, top):
        c.box(x, 480, 296, 82, t, [a, b], kind=kind, tsize=14.5, lsize=12.2)
    c.arrow([(338, 521), (352, 521)], "sync", sw=1.8)
    c.arrow([(648, 521), (662, 521)], "sync", sw=1.8)
    c.arrow([(500, 562), (500, 583), (146, 583), (146, 604)], "durable", dashed=True)
    c.label(514, 587, L("send fails or the API crashes", "发送失败或 API 崩溃"), size=12, fill=STYLE["durable"]["text"], anchor="start", bg="#eef6f8")
    rec = [
        (42, 208, L("Client retries", "客户端重试"), L("same idempotency key", "用同一个幂等键"), "neutral"),
        (270, 208, L("Script says DUP", "脚本返回 DUP"), L("no second deduction", "不会重复扣名额"), "async"),
        (498, 220, L("No final result?", "还没有最终结果？"), L("produce again", "再发一次 Kafka"), "async"),
        (738, 220, L("Worker step 2", "Worker 第 2 步"), L("drops any duplicate", "过滤重复消息"), "store"),
    ]
    for i, (x, w, t, s, kind) in enumerate(rec):
        c.box(x, 604, w, 62, t, [s], kind=kind, tsize=14, lsize=12.2)
        if i:
            px = rec[i - 1][0] + rec[i - 1][1]
            c.arrow([(px, 635), (x, 635)], "sync", sw=1.8)
    c.text(42, 698, L("Treating DUP as success would lose the message for good and leave the user on “processing”.",
                      "如果把 DUP 当成功直接返回，消息就永远丢了，用户会一直看到“处理中”。"),
           size=12.4, fill=STYLE["durable"]["text"], weight=700, maxw=910)

    # Panel C
    c.zone(24, 740, 596, 326, L("Return script · driven by order-events", "归还脚本 · 由 order-events 驱动"), kind="async", size=14)
    cols = [42, 306, 476]
    for x, s in zip(cols, (L("Event", "事件"), "give_back", L("gate", "gate"))):
        c.text(x, 790, s, size=12.8, weight=700, fill=MUTED)
    c.line(42, 799, 602, 799)
    rows = [
        (L("StockReleased (expired)", "StockReleased（过期）"), "1", L("+ qty", "+ qty"), "ok"),
        (L("Rejected: LIMIT_REACHED", "拒绝：LIMIT_REACHED"), "1", L("+ qty", "+ qty"), "ok"),
        (L("Rejected: PAUSED", "拒绝：PAUSED"), "1", L("+ qty", "+ qty"), "ok"),
        (L("Rejected: SOLD_OUT", "拒绝：SOLD_OUT"), "0", L("unchanged", "不变"), "durable"),
    ]
    for i, (e, g, r, kind) in enumerate(rows):
        y = 824 + i * 28
        c.text(cols[0], y, e, size=13, fill=INK, maxw=256)
        c.text(cols[1] + 28, y, g, size=13.5, weight=700, mono=True, fill=STYLE[kind]["text"])
        c.text(cols[2], y, r, size=13, weight=700, fill=STYLE[kind]["text"], maxw=130)
    c.box(42, 930, 560, 118, L("seen becomes 'R', never deleted", "seen 改为 'R'，绝不删除"),
          [L("A repeated event finds 'R' and returns 0.", "重复事件看到 'R'，直接返回 0。"),
           L("An old key still gets DUP, so an expired order cannot take", "旧幂等键仍得到 DUP，过期订单不会再占"),
           L("another slot and leak it.", "一个名额并造成泄漏。")],
          kind="neutral", tsize=14, lsize=12.4, align="start")

    c.zone(640, 740, 336, 326, L("Calibration job", "校准任务"), kind="ok", size=14)
    c.box(658, 778, 300, 62, L("Consumer lag = 0, twice", "consumer lag 连续两次为 0"), [L("the queue is drained", "队列已经清空")], kind="neutral", tsize=14, lsize=12.2)
    c.arrow([(808, 840), (808, 862)], "ok", dashed=False)
    c.box(658, 862, 300, 62, "gate ≠ available ?", [L("compare with PostgreSQL", "与 PostgreSQL 比较")], kind="neutral", tsize=14, lsize=12.2)
    c.arrow([(808, 924), (808, 946)], "ok", dashed=False)
    c.box(658, 946, 300, 50, "SET gate = available", kind="ok", mono_title=True, tsize=13.4)
    c.text(658, 1022, L("May admit a few extra requests;", "可能多放几个请求，"), size=12.2, fill=MUTED, maxw=300)
    c.text(658, 1042, L("the database rejects them.", "数据库会拦住。"), size=12.2, fill=MUTED, maxw=300)
    return c


# --------------------------------------------------------------------------
# Figure 4. State machines and the minute-10 race
# --------------------------------------------------------------------------
def payment_race(lang):
    L = pick(lang)
    c = Canvas(1000, 1040,
               L("Order and payment state machines and the minute-10 race", "订单与支付状态机，以及第 10 分钟的竞态"),
               L("Orders move from PENDING_PAYMENT to PAID or EXPIRED, and from PAID to CANCELED if capture fails for "
                 "good. Payments move from INITIATED to capture, void, or refund. Two timelines show that whichever "
                 "transaction locks the order row first wins: payment is captured, or the late authorization is voided. "
                 "Locks are always taken in the order orders, inventory, user_quota.",
                 "订单从 PENDING_PAYMENT 变为 PAID 或 EXPIRED，扣款最终失败时从 PAID 变为 CANCELED。支付从 INITIATED 走向扣款、"
                 "取消授权或退款。两条时间线说明谁先锁住订单行谁赢：要么支付被扣款，要么迟到的授权被取消。加锁顺序固定为 "
                 "orders、inventory、user_quota。"),
               lang)
    c.header(L("Payment and expiry: one row, one winner", "支付与过期：同一行，只有一个赢家"),
             L("Both transactions require status = 'PENDING_PAYMENT'", "两个事务都要求 status = 'PENDING_PAYMENT'"))

    # Orders state machine
    c.zone(24, 88, 380, 370, L("orders", "orders 状态机"), kind="store", size=14)
    c.box(44, 126, 120, 40, L("(new)", "（新请求）"), kind="muted", tsize=13.5)
    c.box(236, 126, 150, 40, "REJECTED", kind="durable", mono_title=True, tsize=13)
    c.arrow([(164, 146), (236, 146)], "durable", dashed=False)
    c.arrow([(104, 166), (104, 214)], "store", dashed=False)
    c.label(116, 194, L("accepted in the batch", "批量事务接受"), size=12, anchor="start", bg="#f1f4fa")
    c.box(44, 214, 190, 46, "PENDING_PAYMENT", kind="async", mono_title=True, tsize=13)
    c.box(272, 214, 114, 46, "EXPIRED", kind="durable", mono_title=True, tsize=13)
    c.arrow([(234, 237), (272, 237)], "durable", dashed=False)
    c.text(386, 280, L("timeout: stock released", "超时：释放库存"), size=12, fill=MUTED, anchor="end")
    c.arrow([(104, 260), (104, 326)], "ok", dashed=False)
    c.label(116, 310, L("authorized in time", "及时完成授权"), size=12, anchor="start", bg="#f1f4fa")
    c.box(44, 326, 120, 46, "PAID", kind="ok", mono_title=True, tsize=13)
    c.box(250, 326, 136, 46, "CANCELED", kind="durable", mono_title=True, tsize=13)
    c.arrow([(164, 349), (250, 349)], "durable", dashed=False)
    c.text(386, 394, L("capture failed for good", "扣款最终失败"), size=12, fill=MUTED, anchor="end")
    c.text(44, 432, L("orders_expiry indexes only PENDING_PAYMENT", "orders_expiry 只索引 PENDING_PAYMENT"), size=12, fill=STYLE["store"]["text"], maxw=344)

    # Payments state machine
    c.zone(24, 478, 380, 290, L("payments", "payments 状态机"), kind="violet", size=14)
    c.box(44, 516, 130, 42, "INITIATED", kind="neutral", mono_title=True, tsize=13)
    py = [(576, "CAPTURE_PENDING", "CAPTURED", "ok"), (634, "VOID_PENDING", "VOIDED", "async"), (692, "REFUND_PENDING", "REFUNDED", "durable")]
    c.line(66, 558, 66, 713, color=STYLE["violet"]["stroke"], sw=2)
    for y, a, b, kind in py:
        c.arrow([(66, y + 21), (90, y + 21)], "violet", dashed=False)
        c.box(90, y, 168, 42, a, kind=kind, mono_title=True, tsize=12.6)
        c.arrow([(258, y + 21), (286, y + 21)], kind, dashed=False)
        c.box(286, y, 102, 42, b, kind=kind, mono_title=True, tsize=12.6)
    c.text(192, 533, L("authorize only:", "只授权："), size=12, fill=MUTED)
    c.text(192, 550, L("funds held, not taken", "冻结资金，不扣款"), size=12, fill=MUTED)
    c.text(44, 756, L("Refund: only when the PSP cannot separate capture", "退款：仅用于 PSP 不支持两段式时"), size=11.6, fill=MUTED, maxw=350)

    # Race A
    def race(y0, title, kind, left, right, outcome, outcome_kind):
        c.zone(424, y0, 552, 330, title, kind=kind, size=14)
        xl, xr = 584, 838
        c.text(xl, y0 + 52, L("Payment transaction", "支付事务"), size=13, weight=700, anchor="middle", fill=STYLE["sync"]["text"])
        c.text(xr, y0 + 52, L("Expiry transaction", "过期事务"), size=13, weight=700, anchor="middle", fill=STYLE["async"]["text"])
        c.line(448, y0 + 62, 448, y0 + 264, color="#9aa7b8", sw=1.6)
        for i in range(4):
            yy = y0 + 86 + i * 50
            dot(c, 448, yy, "neutral", 5)
            c.text(436, yy + 4, "", size=11)
            c.text(458, yy - 8, f"T{i + 1}", size=11.5, weight=700, fill=MUTED)
        for i, (s, k) in left:
            c.box(490, y0 + 66 + i * 50, 200, 42, "", s, kind=k, lsize=11.8)
        for i, (s, k) in right:
            c.box(738, y0 + 66 + i * 50, 220, 42, "", s, kind=k, lsize=11.8)
        c.box(442, y0 + 274, 516, 42, outcome, kind=outcome_kind, tsize=13.4)

    race(88, L("Case A · payment locks the row first", "情形 A · 支付先锁住该行"), "sync",
         [(0, ([L("UPDATE … locks the row", "UPDATE … 锁住该行")], "sync")),
          (2, ([L("COMMIT: status = PAID", "COMMIT：status = PAID")], "ok"))],
         [(1, ([L("SKIP LOCKED: row skipped", "SKIP LOCKED：跳过该行")], "async")),
          (3, ([L("next scan: not in the index", "下轮扫描：已不在索引里")], "muted"))],
         L("Payment won: CAPTURE_PENDING, then capture", "支付赢：CAPTURE_PENDING，随后扣款"), "ok")
    race(438, L("Case B · expiry locks the row first", "情形 B · 过期先锁住该行"), "async",
         [(1, ([L("UPDATE … waits for lock", "UPDATE … 等待行锁")], "muted")),
          (3, ([L("WHERE re-checked: 0 rows", "重新检查 WHERE：0 行")], "durable"))],
         [(0, ([L("SELECT … locks the row", "SELECT … 锁住该行")], "async")),
          (2, ([L("COMMIT: status = EXPIRED", "COMMIT：status = EXPIRED")], "durable"))],
         L("Expiry won: VOID_PENDING, the user is not charged", "过期赢：VOID_PENDING，用户没有被扣款"), "durable")

    # Grace period strip
    c.text(32, 806, L("Around minute 10", "第 10 分钟前后"), size=14.5, weight=700, fill=INK)
    ax = 832
    c.line(60, ax + 24, 950, ax + 24, color="#7a8799", sw=2)
    st = STYLE
    for x1, x2, s, kind in [(60, 470, L("new payments allowed", "可以发起新支付"), "ok"),
                            (470, 720, L("60 s grace: late webhooks can win", "60 秒宽限：迟到 webhook 仍可赢"), "async"),
                            (720, 950, L("Expiry Worker may release", "Expiry Worker 可释放"), "durable")]:
        c.body.append(f'<rect x="{x1}" y="{ax}" width="{x2 - x1}" height="34" fill="{st[kind]["fill"]}" stroke="{st[kind]["stroke"]}" stroke-width="1.4"/>')
        c.text((x1 + x2) / 2, ax + 22, s, size=12.2, weight=700, fill=st[kind]["text"], anchor="middle", maxw=x2 - x1 - 8)
    for x, s in [(60, L("order written", "订单写库")), (470, "expires_at"), (720, "expires_at + 60 s")]:
        c.line(x, ax - 4, x, ax + 42, color=INK, sw=1.6)
        c.text(x, ax + 56, s, size=12, fill=MUTED, anchor="start" if x == 60 else "middle", mono=x != 60)

    # Lock order
    c.zone(24, 916, 952, 100, L("Fixed lock order, so transactions cannot form a cycle", "加锁顺序固定，事务之间不会成环"), kind="muted", size=14)
    for i, (t, x) in enumerate([("orders", 44), ("inventory", 254), ("user_quota", 464)]):
        c.box(x, 957, 170, 44, t, kind="store", mono_title=True, tsize=13.4)
        c.badge(x + 12, 957, str(i + 1), kind="store")
        if i < 2:
            c.arrow([(x + 170, 979), (x + 210, 979)], "store", dashed=False)
    c.text(662, 975, L("Order Worker inserts new orders that", "Order Worker 插入的新订单在提交前"), size=12, fill=MUTED, maxw=306)
    c.text(662, 994, L("nobody else can see before commit", "对其他事务不可见，不会成环"), size=12, fill=MUTED, maxw=306)
    return c


# --------------------------------------------------------------------------
# Figure 5. Waiting room
# --------------------------------------------------------------------------
def waiting_room(lang):
    L = pick(lang)
    c = Canvas(1000, 1000,
               L("Stateless fair waiting room and the commit-reveal admission loop", "无状态公平 waiting room 与 commit-reveal 准入循环"),
               L("Thirty minutes before the sale, signed tickets are issued and the hash of the seed is published. At "
                 "opening the seed is revealed and everyone computes the same rank. A threshold rises from 0 and admits "
                 "lower ranks first; late arrivals rank above 1. A controller reads gate slots, Kafka lag, and database "
                 "stock every second and updates the CDN admission file.",
                 "开售前 30 分钟发放签名 ticket，并公布 seed 的哈希。开售时公布 seed，所有人算出相同的名次。threshold 从 0 上升，"
                 "名次小的先放行；迟到者名次大于 1。控制器每秒读取闸门剩余、Kafka lag 和数据库库存，更新 CDN 上的准入文件。"),
               lang)
    c.header(L("A fair queue that nobody has to store", "一个不需要存储的公平队列"),
             L("rank is a pure function of the seed and user_id", "名次是 seed 和 user_id 的纯函数"))

    # Timeline
    section(c, 32, 104, L("Commit, then reveal", "先承诺，后公开（commit-reveal）"))
    c.arrow([(40, 136), (966, 136)], "neutral", dashed=False)
    phases = [
        (40, 300, L("T − 30 min", "开售前 30 分钟"), L("Collect tickets", "领取 ticket"),
         [L("signed, not stored", "只签名，不存储"), L("publish hash(seed)", "公布 hash(seed)"), L("risk checks, CAPTCHA", "风控检查、CAPTCHA")], "muted"),
        (356, 292, L("T = 0", "开售时刻 T = 0"), L("Reveal the seed", "公布 seed"),
         [L("anyone can verify it against", "任何人都能用之前公布的"), L("the published hash", "哈希验证"), L("late tickets join behind", "之后领票的人排在后面")], "violet"),
        (664, 296, L("T + 1 s, 2 s, …", "T + 1 秒、2 秒……"), L("Raise the threshold", "逐秒提高 threshold"),
         [L("admitted ÷ pool_size per second", "每秒增加 放行人数 ÷ pool_size"), L("10K ÷ 2.5M = 0.004", "1 万 ÷ 250 万 = 0.004"), L("on the hottest SKU", "（最热 SKU）")], "ok"),
    ]
    for x, w, when, t, lines, kind in phases:
        dot(c, x + 20, 136, kind if kind != "muted" else "neutral", 7)
        c.text(x + 34, 126, when, size=12.5, weight=700, fill=MUTED)
        c.box(x, 156, w, 104, t, lines, kind=kind, lsize=12.4)

    # Rank formula and number line
    c.zone(24, 284, 952, 290, L("Client and Gateway compute the same rank independently", "客户端与 Gateway 各自独立算出相同的名次"), kind="violet", size=14)
    c.box(44, 320, 440, 62, L("Ticket issued before the start", "开售前领票"), ["rank = hash(seed, user_id) / 2^64"], kind="violet", mono_lines=True, tsize=13.6, lsize=12.6)
    c.box(516, 320, 440, 62, L("Ticket issued after the start", "开售后领票"), ["rank = 1 + seconds_after_start / 3600"], kind="muted", mono_lines=True, tsize=13.6, lsize=12.6)
    x0, x1, xe, y = 70, 690, 930, 462
    xt = 256
    f = STYLE
    c.body.append(f'<rect x="{x0}" y="{y - 17}" width="{xt - x0}" height="34" fill="{f["ok"]["fill"]}" stroke="{f["ok"]["stroke"]}" stroke-width="1.4"/>')
    c.body.append(f'<rect x="{xt}" y="{y - 17}" width="{x1 - xt}" height="34" fill="{f["violet"]["fill"]}" stroke="{f["violet"]["stroke"]}" stroke-width="1.4"/>')
    c.body.append(f'<rect x="{x1}" y="{y - 17}" width="{xe - x1}" height="34" fill="{f["muted"]["fill"]}" stroke="{f["muted"]["stroke"]}" stroke-width="1.4"/>')
    c.text((x0 + xt) / 2, y + 5, L("admitted", "已放行"), size=13, weight=700, anchor="middle", fill=f["ok"]["text"])
    c.text((xt + x1) / 2, y + 5, L("waiting, in random order", "等待中，随机顺序"), size=13, weight=700, anchor="middle", fill=f["violet"]["text"])
    c.text((x1 + xe) / 2, y + 5, L("late arrivals", "迟到者"), size=13, weight=700, anchor="middle", fill=f["muted"]["text"])
    c.line(xt, y - 36, xt, y + 26, color=f["durable"]["stroke"], sw=2.6)
    c.arrow([(xt, y - 32), (xt + 58, y - 32)], "durable", dashed=False)
    c.text(xt + 68, y - 27, L("threshold rises every second", "threshold 每秒上升"), size=12.6, weight=700, fill=f["durable"]["text"])
    for x, s in [(x0, "0"), (x1, "1")]:
        c.text(x, y + 38, s, size=13, weight=700, mono=True, anchor="middle", fill=INK)
    c.text(xe, y + 38, "rank →", size=12.5, mono=True, anchor="end", fill=MUTED)
    c.text(44, 532, L("Admitted when rank < threshold. More clicks, more devices, or a faster network change nothing.",
                      "rank < threshold 即放行。多点几次、多开设备、网速更快，都不会改变名次。"), size=12.6, weight=700, fill=INK, maxw=912)
    c.text(44, 554, L("The rank is tied to user_id, not to the ticket, so collecting extra tickets does not help either.",
                      "名次绑定 user_id 而不是 ticket，重复领票同样没有好处。"), size=12.4, fill=MUTED, maxw=912)

    # Control loop
    section(c, 32, 606, L("The admission loop, once per second", "准入控制循环，每秒一次"))
    sig = [
        (L("Redis gate", "Redis 闸门"), L("slots left", "剩余名额"), "violet"),
        ("Kafka lag", L("over 2 s: stop admitting", "超过 2 秒：停止放行"), "async"),
        (L("DB available", "数据库 available"), L("0: change the state", "归零：切换 state"), "store"),
    ]
    for i, (t, s, kind) in enumerate(sig):
        yy = 624 + i * 74
        c.box(24, yy, 226, 60, t, [s], kind=kind, tsize=14, lsize=12.2)
        c.arrow([(250, yy + 30), (276, yy + 30), (276, 728), (302, 728)], "async", head=i == 1)
    c.box(302, 672, 220, 112, L("Admission Controller", "Admission Controller"),
          [L("one leader, standbys", "一主多备"), L("threshold kept in the DB", "threshold 存数据库"), L("dies: threshold freezes", "宕机：threshold 不再增加")], kind="sync", tsize=14.2, lsize=12.2)
    c.arrow([(522, 728), (560, 728)], "sync")
    c.rect(560, 640, 416, 176, "muted")
    c.text(768, 670, L("CDN admission file · TTL 1 s", "CDN 准入文件 · TTL 1 秒"), size=14.2, weight=700,
           fill=STYLE["muted"]["text"], anchor="middle", maxw=396)
    for i, line in enumerate(["{", '"seed": "...",', '"threshold": 0.0042,', '"state": "OPEN",',
                              '"next_poll_ms": 3000', "}"]):
        c.text(640 if line in "{}" else 662, 696 + i * 20, line, size=12.8, mono=True, maxw=300)
    c.arrow([(660, 816), (660, 860)], "sync")
    c.label(672, 844, L("poll", "轮询"), size=12, anchor="start", fill=STYLE["sync"]["text"])
    c.arrow([(890, 816), (890, 860)], "sync")
    c.label(878, 844, L("pull", "拉取"), size=12, anchor="end", fill=STYLE["sync"]["text"])
    c.box(520, 860, 214, 70, L("Client", "客户端"), [L("rank < threshold:", "rank < threshold 时"), L("submits automatically", "自动提交抢购")], kind="neutral", tsize=14, lsize=12.2)
    c.arrow([(734, 895), (770, 895)], "sync")
    c.box(770, 860, 206, 70, "Gateway", [L("checks rank again;", "再验一次名次；"), L("NOT_ADMITTED: retry", "NOT_ADMITTED 可重试")], kind="sync", tsize=14, lsize=12.2)

    for i, (t, s, kind) in enumerate([
        ("AVAILABLE", "available > 0", "ok"),
        ("HELD_OUT", L("all reserved, some unpaid", "全被占，有人未付款"), "async"),
        ("SOLD_OUT", L("sold = total", "sold = total"), "durable")]):
        yy = 860 + i * 38
        c.box(24, yy, 130, 30, t, kind=kind, mono_title=True, tsize=12.4, rx=7)
        c.text(168, yy + 20, s, size=12.6, fill=INK, maxw=330)
    c.text(520, 964, L("The Gateway copy can be 1 s older, so NOT_ADMITTED is retryable.", "Gateway 可能比客户端旧 1 秒，所以 NOT_ADMITTED 必须可重试。"), size=12.2, fill=MUTED, maxw=456)
    return c


FIGURES = {
    "traffic-funnel": traffic_funnel,
    "architecture": architecture,
    "redis-gate": redis_gate,
    "payment-race": payment_race,
    "waiting-room": waiting_room,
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
