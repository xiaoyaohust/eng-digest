"""Render the bilingual figures for the timeouts field note.

Usage, from site/:

    python scripts/illustrations/timeouts/generate.py /path/to/fonts

The canvas, font, and overflow checks come from ../server-sent-events/generate.py,
so the networking notes share one drawing style. The font directory and Python
packages are the same as described in that folder's README.md.
"""
from math import cos, erf, log, log10, pi, sin, sqrt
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

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/timeouts"
base.HEIGHTS = {name: 1000 for name in ("budget", "timers", "propagation", "outcomes", "two-sided")}
FULL = WIDTH - 64  # usable width between the 32 px margins


def false_timeout_share(limit_ms, median=20, p99=200):
    """Share of calls slower than the limit for a lognormal latency with this median and p99."""
    sigma = log(p99 / median) / 2.3263478740408408
    return 0.5 * (1 - erf(log(limit_ms / median) / sigma / sqrt(2)))


# ---------------------------------------------------------------- Figure 1
def budget(fonts, zh):
    t = pick(zh)
    title = t("One request, many timers", "一个请求，许多计时器")
    c = Canvas(fonts, "budget", title,
               t("Limits on each phase under one deadline, nested limits on the server, and a body that trickles.",
                 "一个截止时间之下的各阶段时限、服务端的嵌套时限，以及缓慢滴出的响应体。"))
    c.frame(title, t("All limits in milliseconds", "所有时限的单位都是毫秒"), zh)

    c.section(136, t("Limits at the client, end to end", "客户端的时限，首尾相接"))
    x0, x1 = 170, 600
    sx = lambda ms: x0 + (x1 - x0) * ms / 1350
    c.text(32, 180, t("Deadline", "截止时间"), 16, 700, TEAL)
    c.box(sx(0), 160, sx(1000) - sx(0), 30, fill=TEAL_BG, stroke=TEAL, rx=6)
    c.text(sx(500), 181, "1,000", 16, 700, TEAL, "middle")
    phases = [
        (t("Pool wait", "等待连接池"), 100), (t("DNS", "DNS"), 150), (t("TCP connect", "TCP 连接"), 250),
        (t("TLS", "TLS"), 250), (t("Headers", "响应头"), 600),
    ]
    start = 0
    for i, (name, limit) in enumerate(phases):
        y = 208 + i * 38
        end = start + limit
        c.text(32, y + 20, name, 16, 500, max_width=130)
        inside = min(end, 1000)
        c.box(sx(start), y, sx(inside) - sx(start), 28, fill=BLUE_BG, stroke=BLUE, rx=5)
        if end > 1000:
            c.box(sx(1000), y, sx(end) - sx(1000), 28, fill=RED_BG, stroke=RED, rx=5, dash=True)
            c.text(sx((start + 1000) / 2), y + 20, "600", 15, 700, BLUE, "middle")
        elif limit >= 150:
            c.text(sx((start + end) / 2), y + 20, str(limit), 15, 700, BLUE, "middle")
        else:
            c.text(sx(end) + 8, y + 20, str(limit), 15, 700, BLUE)
        start = end
    c.line(sx(1000), 152, sx(1000), 402, RED, 2.4, dash=True)
    c.text(32, 428, t("The five limits allow 1,350. The deadline stops the request at 1,000.",
                      "五个时限加起来允许 1,350，截止时间让请求停在 1,000。"), 15, 500, INK, max_width=FULL)

    c.section(478, t("Inside the 600 for headers", "等待响应头的 600 里面"), AMBER)
    nested = [
        (t("Client waits for headers", "客户端等待响应头"), 600, BLUE, BLUE_BG),
        (t("Handler", "处理函数"), 550, AMBER, AMBER_BG),
        (t("Database statement", "数据库语句"), 400, TEAL, TEAL_BG),
        (t("Lock wait", "等待锁"), 100, RED, RED_BG),
    ]
    for i, (name, limit, color, bg) in enumerate(nested):
        y = 502 + i * 42
        width = FULL * limit / 600
        c.box(32, y, width, 34, fill=bg, stroke=color, rx=7)
        if limit > 100:
            c.text(46, y + 23, name, 16, 700, color, max_width=width - 80)
            c.text(32 + width - 12, y + 23, str(limit), 16, 700, color, "end")
        else:
            c.text(32 + width / 2, y + 23, str(limit), 16, 700, color, "middle")
            c.text(32 + width + 12, y + 23, name, 16, 700, color)
    c.text(32, 694, t("The innermost limit fires first and names the cause.", "最里面的时限最先触发，也最能说明原因。"),
           15, 500, INK, max_width=FULL)

    c.section(744, t("A body that trickles, gap limit 200", "缓慢滴出的响应体，间隔时限 200"), RED)
    bx = lambda ms: 48 + 540 * ms / 1620
    c.line(bx(0), 806, bx(1000), 806, BLUE, 2.4)
    c.line(bx(1000), 806, bx(1620), 806, GREY, 2, dash=True)
    for k in range(10):
        ms = k * 180
        alive = ms <= 1000
        c.dot(bx(ms), 806, 8, BLUE if alive else GREY_BG, None if alive else GREY)
        if k < 5:
            c.text(bx(ms + 90), 792, "180", 14, 500, MUTED, "middle")
    c.line(bx(1000), 774, bx(1000), 838, RED, 2.6, dash=True)
    c.text(bx(1000) + 10, 836, t("deadline", "截止时间"), 15, 700, RED)
    c.text(48, 840, t("one piece of data", "一小段数据"), 14, 500, MUTED)
    c.box(32, 870, FULL, 84, stroke=FRAME, rx=10)
    c.text(48, 902, t("Gap limit: restarts at every piece and never fires", "间隔时限：每来一段就重新计时，从不触发"), 16, 700, BLUE, max_width=FULL - 30)
    c.text(48, 934, t("Overall deadline: the only limit on the total", "整体截止时间：唯一约束总时长的时限"), 16, 700, RED, max_width=FULL - 30)
    return c


