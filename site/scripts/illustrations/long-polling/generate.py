"""Render the bilingual figures for the Long Polling field note.

Usage, from site/:

    python scripts/illustrations/long-polling/generate.py /path/to/fonts

The canvas, font, and overflow checks come from ../server-sent-events/generate.py,
so both notes share one drawing style. The font directory and Python packages are
the same as described in that folder's README.md.
"""
from pathlib import Path
import importlib.util
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("sse_figures", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

from_base = ("Canvas Fonts pick WIDTH INK MUTED WHITE FRAME TEAL TEAL_BG AMBER AMBER_BG RED RED_BG "
             "BLUE BLUE_BG GREEN GREEN_BG GREY GREY_BG")
globals().update({name: getattr(base, name) for name in from_base.split()})

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/long-polling"
base.HEIGHTS = {
    "poll-timelines": 980,
    "server-waiters": 1000,
    "timeout-chain": 960,
    "scale-out": 990,
    "transport-choice": 990,
}
FULL = WIDTH - 64  # usable width between the 32 px margins


# ---------------------------------------------------------------- Figure 1
def poll_timelines(fonts, zh):
    t = pick(zh)
    title = t("Two ways to wait, and the gap between polls", "两种等待方式，以及轮询之间的间隙")
    c = Canvas(fonts, "poll-timelines", title,
               t("Short and long polling over 45 seconds, then the 90 milliseconds between two long polls.",
                 "45 秒内的短轮询与长轮询，以及两次长轮询之间的 90 毫秒。"))
    c.frame(title, t("One client, two events, and a 25 second limit on each long poll",
                     "一个客户端，两个事件，每次长轮询最多挂起 25 秒"), zh)
    c.section(136, t("45 seconds of requests", "45 秒内的请求"))
    x0, x1 = 40, 600
    sx = lambda s: x0 + (x1 - x0) * s / 45
    events = [7, 12]
    c.text(32, 176, t("Short polling every 5 s", "每 5 秒短轮询一次"), 18, 700)
    c.text(608, 176, t("10 requests, 8 empty", "10 个请求，8 个为空"), 15, 500, MUTED, "end")
    y = 224
    c.line(x0, y, x1, y, FRAME, 2)
    for k in range(10):
        hit = k in (2, 3)
        c.box(sx(5 * k) - 6, y - 12, 12, 24, fill=TEAL if hit else GREY_BG, stroke=TEAL if hit else GREY, rx=3, width=1.5)
    for e, seen in zip(events, (10, 15)):
        c.dot(sx(e), y - 26, 5, AMBER)
        c.arrow(sx(e) + 6, y - 24, sx(seen) - 7, y - 13, AMBER, 1.6, head=7)
    c.text(32, 278, t("Long polling", "长轮询"), 18, 700)
    c.text(608, 278, t("2 answers with events, 1 empty", "2 个回答带事件，1 个为空"), 15, 500, MUTED, "end")
    y = 310
    c.line(x0, y, x1, y, FRAME, 2)
    for a, b, kind in [(0, 7, "event"), (7.3, 12, "event"), (12.3, 37, "empty"), (37.3, 45, "open")]:
        c.box(sx(a), y - 12, sx(b) - sx(a), 24, fill=AMBER_BG, stroke=AMBER, rx=4, width=1.5, dash=kind == "open")
        if kind == "event":
            c.dot(sx(b) - 7, y, 5, TEAL)
        elif kind == "empty":
            c.dot(sx(b) - 8, y, 5, WHITE, GREY)
            c.text((sx(a) + sx(b)) / 2, y + 5, t("held for 25 s", "挂起 25 秒"), 14, 700, AMBER, "middle")
    for s in range(0, 46, 5):
        c.line(sx(s), 336, sx(s), 342, MUTED, 1.5)
        if s % 10 == 0:
            c.text(sx(s), 360, f"{s} s", 14, 500, MUTED, "middle")
    ly = 392
    c.dot(40, ly - 5, 5, AMBER); c.text(52, ly, t("event occurs", "事件发生"), 14, 500, MUTED)
    c.box(168, ly - 14, 12, 18, fill=TEAL, stroke=TEAL, rx=3); c.text(188, ly, t("poll finds it", "轮询取到事件"), 14, 500, MUTED)
    c.dot(312, ly - 5, 5, TEAL); c.text(324, ly, t("answered with event", "带事件回答"), 14, 500, MUTED)
    c.dot(492, ly - 5, 5, WHITE, GREY); c.text(504, ly, t("empty answer", "空回答"), 14, 500, MUTED)

    c.section(446, t("Inside the gap: 90 ms with no request waiting", "间隙内部：90 毫秒里没有请求在等待"))
    mx = lambda ms: 70 + ms * 3.9
    cy, sy = 520, 690
    c.box(mx(0), cy, mx(90) - mx(0), sy - cy, fill=RED_BG, stroke=RED_BG, rx=0, width=0.5)
    c.text(32, cy - 14, t("Printer", "打印机"), 17, 700, BLUE)
    c.text(32, sy + 28, t("Server", "服务端"), 17, 700, BLUE)
    c.line(mx(-8), cy, mx(136), cy, BLUE, 3)
    c.line(mx(-8), sy, mx(136), sy, BLUE, 3)
    c.arrow(mx(0), sy, mx(40), cy + 2, TEAL)
    c.arrow(mx(50), cy, mx(90), sy - 2, INK)
    c.arrow(mx(92), sy, mx(132), cy + 2, TEAL)
    c.box(mx(40), cy - 9, mx(50) - mx(40), 18, fill=BLUE_BG, stroke=BLUE, rx=3, width=1.5)
    c.text(mx(45), cy - 18, t("process 1042", "处理 1042"), 14, 500, MUTED, "middle")
    c.text(mx(6), cy + 40, t("answer:", "回答："), 15, 700, TEAL)
    c.text(mx(6), cy + 60, "1042", 15, 700, TEAL)
    c.text(mx(64), cy + 40, "after=1042", 15, 700, INK)
    c.text(mx(119), sy - 30, "1043", 15, 700, TEAL)
    c.dot(mx(62), sy, 8, AMBER)
    c.text(mx(62), sy + 30, t("1043 arrives", "1043 到达"), 15, 700, AMBER, "middle")
    for ms in (0, 40, 50, 90):
        c.line(mx(ms), sy + 46, mx(ms), sy + 52, MUTED, 1.5)
        c.text(mx(ms) + (-8 if ms == 40 else 8 if ms == 50 else 0), sy + 70, f"{ms}", 14, 500, MUTED, "middle")
    c.text(mx(100), sy + 70, "ms", 14, 500, MUTED)
    bw = (FULL - 16) / 2
    c.card(32, 790, bw, 110, t("Without a cursor", "没有游标"),
           t("The server had nobody to answer, so 1043 is lost", "服务端找不到可以回答的请求，1043 就此丢失"), zh,
           color=RED, fill=RED_BG, title_size=18, body_size=15, max_lines=2)
    c.card(48 + bw, 790, bw, 110, t("With after=1042", "带上 after=1042"),
           t("The next poll reads the log and returns 1043 at once", "下一次轮询读取日志，立即返回 1043"), zh,
           color=TEAL, fill=TEAL_BG, title_size=18, body_size=15, max_lines=2)
    c.paragraph(32, 936, t("At 100,000 printers, about 7 events per second land in somebody's gap.",
                           "有 100,000 台打印机时，每秒约有 7 个事件落进某台的间隙。"), FULL, zh, size=15, fill=MUTED, max_lines=1)
    return c


# ---------------------------------------------------------------- Figure 2
def server_waiters(fonts, zh):
    t = pick(zh)
    title = t("What a server spends on a held request", "服务端为挂起的请求付出什么")
    c = Canvas(fonts, "server-waiters", title,
               t("A blocking thread pool filled by 200 quiet polls, compared with an event loop and a waiter table with three exits.",
                 "被 200 个安静轮询占满的阻塞线程池，与带有三个出口的事件循环和等待表对比。"))
    c.frame(title, t("The same quiet clients on two server designs", "同样的安静客户端，两种服务器设计"), zh)
    c.section(136, t("One thread per request", "每个请求一个线程"), RED)
    for i, name in enumerate(["1", "2", "3", "", "200"]):
        x = 32 + i * 118
        if not name:
            for k in range(3):
                c.dot(x + 37 + k * 16, 196, 4, RED)
            continue
        c.box(x, 162, 104, 68, fill=RED_BG, stroke=RED, rx=8)
        c.text(x + 52, 190, t(f"thread {name}", f"线程 {name}"), 16, 700, RED, "middle", max_width=98)
        c.text(x + 52, 214, t("waits 25 s", "等 25 秒"), 14, 500, INK, "middle", max_width=98)
    c.box(32, 250, 236, 48, fill=GREY_BG, stroke=GREY, rx=8, dash=True)
    c.centered(32, 250, 236, 48, t("Request 201 waits in line", "第 201 个请求在排队"), zh, 16, 700, INK, 1)
    c.paragraph(288, 268, t("200 threads ÷ 25 s = 8 polls finished per second, with the CPU idle",
                            "200 个线程 ÷ 25 秒 = 每秒完成 8 次轮询，而 CPU 闲着"), 320, zh, size=15, fill=MUTED, max_lines=2)

    c.section(346, t("An event loop and a waiter table", "事件循环与等待表"), TEAL)
    for i in range(24):
        c.dot(44 + i * 24, 382, 6, TEAL_BG, TEAL)
    c.text(32, 416, t("Quiet sockets: memory, and no thread", "安静的套接字：占内存，不占线程"), 15, 500, MUTED, max_width=FULL)
    c.arrow(WIDTH / 2, 428, WIDTH / 2, 454, INK)
    c.card(32, 456, FULL, 66, t("Event loop on a few threads", "少量线程上的事件循环"),
           t("epoll or kqueue reports only sockets with work", "epoll 或 kqueue 只报告有事可做的套接字"), zh,
           color=TEAL, title_size=18, body_size=15, max_lines=1)
    c.arrow(WIDTH / 2, 524, WIDTH / 2, 550, INK)
    c.box(32, 552, FULL, 178, fill=TEAL_BG, stroke=TEAL, rx=12)
    c.text(48, 580, t("Waiter table, keyed by shop", "以门店为键的等待表"), 17, 700, TEAL, max_width=FULL - 32)
    cols = [48, 200, 400]
    heads = [t("key", "键"), t("cursor", "游标"), t("deadline in", "距截止时间")]
    for x, h in zip(cols, heads):
        c.text(x, 606, h, 14, 700, MUTED)
    for r, row in enumerate([("s1", "after 1041", "22 s"), ("s1", "after 1038", "4 s"), ("s7", "after 990", "13 s")]):
        y = 616 + r * 36
        c.box(44, y, FULL - 24, 30, fill=WHITE, stroke=FRAME, rx=6, width=1.4)
        for x, cell in zip(cols, row):
            c.text(x + 8, y + 21, cell, 15, 500, INK)
    c.text(32, 766, t("Three exits. The first to fire cancels the others.", "三个出口，最先触发的那个取消其余两个。"), 17, 700, INK, max_width=FULL)
    gw = (FULL - 28) / 3
    exits = [
        (t("Event", "事件到达"), t("wake, read the log, answer", "唤醒，读日志，回答"), TEAL, TEAL_BG),
        (t("Deadline", "到达截止时间"), t("empty answer with a new cursor", "空回答，附上新游标"), AMBER, AMBER_BG),
        (t("Client gone", "客户端离开"), t("free the entry, send nothing", "释放条目，不再回答"), RED, RED_BG),
    ]
    for i, (name, body, color, bg) in enumerate(exits):
        x = 32 + i * (gw + 14)
        c.card(x, 786, gw, 108, name, body, zh, color=color, fill=bg, title_size=18, body_size=15, max_lines=2)
    c.paragraph(32, 930, t("Register the waiter before reading the log. An event between the two steps then triggers a second read instead of being missed.",
                           "先登记等待者，再读日志。两步之间到达的事件会触发第二次读取，不会漏掉。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 3
def timeout_chain(fonts, zh):
    t = pick(zh)
    title = t("The shortest timer decides who answers", "最短的计时器决定由谁回答")
    c = Canvas(fonts, "timeout-chain", title,
               t("A healthy timeout order, a proxy limit that is too short, and the return burst after a broadcast.",
                 "健康的超时顺序、过短的代理上限，以及广播之后的集中返回。"))
    c.frame(title, t("Timers along the path of one quiet poll", "一次安静的轮询沿途的计时器"), zh)
    c.section(136, t("Healthy: the server is first", "健康：服务端最先到时"), TEAL)
    x0 = 190
    sx = lambda s: x0 + s * 5.2
    rows = [
        (t("Server hold", "服务端挂起"), 30, "20–30 s", TEAL, TEAL_BG),
        (t("Proxy limit", "代理上限"), 60, "60 s", AMBER, AMBER_BG),
        (t("Client limit", "客户端上限"), 75, "75 s", BLUE, BLUE_BG),
    ]
    for i, (name, end, label, color, bg) in enumerate(rows):
        y = 164 + i * 46
        c.text(32, y + 22, name, 17, 700, color, max_width=150)
        c.box(x0, y, sx(end) - x0, 32, fill=bg, stroke=color, rx=6)
        if i == 0:
            c.box(sx(20), y, sx(30) - sx(20), 32, fill=TEAL, stroke=TEAL, rx=6)
        c.text(sx(end) - 10 if i else sx(30) + 10, y + 22, label.replace("–", t(" to ", " 到 ")), 15, 700, color, "end" if i else "start")
    for s in range(0, 76, 15):
        c.line(sx(s), 304, sx(s), 310, MUTED, 1.5)
        c.text(sx(s), 328, f"{s} s", 14, 500, MUTED, "middle")
    c.text(32, 362, t("Every quiet cycle ends with a normal 200 and a new cursor.", "每个安静的周期都以正常的 200 和新游标结束。"), 16, 500, INK, max_width=FULL)

    c.section(410, t("Broken: a 15 s proxy limit under a 25 s hold", "错配：代理上限 15 秒，服务端挂起 25 秒"), RED)
    c.text(32, 460, t("Server hold", "服务端挂起"), 17, 700, TEAL, max_width=150)
    c.box(x0, 438, 25 * 6.6, 32, fill=WHITE, stroke=TEAL, rx=6, dash=True)
    c.text(x0 + 25 * 6.6 + 12, 460, t("never finishes", "永远等不到结束"), 15, 500, MUTED)
    c.text(32, 510, t("Proxy limit", "代理上限"), 17, 700, RED, max_width=150)
    for k in range(4):
        x = x0 + k * 15 * 6.6
        c.box(x + 1, 488, 15 * 6.6 - 3, 32, fill=RED_BG, stroke=RED, rx=6)
        c.text(x + 15 * 6.6 - 10, 510, "504", 15, 700, RED, "end")
    for s in range(0, 61, 15):
        c.line(x0 + s * 6.6, 530, x0 + s * 6.6, 536, MUTED, 1.5)
        c.text(x0 + s * 6.6, 554, f"{s} s", 14, 500, MUTED, "middle")
    c.paragraph(32, 588, t("Quiet clients send about 6,700 requests per second instead of 4,000, and each one ends in an error.",
                           "安静的客户端每秒发出约 6,700 个请求，原本是 4,000 个，而且每个都以错误结束。"), FULL, zh, size=16, fill=INK, max_lines=2)

    c.section(658, t("After a broadcast: 100,000 clients return", "一次广播之后：100,000 个客户端返回"), AMBER)
    base_y, w = 850, 270
    for x, name, color in [(32, t("All at once", "同时返回"), RED), (338, t("Random delay up to 5 s", "随机延迟，最多 5 秒"), TEAL)]:
        c.text(x, 698, name, 17, 700, color, max_width=w)
        c.line(x, base_y, x + w, base_y, MUTED, 2)
    c.box(38, 716, 12, base_y - 716, fill=RED, stroke=RED, rx=2)
    c.text(62, 736, t("500,000 per second", "每秒 500,000"), 16, 700, RED)
    c.text(62, 760, t("within 0.2 s", "集中在 0.2 秒内"), 15, 500, MUTED)
    c.box(344, base_y - 14, 250, 14, fill=TEAL, stroke=TEAL, rx=2)
    c.text(344, 812, t("20,000 per second", "每秒 20,000"), 16, 700, TEAL)
    for x in (32, 338):
        c.text(x + 6, base_y + 22, "0 s", 14, 500, MUTED)
        c.text(x + 256, base_y + 22, "5 s", 14, 500, MUTED, "middle")
    c.paragraph(32, 904, t("With a fixed hold, the spike returns every 25 seconds. Random holds spread it out.",
                           "挂起时长固定时，尖峰每 25 秒重来一次。随机的挂起时长会把它摊开。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 4
def scale_out(fonts, zh):
    t = pick(zh)
    title = t("The log holds events, the channel carries hints", "日志保存事件，通道传递提示")
    c = Canvas(fonts, "scale-out", title,
               t("Stateless poll nodes behind a load balancer, woken by hints and answering from a retained log.",
                 "负载均衡器后面的无状态轮询节点，由提示唤醒，从保留日志中读取并回答。"))
    c.frame(title, t("A poll waits on node B while its event enters elsewhere", "轮询在节点 B 上等待，事件却从别处进来"), zh)
    c.card(32, 124, FULL, 62, t("Publisher", "发布方"), t("head office creates label 1042 for shop s1", "总部为门店 s1 创建标签 1042"), zh,
           color=BLUE, title_size=18, body_size=15, max_lines=1)
    c.arrow(180, 188, 180, 242, BLUE)
    c.text(192, 222, t("1. append", "1. 追加"), 15, 700, BLUE)
    c.arrow(480, 188, 480, 242, AMBER)
    c.text(492, 222, t("2. hint", "2. 提示"), 15, 700, AMBER)
    c.box(32, 244, 316, 116, fill=BLUE_BG, stroke=BLUE, rx=12)
    c.text(48, 272, t("Retained log, shop s1", "保留日志，门店 s1"), 17, 700, BLUE, max_width=290)
    for k in range(6):
        old = k < 1
        new = k == 5
        x = 46 + k * 49
        c.box(x, 288, 45, 30, fill=TEAL_BG if new else GREY_BG if old else WHITE, stroke=TEAL if new else GREY if old else BLUE,
              rx=4, width=1.5, dash=old)
        c.text(x + 22.5, 308, str(1037 + k), 14, 700 if new else 500, TEAL if new else MUTED if old else INK, "middle")
    c.text(48, 346, t("events in commit order", "事件按提交顺序排列"), 14, 500, MUTED, max_width=290)
    c.card(364, 244, 244, 116, t("Wake channel", "唤醒通道"), t("\"s1 changed\", with no payload", "“s1 有变化”，不带载荷"), zh, color=AMBER, fill=AMBER_BG,
           title_size=17, body_size=15, max_lines=2)

    gw, gy = (FULL - 28) / 3, 432
    nodes = [(t("Node A", "节点 A"), t("holds s7, s9", "挂着 s7、s9")), (t("Node B", "节点 B"), t("holds s1", "挂着 s1")), (t("Node C", "节点 C"), t("holds s4", "挂着 s4"))]
    for i, (name, note) in enumerate(nodes):
        x = 32 + i * (gw + 14)
        c.card(x, gy, gw, 84, name, note, zh, color=TEAL if i == 1 else GREY, fill=TEAL_BG if i == 1 else WHITE,
               title_size=17, body_size=15, max_lines=1)
    c.arrow(392, 362, 392, gy - 3, AMBER)
    c.text(404, 402, t("3. wake", "3. 唤醒"), 15, 700, AMBER)
    c.arrow(266, 362, 266, gy - 3, BLUE)
    c.text(254, 402, t("4. read after 1041", "4. 读取 1041 之后"), 15, 700, BLUE, "end")
    for i in range(3):
        x = 32 + i * (gw + 14) + gw / 2
        if i == 1:
            c.arrow(x, gy + 86, x, 551, TEAL)
            c.text(x + 12, 540, t("5. answer", "5. 回答"), 15, 700, TEAL)
        else:
            c.line(x, gy + 86, x, 553, GREY, 2)
    c.box(32, 554, FULL, 44, fill=WHITE, stroke=FRAME, rx=10)
    c.centered(32, 554, FULL, 44, t("Load balancer: any poll can go to any node", "负载均衡：任何轮询都可以去任何节点"), zh, 16, 700, INK, 1)
    c.arrow(WIDTH / 2, 600, WIDTH / 2, 626, TEAL)
    c.box(32, 628, FULL, 44, fill=GREY_BG, stroke=GREY, rx=10)
    c.centered(32, 628, FULL, 44, t("Printers, each carrying its own cursor", "打印机，各自携带自己的游标"), zh, 16, 700, INK, 1)

    c.section(722, t("When a client returns", "客户端返回时"))
    bw = (FULL - 16) / 2
    c.card(32, 748, bw, 112, t("after=1039", "after=1039"), t("Inside the log. Any node returns 1040 to 1042.", "仍在日志内，任何节点都能返回 1040 到 1042。"), zh,
           color=TEAL, fill=TEAL_BG, title_size=18, body_size=15, max_lines=2)
    c.card(48 + bw, 748, bw, 112, t("after=200", "after=200"), t("Older than the log. Return 410, then load a snapshot.", "比日志更旧。返回 410，再加载快照。"), zh,
           color=RED, fill=RED_BG, title_size=18, body_size=15, max_lines=2)
    c.paragraph(32, 902, t("A lost hint costs only delay. The poll reaches its deadline, the client asks again, and the first read finds the event.",
                           "丢一个提示只会带来延迟。轮询到了截止时间，客户端再问一次，第一次读取就能找到事件。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 5
def transport_choice(fonts, zh):
    t = pick(zh)
    title = t("Five shapes of server updates", "服务端更新的五种形态")
    c = Canvas(fonts, "transport-choice", title,
               t("Short polling, long polling, SSE, WebSocket, and gRPC streaming or WebTransport compared by wire shape and fit.",
                 "按线路形态和适用场景比较短轮询、长轮询、SSE、WebSocket，以及 gRPC 流或 WebTransport。"))
    c.frame(title, t("Top line is the client, bottom line is the server", "上方的线是客户端，下方的线是服务端"), zh)
    rows = [
        (t("Short polling", "短轮询"), t("client asks on a timer", "客户端定时询问"), GREY, GREY_BG, "short",
         t("Loose freshness, few clients, any HTTP path", "新鲜度宽松，客户端少，任何 HTTP 路径")),
        (t("Long polling", "长轮询"), t("server answers late", "服务端晚些回答"), AMBER, AMBER_BG, "long",
         t("Sparse events, job pickup, unknown proxies", "稀疏事件，领取任务，未知的代理")),
        ("SSE", t("one open response", "一个打开的响应"), TEAL, TEAL_BG, "sse",
         t("Frequent text updates, proxies that do not buffer", "频繁的文本更新，代理不做缓冲")),
        ("WebSocket", t("both ways, one connection", "双向，一条连接"), BLUE, BLUE_BG, "ws",
         t("Client sends often, upgrade allowed on every hop", "客户端频繁发送，每一跳都允许升级")),
        (t("gRPC, WebTransport", "gRPC、WebTransport"), t("many streams, one session", "一个会话，多条流"), GREEN, GREEN_BG, "multi",
         t("HTTP/2 or HTTP/3 on the whole path", "整条路径支持 HTTP/2 或 HTTP/3")),
    ]
    y, h = 116, 116
    for name, note, color, bg, kind, fit in rows:
        c.box(32, y, FULL, h - 12, fill=bg, stroke=color, rx=12)
        ink = INK if color == GREY else color
        c.text(46, y + 46, name, 17, 700, ink, max_width=184)
        c.text(46, y + 70, note, 14, 500, MUTED, max_width=184)
        a, b, top, bottom = 238, 410, y + 24, y + 80
        c.line(a, top, b, top, INK, 2)
        c.line(a, bottom, b, bottom, INK, 2)
        down = lambda x, col=INK: c.arrow(x, top + 1, x, bottom - 2, col, 2, head=8)
        up = lambda x, col=TEAL: c.arrow(x, bottom - 1, x, top + 2, col, 2, head=8)
        if kind == "short":
            for k in range(5):
                down(a + 10 + k * 34); up(a + 20 + k * 34, TEAL if k == 3 else GREY)
        elif kind == "long":
            for s, e in ((8, 58), (70, 100), (112, 162)):
                down(a + s)
                c.box(a + s + 5, bottom - 6, e - s - 10, 12, fill=AMBER, stroke=AMBER, rx=3, width=1)
                up(a + e)
        elif kind == "sse":
            down(a + 8)
            c.box(a + 14, bottom - 6, 150, 12, fill=TEAL, stroke=TEAL, rx=3, width=1)
            for x in (34, 56, 92, 108, 124, 154):
                up(a + x)
        elif kind == "ws":
            c.box(a + 4, top - 5, 164, 10, fill=BLUE, stroke=BLUE, rx=3, width=1)
            c.box(a + 4, bottom - 5, 164, 10, fill=BLUE, stroke=BLUE, rx=3, width=1)
            for x, d in ((16, 1), (40, 0), (56, 0), (80, 1), (100, 0), (120, 1), (136, 1), (156, 0)):
                if d:
                    c.arrow(a + x, top + 6, a + x, bottom - 6, INK, 2, head=8)
                else:
                    c.arrow(a + x, bottom - 6, a + x, top + 6, TEAL, 2, head=8)
        else:
            for k in range(3):
                yy = top + 14 + k * 14
                c.line(a + 6, yy, b - 6, yy, GREEN, 5)
                for x in (24 + k * 12, 74 + k * 12, 122 + k * 12):
                    c.dot(a + x, yy, 4, WHITE, TEAL if (x + k) % 2 else INK)
        c.paragraph(424, y + 38, fit, 176, zh, size=14, fill=INK, max_lines=4, leading=1.36)
        y += h
    c.dot(44, y + 9, 5, INK); c.text(56, y + 14, t("from client", "来自客户端"), 14, 500, MUTED)
    c.dot(184, y + 9, 5, TEAL); c.text(196, y + 14, t("event from server", "来自服务端的事件"), 14, 500, MUTED)
    c.box(362, y, 24, 14, fill=AMBER, stroke=AMBER, rx=3); c.text(394, y + 14, t("held request", "挂起的请求"), 14, 500, MUTED)

    c.section(766, t("A starting point, by traffic for each client", "按每个客户端的流量选择起点"))
    gw = (FULL - 28) / 3
    picks = [
        (t("Long polling", "长轮询"), t("less than one event every few seconds", "每隔几秒不到一个事件"), AMBER, AMBER_BG),
        (t("Server stream", "服务端流"), t("events arrive several times per second", "每秒到达好几个事件"), TEAL, TEAL_BG),
        (t("Two way channel", "双向通道"), t("the client also sends often", "客户端也频繁发送"), BLUE, BLUE_BG),
    ]
    for i, (name, body, color, bg) in enumerate(picks):
        c.card(32 + i * (gw + 14), 792, gw, 112, name, body, zh, color=color, fill=bg, title_size=17, body_size=15, max_lines=3)
    c.paragraph(32, 938, t("If most polls come back with data, move one card to the right.", "如果大多数轮询都带回数据，就往右移一格。"),
                FULL, zh, size=15, fill=MUTED, max_lines=1)
    return c


FIGURES = [poll_timelines, server_waiters, timeout_chain, scale_out, transport_choice]


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fonts = Fonts(sys.argv[1])
    for figure in FIGURES:
        for lang in ("en", "zh"):
            figure(fonts, lang == "zh").save(lang)
            print(f"wrote {figure.__name__} ({lang})")


if __name__ == "__main__":
    main()
