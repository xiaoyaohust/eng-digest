"""Render the bilingual figures for the content delivery network field note.

Usage, from site/:

    python scripts/illustrations/content-delivery-networks/generate.py <font folder>

The canvas, outlined text, and overflow checks come from ../server-sent-events/generate.py.
"""
import importlib.util
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("networking_figures", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/content-delivery-networks"
base.HEIGHTS = {"request-path": 1010, "cache-tiers": 1010, "stampede-and-load": 1020, "edge-and-data": 1000}
from_base = ("Canvas Fonts pick WIDTH INK MUTED WHITE FRAME TEAL TEAL_BG AMBER AMBER_BG RED RED_BG "
             "BLUE BLUE_BG GREEN GREEN_BG GREY GREY_BG")
globals().update({name: getattr(base, name) for name in from_base.split()})
FULL = WIDTH - 64


def bar(c, x, y, w, h, label, color, bg, size=15):
    c.box(x, y, w, h, fill=bg, stroke=color, rx=5, width=1.6)
    if label:
        c.text(x + w / 2, y + h / 2 + size * 0.36, label, size, 700, MUTED if color == GREY else color, "middle", max_width=w - 4)


# ---------------------------------------------------------------- Figure 1
def request_path(fonts, zh):
    t = pick(zh)
    title = t("From Seoul to Oregon, with a stop nearby", "从首尔到俄勒冈，先在附近停一站")
    c = Canvas(fonts, "request-path", title,
               t("Two ways to choose an edge site, the path through it, and three timelines for the same image.",
                 "选择边缘站点的两种办法、经过它的路径，以及取同一张图片的三条时间线。"))
    c.frame(title, t("Routing, connection termination, and time to load", "路由、连接终止与加载时间"), zh)

    c.section(136, t("Choosing a site", "选择站点"), BLUE)
    c.card(32, 162, 280, 92, "Anycast", t("Every site announces one address. BGP picks the route.", "所有站点宣告同一个地址，\n由 BGP 选路"),
           zh, BLUE, BLUE_BG, body_size=15, max_lines=2)
    c.card(328, 162, 280, 92, "DNS + ECS", t("The name server returns the address of a chosen site.", "权威 DNS 选好站点，返回它的地址"),
           zh, TEAL, TEAL_BG, body_size=15, max_lines=2)
    c.arrow(172, 254, 268, 302, BLUE)
    c.arrow(468, 254, 372, 302, TEAL)

    c.card(32, 304, 128, 92, t("Visitor", "访客"), t("Seoul", "首尔"), zh, GREY, WHITE)
    c.card(232, 304, 176, 92, t("Edge site", "边缘站点"), t("ends TCP and TLS, checks cache", "终止 TCP 和 TLS，\n查询缓存"),
           zh, TEAL, TEAL_BG, body_size=15, max_lines=2)
    c.card(480, 304, 128, 92, t("Origin", "源站"), t("Oregon", "俄勒冈"), zh, AMBER, AMBER_BG)
    c.arrow(160, 350, 231, 350, TEAL)
    c.arrow(408, 350, 479, 350, AMBER)
    c.text(195, 340, "30 ms", 15, 700, TEAL, "middle")
    c.text(443, 340, "120 ms", 15, 700, AMBER, "middle")
    c.text(195, 420, t("new connection", "新建连接"), 15, 500, MUTED, "middle")
    c.text(443, 420, t("warm pool", "已预热的连接池"), 15, 500, MUTED, "middle")

    c.section(466, t("Time to fetch a 100 KB image on a new connection", "在新连接上获取一张 100 KB 图片的时间"), INK)
    x0, scale = 40, 0.69
    sx = lambda ms: x0 + ms * scale
    lanes = [
        (508, t("Direct to Oregon", "直连俄勒冈"), RED, "500 ms", "800 ms",
         [(0, 150, "TCP 150", RED, RED_BG), (150, 300, "TLS 150", RED, RED_BG),
          (300, 500, t("request 150 + 50", "请求 150 + 50"), RED, RED_BG),
          (500, 800, t("two more trips, 300", "再往返两次，300"), GREY, GREY_BG)]),
        (638, t("Through the edge, cache miss", "经过边缘，未命中"), AMBER, "260 ms", "320 ms",
         [(0, 90, "3 × 30", TEAL, TEAL_BG), (90, 260, "120 + 50", AMBER, AMBER_BG), (260, 320, "60", GREY, GREY_BG)]),
        (768, t("Through the edge, cache hit", "经过边缘，命中"), TEAL, "90 ms", "150 ms",
         [(0, 90, "3 × 30", TEAL, TEAL_BG), (90, 150, "60", GREY, GREY_BG)]),
    ]
    for y, name, color, first, total, parts in lanes:
        c.text(32, y, name, 18, 700, color, max_width=300)
        for start, end, label, stroke, bg in parts:
            bar(c, sx(start), y + 14, (end - start) * scale, 38, label, stroke, bg)
        first_ms, total_ms = int(first.split()[0]), int(total.split()[0])
        c.line(sx(first_ms), y + 10, sx(first_ms), y + 62, INK, 2.4)
        if first_ms == 500:
            c.text(sx(first_ms), y + 82, t("first byte ", "首字节 ") + first, 16, 700, INK, "middle")
            c.text(sx(total_ms), y + 82, t("done ", "完成 ") + total, 16, 700, MUTED, "end")
        else:
            c.text(sx(total_ms) + 16, y + 30, t("first byte ", "首字节 ") + first, 16, 700, INK)
            c.text(sx(total_ms) + 16, y + 51, t("done ", "完成 ") + total, 16, 700, MUTED)
    axis = 854
    c.line(x0, axis, sx(800), axis, MUTED, 1.5)
    for ms in (0, 200, 400, 600, 800):
        c.line(sx(ms), axis, sx(ms), axis + 6, MUTED, 1.4)
        c.text(sx(ms), axis + 24, str(ms) if ms else "0 ms", 14, 500, MUTED, "middle")

    c.box(32, 900, FULL, 76, fill=WHITE, stroke=TEAL)
    c.text(48, 930, t("On a connection that is already warm", "如果连接已经建好"), 17, 700, TEAL, max_width=540)
    c.text(48, 957, t("Direct 200 ms, edge miss 200 ms, edge hit 30 ms", "直连 200 ms，边缘未命中 200 ms，边缘命中 30 ms"),
           17, 500, INK, max_width=540)
    return c


# ---------------------------------------------------------------- Figure 2
def cache_tiers(fonts, zh):
    t = pick(zh)
    title = t("One owner per object, one path per miss", "每个对象一个归属，每次未命中一条路")
    c = Canvas(fonts, "cache-tiers", title,
               t("A hash ring inside one site, then edge, regional, and shield caches in front of the origin.",
                 "站点内部的哈希环，以及源站前面的边缘、区域和护盾三层缓存。"))
    c.frame(title, t("Sharding inside a site and tiers between sites", "站点内分片，站点间分层"), zh)

    c.section(136, t("Inside one edge site", "一个边缘站点内部"), TEAL)
    c.card(32, 160, 236, 62, t("L4 load balancer", "四层负载均衡"), t("picks any healthy server", "任选一台健康的服务器"), zh, BLUE, BLUE_BG,
           title_size=17, body_size=15)
    c.arrow(150, 222, 150, 246, BLUE)
    c.card(32, 247, 236, 84, t("Front server", "接入服务器"), t("ends TLS, builds the cache key, hashes it", "终止 TLS，生成缓存键并求哈希"),
           zh, BLUE, BLUE_BG, title_size=17, body_size=15, max_lines=2)
    c.arrow(150, 331, 150, 355, TEAL)
    c.card(32, 356, 236, 84, t("Owner of the key", "这个键的归属服务器"), t("looks on disk, collapses misses", "查磁盘，合并未命中的请求"),
           zh, TEAL, TEAL_BG, title_size=17, body_size=15, max_lines=2)

    cx, cy, r = 452, 292, 92
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GREY}" stroke-width="3"/>')
    c.text(cx, cy - 6, t("Hash ring", "哈希环"), 18, 700, INK, "middle")
    c.text(cx, cy + 18, t("40 servers", "40 台服务器"), 15, 500, MUTED, "middle")
    pos = lambda deg, rad: (cx + rad * math.cos(math.radians(deg)), cy + rad * math.sin(math.radians(deg)))
    for name, deg in (("A", -90), ("B", 0), ("C", 90), ("D", 180)):
        x, y = pos(deg, r)
        own = name == "B"
        c.dot(x, y, 19, TEAL if own else WHITE, None if own else GREY)
        c.text(x, y + 6, name, 17, 700, WHITE if own else INK, "middle")
    x, y = pos(-48, r)
    c.dot(x, y, 8, AMBER)
    c.text(x + 14, y - 6, t("key", "键"), 15, 700, AMBER)
    x1, y1 = pos(-34, r + 15)
    x2, y2 = pos(-14, r + 15)
    c.arrow(x1, y1, x2, y2, AMBER, head=9)
    c.text(cx, 430, t("Add a 41st: 2.4% of keys move", "加第 41 台，只有 2.4% 的键搬家"), 15, 700, TEAL, "middle", max_width=320)

    c.section(482, t("Between sites", "站点之间"), AMBER)
    for i in range(5):
        x = 32 + i * 118
        last = i == 4
        c.box(x, 508, 104, 50, fill=WHITE if last else TEAL_BG, stroke=TEAL, dash=last)
        c.text(x + 52, 539, t("200 sites", "共 200 个") if last else t("Edge", "边缘"), 16, 700, TEAL, "middle", max_width=96)
    for i, target in enumerate((160, 190, 440, 460, 490)):
        c.arrow(84 + i * 118, 558, target, 595, MUTED, head=8, width=2)
    c.card(72, 596, 220, 52, t("Regional cache", "区域缓存"), "", zh, BLUE, BLUE_BG, title_size=17)
    c.card(348, 596, 220, 52, t("Regional cache", "区域缓存"), "", zh, BLUE, BLUE_BG, title_size=17)
    c.arrow(182, 648, 270, 685, MUTED, head=9)
    c.arrow(458, 648, 370, 685, MUTED, head=9)
    c.card(170, 686, 300, 66, t("Origin shield", "源站护盾"), t("simultaneous misses become one", "同时到来的未命中合并成一个"), zh, AMBER, AMBER_BG,
           title_size=18, body_size=15)
    c.arrow(320, 752, 320, 779, AMBER)
    c.text(334, 770, t("one request, warm connection", "一个请求，走已预热的连接"), 15, 700, AMBER, max_width=270)
    c.card(220, 780, 200, 46, t("Origin", "源站"), "", zh, GREY, WHITE, title_size=18)

    c.section(862, t("One object, 100 requests per hour, TTL one hour", "一个对象，每小时 100 次请求，TTL 一小时"), INK)
    c.text(32, 906, t("200 separate edges", "200 个独立边缘"), 16, 700, RED, max_width=170)
    c.box(210, 888, 200, 26, fill=RED_BG, stroke=RED, rx=5)
    c.text(420, 907, t("67 origin requests/h", "每小时回源 67 次"), 16, 700, RED, max_width=186)
    c.text(32, 950, t("With one shield", "加一层护盾"), 16, 700, TEAL, max_width=170)
    c.box(210, 932, 4, 26, fill=TEAL, stroke=TEAL, rx=1, width=1)
    c.text(228, 951, t("about 1 origin request/h", "每小时回源约 1 次"), 16, 700, TEAL, max_width=370)
    c.text(32, 982, t("Edge hit ratio is 33% in both cases.", "两种情况下，边缘命中率都是 33%。"), 15, 500, MUTED, max_width=FULL)
    return c