# ---------------------------------------------------------------- Figure 2
def timers(fonts, zh):
    t = pick(zh)
    title = t("Where a timeout is stored", "超时存放在哪里")
    c = Canvas(fonts, "timers", title,
               t("A minimum heap, a timing wheel, a hierarchy of wheels, and an event loop with a late timer.",
                 "最小堆、时间轮、分层时间轮，以及计时器迟到的事件循环。"))
    c.frame(title, t("Most entries are removed before they fire", "大多数条目在触发之前就被移除"), zh)

    c.box(32, 114, 280, 270, stroke=AMBER, rx=12)
    c.text(172, 142, t("Minimum heap", "最小堆"), 18, 700, AMBER, "middle")
    nodes = [(172, 180, "12"), (107, 232, "31"), (237, 232, "25"), (74, 288, "90"), (140, 288, "55"), (204, 288, "60"), (270, 288, "40")]
    for parent, child in ((0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)):
        hot = child in (2, 6)
        c.line(nodes[parent][0], nodes[parent][1], nodes[child][0], nodes[child][1], AMBER if hot else GREY, 3 if hot else 1.8)
    for i, (x, y, label) in enumerate(nodes):
        hot = i in (0, 2, 6)
        c.dot(x, y, 19, AMBER_BG if hot else WHITE, AMBER if hot else GREY)
        c.text(x, y + 6, label, 15, 700, AMBER if hot else INK, "middle")
    c.text(172, 338, t("insert walks one path", "插入只走一条路径"), 15, 500, INK, "middle", max_width=264)
    c.text(172, 362, t("200,000 timers: 18 levels", "200,000 个计时器：18 层"), 15, 500, MUTED, "middle", max_width=264)

    c.box(328, 114, 280, 270, stroke=TEAL, rx=12)
    c.text(468, 142, t("Timing wheel, 64 slots", "时间轮，64 格"), 18, 700, TEAL, "middle", max_width=264)
    cx, cy = 468, 236
    for k in range(64):
        a = 2 * pi * k / 64 - pi / 2
        hot = k == 20
        r1, r2 = 54, 82 if hot else 74
        c.line(cx + r1 * cos(a), cy + r1 * sin(a), cx + r2 * cos(a), cy + r2 * sin(a), TEAL if hot or k == 0 else GREY, 5 if hot else (4 if k == 0 else 2))
    c.arrow(cx, cy, cx, cy - 48, INK, 2.6)
    c.text(cx, cy + 22, t("now", "现在"), 14, 700, INK, "middle")
    a = 2 * pi * 20 / 64 - pi / 2
    c.text(cx + 92 * cos(a), cy + 92 * sin(a) + 8, "+20", 15, 700, TEAL)
    c.text(468, 338, t("insert goes straight to a slot", "插入直接落到某一格"), 15, 500, INK, "middle", max_width=264)
    c.text(468, 362, t("the same cost at any size", "无论多少，代价相同"), 15, 500, MUTED, "middle", max_width=264)

    c.section(430, t("A timer for 1,500 ms in three wheels", "1,500 毫秒的计时器与三层时间轮"))
    rows = [(t("slots of 1 ms", "每格 1 毫秒"), t("reaches 64 ms", "覆盖 64 毫秒"), None),
            (t("slots of 64 ms", "每格 64 毫秒"), t("reaches 4 seconds", "覆盖约 4 秒"), 23),
            (t("slots of about 4 s", "每格约 4 秒"), t("reaches 4 minutes", "覆盖约 4 分钟"), None)]
    cell = FULL / 64
    for i, (name, reach, hot) in enumerate(rows):
        y = 470 + i * 62
        c.text(32, y, name, 15, 700)
        c.text(608, y, reach, 15, 500, MUTED, "end")
        for k in range(64):
            on = k == hot
            c.box(32 + k * cell, y + 9, cell - 1.6, 22, fill=TEAL if on else GREY_BG, stroke=TEAL if on else GREY, rx=1.5, width=0.9)
        if hot is not None:
            c.text(32 + (hot + 1.6) * cell, y - 1, t("slot 23", "第 23 格"), 15, 700, TEAL)
    c.text(32, 648, t("1,500 / 64 = 23.4. Some wheels move it down later. Linux fires it from here.",
                      "1,500 / 64 = 23.4。有的实现之后会把它下移，Linux 就在这里触发。"), 14, 500, MUTED, max_width=FULL)

    c.section(696, t("The loop that has to look", "负责查看的循环"), BLUE)
    steps = [t("nearest\ndeadline", "最近的\n到期时间"), "epoll_wait", t("ready\nsockets", "就绪的\n套接字"), t("expired\ntimers", "到期的\n计时器")]
    for i, name in enumerate(steps):
        x = 32 + i * 150
        c.box(x, 722, 126, 56, fill=BLUE_BG, stroke=BLUE, rx=8)
        c.centered(x, 722, 126, 56, name, zh, 16, 700, BLUE, 2)
        if i:
            c.arrow(x - 23, 750, x - 2, 750, BLUE, 2.2, head=8)
    c.line(545, 780, 545, 798, BLUE, 2.2)
    c.line(545, 798, 95, 798, BLUE, 2.2)
    c.arrow(95, 798, 95, 781, BLUE, 2.2, head=8)

    sx = lambda ms: 48 + 520 * ms / 400
    c.box(sx(0), 846, sx(300) - sx(0), 34, fill=RED_BG, stroke=RED, rx=6)
    c.text(sx(200), 869, t("one callback computes", "一个回调在计算"), 16, 700, RED, "middle", max_width=250)
    c.line(sx(100), 832, sx(100), 896, INK, 2.4, dash=True)
    c.text(sx(100), 824, t("due at 100", "应在 100 触发"), 15, 700, INK, "middle")
    c.line(sx(300), 832, sx(300), 896, RED, 2.6)
    c.text(sx(300), 824, t("fires at 300", "在 300 才触发"), 15, 700, RED, "middle")
    c.line(sx(0), 896, sx(400), 896, MUTED, 1.8)
    for ms in (0, 100, 200, 300, 400):
        c.text(sx(ms), 916, str(ms), 14, 500, MUTED, "middle")
    c.text(32, 952, t("A blocked loop makes healthy dependencies look slow.", "循环被堵住时，健康的依赖看起来也变慢了。"), 15, 500, INK, max_width=FULL)
    return c


