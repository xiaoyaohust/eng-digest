"""Render the bilingual figures for the RPC, REST, and gRPC field note.

Usage, from site/:

    python scripts/illustrations/rpc-rest-and-grpc/generate.py /path/to/fonts

The canvas, font, and overflow checks come from ../server-sent-events/generate.py,
so the networking notes share one drawing style. The font directory and Python
packages are the same as described in that folder's README.md.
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

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/rpc-rest-and-grpc"
base.HEIGHTS = {
    "call-outcomes": 980,
    "http-exchange": 985,
    "grpc-on-http2": 1005,
    "deadline-budget": 985,
    "boundary-choice": 965,
}
FULL = WIDTH - 64  # usable width between the 32 px margins


# ---------------------------------------------------------------- Figure 1
def call_outcomes(fonts, zh):
    t = pick(zh)
    title = t("A local call, a remote call, a lost reply", "本地调用、远程调用与丢失的回答")
    c = Canvas(fonts, "call-outcomes", title,
               t("The path of a local call and a remote call, and three histories behind one timeout.",
                 "本地调用与远程调用的路径，以及同一次超时背后的三种经过。"))
    c.frame(title, t("Checkout buys a shipping label", "结账服务购买一张运单标签"), zh)
    c.section(136, t("Inside one process", "在同一个进程里"))
    c.box(32, 160, 200, 56, fill=BLUE_BG, stroke=BLUE)
    c.centered(32, 160, 200, 56, t("Checkout code", "结账代码"), zh, 18, 700, BLUE, 1)
    c.box(408, 160, 200, 56, fill=TEAL_BG, stroke=TEAL)
    c.centered(408, 160, 200, 56, "buyLabel()", zh, 18, 700, TEAL, 1)
    c.arrow(234, 176, 405, 176, INK)
    c.arrow(406, 202, 235, 202, TEAL)
    c.text(320, 168, t("call", "调用"), 15, 500, MUTED, "middle")
    c.text(320, 222, t("returns or throws", "返回或抛出异常"), 15, 500, MUTED, "middle")

    c.section(272, t("Across a network", "跨过网络"))
    cols = [(32, t("Caller machine", "调用方机器"), BLUE, BLUE_BG), (368, t("Server machine", "服务端机器"), TEAL, TEAL_BG)]
    for x, name, color, bg in cols:
        c.box(x, 294, 240, 236, fill=bg, stroke=color, rx=12)
        c.text(x + 120, 320, name, 16, 700, color, "middle", max_width=220)
    steps = [
        [t("Checkout code", "结账代码"), t("Client stub", "客户端存根"), t("Runtime", "运行时")],
        ["buyLabel()", t("Server stub", "服务端存根"), t("Runtime", "运行时")],
    ]
    for (x, _, color, _), names in zip(cols, steps):
        for i, name in enumerate(names):
            y = 336 + i * 64
            c.box(x + 20, y, 200, 44, stroke=color, rx=8)
            c.centered(x + 20, y, 200, 44, name, zh, 16, 700, INK, 1)
            if i:
                c.arrow(x + 90, y - 19, x + 90, y - 1, INK, 2, head=8) if x == 32 else c.arrow(x + 90, y - 1, x + 90, y - 19, INK, 2, head=8)
                c.arrow(x + 150, y - 1, x + 150, y - 19, TEAL, 2, head=8) if x == 32 else c.arrow(x + 150, y - 19, x + 150, y - 1, TEAL, 2, head=8)
    c.arrow(254, 478, 385, 478, INK)
    c.arrow(386, 498, 255, 498, TEAL)
    c.text(320, 462, t("request", "请求"), 14, 700, INK, "middle")
    c.text(320, 520, t("reply", "回答"), 14, 700, TEAL, "middle")
    c.text(32, 560, t("Stubs turn arguments into bytes and back. A call ID pairs each reply with its call.",
                      "存根把参数变成字节再变回来。调用标识把每个回答和它的调用配对。"), 14, 500, MUTED, max_width=FULL)

    c.section(608, t("One timeout, three histories", "同一次超时，三种经过"), RED)
    rows = [
        (t("Request lost", "请求丢失"), 0.35, t("not bought", "没有买"), GREY),
        (t("Server crashes", "服务端崩溃"), 1.0, t("partly done", "做了一半"), AMBER),
        (t("Reply lost", "回答丢失"), 1.65, t("bought", "已经买了"), RED),
    ]
    x0, x1 = 178, 440
    for i, (name, stop, state, color) in enumerate(rows):
        y = 648 + i * 68
        c.text(32, y + 14, name, 17, 700, INK, max_width=140)
        c.dot(x0, y + 8, 6, BLUE)
        c.dot(x1, y + 8, 6, TEAL)
        end = x0 + (x1 - x0) * min(stop, 1)
        if stop < 1:
            c.line(x0 + 10, y, end - 10, y, INK, 2.2)
        else:
            c.arrow(x0 + 10, y, x1 - 9, y, INK, 2.2)
        mx, my = (end, y) if stop < 1 else (x1, y + 8) if stop == 1 else (x1 - (x1 - x0) * 0.6, y + 18)
        if stop > 1:
            c.line(x1 - 10, y + 18, mx + 10, y + 18, TEAL, 2.2)
        c.line(mx - 7, my - 7, mx + 7, my + 7, RED, 3)
        c.line(mx - 7, my + 7, mx + 7, my - 7, RED, 3)
        c.box(468, y - 12, 140, 40, fill={GREY: GREY_BG, AMBER: AMBER_BG, RED: RED_BG}[color], stroke=color, rx=8)
        c.centered(468, y - 12, 140, 40, state, zh, 16, 700, INK if color == GREY else color, 1)
    c.text(x0, 852, t("checkout", "结账"), 14, 500, MUTED, "middle")
    c.text(x1, 852, t("shipping", "物流"), 14, 500, MUTED, "middle")
    c.box(32, 872, FULL, 74, fill=RED_BG, stroke=RED, rx=12)
    c.centered(32, 872, FULL, 74, t("Checkout sees the same timeout each time. Repeating is safe only if the label carries a key that shipping remembers.",
                                    "三种情况下结账服务看到的超时都一样。只有标签带着物流服务记得的键，重复请求才安全。"), zh, 16, 700, INK, 2)
    return c


# ---------------------------------------------------------------- Figure 2
def http_exchange(fonts, zh):
    t = pick(zh)
    title = t("A request that every hop can read", "沿途每一跳都读得懂的请求")
    c = Canvas(fonts, "http-exchange", title,
               t("What intermediaries learn from an HTTP request, how a cache answers a read, and how a key makes a purchase repeatable.",
                 "中间设备能从 HTTP 请求里知道什么，缓存怎样回答读取，以及键怎样让购买可以重复请求。"))
    c.frame(title, t("One quote to read, one label to buy", "读取一个报价，购买一张标签"), zh)
    c.section(136, t("What the message says by itself", "消息自己说明了什么"))
    rows = [
        ("GET", t("a safe read, may be repeated", "安全的读取，可以重复"), TEAL),
        ("/v1/orders/1042/quote", t("which resource", "哪个资源"), BLUE),
        ("Accept: application/json", t("which format to return", "返回哪种格式"), BLUE),
        ('If-None-Match: "q-77"', t("the copy already held", "手里已有的那份副本"), AMBER),
    ]
    for i, (code, note, color) in enumerate(rows):
        y = 160 + i * 42
        c.box(32, y, 290, 34, fill={TEAL: TEAL_BG, BLUE: BLUE_BG, AMBER: AMBER_BG}[color], stroke=color, rx=7, width=1.5)
        c.text(44, y + 23, code, 15, 700, color, max_width=270, mono=True)
        c.text(338, y + 23, note, 16, 500, INK, max_width=268)

    c.section(368, t("A shared cache answers reads of a public list", "共享缓存回答对公开列表的读取"), TEAL)
    xs = [100, 320, 540]
    names = [t("Clients", "客户端"), t("Cache", "缓存"), t("Origin", "源站")]
    for x, name in zip(xs, names):
        c.box(x - 68, 392, 136, 38, stroke=BLUE, fill=BLUE_BG, rx=8)
        c.centered(x - 68, 392, 136, 38, name, zh, 17, 700, BLUE, 1)
        c.line(x, 432, x, 604, FRAME, 2)
    c.arrow(xs[0] + 4, 462, xs[1] - 4, 462, INK); c.text(210, 454, "GET /levels", 15, 700, INK, "middle")
    c.arrow(xs[1] - 4, 488, xs[0] + 4, 488, TEAL); c.text(210, 508, t("200 from the copy", "200，来自副本"), 14, 700, TEAL, "middle")
    c.text(334, 478, t("fresh: the origin is idle", "仍新鲜：源站无事可做"), 15, 500, MUTED, max_width=272)
    c.arrow(xs[0] + 4, 546, xs[1] - 4, 546, INK); c.text(210, 538, "GET /levels", 15, 700, INK, "middle")
    c.arrow(xs[1] + 4, 552, xs[2] - 4, 552, AMBER); c.text(430, 544, t("still s-12?", "还是 s-12 吗？"), 15, 700, AMBER, "middle")
    c.arrow(xs[2] - 4, 578, xs[1] + 4, 578, AMBER); c.text(430, 598, t("304, no body", "304，没有响应体"), 14, 700, AMBER, "middle")
    c.arrow(xs[1] - 4, 584, xs[0] + 4, 584, TEAL); c.text(210, 604, "200", 14, 700, TEAL, "middle")
    c.text(32, 636, t("Stale: one short question replaces a full transfer.", "已过期：一次简短的询问代替整份传输。"), 15, 500, MUTED, max_width=FULL)

    c.section(684, t("A purchase needs a key", "购买需要一个键"), RED)
    cx, sx = 130, 420
    for x, name in ((cx, t("Checkout", "结账服务")), (sx, t("Shipping", "物流服务"))):
        c.box(x - 80, 706, 160, 36, stroke=BLUE, fill=BLUE_BG, rx=8)
        c.centered(x - 80, 706, 160, 36, name, zh, 16, 700, BLUE, 1)
        c.line(x, 744, x, 896, FRAME, 2)
    c.arrow(cx + 4, 774, sx - 4, 774, INK); c.text(275, 766, t("POST, key 7f3a", "POST，键 7f3a"), 15, 700, INK, "middle")
    c.card(438, 750, 170, 58, t("buys the label", "买下标签"), t("saves the result", "保存结果"), zh, color=TEAL, fill=TEAL_BG, title_size=15, body_size=14, max_lines=1)
    c.line(sx - 4, 802, 292, 802, TEAL, 2.4)
    c.line(269, 795, 283, 809, RED, 3); c.line(269, 809, 283, 795, RED, 3)
    c.text(258, 807, t("reply lost", "回答丢失"), 14, 700, RED, "end")
    c.arrow(cx + 4, 848, sx - 4, 848, INK); c.text(275, 840, t("POST, key 7f3a", "POST，键 7f3a"), 15, 700, INK, "middle")
    c.card(438, 822, 170, 58, t("key is known", "认得这个键"), t("buys nothing", "不再购买"), zh, color=AMBER, fill=AMBER_BG, title_size=15, body_size=14, max_lines=1)
    c.arrow(sx - 4, 876, cx + 4, 876, TEAL); c.text(275, 896, t("201, the saved result", "201，保存的结果"), 14, 700, TEAL, "middle")
    c.paragraph(32, 934, t("Generic software understands the method and the freshness rules. Only shipping understands the key.",
                           "通用软件理解方法和新鲜度规则，只有物流服务理解这个键。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 3
def grpc_on_http2(fonts, zh):
    t = pick(zh)
    title = t("One gRPC call on one HTTP/2 stream", "一条 HTTP/2 流上的一次 gRPC 调用")
    c = Canvas(fonts, "grpc-on-http2", title,
               t("Frames of a unary call, the flow control window, and how long connections affect load balancing.",
                 "一元调用的各个帧、流控窗口，以及长连接对负载均衡的影响。"))
    c.frame(title, t("Frames in order, then what a shared connection does", "依次发送的帧，以及共用一条连接的后果"), zh)
    c.section(136, t("GetQuote on stream 5", "流 5 上的 GetQuote"))
    c.text(118, 172, t("Client", "客户端"), 17, 700, BLUE, "middle")
    c.text(522, 172, t("Server", "服务端"), 17, 700, TEAL, "middle")
    c.line(40, 184, 40, 494, BLUE, 3)
    c.line(600, 184, 600, 494, TEAL, 3)
    frames = [
        ("HEADERS", t("path, grpc-timeout = 800m", "路径，grpc-timeout = 800m"), True, BLUE, BLUE_BG),
        ("DATA", t("5 byte prefix + 17 byte message", "5 字节前缀 + 17 字节消息"), True, BLUE, BLUE_BG),
        ("HEADERS", ":status = 200", False, TEAL, TEAL_BG),
        ("DATA", t("5 byte prefix + 14 byte message", "5 字节前缀 + 14 字节消息"), False, TEAL, TEAL_BG),
        ("HEADERS", t("trailer: grpc-status = 0", "尾部：grpc-status = 0"), False, AMBER, AMBER_BG),
    ]
    for i, (kind, note, out, color, bg) in enumerate(frames):
        y = 188 + i * 62
        x = 62 if out else 122
        c.box(x, y, 456, 44, fill=bg, stroke=color, rx=8)
        c.text(x + 14, y + 28, kind, 16, 700, color, mono=True)
        c.text(x + 112, y + 28, note, 16, 500, INK, max_width=334)
        if out:
            c.arrow(520, y + 22, 596, y + 22, color)
        else:
            c.arrow(120, y + 22, 44, y + 22, color)
    c.text(32, 520, t("The result of the call arrives last. The HTTP status left before the reply did.",
                      "调用的结果最后才到。HTTP 状态比回答的内容更早发出。"),
           14, 500, MUTED, max_width=FULL)

    c.section(566, t("Flow control: credit for DATA frames", "流控：DATA 帧的额度"), AMBER)
    c.box(32, 588, 400, 36, fill=WHITE, stroke=AMBER, rx=6)
    c.box(32, 588, 290, 36, fill=AMBER_BG, stroke=AMBER, rx=6)
    c.text(177, 612, t("sent, not yet read", "已发送，尚未读取"), 15, 700, AMBER, "middle")
    c.text(377, 612, t("credit left", "剩余额度"), 15, 700, INK, "middle")
    c.text(446, 604, t("65,535 bytes", "65,535 字节"), 15, 700, INK, max_width=162)
    c.text(446, 623, t("initial window", "初始窗口"), 14, 500, MUTED, max_width=162)
    c.text(32, 650, t("At zero the sender waits. HEADERS frames are not counted.", "额度为零时发送方等待。HEADERS 帧不计入。"), 14, 500, MUTED, max_width=FULL)

    c.section(696, t("Three clients, ten servers", "三个客户端，十台服务端"))
    pw = 276
    for px, name, color, bg in ((32, t("Layer 4 balancer", "四层负载均衡"), RED, RED_BG), (332, t("Balanced per call", "按调用均衡"), TEAL, TEAL_BG)):
        c.box(px, 718, pw, 208, fill=WHITE, stroke=color, rx=12)
        c.text(px + pw / 2, 744, name, 17, 700, color, "middle", max_width=pw - 20)
        cl = [px + 58 + k * 80 for k in range(3)]
        sv = [px + 21 + k * 26 for k in range(10)]
        used = {1: 0, 4: 1, 8: 2} if color == RED else None
        c.box(px + 30, 806, pw - 60, 24, fill=bg, stroke=color, rx=6, width=1.4)
        for k, x in enumerate(cl):
            c.line(x, 778, x, 805, INK, 2)
            c.dot(x, 770, 9, BLUE_BG, BLUE)
        for k, x in enumerate(sv):
            hot = used is None or k in used
            if hot:
                c.line(max(px + 34, min(px + pw - 34, x)), 831, x, 866, color, 2)
            c.box(x - 9, 868, 18, 24, fill=(bg if hot else GREY_BG), stroke=(color if hot else GREY), rx=4, width=1.5)
        c.text(px + pw / 2, 914, t("3 busy, 7 idle", "3 台忙，7 台闲") if color == RED else t("10 share the calls", "10 台分担调用"),
               15, 700, INK, "middle", max_width=pw - 20)
    c.paragraph(32, 956, t("A layer 4 balancer places each connection once. New servers stay empty until clients reconnect. A proxy or the client itself can place every call.",
                           "四层均衡器只为每条连接选一次位置，新服务端要等客户端重连才有流量。代理或客户端自己可以为每次调用选择位置。"),
                FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 4
def deadline_budget(fonts, zh):
    t = pick(zh)
    title = t("A budget that shrinks at every hop", "每一跳都在缩小的预算")
    c = Canvas(fonts, "deadline-budget", title,
               t("An 800 millisecond deadline across three calls, cancellation after it expires, and retry amplification.",
                 "800 毫秒的截止时间穿过三次调用，过期之后的取消，以及重试放大。"))
    c.frame(title, t("One quote, three calls, 800 ms in total", "一个报价，三次调用，总共 800 毫秒"), zh)
    c.section(136, t("Time left when each call starts", "每次调用开始时剩下的时间"))
    x0, x1 = 172, 600
    sx = lambda ms: x0 + (x1 - x0) * ms / 800
    rows = [
        (t("Checkout", "结账"), 0, 50, 800, BLUE, BLUE_BG),
        (t("Shipping", "物流"), 50, 120, 750, TEAL, TEAL_BG),
        (t("Pricing", "计价"), 170, 80, 630, GREEN, GREEN_BG),
        (t("Carrier adapter", "承运商适配"), 250, 0, 550, AMBER, AMBER_BG),
    ]
    for i, (name, start, own, left, color, bg) in enumerate(rows):
        y = 164 + i * 58
        c.text(32, y + 24, name, 16, 700, color, max_width=136)
        c.box(sx(start), y, sx(800) - sx(start), 36, fill=bg, stroke=color, rx=6)
        if own:
            c.box(sx(start), y, sx(own) - sx(0), 36, fill=color, stroke=color, rx=6)
            c.text(sx(start + own) + 8, y + 24, t(f"{own} ms own work", f"自身 {own} 毫秒"), 14, 500, INK)
        c.text(592, y + 24, t(f"{left} ms left", f"剩 {left} 毫秒"), 15, 700, color, "end")
        if i < 3:
            c.arrow(sx(start + own), y + 38, sx(start + own), y + 57, INK, 2, head=8)
    for ms in range(0, 801, 200):
        c.line(sx(ms), 396, sx(ms), 402, MUTED, 1.5)
        c.text(sx(ms), 420, f"{ms}", 14, 500, MUTED, "middle")
    c.text(32, 420, t("ms since the start", "起始后的毫秒数"), 14, 500, MUTED, max_width=134)

    c.section(470, t("When the budget runs out", "预算用完之后"), RED)
    gw, names = 126, [t("Checkout", "结账"), t("Shipping", "物流"), t("Pricing", "计价"), t("Adapter", "适配器")]
    for i, name in enumerate(names):
        x = 32 + i * (gw + 24)
        ignores = i == 3
        color, bg = (RED, RED_BG) if ignores else (TEAL, TEAL_BG)
        c.box(x, 496, gw, 66, fill=bg, stroke=color, rx=10, dash=ignores)
        c.text(x + gw / 2, 522, name, 16, 700, color, "middle", max_width=gw - 10)
        note = [t("stops waiting", "停止等待"), t("stops", "停下"), t("stops", "停下"), t("keeps working", "继续工作")][i]
        c.text(x + gw / 2, 546, note, 15, 500, INK, "middle", max_width=gw - 8)
        if i < 3:
            c.arrow(x + gw + 2, 529, x + gw + 22, 529, RED, 2.2, head=8)
    c.text(32, 590, t("Arrows carry the cancel signal. A handler has to check for it.", "箭头传递取消信号，处理函数必须主动检查它。"), 15, 500, INK, max_width=FULL)
    bw = (FULL - 16) / 2
    c.card(32, 610, bw, 82, t("Cancel", "取消"), t("saves work, undoes nothing already done", "省下后续工作，已做的不会撤销"), zh, color=TEAL, fill=TEAL_BG,
           title_size=17, body_size=15, max_lines=2)
    c.card(48 + bw, 610, bw, 82, t("Retry", "重试"), t("adds work, and may do it twice without a key", "增加工作，没有键时可能做两遍"), zh, color=AMBER, fill=AMBER_BG,
           title_size=17, body_size=15, max_lines=2)

    c.section(742, t("Three attempts at each layer", "每一层都尝试三次"), AMBER)
    for px, name, counts, color in ((32, t("Every layer retries", "每一层都重试"), (3, 9, 27), RED), (332, t("Only the last layer retries", "只有最后一层重试"), (1, 1, 3), TEAL)):
        c.text(px, 780, name, 16, 700, color, max_width=276)
        for k, count in enumerate(counts):
            y = 794 + k * 36
            c.text(px, y + 18, t(f"layer {k + 1}", f"第 {k + 1} 层"), 14, 500, MUTED)
            step = 190 / 27
            for m in range(count):
                c.box(px + 56 + m * step, y + 4, step - 1.6, 18, fill=color, stroke=color, rx=1, width=0.4)
            c.text(px + 56 + count * step + 6, y + 19, str(count), 15, 700, color)
    c.paragraph(32, 938, t("The deadline should cover all attempts together, and a budget should cap the extra calls.",
                           "截止时间应当覆盖全部尝试，额外的调用应当有预算上限。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 5
def boundary_choice(fonts, zh):
    t = pick(zh)
    title = t("Four goals compete at one boundary", "一个边界上，四个目标相互竞争")
    c = Canvas(fonts, "boundary-choice", title,
               t("How directly an HTTP API, Connect, and gRPC serve four goals, and a layout that uses more than one.",
                 "HTTP API、Connect 与 gRPC 对四个目标的支持程度，以及一种混合使用的布局。"))
    c.frame(title, t("Pick the first goal, then accept what it costs", "先选定第一目标，再接受它的代价"), zh)
    heads = [t("HTTP API", "HTTP API"), "Connect", "gRPC"]
    hx = [318, 430, 542]
    for x, h in zip(hx, heads):
        c.text(x, 134, h, 17, 700, BLUE, "middle")
    c.line(32, 146, 608, 146, FRAME, 1.5)
    # 3 = built in, 2 = with limits, 1 = needs an extra component
    goals = [
        (t("Browsers and shared caches", "浏览器与共享缓存"), (3, 2, 1)),
        (t("Streams in both directions", "双向的流"), (1, 2, 3)),
        (t("Schema and generated clients", "模式与生成的客户端"), (2, 3, 3)),
        (t("A person with curl", "人直接用 curl"), (3, 3, 1)),
    ]
    style = {3: (TEAL, TEAL_BG), 2: (AMBER, AMBER_BG), 1: (GREY, GREY_BG)}
    notes = [
        (t("native", "原生支持"), t("GET calls", "GET 调用"), t("translator", "需要转换")),
        (t("WebSocket", "WebSocket"), t("not all paths", "视路径而定"), t("built in", "内建")),
        (t("if enforced", "需要强制执行"), t("built in", "内建"), t("built in", "内建")),
        (t("native", "原生支持"), t("unary calls", "一元调用"), t("own tool", "专用工具")),
    ]
    for i, ((goal, marks), row) in enumerate(zip(goals, notes)):
        y = 162 + i * 74
        c.paragraph(32, y + 27 if len(c.wrap(goal, 17, 700, 220, zh)) > 1 else y + 38, goal, 220, zh, size=17, weight=700, max_lines=2)
        for x, mark, note in zip(hx, marks, row):
            color, bg = style[mark]
            c.box(x - 51, y, 102, 60, fill=bg, stroke=color, rx=8, width=1.5)
            for k in range(3):
                c.dot(x - 16 + k * 16, y + 19, 5, color if k < mark else WHITE, color)
            c.text(x, y + 47, note, 14, 500, INK, "middle", max_width=98)
    ly = 478
    for x, mark, label in ((32, 3, t("part of the design", "设计自带")), (222, 2, t("with limits", "有限制")), (380, 1, t("needs another component", "需要另加组件"))):
        color, _ = style[mark]
        for k in range(3):
            c.dot(x + 6 + k * 13, ly - 5, 4.5, color if k < mark else WHITE, color)
        c.text(x + 46, ly, label, 14, 500, MUTED)

    c.section(528, t("One system, several boundaries", "一个系统，多个边界"))
    bw = 180
    for k, (name, note) in enumerate([(t("Browsers", "浏览器"), t("cookies, caches", "cookie、缓存")), (t("Partners", "合作方"), t("any language", "任何语言")), (t("Scripts", "脚本"), "curl")]):
        x = 32 + k * (bw + 18)
        c.card(x, 552, bw, 60, name, note, zh, color=BLUE, fill=BLUE_BG, title_size=16, body_size=14, max_lines=1)
        c.arrow(x + bw / 2, 614, x + bw / 2, 654, BLUE)
    c.text(332, 639, t("HTTP API, JSON", "HTTP API，JSON"), 14, 700, BLUE)
    c.card(32, 656, FULL, 66, t("Gateway", "网关"), t("identity, limits, translation, public version", "身份、限流、转换、公开版本"), zh, color=AMBER, fill=AMBER_BG,
           title_size=17, body_size=15, max_lines=1)
    c.arrow(WIDTH / 2, 724, WIDTH / 2, 764, TEAL)
    c.text(332, 749, t("gRPC, deadline attached", "gRPC，带截止时间"), 14, 700, TEAL)
    c.box(32, 766, 420, 92, fill=TEAL_BG, stroke=TEAL, rx=12)
    for k, name in enumerate([t("Shipping", "物流"), t("Pricing", "计价"), t("Tracking", "追踪")]):
        x = 48 + k * 134
        c.box(x, 788, 118, 48, stroke=TEAL, rx=8)
        c.centered(x, 788, 118, 48, name, zh, 16, 700, TEAL, 1)
        if k:
            c.arrow(x - 15, 812, x - 1, 812, TEAL, 2, head=7)
    c.arrow(454, 812, 476, 812, GREY, 2.2, head=8)
    c.card(478, 766, 130, 92, t("Queue", "队列"), t("work nobody waits for", "无人等待的工作"), zh, color=GREY, fill=GREY_BG, title_size=16, body_size=14, max_lines=2)
    c.paragraph(32, 894, t("The public contract changes slowly and serves strangers. The internal contract changes often and serves teams that share a build. Rank the goals for each boundary on its own.",
                           "公开的契约变化慢，服务的是陌生人。内部的契约变化快，服务的是共用构建流程的团队。每个边界应当单独给目标排序。"),
                FULL, zh, size=15, fill=MUTED, max_lines=3)
    return c


FIGURES = [call_outcomes, http_exchange, grpc_on_http2, deadline_budget, boundary_choice]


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