# ---------------------------------------------------------------- Figure 3
def stampede_and_load(fonts, zh):
    t = pick(zh)
    title = t("The origin sees only the misses", "源站看到的只有未命中")
    c = Canvas(fonts, "stampede-and-load", title,
               t("Origin load for three hit ratios, a stampede with and without protection, and four controls.",
                 "三种命中率下的源站负载、有无防护时的惊群，以及四种控制手段。"))
    c.frame(title, t("Hit ratio, one expiry, and four controls", "命中率、一次过期与四种手段"), zh)

    c.section(136, t("100,000 requests per second at the edge", "边缘每秒收到 100,000 个请求"), RED)
    c.text(32, 176, t("Hit ratio", "命中率"), 15, 700, MUTED)
    c.text(130, 176, t("Requests per second at the origin", "源站每秒收到的请求"), 15, 700, MUTED)
    for i, (ratio, load, color, bg) in enumerate((("99%", 1000, TEAL, TEAL_BG), ("97%", 3000, AMBER, AMBER_BG), ("90%", 10000, RED, RED_BG))):
        y = 192 + i * 50
        width = load / 10000 * 370
        c.text(32, y + 25, ratio, 20, 700, color)
        c.box(130, y, width, 36, fill=bg, stroke=color, rx=5)
        note = f"{load:,}" + ({0: "", 1: "", 2: t(", ten times", "，十倍")}[i])
        if i == 2:
            c.text(130 + width * 0.65, y + 25, note, 18, 700, color, "middle")
        else:
            c.text(130 + width + 12, y + 25, note, 18, 700, color)
    limit = 130 + 0.3 * 370
    c.line(limit, 186, limit, 342, INK, 2, dash=True)
    c.text(limit + 10, 362, t("tested origin capacity: 3,000", "源站压测容量：3,000"), 15, 700, INK, max_width=350)

    c.section(406, t("One object expires: 20,000 requests/s, 500 ms fetch", "一个对象过期：每秒 20,000 次请求，回源 500 ms"), AMBER)
    columns = [
        (t("No protection", "没有防护"), RED, RED_BG, 10, "10,000", t("requests to the origin", "个请求打到源站")),
        (t("Collapse per site", "各站点合并"), AMBER, AMBER_BG, 5, "200", t("one from each site", "每个站点一个")),
        (t("Add a shield", "再加护盾"), TEAL, TEAL_BG, 1, "1", t("one for the world", "全球只有一个")),
    ]
    for i, (name, color, bg, arrows, count, note) in enumerate(columns):
        x = 32 + i * 197
        c.box(x, 430, 182, 40, fill=bg, stroke=color)
        c.text(x + 91, 456, name, 17, 700, color, "middle", max_width=170)
        for k in range(arrows):
            ax = x + 91 + (k - (arrows - 1) / 2) * 16
            c.arrow(ax, 476, ax, 528, color, head=8, width=2)
        c.box(x, 534, 182, 88, fill=WHITE, stroke=color)
        c.text(x + 91, 572, count, 28, 700, color, "middle")
        c.text(x + 91, 603, note, 15, 500, INK, "middle", max_width=174)

    c.section(664, t("Four controls", "四种手段"), TEAL)
    controls = [
        ("stale-while-revalidate", t("Visitors get the old copy during one background refresh.", "访客先拿到旧副本，后台只刷新一次。"), TEAL, TEAL_BG),
        (t("Random TTLs", "随机 TTL"), t("Objects filled together stop expiring together.", "一起写入的对象不再一起过期。"), TEAL, WHITE),
        (t("Hashed file names", "带哈希的文件名"), t("New content gets a new key. No purge is needed.", "新内容用新的键，不需要清除。"), TEAL, TEAL_BG),
        (t("Origin limit at the shield", "护盾上的回源上限"), t("Excess requests get a stale copy or a quick error.", "超出的请求拿到旧副本，或很快收到错误。"), AMBER, AMBER_BG),
    ]
    for i, (name, note, color, bg) in enumerate(controls):
        y = 690 + i * 76
        c.box(32, y, FULL, 64, fill=bg, stroke=color)
        c.text(48, y + 26, name, 17, 700, color, max_width=540)
        c.text(48, y + 50, note, 16, 500, INK, max_width=544)
    return c