# ---------------------------------------------------------------- Figure 3
def propagation(fonts, zh):
    t = pick(zh)
    title = t("Fixed limits and a deadline that travels", "固定时限与随请求传递的截止时间")
    c = Canvas(fonts, "propagation", title,
               t("The same slow call with a fixed limit at each hop and with the remaining time passed along.",
                 "同一次慢调用：每一跳使用固定时限，以及把剩余时间传下去。"))
    c.frame(title, t("A calls B, B calls C, and C needs 2,500 ms today", "A 调用 B，B 调用 C，今天 C 需要 2,500 毫秒"), zh)
    x0, x1 = 72, 600
    sx = lambda ms: x0 + (x1 - x0) * ms / 2750

    def panel(top, name, color, c_end, notes):
        c.section(top, name, color)
        for i, who in enumerate("ABC"):
            c.text(44, top + 64 + i * 46, who, 20, 700, INK, "middle")
        y = [top + 42 + i * 46 for i in range(3)]
        c.box(sx(0), y[0], sx(1000) - sx(0), 32, fill=TEAL_BG, stroke=TEAL, rx=6)
        c.text(sx(500), y[0] + 22, t("waits 1,000", "等待 1,000"), 16, 700, TEAL, "middle")
        c.box(sx(0), y[1], sx(150) - sx(0), 32, fill=BLUE, stroke=BLUE, rx=4)
        c.box(sx(150), y[1], sx(c_end) - sx(150), 32, fill=BLUE_BG, stroke=BLUE, rx=6)
        c.text(sx(575), y[1] + 22, notes[0], 16, 700, BLUE, "middle", max_width=sx(1000) - sx(150) - 4)
        c.box(sx(150), y[2], sx(min(c_end, 1000)) - sx(150), 32, fill=AMBER_BG, stroke=AMBER, rx=6)
        c.text(sx(565), y[2] + 22, t("works", "工作"), 16, 700, AMBER, "middle")
        if c_end > 1000:
            c.box(sx(1000), y[1], sx(c_end) - sx(1000), 32, fill=RED_BG, stroke=RED, rx=6, dash=True)
            c.text(sx((1000 + c_end) / 2), y[1] + 22, t("still waits", "仍在等待"), 16, 700, RED, "middle")
            c.box(sx(1000), y[2], sx(c_end) - sx(1000), 32, fill=RED_BG, stroke=RED, rx=6)
            c.text(sx((1000 + c_end) / 2), y[2] + 22, t("1,650 for nobody", "1,650 毫秒无人要"), 16, 700, RED, "middle")
        c.line(sx(1000), top + 24, sx(1000), top + 182, RED if c_end > 1000 else TEAL, 2.4, dash=True)
        for ms in (0, 1000, 2000, 2650):
            if ms != 2650 or c_end > 1000:
                c.text(sx(ms), top + 200, f"{ms:,}", 14, 500, MUTED, "middle")
        if c_end <= 1000:
            c.text(sx(1000) + 14, y[0] + 22, t("A hears from B in time", "A 及时收到 B 的回答"), 15, 700, TEAL, max_width=300)
            c.text(sx(1000) + 14, y[2] + 22, t("C stops at 980", "C 停在 980"), 15, 700, AMBER, max_width=300)

    panel(136, t("Fixed: B gives C 3,000 ms", "固定：B 给 C 3,000 毫秒"), RED, 2650, [t("waits for C", "等待 C")])

    def stats(y, left, right, color, bg):
        for x, (big, small) in ((32, left), (328, right)):
            c.box(x, y, 280, 78, fill=bg, stroke=color, rx=10)
            c.text(x + 140, y + 36, big, 24, 700, color, "middle")
            c.text(x + 140, y + 62, small, 15, 500, INK, "middle", max_width=264)

    inflight = t("requests inside C at 200 per second", "每秒 200 个请求时 C 中的请求数")
    after = t("ms of work in C after A left", "A 离开后 C 继续工作的毫秒数")
    stats(352, ("500", inflight), ("1,650", after), RED, RED_BG)

    panel(478, t("Passed along: 1,000 − 150 − 20 = 830", "传递：1,000 − 150 − 20 = 830"), TEAL, 980, [t("waits for C", "等待 C")])
    stats(694, ("166", inflight), ("0", after), TEAL, TEAL_BG)

    c.section(820, t("What B writes on the wire", "B 在线路上写什么"))
    c.box(32, 842, 280, 116, fill=GREEN_BG, stroke=GREEN, rx=10)
    c.text(172, 872, "grpc-timeout: 830m", 17, 700, GREEN, "middle")
    c.text(172, 906, t("a duration", "一段时长"), 16, 700, INK, "middle")
    c.text(172, 934, t("needs no shared clock", "不需要一致的时钟"), 15, 500, INK, "middle", max_width=264)
    c.box(328, 842, 280, 116, fill=RED_BG, stroke=RED, rx=10)
    c.text(468, 872, t("until 12:00:01.000", "到 12:00:01.000 为止"), 17, 700, RED, "middle", max_width=264)
    c.text(468, 906, t("C's clock is 400 ms ahead", "C 的时钟快 400 毫秒"), 16, 700, INK, "middle", max_width=264)
    c.text(468, 934, t("830 looks like 430", "830 看上去只剩 430"), 15, 500, INK, "middle", max_width=264)
    return c


