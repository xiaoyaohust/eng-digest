"""Render the bilingual figures for the load balancer field note.

Usage, from site/:

    python scripts/illustrations/load-balancers/generate.py <font folder>

The canvas, outlined text, and overflow checks come from ../server-sent-events/generate.py.
The chart values in the third figure come from simulate.py.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("networking_figures", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/load-balancers"
base.HEIGHTS = {name: 1040 for name in ("data-paths", "two-tiers", "algorithms", "backend-lifecycle")}
from_base = ("Canvas Fonts pick WIDTH INK MUTED WHITE FRAME TEAL TEAL_BG AMBER AMBER_BG RED RED_BG "
             "BLUE BLUE_BG GREEN GREEN_BG GREY GREY_BG")
globals().update({name: getattr(base, name) for name in from_base.split()})
FULL = WIDTH - 64


def span(c, x1, x2, y, label, color, size=15):
    """A horizontal bracket that shows how far one connection reaches."""
    c.line(x1, y, x2, y, color, 2)
    for x in (x1, x2):
        c.line(x, y - 6, x, y + 6, color, 2)
    c.text((x1 + x2) / 2, y + 21, label, size, 700, color, "middle", max_width=x2 - x1 + 20)


# ---------------------------------------------------------------- Figure 1
def data_paths(fonts, zh):
    t = pick(zh)
    title = t("Where connections end, who carries replies", "谁终止连接，谁运送响应")
    c = Canvas(fonts, "data-paths", title,
               t("Layer 4 NAT, Layer 4 direct server return, and a Layer 7 proxy, with 24 long connections placed two ways.",
                 "四层 NAT、四层直接返回与七层代理的数据路径，以及 24 条长连接的两种分配方式。"))
    c.frame(title, t("100,000 requests/s, 2 KB in and 50 KB out", "每秒 100,000 个请求，请求 2 KB，响应 50 KB"), zh)
    client, server = t("Client", "客户端"), t("Backend", "后端")

    def lane(y, heading, color, bg, balancer, note):
        c.section(y, heading, color)
        c.card(32, y + 28, 104, 72, client, "", zh, GREY, WHITE, title_size=17)
        c.card(238, y + 28, 164, 72, balancer, note, zh, color, bg, title_size=17, body_size=15, max_lines=1)
        c.card(504, y + 28, 104, 72, server, "", zh, GREY, WHITE, title_size=17)

    y = 134
    lane(y, t("L4 with NAT", "四层，NAT"), RED, RED_BG, t("L4 balancer", "四层均衡器"), t("rewrites addresses", "改写地址"))
    for a, b in ((137, 237), (403, 503)):
        c.arrow(a, y + 50, b, y + 50, BLUE)
        c.arrow(b, y + 80, a, y + 80, RED, width=4, head=12)
        c.text((a + b) / 2, y + 43, "1.6 Gb/s", 15, 700, BLUE, "middle")
        c.text((a + b) / 2, y + 102, "40 Gb/s", 15, 700, RED, "middle")
    span(c, 84, 556, y + 122, t("one TCP and TLS connection, client to backend", "一条 TCP 与 TLS 连接，从客户端直到后端"), INK)

    y = 322
    lane(y, t("L4 with direct server return", "四层，直接返回（DSR）"), TEAL, TEAL_BG, t("L4 balancer", "四层均衡器"), t("wraps each packet", "给每个包加外层"))
    for a, b in ((137, 237), (403, 503)):
        c.arrow(a, y + 64, b, y + 64, BLUE)
        c.text((a + b) / 2, y + 55, "1.6 Gb/s", 15, 700, BLUE, "middle")
    c.line(556, y + 100, 556, y + 126, TEAL, 4)
    c.line(556, y + 126, 84, y + 126, TEAL, 4)
    c.arrow(84, y + 126, 84, y + 101, TEAL, width=4, head=12)
    c.text(320, y + 118, t("40 Gb/s, straight back", "40 Gb/s，直接送回"), 15, 700, TEAL, "middle")
    c.text(320, y + 150, t("still one connection, client to backend", "仍是一条从客户端到后端的连接"), 15, 700, INK, "middle")

    y = 510
    lane(y, t("L7 proxy", "七层代理"), AMBER, AMBER_BG, t("L7 proxy", "七层代理"), t("reads each request", "读懂每个请求"))
    for a, b in ((137, 237), (403, 503)):
        c.arrow(a, y + 50, b, y + 50, BLUE)
        c.arrow(b, y + 80, a, y + 80, AMBER, width=4, head=12)
        c.text((a + b) / 2, y + 43, "1.6 Gb/s", 15, 700, BLUE, "middle")
        c.text((a + b) / 2, y + 102, "40 Gb/s", 15, 700, AMBER, "middle")
    span(c, 84, 306, y + 122, t("TCP and TLS end at the proxy", "TCP 与 TLS 在代理终止"), INK)
    span(c, 334, 556, y + 122, t("second, pooled connection", "第二条连接，来自连接池"), INK)

    c.section(698, t("24 long HTTP/2 connections, 20 backends", "24 条 HTTP/2 长连接，20 个后端"), INK)
    random_placement = [2, 0, 1, 1, 4, 0, 1, 2, 0, 1, 3, 1, 0, 2, 1, 0, 2, 1, 0, 2]
    assert sum(random_placement) == 24 and random_placement.count(0) == 6
    rows = [
        (734, 850, t("Chosen per connection (L4)", "按连接选择（四层）"), RED, RED_BG, random_placement,
         t("6 idle, the busiest has 4", "6 个空闲，最忙的有 4 条")),
        (902, 962, t("Chosen per request (L7 or client)", "按请求选择（七层或客户端）"), TEAL, TEAL_BG, [1.2] * 20,
         t("equal share for all 20", "20 个后端份额相同")),
    ]
    for label_y, floor, label, color, bg, loads, note in rows:
        c.text(32, label_y, label, 16, 700, color, max_width=320)
        c.text(608, label_y, note, 16, 500, INK, "end", max_width=240)
        for i, load in enumerate(loads):
            x = 34 + i * 28.8
            if load:
                c.box(x, floor - load * 22, 22, load * 22, fill=bg, stroke=color, rx=3, width=1.5)
            else:
                c.box(x, floor - 5, 22, 5, fill=WHITE, stroke=GREY, rx=2, width=1.2)
        c.line(32, floor, 608, floor, MUTED, 1.5)
    c.text(32, 996, t("Bar height shows the load on each backend.", "柱高表示每个后端承担的负载。"), 15, 500, MUTED, max_width=FULL)
    return c


# ---------------------------------------------------------------- Figure 2
def two_tiers(fonts, zh):
    t = pick(zh)
    title = t("A packet layer in front of a request layer", "数据包层在前，请求层在后")
    c = Canvas(fonts, "two-tiers", title,
               t("Routers, a fleet of L4 balancers with one shared table, L7 proxies, backends in three zones, and two failures.",
                 "路由器、共用同一张表的四层均衡器、七层代理、三个可用区的后端，以及两种故障。"))
    c.frame(title, t("One address, two layers, no shared memory", "一个地址，两层结构，没有共享内存"), zh)

    c.card(200, 116, 240, 44, t("Clients connect to one VIP", "客户端连接同一个 VIP"), "", zh, GREY, WHITE, title_size=16)
    c.arrow(320, 160, 320, 181, INK)
    c.card(120, 182, 400, 62, t("Routers, ECMP", "路由器，ECMP"), t("hash the 5-tuple over four equal paths", "对五元组求哈希，分到四条等价路径"),
           zh, BLUE, BLUE_BG, title_size=17, body_size=15)
    colors = [(TEAL, TEAL_BG), (AMBER, AMBER_BG), (BLUE, BLUE_BG), (GREEN, GREEN_BG), (RED, RED_BG)]

    def strip(x, y, cells, w=14, h=16, dead=None):
        for i, owner in enumerate(cells):
            color, bg = colors[owner]
            c.box(x + i * w, y, w, h, fill=GREY_BG if owner == dead else bg, stroke=GREY if owner == dead else color, rx=2, width=1.3)

    table = [0, 3, 1, 4, 2, 0, 1, 3]
    for i in range(4):
        x = 32 + i * 148
        c.arrow(200 + i * 80, 244, x + 66, 281, BLUE, head=9, width=2)
        c.box(x, 282, 132, 84, fill=WHITE, stroke=BLUE)
        c.text(x + 66, 307, f"L4 {i + 1}", 17, 700, BLUE, "middle")
        strip(x + 10, 318, table)
        c.text(x + 66, 355, t("same table", "同一张表"), 14, 500, MUTED, "middle")
    for i in range(5):
        x = 32 + i * 118
        color, bg = colors[i]
        for k in range(4):
            c.line(98 + k * 148, 366, x + 52, 411, FRAME, 1.2)
        c.box(x, 412, 104, 58, fill=bg, stroke=color)
        c.text(x + 52, 437, t(f"Proxy {i + 1}", f"代理 {i + 1}"), 16, 700, color, "middle")
        c.text(x + 52, 459, t("ends TLS", "终止 TLS"), 14, 500, INK, "middle")
    c.arrow(320, 472, 320, 509, INK)
    c.text(334, 496, t("one choice per request", "每个请求选一次"), 15, 700, INK, max_width=260)
    for i, zone in enumerate("ABC"):
        x = 32 + i * 197
        c.card(x, 510, 182, 60, t(f"Zone {zone}", f"可用区 {zone}"), t("32 backends", "32 个后端"), zh, GREY, WHITE, title_size=16, body_size=15)

    c.section(612, t("An L4 balancer fails", "一台四层均衡器故障"), TEAL)
    c.card(32, 640, 128, 58, "L4 2", t("gone", "已离线"), zh, RED, RED_BG, title_size=17, body_size=15, dash=True)
    c.arrow(160, 669, 213, 669, TEAL)
    c.card(214, 640, 188, 58, "L4 1, 3, 4", t("same hash, same table", "同样的哈希和表"), zh, BLUE, WHITE, title_size=17, body_size=15)
    c.arrow(402, 669, 463, 669, TEAL)
    c.card(464, 640, 144, 58, t("Same proxy", "同一台代理"), t("connection lives", "连接继续"), zh, TEAL, TEAL_BG, title_size=17, body_size=15)
    c.text(32, 726, t("ECMP may move many flows. Every table gives the same answer.", "ECMP 可能移动许多流，但每张表给出的答案相同。"), 15, 500, MUTED, max_width=FULL)

    c.section(772, t("One proxy of ten fails", "十台代理中有一台故障"), RED)
    for y, label, dead in ((796, t("Before", "之前"), False), (838, t("After", "之后"), True)):
        c.text(32, y + 20, label, 16, 700, INK, max_width=76)
        for i in range(30):
            lost, moved = i % 10 == 4, i == 17
            changed = dead and (lost or moved)
            color, bg = (RED, RED_BG) if lost and not dead else (AMBER, AMBER_BG) if changed else (TEAL, TEAL_BG)
            c.box(112 + i * 16.5, y, 16.5, 28, fill=bg, stroke=color, rx=2, width=1.3)
    legend = [(32, RED, RED_BG, t("slots of the lost proxy", "故障代理的槽位")), (300, AMBER, AMBER_BG, t("slots with a new owner", "换了归属的槽位"))]
    for x, color, bg, label in legend:
        c.box(x, 884, 16, 16, fill=bg, stroke=color, rx=2, width=1.4)
        c.text(x + 24, 898, label, 15, 500, INK, max_width=240)
    c.box(32, 918, FULL, 88, fill=WHITE, stroke=TEAL)
    c.text(48, 948, t("About 90% of connections continue", "约 90% 的连接继续"), 17, 700, TEAL, max_width=540)
    c.paragraph(48, 973, t("Lost: those on the failed proxy. A few entries also move, and a local table protects their open connections.",
                           "断开的是故障代理上的连接。另有少量槽位换了归属，本地连接表会保护这些槽位上已有的连接。"),
                544, zh, size=15, leading=1.35, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 3
AGES = (5, 10, 20, 50, 100)
LEAST = (78, 98, 128, 197, 313)
TWO = (78, 83, 91, 114, 148)
RANDOM_P99, ROUND_ROBIN_P99 = 228, 139


def algorithms(fonts, zh):
    t = pick(zh)
    title = t("Old information makes a herd", "过时的信息引发羊群效应")
    c = Canvas(fonts, "algorithms", title,
               t("Herding on old reports, tail latency against the age of the reports, and keys moved by three hash methods.",
                 "依据旧报告产生的羊群效应、尾延迟随报告变旧的变化，以及三种哈希方法移动的键。"))
    c.frame(title, t("Many balancers, one pool of backends", "许多均衡器，共用一组后端"), zh)

    panels = [
        (32, t("Everyone picks the least loaded", "人人都选负载最低的"), RED, RED_BG, [3, 3, 3, 3, 3], [30, 38, 26, 92, 34],
         t("one queue explodes", "一条队列暴涨")),
        (328, t("Each compares two at random", "各自随机比较两台"), TEAL, TEAL_BG, [1, 3, 0, 4, 2], [40, 46, 42, 48, 44],
         t("load stays spread", "负载保持分散")),
    ]
    for x, heading, color, bg, targets, bars, note in panels:
        c.box(x, 114, 280, 262, fill=WHITE, stroke=color)
        c.text(x + 140, 140, heading, 16, 700, color, "middle", max_width=270)
        for k, target in enumerate(targets):
            bx = x + 36 + k * 52
            c.box(bx - 17, 154, 34, 26, fill=BLUE_BG, stroke=BLUE, rx=5, width=1.5)
            c.text(bx, 172, "LB", 14, 700, BLUE, "middle")
            c.arrow(bx, 180, x + 36 + target * 52 + (k - 2) * (3 if x == 32 else 0), 226, color, head=8, width=1.8)
        for k, height in enumerate(bars):
            bx = x + 36 + k * 52
            hot = height > 60
            c.box(bx - 17, 230, 34, height, fill=bg if hot or x != 32 else GREY_BG, stroke=color if hot or x != 32 else GREY, rx=4, width=1.5)
        c.line(x + 14, 229, x + 266, 229, MUTED, 1.4)
        c.text(x + 140, 356, note, 15, 700, color, "middle", max_width=262)

    c.section(412, t("P99 time in ms, as load reports get older", "P99 时间（ms），随负载报告变旧"), INK)
    left, right, floor, top = 78, 470, 690, 440
    sy = lambda v: floor - v * (floor - top) / 330
    sx = lambda i: left + 24 + i * (right - left - 40) / 4
    for v in (0, 100, 200, 300):
        c.line(left, sy(v), right, sy(v), FRAME, 1.2)
        c.text(left - 10, sy(v) + 5, str(v), 14, 500, MUTED, "end")
    for value, label, color in ((RANDOM_P99, t("random, 228", "随机，228"), MUTED), (ROUND_ROBIN_P99, t("turns, 139", "轮询，139"), BLUE)):
        c.line(left, sy(value), right, sy(value), color, 2, dash=True)
    for values, color in ((LEAST, RED), (TWO, TEAL)):
        for i in range(4):
            c.line(sx(i), sy(values[i]), sx(i + 1), sy(values[i + 1]), color, 3)
        for i, v in enumerate(values):
            c.dot(sx(i), sy(v), 4.5, color)
    c.text(right + 8, sy(313) + 5, t("least, 313", "最低，313"), 15, 700, RED, max_width=140)
    c.text(right + 8, sy(228) + 5, t("random, 228", "随机，228"), 15, 700, MUTED, max_width=140)
    c.text(right + 8, sy(148) - 3, t("two, 148", "两选一，148"), 15, 700, TEAL, max_width=140)
    c.text(right + 8, sy(139) + 14, t("turns, 139", "轮询，139"), 15, 700, BLUE, max_width=140)
    for i, age in enumerate(AGES):
        c.text(sx(i), floor + 22, str(age), 14, 500, MUTED, "middle")
    c.text((left + right) / 2, floor + 44, t("time between reports, ms (steps not to scale)", "报告间隔，ms（刻度不等距）"), 14, 500, MUTED, "middle", max_width=420)

    c.section(774, t("Remove one backend of ten: keys that move", "十个后端去掉一个：换归属的键"), AMBER)
    rows = [("hash(key) % N", 89.8, "90%", RED, RED_BG), (t("Ring, 200 points each", "哈希环，各 200 个点"), 9.6, "10%", TEAL, TEAL_BG),
            (t("Maglev table", "Maglev 查找表"), 10.2, "10%", TEAL, TEAL_BG)]
    notes = ["", t("busiest at 1.11 × average", "最忙者为平均的 1.11 倍"), t("busiest at 1.02 × average", "最忙者为平均的 1.02 倍")]
    for i, ((name, value, label, color, bg), note) in enumerate(zip(rows, notes)):
        y = 800 + i * 48
        c.text(32, y + 23, name, 16, 700, color, max_width=180)
        width = value / 100 * 340
        c.box(222, y, width, 34, fill=bg, stroke=color, rx=5)
        c.text(222 + width + 10, y + 23, label, 17, 700, color)
        if note:
            c.text(320, y + 23, note, 15, 500, INK, max_width=288)
    c.box(32, 952, FULL, 56, fill=WHITE, stroke=AMBER)
    c.text(320, 986, t("Even shares of keys still leave a popular key on one server.", "键分得再匀，热门的键仍压在一台服务器上。"), 16, 700, AMBER, "middle", max_width=556)
    return c


# ---------------------------------------------------------------- Figure 4
def backend_lifecycle(fonts, zh):
    t = pick(zh)
    title = t("How a backend joins, serves, and leaves", "后端怎样加入、服务与离开")
    c = Canvas(fonts, "backend-lifecycle", title,
               t("States of a backend from readiness to exit, and the panic threshold for a fleet of 96.",
                 "后端从就绪到退出的各个状态，以及 96 台集群的恐慌阈值。"))
    c.frame(title, t("States of one server, then a rule for the fleet", "先看一台服务器的状态，再看整个集群的规则"), zh)

    c.card(32, 116, 268, 74, t("Starting", "启动中"), t("no traffic until ready", "就绪之前没有流量"), zh, GREY, WHITE, title_size=18, body_size=15)
    c.arrow(166, 190, 166, 235, TEAL)
    c.text(180, 218, t("readiness check passes", "就绪检查通过"), 15, 700, TEAL, max_width=220)
    c.card(32, 236, 268, 74, t("Slow start", "慢启动"), t("weight 10% to 100% in 60 s", "60 秒内权重从 10% 升到 100%"), zh, AMBER, AMBER_BG, title_size=18, body_size=15)
    c.arrow(166, 310, 166, 355, TEAL)
    c.text(180, 338, t("60 s without failure", "60 秒没有故障"), 15, 700, TEAL, max_width=220)
    c.card(32, 356, 268, 86, t("In service", "正常服务"), t("active probes and real traffic are both watched", "主动探测和真实流量都在观察"), zh, TEAL, TEAL_BG, title_size=18, body_size=15, max_lines=2)

    c.card(392, 356, 216, 86, t("Ejected", "已摘除"), t("30 s, longer each time it happens again", "30 秒，再次发生则更久"), zh, RED, RED_BG, title_size=18, body_size=15, max_lines=2)
    c.arrow(300, 399, 391, 399, RED)
    c.text(346, 386, t("5 errors or", "5 次错误或"), 13, 700, RED, "middle")
    c.text(346, 424, t("failed checks", "探测失败"), 13, 700, RED, "middle")
    c.line(500, 356, 500, 273, TEAL, 2.4)
    c.arrow(500, 273, 301, 273, TEAL)
    c.text(410, 262, t("passes checks again", "重新通过检查"), 15, 700, TEAL, "middle", max_width=180)

    c.arrow(166, 442, 166, 487, BLUE)
    c.text(180, 470, t("deploy or scale in", "发布或缩容"), 15, 700, BLUE, max_width=220)
    c.box(32, 488, FULL, 138, fill=BLUE_BG, stroke=BLUE)
    c.text(48, 516, t("Draining", "排空"), 18, 700, BLUE)
    steps = [t("No new work", "不再接新活"), t("Send GOAWAY", "发送 GOAWAY"), t("Finish requests", "做完在途请求"), t("Close port, exit", "关闭端口，退出")]
    for i, step in enumerate(steps):
        x = 48 + i * 137
        c.box(x, 530, 128, 40, fill=WHITE, stroke=BLUE, rx=8, width=1.5)
        c.text(x + 64, 555, step, 15, 700, INK, "middle", max_width=122)
        if i < 3:
            c.arrow(x + 128, 550, x + 137, 550, BLUE, head=7, width=2)
    c.text(48, 606, t("Keep listening for 5 to 15 s, until every balancer knows.", "继续监听 5 到 15 秒，等所有均衡器都得知。"), 15, 500, INK, max_width=540)

    c.section(668, t("Panic threshold: 96 servers, 100,000 requests/s", "恐慌阈值：96 台服务器，每秒 100,000 个请求"), RED)
    cases = [
        (704, 90, t("90 healthy", "90 台健康"), TEAL, t("1,111 requests/s each, below 2,000", "每台每秒 1,111 个，低于 2,000"), t("send to the 90", "只发给这 90 台"), TEAL),
        (800, 36, t("36 healthy", "36 台健康"), RED, t("2,778 requests/s each, above 2,000", "每台每秒 2,778 个，超过 2,000"), t("they would fall next", "它们会接着倒下"), RED),
        (896, 96, t("Panic mode", "恐慌模式"), AMBER, t("below 50% healthy, ignore the checks", "健康比例低于 50%，忽略检查结果"), t("send to all 96", "发给全部 96 台"), AMBER),
    ]
    for y, count, label, color, note, action, action_color in cases:
        c.text(32, y + 4, label, 17, 700, color, max_width=150)
        c.text(608, y + 4, action, 16, 700, action_color, "end", max_width=240)
        for i in range(96):
            on = i < count
            c.box(33 + (i % 48) * 12, y + 14 + (i // 48) * 17, 9.5, 14, fill=color if on else GREY_BG, stroke=color if on else GREY, rx=2, width=1)
        c.text(32, y + 66, note, 15, 500, INK, max_width=FULL)
    c.text(32, 1000, t("At least 50 servers are needed, which is 52% of the fleet.", "至少需要 50 台服务器，占集群的 52%。"), 15, 500, MUTED, max_width=FULL)
    return c


if __name__ == "__main__":
    fonts = Fonts(sys.argv[1])
    for lang in ("en", "zh"):
        for figure in (data_paths, two_tiers, algorithms, backend_lifecycle):
            figure(fonts, lang == "zh").save(lang)