# ---------------------------------------------------------------- Figure 4
def edge_and_data(fonts, zh):
    t = pick(zh)
    title = t("Count the trips to the data", "先数一数要去数据那里几趟")
    c = Canvas(fonts, "edge-and-data", title,
               t("Three placements of the same code, ways to copy data outward, and work suited to each location.",
                 "同一段代码的三种位置、向外复制数据的办法，以及各处适合的工作。"))
    c.frame(title, t("Seoul visitor, warm connections, database in Oregon", "访客在首尔，连接已建好，数据库在俄勒冈"), zh)

    c.section(136, t("Where the code runs", "代码在哪里运行"), INK)
    x0, scale = 40, 1.3
    lanes = [
        (170, t("Edge code, no central data", "边缘代码，不需要中心数据"), TEAL, 30, [(0, 30, "30", TEAL, TEAL_BG)]),
        (254, t("Edge code, three dependent queries", "边缘代码，三次有依赖的查询"), RED, 390,
         [(0, 30, "30", TEAL, TEAL_BG)] + [(30 + 120 * k, 150 + 120 * k, t(f"query {k + 1}: 120", f"查询 {k + 1}：120"), RED, RED_BG) for k in range(3)]),
        (338, t("Code beside the database, same queries", "代码在数据库旁边，同样的查询"), BLUE, 156,
         [(0, 150, t("one trip to Oregon: 150", "去俄勒冈一趟：150"), BLUE, BLUE_BG), (150, 156, "", AMBER, AMBER)]),
    ]
    for y, name, color, total, parts in lanes:
        c.text(32, y, name, 17, 700, color, max_width=400)
        for start, end, label, stroke, bg in parts:
            bar(c, x0 + start * scale, y + 12, (end - start) * scale, 34, label, stroke, bg)
        if total == 390:
            c.text(x0 + total * scale, y, f"{total} ms", 19, 700, color, "end")
        else:
            c.text(x0 + total * scale + 12, y + 36, f"{total} ms", 19, 700, color)
    c.text(32, 418, t("With one query the two are nearly equal: 150 and 152 ms.", "只有一次查询时，两者几乎一样：150 和 152 ms。"),
           15, 500, MUTED, max_width=FULL)

    c.section(462, t("Copying data outward has a price", "把数据复制到外面要付出代价"), AMBER)
    copies = [
        (t("Cached response", "缓存的响应"), t("Old for up to its TTL", "最多旧一个 TTL")),
        (t("Replicated store", "复制的键值存储"), t("Other sites may lag\n60 s or more", "其他站点可能落后\n60 秒以上")),
        (t("One home per item", "每个对象一个归属地"), t("Consistent, far for some visitors", "一致，\n但有些访客离得远")),
    ]
    for i, (name, note) in enumerate(copies):
        x = 32 + i * 197
        c.card(x, 486, 182, 96, name, note, zh, AMBER, AMBER_BG, title_size=17, body_size=15, max_lines=2)

    c.box(32, 616, 280, 352, fill=TEAL_BG, stroke=TEAL)
    c.box(328, 616, 280, 352, fill=BLUE_BG, stroke=BLUE)
    c.text(172, 646, t("Suits the edge", "适合放在边缘"), 19, 700, TEAL, "middle")
    c.text(468, 646, t("Belongs near the data", "应当靠近数据"), 19, 700, BLUE, "middle")
    left = [t("Check a signed token", "校验签名令牌"), t("Redirect by country", "按国家跳转"), t("Normalize the cache key", "规范化缓存键"),
            t("Choose an experiment group", "分配实验分组"), t("Assemble cached parts", "拼装缓存片段")]
    right = [t("Take a payment", "扣款"), t("Reserve stock", "占用库存"), t("Read your latest write", "读到自己刚写入的数据"),
             t("Join several tables", "关联多张表"), t("Revoke a session at once", "立即吊销会话")]
    for column, x, color in ((left, 46, TEAL), (right, 342, BLUE)):
        for k, item in enumerate(column):
            y = 664 + k * 59
            c.box(x, y, 252, 47, fill=WHITE, stroke=color, rx=8, width=1.4)
            c.text(x + 126, y + 30, item, 17, 500, INK, "middle", max_width=244)
    return c


if __name__ == "__main__":
    fonts = Fonts(sys.argv[1])
    for lang in ("en", "zh"):
        for figure in (request_path, cache_tiers, stampede_and_load, edge_and_data):
            figure(fonts, lang == "zh").save(lang)