# ---------------------------------------------------------------- Figure 4
def outcomes(fonts, zh):
    t = pick(zh)
    title = t("One timeout, three histories", "一个超时，三种经过")
    c = Canvas(fonts, "outcomes", title,
               t("A lost request, a running request, and a lost reply give the client the same error.",
                 "请求丢失、仍在执行和回答丢失，给客户端的是同一个错误。"))
    c.frame(title, t("A client asks a payment service to charge a card", "客户端请求支付服务扣款"), zh)
    limit = 392
    panels = [
        (t("The request was lost", "请求丢失了"), BLUE, t("Charges: 0", "扣款：0")),
        (t("Still running", "仍在执行"), AMBER, t("Charges: 0, soon 1", "扣款：0，很快变成 1")),
        (t("The reply was lost", "回答丢失了"), RED, t("Charges: 1", "扣款：1")),
    ]
    for i, (name, color, charges) in enumerate(panels):
        top = 114 + i * 192
        c.box(32, top, FULL, 178, stroke=color, rx=12)
        c.text(48, top + 29, name, 18, 700, color)
        c.text(592, top + 29, charges, 17, 700, color, "end")
        ya, yb = top + 66, top + 136
        c.text(48, ya + 6, t("client", "客户端"), 15, 700)
        c.text(48, yb + 6, t("service", "服务"), 15, 700)
        c.line(124, ya, limit, ya, INK, 2.4)
        c.line(limit, ya, 592, ya, GREY, 2, dash=True)
        c.line(124, yb, 592, yb, FRAME, 2.4)
        c.dot(140, ya, 6, INK)
        if i == 0:
            c.arrow(140, ya, 176, ya + 38, INK, 2.2)
            c.line(174, ya + 34, 190, ya + 50, RED, 3)
            c.line(190, ya + 34, 174, ya + 50, RED, 3)
            c.text(204, ya + 46, t("dropped", "被丢弃"), 15, 700, RED)
        elif i == 1:
            c.arrow(140, ya, 188, yb - 12, INK, 2.2)
            c.box(190, yb - 14, 290, 28, fill=AMBER_BG, stroke=AMBER, rx=6)
            c.text(300, yb + 6, t("working", "处理中"), 15, 700, AMBER, "middle")
            c.dot(480, yb, 11, GREEN, WHITE)
            c.text(498, yb + 26, t("commit", "提交"), 15, 700, GREEN)
        else:
            c.arrow(140, ya, 188, yb - 12, INK, 2.2)
            c.box(190, yb - 14, 90, 28, fill=AMBER_BG, stroke=AMBER, rx=6)
            c.dot(280, yb, 11, GREEN, WHITE)
            c.text(298, yb + 26, t("commit", "提交"), 15, 700, GREEN)
            c.arrow(286, yb - 14, 312, ya + 28, INK, 2.2)
            c.line(308, ya + 10, 324, ya + 26, RED, 3)
            c.line(324, ya + 10, 308, ya + 26, RED, 3)
        c.line(limit, ya - 16, limit, ya + 16, RED, 3)
        c.text(limit + 10, ya - 8, t("timeout", "超时"), 15, 700, RED)

    c.section(722, t("Charges after the client tries again", "客户端再试一次之后的扣款次数"))
    heads = [t("lost request", "请求丢失"), t("still running", "仍在执行"), t("lost reply", "回答丢失")]
    xs = [300, 420, 540]
    for x, head in zip(xs, heads):
        c.text(x, 758, head, 15, 500, MUTED, "middle", max_width=116)
    for j, (name, counts, color, bg) in enumerate((
        (t("blind retry", "直接重试"), (1, 2, 2), RED, RED_BG),
        (t("same key", "使用相同的键"), (1, 1, 1), TEAL, TEAL_BG))):
        y = 776 + j * 62
        c.box(32, y, FULL, 50, fill=WHITE, stroke=color, rx=9)
        c.text(48, y + 32, name, 17, 700, color, max_width=180)
        for x, count in zip(xs, counts):
            ok = count == 1
            c.dot(x, y + 25, 18, GREEN_BG if ok else RED_BG, GREEN if ok else RED)
            c.text(x, y + 32, str(count), 18, 700, GREEN if ok else RED, "middle")
    c.paragraph(32, 928, t("The client creates the key before the first attempt. The service stores it together with the charge.",
                           "客户端在第一次尝试之前生成键。服务把键和扣款一起保存。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 5
def two_sided(fonts, zh):
    t = pick(zh)
    title = t("Too short, too long, and the range between", "太短、太长，以及中间的范围")
    c = Canvas(fonts, "two-sided", title,
               t("Retry overload from a short limit, held slots from a long one, and both costs against the limit.",
                 "时限太短引发的重试过载、时限太长占住的槽位，以及两种代价随时限的变化。"))
    c.frame(title, t("Two failures and one chart for choosing", "两种故障，一张用来选择的图"), zh)
    lw = 280
    lx, rx = 32, 328

    c.box(lx, 112, lw, 366, stroke=RED, rx=12)
    c.text(lx + lw / 2, 140, t("Too short: extra load", "太短：额外的负载"), 18, 700, RED, "middle", max_width=lw - 20)
    c.text(lx + 16, 170, t("requests per second", "每秒请求数"), 14, 500, MUTED)
    unit = (lw - 40) / 2700
    cap = lx + 16 + 1000 * unit
    c.box(lx + 16, 184, 900 * unit, 32, fill=TEAL_BG, stroke=TEAL, rx=5)
    c.text(lx + 16 + 900 * unit + 20, 206, t("normal: 900", "平时：900"), 15, 700, TEAL)
    for k in range(3):
        c.box(lx + 16 + k * 900 * unit, 232, 900 * unit, 32, fill=RED_BG, stroke=RED, rx=5)
        c.text(lx + 16 + (k + 0.5) * 900 * unit, 254, t(f"try {k + 1}", f"第 {k + 1} 次"), 15, 700, RED, "middle")
    c.line(cap, 176, cap, 276, INK, 2.4, dash=True)
    c.text(cap, 294, t("capacity 1,000", "能力 1,000"), 14, 700, INK, "middle")
    c.text(lx + lw - 16, 294, "2,700", 15, 700, RED, "end")
    chain = [(t("a brief slowdown", "短暂变慢"), AMBER, AMBER_BG), (t("every call is over the limit", "每次调用都超出时限"), RED, RED_BG), (t("retries keep it slow", "重试让它一直慢"), RED, RED_BG)]
    for k, (name, color, bg) in enumerate(chain):
        y = 312 + k * 54
        c.box(lx + 16, y, lw - 52, 38, fill=bg, stroke=color, rx=7)
        c.centered(lx + 16, y, lw - 52, 38, name, zh, 15, 700, color, 1)
        if k:
            c.arrow(lx + 126, y - 15, lx + 126, y - 1, color, 2.2, head=7)
    c.line(lx + 244, 439, lx + 262, 439, RED, 2.4)
    c.line(lx + 262, 439, lx + 262, 385, RED, 2.4)
    c.arrow(lx + 262, 385, lx + 246, 385, RED, 2.4, head=8)

    c.box(rx, 112, lw, 366, stroke=AMBER, rx=12)
    c.text(rx + lw / 2, 140, t("Too long: held slots", "太长：占住的槽位"), 18, 700, AMBER, "middle", max_width=lw - 20)
    c.text(rx + 16, 170, t("200 threads, 50 hang per second", "200 个线程，每秒 50 次调用挂起"), 14, 500, MUTED, max_width=lw - 28)
    for k, (label, stuck) in enumerate(((t("0 s", "0 秒"), 0), (t("1 s", "1 秒"), 50), (t("2 s", "2 秒"), 100), (t("4 s", "4 秒"), 200))):
        y = 186 + k * 40
        c.text(rx + 16, y + 20, label, 15, 700)
        for i in range(20):
            hung = i < stuck / 10
            busy = not hung and i < stuck / 10 + 2
            color = AMBER if hung else (TEAL if busy else GREY)
            c.box(rx + 58 + i * 10.4, y, 8.6, 28, fill=color if hung or busy else GREY_BG, stroke=color, rx=2, width=1)
    c.box(rx + 16, 354, 12, 16, fill=AMBER, stroke=AMBER, rx=2, width=1)
    c.text(rx + 34, 367, t("hung", "挂起"), 14, 500)
    c.box(rx + 90, 354, 12, 16, fill=TEAL, stroke=TEAL, rx=2, width=1)
    c.text(rx + 108, 367, t("useful", "有用"), 14, 500)
    c.box(rx + 172, 354, 12, 16, fill=GREY_BG, stroke=GREY, rx=2, width=1)
    c.text(rx + 190, 367, t("free", "空闲"), 14, 500)
    c.box(rx + 16, 386, lw - 32, 76, fill=RED_BG, stroke=RED, rx=8)
    c.centered(rx + 16, 386, lw - 32, 76, t("requests that never call the dependency fail too", "与该依赖无关的请求也会失败"), zh, 16, 700, RED, 2)

    c.section(524, t("400 calls per second, 200 slots", "每秒 400 次调用，200 个槽位"))
    limits = [50, 100, 200, 400, 1000, 5000]
    x0, x1 = 84, 588
    sx = lambda ms: x0 + (x1 - x0) * log10(ms / 50) / 2
    c.add(f'<rect x="{sx(200):.1f}" y="548" width="{sx(500) - sx(200):.1f}" height="372" fill="{GREEN_BG}"/>')
    c.text((sx(200) + sx(500)) / 2, 568, t("workable", "可用"), 15, 700, GREEN, "middle", max_width=sx(500) - sx(200))

    c.text(32, 566, t("calls cut off, normal day", "平时被切断的调用"), 14, 700, RED, max_width=sx(200) - 36)
    top, bottom = 584, 710
    fy = lambda share: bottom - (bottom - top) * share / 0.18
    c.line(x0 - 12, bottom, x1 + 8, bottom, MUTED, 1.6)
    points = [(ms, false_timeout_share(ms)) for ms in limits]
    curve = [50 * 100 ** (k / 60) for k in range(61)]
    for a, b in zip(curve, curve[1:]):
        c.line(sx(a), fy(false_timeout_share(a)), sx(b), fy(false_timeout_share(b)), RED, 3)
    for ms, share in points:
        c.dot(sx(ms), fy(share), 5, RED)
        label = f"{share * 100:.1f}%" if ms <= 200 else (f"{share * 100:.2f}%" if ms == 400 else None)
        if label:
            dx, dy, anchor = (10, 5, "start") if ms == 50 else (8, -10, "start")
            c.text(sx(ms) + dx, fy(share) + dy, label, 15, 700, RED, anchor)
    c.text(x1, bottom - 14, t("near 0", "接近 0"), 15, 700, RED, "end")

    c.text(32, 746, t("slots held in a hang", "挂起时占住的槽位"), 14, 700, AMBER, max_width=sx(200) - 36)
    top2, bottom2 = 762, 906
    gy = lambda slots: bottom2 - (bottom2 - top2) * log10(slots / 8) / log10(250)
    c.line(x0 - 12, bottom2, x1 + 8, bottom2, MUTED, 1.6)
    c.line(sx(50), gy(20), sx(5000), gy(2000), AMBER, 3)
    for ms in limits:
        slots = 400 * ms / 1000
        c.dot(sx(ms), gy(slots), 5, AMBER)
        anchor, dx = ("end", -10) if ms >= 1000 else ("start", 10)
        c.text(sx(ms) + dx, gy(slots) + (-10 if ms >= 1000 else 18), f"{slots:,.0f}", 15, 700, AMBER, anchor)
    c.line(x0 - 12, gy(200), x1 + 8, gy(200), INK, 2, dash=True)
    c.text(x1 + 8, gy(200) + 20, t("all 200 slots", "全部 200 个"), 14, 700, INK, "end")
    for ms in limits:
        c.text(sx(ms), 932, f"{ms:,}", 14, 500, INK, "middle")
    c.text(320, 960, t("time limit in ms, logarithmic scale", "时限，毫秒，对数刻度"), 14, 500, MUTED, "middle")
    return c


FIGURES = [("budget", budget), ("timers", timers), ("propagation", propagation), ("outcomes", outcomes), ("two-sided", two_sided)]


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fonts = Fonts(sys.argv[1])
    for name, figure in FIGURES:
        for lang in ("en", "zh"):
            figure(fonts, lang == "zh").save(lang)
            print(f"wrote {name} ({lang})")


if __name__ == "__main__":
    main()
