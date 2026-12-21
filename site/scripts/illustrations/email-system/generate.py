"""Render the bilingual figures for the Email System design article.

Usage (from site/):  python3 scripts/illustrations/email-system/generate.py

Writes <name>-en.svg and <name>-zh.svg to public/images/system-design/email-system/.
Each figure is drawn once from a shared layout with English or Chinese labels,
so both language versions keep identical structure. Requires Pillow (for text
measurement) and runs on macOS, where the Arial and Menlo metrics are found.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("FONT_SCALE", "1.08")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from svgkit import SITE, STYLE, MUTED, INK, Canvas  # noqa: E402

OUT = SITE / "public/images/system-design/email-system"


def legend_row(c, y, items, xs):
    for (kind, dashed, s), x in zip(items, xs):
        c.arrow([(x, y), (x + 34, y)], kind=kind, dashed=dashed, sw=2)
        c.text(x + 44, y + 4.5, s, size=12.5, fill=MUTED)


# --------------------------------------------------------------------------
# Figure 1. High-level architecture
# --------------------------------------------------------------------------
def architecture(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 876,
               L("Email system high-level architecture", "邮件系统高层架构"),
               L("Synchronous user path on the left, Kafka-driven asynchronous workers in the middle, "
                 "and the inbound SMTP durability boundary on the right, over a storage layer whose "
                 "Mailbox DB is the single source of truth.",
                 "左侧为同步用户路径，中间为 Kafka 驱动的异步 Worker，右侧为入站 SMTP 持久化边界，"
                 "底部存储层中 Mailbox DB 是唯一事实来源。"),
               lang)
    c.header(L("High-level architecture", "高层架构"),
             L("Sync user path · async Kafka workers · inbound durability boundary",
               "同步用户路径 · Kafka 异步 Worker · 入站持久化边界"))

    # Band 1
    c.box(30, 96, 240, 64, L("Web / mobile clients", "Web / 移动客户端"), [L("HTTPS · WebSocket", "HTTPS · WebSocket")])
    c.box(480, 96, 490, 64, L("External MTAs (internet)", "外部 MTA（互联网）"),
          [L("SMTP peers retry a 4xx for days", "对端收到 4xx 会持续重试数天")])
    # Band 2
    c.box(30, 196, 240, 56, "API Gateway", [L("TLS · auth · rate limits", "TLS · 鉴权 · 限流")], kind="sync")
    c.box(30, 284, 240, 92, "Mail API",
          [L("mailbox transactions", "邮箱读写事务"), L("send: persist, then 202", "发送：先落库，再回 202"),
           L("search orchestration", "搜索查询编排")], kind="sync")
    c.box(310, 196, 150, 56, "Push Gateway", [L("WebSocket hints", "WebSocket 提示")], kind="async")
    c.box(310, 284, 150, 92, "Push Fanout", [L("coalesce ≤ 1 / s", "合并 ≤ 1 次/秒"), "APNs / FCM"], kind="async")
    c.box(480, 196, 150, 180, "SMTP Outbound", tsize=14, lines=
          [L("MX lookup", "MX 查询"), L("per-domain pools", "按域名连接池"), L("token bucket", "全局令牌桶"),
           L("retry ≤ 5 days", "重试最长 5 天"), L("bounce (DSN)", "退信（DSN）")], kind="async")
    # SMTP Inbound with its durability boundary
    c.rect(650, 196, 320, 180, "neutral")
    c.text(810, 220, L("SMTP Inbound (MX)", "SMTP Inbound（MX）"), size=15.5, weight=700, anchor="middle", maxw=296)
    c.text(810, 242, L("IP reputation · SPF / DKIM / DMARC", "IP 信誉 · SPF / DKIM / DMARC"), size=12.8,
           anchor="middle", maxw=296)
    c.text(810, 261, L("RCPT TO checked against the directory", "RCPT TO 阶段查地址目录"), size=12.8,
           anchor="middle", maxw=296)
    c.box(664, 272, 292, 94, L("Durability boundary", "持久化边界"),
          [L("① raw MIME → spool/{ingest_id}", "① 原始 MIME → spool/{ingest_id}"),
           L("② inbound event, Kafka acks=all", "② inbound 事件，Kafka acks=all"),
           L("then 250 OK · any failure → 451", "之后才回 250 OK · 任一失败回 451")],
          kind="durable", tsize=14, lsize=12.3)

    c.arrow([(150, 160), (150, 196)], "sync")
    c.label(186, 183, "HTTPS", size=12, fill=STYLE["sync"]["text"])
    c.arrow([(150, 252), (150, 284)], "sync")
    c.arrow([(895, 160), (895, 196)], "sync")
    c.label(928, 183, "SMTP", size=12, fill=STYLE["sync"]["text"])
    c.arrow([(555, 196), (555, 160)], "async")
    c.label(588, 183, "SMTP", size=12, fill=STYLE["async"]["text"])
    c.arrow([(385, 284), (385, 252)], "async")
    c.arrow([(310, 224), (290, 224), (290, 128), (270, 128)], "async")

    # Band 3: Kafka
    c.box(166, 416, 118, 50, "Kafka", [L("~1 KB refs only", "只传 ~1 KB 引用")], kind="muted", tsize=14,
          lsize=11.5, rx=8, title_fill=STYLE["async"]["text"])
    chips = [(310, "mailbox-events", L("CDC · key user_id", "CDC · key=user_id")),
             (480, "outbound-smtp", L("key domain · retry", "key=域名 · 重试")),
             (650, "delivery", L("one per recipient", "每个收件人一条")),
             (820, "inbound", L("one per message", "每封唯一邮件一条"))]
    for x, name, sub in chips:
        c.box(x, 416, 150, 50, name, [sub], kind="async", tsize=13.5, lsize=11.5, mono_title=True, rx=8)
    c.arrow([(385, 416), (385, 376)], "async")
    c.arrow([(555, 416), (555, 376)], "async")
    c.arrow([(895, 376), (895, 416)], "durable", dashed=False)

    # Band 4: workers
    c.box(310, 516, 150, 92, "Indexer", [L("version = modseq", "version = modseq"),
                                         L("skips read flags", "不索引已读/星标")], kind="async")
    c.box(480, 516, 150, 92, "Send Scheduler", tsize=14.5, lines=[L("CAS claim · lease", "CAS 抢占 · 租约"),
                                                L("MIME · DKIM sign", "生成 MIME · DKIM")], kind="async")
    c.box(650, 516, 150, 92, "Mailbox Writer", [L("1 txn per recipient", "每收件人一个事务"),
                                                L("dedupe_key", "dedupe_key 去重")], kind="async")
    c.rect(820, 516, 150, 92, "async")
    c.text(895, 540, "Parser", size=15.5, weight=700, anchor="middle", fill=STYLE["async"]["text"])
    c.text(895, 559, L("MIME · fan-out", "MIME 解析 · 扇出"), size=12.8, anchor="middle", maxw=126)
    c.box(832, 568, 126, 32, L("Anti-spam / AV", "反垃圾 / 反病毒"), [], kind="violet", tsize=12.8, rx=7)

    c.arrow([(385, 466), (385, 516)], "async")
    c.arrow([(555, 516), (555, 466)], "async")
    c.arrow([(615, 516), (615, 491), (680, 491), (680, 466)], "async")
    c.arrow([(725, 466), (725, 516)], "async")
    c.arrow([(835, 516), (835, 491), (770, 491), (770, 466)], "async")
    c.arrow([(895, 466), (895, 516)], "async")

    # Band 5: storage
    c.zone(24, 640, 952, 196, L("Storage", "存储层"), kind="store")
    c.box(36, 674, 110, 66, "Redis", [L("cache · mseq", "缓存 · mseq")], kind="store")
    c.box(170, 674, 110, 66, L("Directory", "全局目录"), [L("addr → shard", "地址 → 分片")], kind="store")
    c.box(310, 674, 150, 66, "Search", ["ES / OpenSearch", "routing = user_id"], kind="store")
    c.box(820, 674, 150, 150, "Blob Store",
          [L("spool/ (7 days)", "spool/（保留 7 天）"), "body/{sha256}", "att/{sha256}",
           L("erasure coded", "纠删码")], kind="store")
    c.box(36, 756, 764, 68, L("Mailbox DB · SQL sharded by user_id · the source of truth",
                              "Mailbox DB · 按 user_id 分片的 SQL · 唯一事实来源"),
          [L("MySQL + MyRocks · Vitess · single-user local transactions · one modseq per mailbox",
             "MySQL + MyRocks · Vitess · 单用户本地事务 · 每个邮箱一个 modseq")], kind="store")

    c.arrow([(158, 376), (158, 756)], "sync")
    c.label(214, 520, L("sync read / write", "同步读写"), size=12, fill=STYLE["sync"]["text"])
    c.arrow([(290, 756), (290, 441), (310, 441)], "async")
    c.label(232, 600, L("CDC (binlog)", "CDC（binlog）"), size=12, fill=STYLE["async"]["text"])
    c.arrow([(385, 608), (385, 674)], "async")
    c.arrow([(555, 756), (555, 608)], "async")
    c.label(555, 712, L("scan due sends", "扫描到期发送"), size=12, fill=STYLE["async"]["text"])
    c.arrow([(725, 608), (725, 756)], "async")
    c.label(725, 712, L("1 txn / recipient", "单用户事务写入"), size=12, fill=STYLE["async"]["text"])
    c.arrow([(895, 608), (895, 674)], "async")
    c.arrow([(970, 330), (986, 330), (986, 748), (970, 748)], "durable", dashed=False)

    legend_row(c, 858, [("sync", False, L("Synchronous main path", "同步主链路")),
                        ("async", True, L("Asynchronous, Kafka-driven", "异步，由 Kafka 驱动")),
                        ("durable", False, L("Before 250 OK (durability boundary)", "回 250 OK 之前（持久化边界）"))],
               [40, 320, 620])
    return c


# --------------------------------------------------------------------------
# Figure 2. Mailbox shard transaction, blob dedupe, modseq cache validation
# --------------------------------------------------------------------------
def mailbox_storage(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 900,
               L("Mailbox shard transaction, blob deduplication, and modseq cache validation",
                 "Mailbox 分片事务、Blob 去重与 modseq 缓存校验"),
               L("A directory maps the user to one shard where one local transaction advances modseq and "
                 "updates messages, labels, counters, and the change log. Attachments are stored once by "
                 "SHA-256 and reclaimed through blob_refs after a seven-day grace period. Redis entries are "
                 "served only when their modseq is current.",
                 "目录把用户映射到一个分片，单个本地事务推进 modseq 并更新邮件、标签、计数和变更日志。"
                 "附件按 SHA-256 只存一份，通过 blob_refs 在 7 天宽限期后回收。Redis 缓存只有在 modseq "
                 "最新时才被使用。"),
               lang)
    c.header(L("Mailbox storage: one shard, one transaction, one modseq",
               "邮箱存储：一个分片、一个事务、一个 modseq"),
             L("Per-user SQL shard · content-addressed blobs · modseq-validated cache",
               "按用户分片的 SQL · 内容寻址 Blob · 用 modseq 校验缓存"))

    # Panel A
    c.zone(24, 90, 520, 516, L("① One user, one shard, one local transaction", "① 一个用户、一个分片、一个本地事务"),
           kind="store", size=14.5)
    c.box(44, 126, 200, 52, L("Mailbox write", "邮箱写请求"), ["user_id = 12345"], kind="sync", lsize=12.3)
    c.box(310, 126, 214, 52, "user_directory", [L("12345 → shard 0421", "12345 → 分片 0421")], kind="store",
          mono_title=True, tsize=14, lsize=12.3)
    c.arrow([(244, 152), (310, 152)], "sync")
    c.rect(44, 204, 480, 388, "neutral")
    c.text(60, 228, L("Shard 0421 · MySQL + MyRocks (Vitess)", "分片 0421 · MySQL + MyRocks（Vitess）"),
           size=14.5, weight=700, fill=STYLE["store"]["text"], maxw=448)
    c.arrow([(417, 178), (417, 204)], "sync")
    c.text(60, 254, "BEGIN;", size=13, mono=True, fill=MUTED)
    rows = [
        ("mailboxes", L("modseq 88123 → 88124 · always locked first", "modseq 88123 → 88124 · 永远第一个加锁")),
        ("messages", L("one row per recipient · is_read · body_blob_key", "每收件人一行 · is_read · body_blob_key")),
        ("message_labels", L("(label_id, internal_date, message_id, is_read)", "(label_id, internal_date, message_id, is_read)")),
        ("labels", L("total_count / unread_count in the same txn", "total_count / unread_count 同一事务维护")),
        ("mailbox_changes", L("(user_id, modseq 88124) · outbox for CDC", "(user_id, modseq 88124) · CDC 的 outbox")),
    ]
    for i, (name, desc) in enumerate(rows):
        y = 266 + i * 56
        kind = "durable" if i == 0 else ("async" if i == 4 else "store")
        c.rect(60, y, 448, 48, kind, rx=8)
        c.badge(82, y + 24, str(i + 1), kind=kind)
        c.text(104, y + 20, name, size=13.5, weight=700, mono=True, fill=STYLE[kind]["text"], maxw=396)
        c.text(104, y + 38, desc, size=12.3, fill=INK, maxw=396)
    c.text(60, 562, "COMMIT;", size=13, mono=True, fill=MUTED)
    c.text(140, 562, L("no cross-shard transaction, ever", "永远不需要跨分片事务"), size=12.5,
           fill=STYLE["store"]["text"], weight=700, maxw=370)
    c.text(60, 583, L("Directory sharding moves one user at a time.", "目录式分片可以按用户逐个迁移。"),
           size=12.3, fill=MUTED, maxw=448)

    # Panel B
    c.zone(564, 90, 412, 516, L("② Content-addressed blobs", "② 内容寻址的 Blob"), kind="store", size=14.5)
    c.text(580, 134, L("Stored once, reclaimed through a reference set", "只存一份，用引用集合回收"),
           size=12.5, fill=MUTED, maxw=380)
    users = [("Alice", "m1"), ("Bob", "m7"), ("Carol", "m3")]
    for i, (u, m) in enumerate(users):
        y = 150 + i * 56
        c.box(580, y, 150, 44, f"{u} · {m}", ["attachments_json"], kind="neutral", tsize=13, lsize=11.3,
              mono_lines=True)
        c.arrow([(730, y + 22), (764, y + 22), (764, 206), (790, 206)], "store", dashed=False, sw=1.6,
                head=(i == 1))
    c.box(790, 168, 170, 76, "att/9f1…", [L("SHA-256 key", "SHA-256 作为 key"), L("stored once · EC", "只存一份 · 纠删码")],
          kind="store", mono_title=True, tsize=14)
    # blob_refs table
    c.rect(580, 322, 380, 132, "neutral", rx=8)
    c.text(594, 344, "blob_refs", size=13.5, weight=700, mono=True, fill=STYLE["store"]["text"])
    c.text(688, 344, L("wide-column · partition = blob_hash", "宽列存储 · 分区键 blob_hash"), size=12,
           fill=MUTED, maxw=270)
    c.line(580, 354, 960, 354)
    for i, (u, m) in enumerate(users):
        y = 376 + i * 26
        c.text(596, y, "9f1…", size=12.5, mono=True, fill=INK)
        c.text(680, y, f"({u}, {m})", size=12.5, mono=True, fill=INK)
    c.text(810, 402, L("a set, not", "是集合，不是"), size=12, fill=STYLE["ok"]["text"], weight=700, maxw=140)
    c.text(810, 420, L("a counter:", "计数器："), size=12, fill=STYLE["ok"]["text"], weight=700, maxw=140)
    c.text(810, 438, L("idempotent", "插删都幂等"), size=12, fill=STYLE["ok"]["text"], weight=700, maxw=140)
    # reclamation
    steps = [L(["Purge writes", "REMOVED"], ["清除任务写", "REMOVED"]),
             L(["Reference set", "becomes empty"], ["引用集合", "变为空"]),
             L(["Delete after", "7-day grace"], ["7 天宽限期", "后才删除"])]
    for i, s in enumerate(steps):
        x = 580 + i * 130
        kind = "durable" if i == 2 else "muted"
        c.box(x, 486, 120, 58, "", s, kind=kind, lsize=11.8)
        if i < 2:
            c.arrow([(x + 120, 515), (x + 130, 515)], "store", dashed=False, sw=1.6)
    c.text(580, 572, L("The grace period closes the race with a new delivery", "宽限期用于消除“刚检查完无引用，"),
           size=12, fill=MUTED, maxw=380)
    c.text(580, 590, L("that starts referencing the same blob.", "又有新投递引用它”的竞态。"),
           size=12, fill=MUTED, maxw=380)

    # Panel C
    c.zone(24, 624, 952, 252, L("③ Read-your-writes: a cache entry counts only when its modseq is current",
                                "③ Read-your-writes：只有 modseq 最新的缓存才算命中"), kind="sync", size=14.5)
    c.box(44, 668, 186, 112, L("Client", "客户端"),
          [L("PATCH → modseq 88124", "PATCH → modseq 88124"), L("next read sends", "下一次读带上"),
           "min_modseq=88124"], kind="neutral", lsize=12.3)
    c.box(262, 668, 150, 112, "Mail API", [L("read mseq and", "读取 mseq 和"), L("the cache entry", "缓存条目")],
          kind="sync")
    c.rect(444, 668, 214, 112, "store")
    c.text(551, 692, "Redis", size=15, weight=700, anchor="middle", fill=STYLE["store"]["text"])
    c.text(460, 718, "mseq:12345 = 88124", size=12.5, mono=True, fill=INK, maxw=190)
    c.text(460, 742, "list:12345:1", size=12.5, mono=True, fill=INK, maxw=190)
    c.text(460, 762, L("  built at 88120", "  生成于 88120"), size=12.5, mono=True, fill=STYLE["durable"]["text"],
           maxw=190)
    c.rect(690, 668, 120, 112, "async", rx=10, dash="5 4")
    c.text(750, 698, L("cached ≥", "缓存 ≥"), size=13, weight=700, anchor="middle", fill=STYLE["async"]["text"])
    c.text(750, 720, "max(mseq,", size=12.5, mono=True, anchor="middle", fill=INK, maxw=108)
    c.text(750, 740, "min_modseq)", size=12.5, mono=True, anchor="middle", fill=INK, maxw=108)
    c.text(750, 764, L("?", "？"), size=14, weight=700, anchor="middle", fill=STYLE["async"]["text"])
    c.box(842, 664, 118, 50, L("yes: serve", "是：直接"), [L("from cache", "返回缓存")], kind="ok", tsize=13,
          lsize=12.3)
    c.box(842, 724, 118, 64, L("no: primary", "否：读主库"), [L("or caught-up", "或已追上的"), L("replica, refill", "副本并回填")],
          kind="durable", tsize=13, lsize=12)
    c.arrow([(230, 724), (262, 724)], "sync")
    c.arrow([(412, 724), (444, 724)], "sync")
    c.arrow([(658, 724), (690, 724)], "sync")
    c.arrow([(810, 712), (826, 712), (826, 689), (842, 689)], "ok", dashed=False)
    c.arrow([(810, 736), (826, 736), (826, 756), (842, 756)], "durable", dashed=False)
    c.text(44, 812, L("Writers raise mseq:{user_id} after commit with a Lua compare-and-set that only increases.",
                      "写入方提交后用 Lua 比较写入推进 mseq:{user_id}，只增不减。"), size=12.8, fill=INK, maxw=912)
    c.text(44, 836, L("No delete-then-refill race: a stale refill carries an old modseq and is never served.",
                      "没有“删缓存后被旧值回填”的竞态：旧值带着旧 modseq，永远不会被当作命中。"),
           size=12.8, fill=INK, maxw=912)
    c.text(44, 860, L("Example: the list cache at 88120 is older than 88124, so this read bypasses it.",
                      "示例：列表缓存生成于 88120，早于 88124，所以这次读取绕过缓存。"), size=12.8, fill=MUTED,
           maxw=912)
    return c


# --------------------------------------------------------------------------
# Figure 3. Inbound and outbound delivery flows
# --------------------------------------------------------------------------
def delivery_flows(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 1020,
               L("Outbound and inbound email delivery flows", "出站与入站邮件投递流程"),
               L("Outbound, one sender-shard transaction persists the Sent copy and send task before 202, "
                 "then the scheduler dispatches local recipients through the delivery topic and external "
                 "recipients through per-domain SMTP queues with retries and bounces. Inbound, SMTP Inbound "
                 "writes the spool and a Kafka event before 250 OK, returns 451 on any failure, and the "
                 "Parser and Mailbox Writer deliver idempotently with dedupe_key.",
                 "出站：发件人分片上的一个事务先持久化 Sent 副本和发送任务再回 202，随后调度器把站内收件人"
                 "交给 delivery topic、把外部收件人交给按域名划分的 SMTP 队列重试或退信。入站：SMTP Inbound "
                 "先写 spool 和 Kafka 事件再回 250 OK，任一失败回 451，Parser 与 Mailbox Writer 用 "
                 "dedupe_key 幂等投递。"),
               lang)
    c.header(L("Delivery flows: where each direction becomes durable", "投递流程：两个方向各自在哪里变得持久"),
             L("Outbound durable at the sender-shard commit (202) · inbound durable at spool + Kafka (250 OK)",
               "出站在发件人分片提交时持久（202）· 入站在 spool + Kafka 确认时持久（250 OK）"))

    # ---------------- outbound lane
    c.zone(24, 90, 952, 444, L("Outbound · send", "出站 · 发送"), kind="sync", size=14.5)
    c.box(44, 126, 150, 76, L("Client", "客户端"), ["POST :send", "Idempotency-Key"], kind="neutral", lsize=12.3)
    c.box(226, 126, 170, 76, "Mail API", [L("auth · ≤ 500 rcpts", "鉴权 · ≤ 500 收件人"),
                                          L("quota · rl:send", "配额 · rl:send 限速")], kind="sync")
    c.box(428, 118, 290, 92, L("Sender shard · one local txn", "发件人分片 · 一个本地事务"),
          [L("Sent copy + outbound_messages", "Sent 副本 + outbound_messages"),
           L("+ outbound_recipients", "+ outbound_recipients"),
           L("+ labels + mailbox_changes", "+ labels + mailbox_changes")], kind="durable", lsize=12.3)
    c.box(750, 118, 210, 92, L("Idempotency", "幂等"),
          [L("uk_idem (user_id, key)", "uk_idem (user_id, key)"), L("conflict → return the", "冲突 → 原样返回"),
           L("existing message_id", "已存在的 message_id")], kind="muted", lsize=12.3)
    c.arrow([(194, 164), (226, 164)], "sync")
    c.arrow([(396, 164), (428, 164)], "sync")
    c.arrow([(718, 164), (750, 164)], "muted", dashed=True, sw=1.5)
    c.arrow([(520, 210), (520, 226), (119, 226), (119, 202)], "sync")
    c.label(320, 230, L("202 · message_id · modseq · undo_until", "202 · message_id · modseq · undo_until"),
            size=12, fill=STYLE["sync"]["text"])

    c.box(428, 262, 290, 96, L("Send Scheduler / Dispatcher", "发送调度器 / Dispatcher"),
          [L("every ~200 ms: CAS SCHEDULED →", "每约 200 ms：CAS SCHEDULED →"),
           L("DISPATCHING, 60 s lease", "DISPATCHING，租约 60 秒"),
           L("MIME without Bcc · DKIM sign", "MIME 去掉 Bcc 头 · DKIM 签名")], kind="async", lsize=12.3)
    c.arrow([(573, 210), (573, 262)], "async")
    c.label(573, 244, L("send_at due", "send_at 到期"), size=12, fill=STYLE["async"]["text"])
    c.box(750, 254, 210, 50, L("Local recipients", "站内收件人"), [L("delivery → Mailbox Writer", "delivery → Mailbox Writer")],
          kind="async", tsize=13.5, lsize=12)
    c.box(750, 316, 210, 50, L("External recipients", "外部收件人"), [L("outbound-smtp, key = domain", "outbound-smtp，key = 域名")],
          kind="async", tsize=13.5, lsize=12)
    c.arrow([(718, 296), (734, 296), (734, 279), (750, 279)], "async")
    c.arrow([(718, 324), (734, 324), (734, 341), (750, 341)], "async")

    c.box(428, 394, 290, 96, L("SMTP Outbound Sender", "SMTP Outbound Sender"),
          [L("MX lookup · TLS · per-domain pools", "MX 查询 · TLS · 按域名连接池"),
           L("gmail.com split: domain + hash % K", "大域名拆分：域名 + hash % K"),
           L("global token bucket per domain", "按域名的全局令牌桶")], kind="async", lsize=12.3)
    c.arrow([(855, 366), (855, 442), (718, 442)], "async")

    outcomes = [
        ("ok", "2xx", L("DELIVERED · outbound_recipients", "DELIVERED · 写回 outbound_recipients")),
        ("async", L("4xx / greylist", "4xx / 灰名单"), L("DEFERRED · 1m → 10m → 1h → 6h, ≤ 5 days", "DEFERRED · 1m → 10m → 1h → 6h，最长 5 天")),
        ("durable", L("5xx, or 5 days", "5xx，或 5 天仍失败"), L("BOUNCED · DSN to the sender's Inbox", "BOUNCED · 退信 DSN 投到发件人 Inbox")),
    ]
    for i, (kind, head, desc) in enumerate(outcomes):
        y = 262 + i * 76
        c.box(44, y, 344, 64, head, [desc], kind=kind, tsize=13.5, lsize=12.2)
    c.arrow([(428, 442), (408, 442), (408, 294), (388, 294)], kind="ok", dashed=False, sw=1.6)
    c.arrow([(408, 370), (388, 370)], kind="async", dashed=False, sw=1.6)
    c.arrow([(408, 442), (408, 446), (388, 446)], kind="durable", dashed=False, sw=1.6)
    c.text(44, 516, L("External delivery is at-least-once: every retry reuses the same rfc_message_id so peers can deduplicate.",
                      "对外投递是 at-least-once：每次重试复用同一个 rfc_message_id，让对端按 Message-ID 去重。"),
           size=12.5, fill=MUTED, maxw=912)

    # ---------------- inbound lane
    c.zone(24, 552, 952, 452, L("Inbound · receive", "入站 · 接收"), kind="durable", size=14.5)
    c.box(44, 590, 150, 170, L("External MTA", "外部 MTA"), [L("sender keeps", "对端在收到"), L("the message", "250 之前"),
                                                           L("until 250", "一直保留原信")], kind="neutral", lsize=12.3)
    c.box(226, 590, 240, 112, L("SMTP Inbound session", "SMTP Inbound 会话"),
          [L("IP reputation · RBL · STARTTLS", "IP 信誉 · RBL · STARTTLS"),
           L("RCPT TO: unknown → 550", "RCPT TO：地址不存在 → 550"),
           L("DATA: SPF / DKIM / DMARC", "DATA：SPF / DKIM / DMARC"),
           L("non-local domain → reject", "非本系统域名 → 拒收")], kind="neutral", lsize=12.2)
    c.box(498, 590, 270, 112, L("Durability boundary", "持久化边界"),
          [L("① PUT spool/{ingest_id}, multi-AZ", "① PUT spool/{ingest_id}，多 AZ"),
           L("② inbound event {ingest_id, rcpts}", "② inbound 事件 {ingest_id, rcpts}"),
           L("Kafka acks=all, min.insync=2", "Kafka acks=all，min.insync=2")], kind="durable", lsize=12.3)
    c.box(800, 598, 160, 96, "250 OK", [L("responsibility", "这封信的责任"), L("moves to us", "转移给我们")], kind="ok",
          tsize=17)
    c.arrow([(194, 646), (226, 646)], "sync")
    c.arrow([(466, 646), (498, 646)], "durable", dashed=False)
    c.arrow([(768, 646), (800, 646)], "ok", dashed=False)
    c.box(226, 722, 240, 40, L("any failure → 451, peer retries", "任一失败 → 451，对端稍后重试"), [], kind="durable",
          tsize=12.8, rx=8)
    c.arrow([(540, 702), (540, 742), (466, 742)], "durable", dashed=False, sw=1.6)
    c.arrow([(226, 742), (194, 742)], "durable", dashed=False, sw=1.6)

    c.box(498, 790, 270, 100, L("Parser · once per message", "Parser · 每封唯一邮件一次"),
          [L("MIME → body/ and att/ by sha256", "MIME → 按 sha256 写 body/ 与 att/"),
           L("virus scan · spam score", "病毒扫描 · 反垃圾打分"),
           L("fan out: one delivery per recipient", "扇出：每个收件人一条 delivery")], kind="async", lsize=12.3)
    c.arrow([(690, 702), (690, 790)], "async")
    c.label(690, 752, L("inbound topic", "inbound topic"), size=12, fill=STYLE["async"]["text"], mono=True)
    c.box(800, 778, 160, 124, "Mailbox Writer", [L("filters → INBOX", "过滤规则 → INBOX"), L("or SPAM · thread_id", "或 SPAM · thread_id"),
                                                 L("single-user txn", "单用户事务"), L("uk_dedupe hit →", "uk_dedupe 冲突 →"),
                                                 L("ack and skip", "确认并跳过")], kind="async", lsize=12)
    c.arrow([(768, 840), (800, 840)], "async")
    c.box(498, 914, 462, 70, L("After commit: CDC → mailbox-events", "提交之后：CDC → mailbox-events"),
          [L("→ Indexer · Push Fanout · blob_refs writer", "→ Indexer · Push Fanout · blob_refs 写入")], kind="muted",
          tsize=13.5, lsize=12.3)
    c.arrow([(880, 902), (880, 914)], "async")

    c.rect(44, 790, 422, 194, "neutral")
    c.text(60, 814, L("Why a partial failure is safe", "为什么部分失败是安全的"), size=14.5, weight=700,
           fill=STYLE["durable"]["text"], maxw=390)
    notes = [
        (L("Blob ✓, Kafka ✗", "Blob ✓，Kafka ✗"), L("451; the orphan spool expires in 7 days", "回 451；孤儿 spool 7 天后自动清理")),
        (L("Kafka ✓, 250 lost", "Kafka ✓，250 丢失"), L("peer resends; dedupe_key drops it", "对端重发；dedupe_key 去重")),
        (L("Consumer crash", "Consumer 崩溃"), L("replay is idempotent per recipient", "重放对每个收件人都幂等")),
        ("dedupe_key", L("hash(Message-ID), else hash(ingest_id)", "hash(Message-ID)，没有则 hash(ingest_id)")),
    ]
    for i, (a, b) in enumerate(notes):
        y = 842 + i * 36
        c.text(60, y, a, size=12.5, weight=700, fill=INK, maxw=390, mono=(a == "dedupe_key"))
        c.text(60, y + 17, b, size=12.3, fill=MUTED, maxw=390)
    return c


# --------------------------------------------------------------------------
# Figure 4. Multi-device sync and externally versioned search
# --------------------------------------------------------------------------
def sync_and_search(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 900,
               L("Multi-device state sync and externally versioned search indexing",
                 "多设备状态同步与外部版本号搜索索引"),
               L("A phone marks message m42 read while a laptop archives it. Both transactions lock the mailboxes "
                 "row first, commit serially as modseq 88124 and 88125, and both changes take effect. CDC "
                 "publishes the change log to mailbox-events partitioned by user_id. Push Fanout sends a "
                 "hint and devices pull changes since their last modseq. The Indexer writes Elasticsearch "
                 "with version equal to modseq, so a replayed older event is rejected, and results are "
                 "filtered against the database.",
                 "手机把 m42 标为已读，同时笔记本把它归档。两个事务都先锁 mailboxes 行，按 modseq 88124、88125 "
                 "串行提交，两个修改都生效。CDC 把变更日志发到按 user_id 分区的 mailbox-events。Push Fanout "
                 "只推提示，设备按上次的 modseq 拉取增量。Indexer 以 modseq 作为 Elasticsearch 外部版本号，"
                 "重放的旧事件被拒绝，查询结果回表过滤。"),
               lang)
    c.header(L("Multi-device sync and search share one ordering: modseq", "多设备同步与搜索共用一个顺序：modseq"),
             L("Serialize per user · push a hint, pull the delta · version search documents by modseq",
               "按用户串行化 · 推送提示、拉取增量 · 用 modseq 给搜索文档定版本"))

    c.zone(24, 90, 952, 300, L("① Concurrent devices serialize on the mailboxes row", "① 并发设备在 mailboxes 行上串行化"),
           kind="store", size=14.5)
    c.box(44, 130, 170, 70, L("Phone", "手机"), ["PATCH m42", "is_read = true"], kind="neutral", lsize=12.3, mono_lines=True)
    c.box(44, 226, 170, 70, L("Laptop", "笔记本"), ["PATCH m42", "remove_labels [1]"], kind="neutral", lsize=12.3,
          mono_lines=True)
    c.rect(250, 124, 380, 248, "neutral")
    c.text(266, 148, L("Shard 0421 · user 12345", "分片 0421 · 用户 12345"), size=14.5, weight=700,
           fill=STYLE["store"]["text"], maxw=348)
    c.box(266, 162, 348, 58, L("T1 locks mailboxes → modseq 88124", "T1 锁 mailboxes → modseq 88124"),
          [L("is_read 0 → 1 · Inbox unread −1", "is_read 0 → 1 · Inbox 未读数 −1")], kind="store", tsize=13.2, lsize=12.2)
    c.box(266, 232, 348, 58, L("T2 waits on the row → modseq 88125", "T2 等待行锁 → modseq 88125"),
          [L("remove INBOX label · counters adjusted", "去掉 INBOX 标签 · 计数同步调整")], kind="store", tsize=13.2,
          lsize=12.2)
    c.box(266, 302, 348, 56, L("Incremental intents: both changes survive", "增量意图：两个修改都生效"),
          [L("a full \"set labels\" overwrite would lose one", "整体覆盖式“设置标签”会丢掉其中一个")], kind="ok",
          tsize=13.2, lsize=12.2)
    c.arrow([(214, 165), (266, 191)], "sync")
    c.arrow([(214, 261), (266, 261)], "sync")
    c.rect(662, 124, 298, 248, "async")
    c.text(678, 148, "mailbox_changes", size=14, weight=700, mono=True, fill=STYLE["async"]["text"])
    c.text(678, 168, L("outbox + sync log, kept 30 days", "outbox + 同步日志，保留 30 天"), size=12, fill=MUTED, maxw=270)
    log = [("88123", "ADDED", "m42"), ("88124", "FLAGS", "is_read"), ("88125", "LABELS", "−INBOX")]
    c.line(678, 182, 944, 182, color=STYLE["async"]["stroke"])
    for i, (seq, kind, what) in enumerate(log):
        y = 210 + i * 34
        c.text(680, y, seq, size=13, mono=True, weight=700, fill=INK)
        c.text(744, y, kind, size=13, mono=True, fill=STYLE["async"]["text"])
        c.text(830, y, what, size=13, mono=True, fill=INK)
        c.line(678, y + 12, 944, y + 12, color="#ecd6b3")
    c.text(678, 330, L("strictly increasing per user", "每个用户内严格递增"), size=12.3, weight=700,
           fill=STYLE["async"]["text"], maxw=270)
    c.text(678, 352, L("CDC reads the binlog", "CDC 读取 binlog"), size=12.3, fill=MUTED, maxw=270)
    c.arrow([(614, 261), (662, 261)], "async", dashed=False)

    c.box(250, 412, 710, 46, "", [L("Kafka mailbox-events · partition key user_id · per-user order preserved",
                                    "Kafka mailbox-events · 分区键 user_id · 保证单用户有序")], kind="async", lsize=13.2,
          line_fill=STYLE["async"]["text"])
    c.arrow([(810, 372), (810, 412)], "async")
    c.label(840, 396, "CDC", size=12, fill=STYLE["async"]["text"], anchor="start")

    # Sync half
    c.zone(24, 476, 464, 400, L("② Sync: push a hint, pull the delta", "② 同步：推送提示，拉取增量"), kind="sync",
           size=14.5)
    c.box(44, 514, 196, 64, "Push Fanout", [L("≤ 1 hint / user / s", "每用户 ≤ 1 次提示/秒")], kind="async")
    c.box(44, 608, 196, 64, "Push Gateway", [L("conn:{uid} → node", "conn:{uid} → 节点")], kind="async")
    c.box(272, 608, 196, 64, L("Laptop", "笔记本"), [L("last seen 88123", "上次见到 88123")], kind="neutral")
    c.box(272, 702, 196, 82, "GET /changes", ["since_modseq=88123", L("→ 88124, 88125", "→ 88124、88125")],
          kind="sync", mono_title=True, tsize=13.5, lsize=12.2, mono_lines=True)
    c.arrow([(340, 458), (340, 546), (240, 546)], "async")
    c.arrow([(142, 578), (142, 608)], "async")
    c.arrow([(240, 640), (272, 640)], "async")
    c.label(256, 700, '{"modseq":88125}', size=11.5, mono=True, fill=STYLE["async"]["text"])
    c.arrow([(370, 672), (370, 702)], "sync")
    c.text(44, 812, L("Lost push? Clients poll every 60 s and pull on reconnect.", "推送丢了？客户端每 60 秒兜底拉取，重连时也拉。"),
           size=12.5, fill=INK, maxw=430)
    c.text(44, 834, L("since_modseq older than 30 days → 410 → full resync.", "since_modseq 早于 30 天 → 410 → 全量重新同步。"),
           size=12.5, fill=INK, maxw=430)
    c.text(44, 856, L("The database stays the only source of truth.", "数据库始终是唯一的事实来源。"), size=12.5,
           fill=MUTED, maxw=430)

    # Search half
    c.zone(512, 476, 464, 400, L("③ Search: modseq is the external version", "③ 搜索：modseq 就是外部版本号"),
           kind="store", size=14.5)
    c.box(532, 514, 200, 64, "Indexer", [L("skips FLAGS events", "跳过 FLAGS 事件")], kind="async")
    c.box(756, 514, 200, 64, L("ES routing = 12345", "ES routing = 12345"), [L("one shard per query", "每次查询只打一个 shard")],
          kind="store", tsize=14)
    c.arrow([(500, 458), (500, 546), (532, 546)], "async")
    c.arrow([(732, 546), (756, 546)], "async")
    c.rect(532, 596, 424, 140, "neutral", rx=8)
    c.text(548, 620, L("Document m42, version_type = external", "文档 m42，version_type = external"), size=13.5,
           weight=700, fill=STYLE["store"]["text"], maxw=392)
    c.box(548, 632, 392, 42, "", [L("LABELS @ 88125 → accepted, version 88125", "LABELS @ 88125 → 接受，版本 88125")],
          kind="ok", lsize=12.5, rx=7)
    c.box(548, 682, 392, 42, "", [L("replayed ADDED @ 88120 → rejected (older)", "重放的 ADDED @ 88120 → 拒绝（版本更旧）")],
          kind="durable", lsize=12.5, rx=7)
    c.box(532, 752, 424, 108, L("Query, then filter in the database", "先查询，再回表过滤"),
          [L("ES returns candidate message_ids only", "ES 只返回候选 message_id"),
           L("SQL keeps state = 'ACTIVE' rows", "SQL 只保留 state = 'ACTIVE' 的行"),
           L("deleted mail never returns, even after", "即使 gc_deletes（60 秒）过后旧事件"),
           L("gc_deletes (60 s) lets a replay resurrect it", "让文档“复活”，已删除邮件也不会返回")],
          kind="store", tsize=13.5, lsize=12.2)
    return c


# --------------------------------------------------------------------------
# Figure 5. Reliability topology
# --------------------------------------------------------------------------
def reliability(lang):
    L = (lambda en, zh: en if lang == "en" else zh)
    c = Canvas(1000, 880,
               L("Multi-AZ and multi-region reliability with overload protection",
                 "多可用区与多 Region 容灾及过载保护"),
               L("The home region runs each mailbox shard as a primary and two semi-synchronous replicas across "
                 "three availability zones, with Kafka at replication factor three and erasure-coded blobs. "
                 "Mail arriving in another region is persisted there before 250 OK and forwarded home. If the "
                 "home region fails, an asynchronous DR replica is promoted and recent deliveries are replayed "
                 "from Kafka and the seven-day spool. Under overload SMTP Inbound returns 451 and lower "
                 "priority work degrades first.",
                 "Home region 中每个邮箱分片在三个可用区部署一主两从并半同步复制，Kafka 三副本，Blob 使用纠删码。"
                 "到达其他 region 的邮件先在当地持久化再回 250 OK，然后转发回 home region。Home region 故障时"
                 "提升异步 DR 副本，并从 Kafka 和 7 天 spool 重放最近的投递。过载时 SMTP Inbound 回 451，"
                 "低优先级工作先降级。"),
               lang)
    c.header(L("Reliability: zones, regions, and overload", "可靠性：可用区、Region 与过载"),
             L("Acknowledged mail survives a zone or region loss · SMTP retries become backpressure",
               "已确认的邮件在 AZ 或 region 故障时都不丢 · SMTP 重试就是背压"))

    c.zone(24, 90, 600, 420, L("Home region (writes for this user)", "Home region（该用户的主写 region）"),
           kind="store", size=14.5)
    azs = [("AZ-a", L("primary", "主库"), "durable"), ("AZ-b", L("replica (semi-sync)", "副本（半同步）"), "store"),
           ("AZ-c", L("replica", "副本"), "store")]
    for i, (az, role, kind) in enumerate(azs):
        x = 44 + i * 194
        c.rect(x, 130, 180, 290, "muted", rx=10, dash="4 4")
        c.text(x + 90, 154, az, size=14, weight=700, anchor="middle", fill=MUTED)
        c.box(x + 12, 166, 156, 60, L("Shard 0421", "分片 0421"), [role], kind=kind, tsize=14)
        c.box(x + 12, 272, 156, 60, L("Kafka broker", "Kafka broker"), ["RF = 3"], kind="async", tsize=14)
        c.box(x + 12, 346, 156, 60, L("Blob EC stripe", "Blob 纠删码条带"), [L("one fragment", "一个分片段")], kind="store",
              tsize=14)
    c.arrow([(134, 226), (134, 246), (328, 246), (328, 226)], "store", dashed=False, sw=1.8)
    c.arrow([(328, 246), (522, 246), (522, 226)], "store", dashed=False, sw=1.8)
    c.label(328, 262, L("binlog · semi-sync (≥ 1 replica before commit)", "binlog · 半同步（提交前至少 1 个副本收到）"),
            size=11.5, fill=STYLE["store"]["text"], bg=STYLE["store"]["fill"])
    c.text(44, 450, L("Commit waits until at least one replica has the binlog: RPO 0 for acknowledged writes.",
                      "提交前至少一个副本已收到 binlog：已确认的写入 RPO = 0。"), size=12.3, fill=INK, maxw=570)
    c.text(44, 472, L("Kafka min.insync.replicas = 2 · blob stripes span all three zones.",
                      "Kafka min.insync.replicas = 2 · Blob 条带跨三个可用区分布。"), size=12.3, fill=INK, maxw=570)
    c.text(44, 494, L("A zone loss fails over in 10–30 s; writes return 503 and clients retry.",
                      "单 AZ 故障 10–30 秒内完成 failover；期间写返回 503，客户端退避重试。"), size=12.3, fill=MUTED,
           maxw=570)

    c.zone(648, 90, 328, 420, L("Another region", "另一个 region"), kind="muted", size=14.5)
    c.box(668, 126, 288, 86, L("MX in this region", "本 region 的 MX"),
          [L("persist locally: spool + Kafka", "先在本地持久化：spool + Kafka"), L("then 250 OK", "然后回 250 OK")],
          kind="durable", tsize=14, lsize=12.3)
    c.box(668, 236, 288, 70, L("Cross-region inbound topic", "跨 region 复制的 inbound topic"),
          [L("forwarded to the home region", "转发到 home region")], kind="async", tsize=14, lsize=12.3)
    c.box(668, 330, 288, 90, L("DR replica of shard 0421", "分片 0421 的 DR 副本"),
          [L("asynchronous replication", "异步复制"), L("RPO ≈ a few seconds", "RPO ≈ 几秒")], kind="store",
          tsize=14, lsize=12.3)
    c.arrow([(812, 212), (812, 236)], "async")
    c.arrow([(668, 271), (626, 271)], "async")
    c.arrow([(626, 375), (668, 375)], "store", dashed=True, sw=1.8)

    # Bottom panels
    c.zone(24, 530, 470, 330, L("Home region fails", "Home region 整体故障"), kind="durable", size=14.5)
    steps = [
        (L("Promote the DR replica", "提升 DR 副本为主"), L("RPO ≈ seconds of asynchronous lag", "RPO ≈ 几秒的异步复制延迟")),
        (L("Replay recent deliveries", "重放最近的投递"), L("Kafka inbound / delivery + 7-day spool", "Kafka inbound / delivery + 7 天 spool")),
        (L("Idempotent by dedupe_key", "dedupe_key 保证幂等"), L("duplicates collapse per recipient", "每个收件人的重复投递被合并")),
        (L("Accepted trade-off", "明确接受的取舍"), L("a few seconds of flag changes may be lost", "几秒内的状态修改（如已读）可能丢失")),
    ]
    for i, (a, b) in enumerate(steps):
        y = 566 + i * 70
        c.badge(62, y + 26, str(i + 1), kind="durable" if i < 3 else "async")
        c.rect(84, y, 390, 56, "durable" if i < 3 else "async", rx=8)
        c.text(100, y + 22, a, size=13.5, weight=700, fill=INK, maxw=360)
        c.text(100, y + 42, b, size=12.3, fill=MUTED, maxw=360)

    c.zone(506, 530, 470, 330, L("Overload protection", "过载保护"), kind="async", size=14.5)
    c.box(526, 566, 430, 70, L("delivery backlog > threshold", "delivery 积压超过阈值"),
          [L("SMTP Inbound answers new sessions with 451", "SMTP Inbound 对新连接回 451"),
           ], kind="durable", tsize=13.5, lsize=12.3)
    c.text(526, 660, L("Senders buffer and retry: SMTP's built-in backpressure.", "发件方替我们缓冲并重试：SMTP 天然的背压。"),
           size=12.3, fill=MUTED, maxw=430)
    pr = [L("1 Interactive API", "1 交互式 API"), L("2 Normal delivery", "2 普通邮件投递"),
          L("3 Bulk delivery", "3 批量邮件投递"), L("4 Reindexing", "4 重建索引")]
    for i, s in enumerate(pr):
        y = 680 + i * 42
        kind = "ok" if i == 0 else ("sync" if i == 1 else ("async" if i == 2 else "muted"))
        c.box(526, y, 250, 34, s, [], kind=kind, tsize=13.2, rx=7, align="start")
    c.text(790, 702, L("← protected longest", "← 最后才降级"), size=12.5, weight=700, fill=STYLE["ok"]["text"], maxw=170)
    c.text(790, 786, L("← degraded early", "← 较早降级"), size=12.5, weight=700, fill=STYLE["async"]["text"], maxw=170)
    c.text(790, 828, L("← degraded first", "← 最先降级"), size=12.5, weight=700, fill=STYLE["durable"]["text"], maxw=170)
    return c


FIGURES = {
    "architecture": architecture,
    "mailbox-storage": mailbox_storage,
    "delivery-flows": delivery_flows,
    "sync-and-search": sync_and_search,
    "reliability": reliability,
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
