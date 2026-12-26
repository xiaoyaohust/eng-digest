"""Render the bilingual figures for the connection pools field note.

Usage, from site/:

    python scripts/illustrations/connection-pools/generate.py /path/to/fonts

The canvas, font, and overflow checks come from ../server-sent-events/generate.py,
so the networking notes share one drawing style. The font directory and Python
packages are the same as described in that folder's README.md.
"""
from math import factorial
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

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/connection-pools"
base.HEIGHTS = {
    "lifecycle": 990,
    "sizing": 1000,
    "protocols": 985,
    "proxy": 1000,
    "failures": 1005,
}
FULL = WIDTH - 64  # usable width between the 32 px margins


def erlang_wait_ms(servers, rate, hold):
    """Mean wait in ms for random arrivals and exponential hold times, or None if unstable."""
    load = rate * hold
    if load >= servers:
        return None
    top = load ** servers / factorial(servers) * servers / (servers - load)
    busy = top / (sum(load ** k / factorial(k) for k in range(servers)) + top)
    return 1000 * busy / (servers / hold - rate)


# ---------------------------------------------------------------- Figure 1
def lifecycle(fonts, zh):
    t = pick(zh)
    title = t("The life of a pooled connection", "一条池化连接的一生")
    c = Canvas(fonts, "lifecycle", title,
               t("States of a pooled connection, the waiting queue, and the effect of lending order.",
                 "池化连接的各个状态、等待队列，以及借出顺序的影响。"))
    c.frame(title, t("Created once, leased thousands of times", "创建一次，借出成千上万次"), zh)

    c.section(136, t("States", "状态"))
    c.box(32, 160, FULL, 88, fill=BLUE_BG, stroke=BLUE, rx=12)
    c.text(48, 186, t("Creating: 6 or 7 round trips", "创建：6 或 7 次往返"), 17, 700, BLUE)
    steps = ["TCP", "TLS", t("login", "登录"), t("password", "密码")]
    for i, name in enumerate(steps):
        x = 48 + i * 138
        c.box(x, 200, 116, 34, stroke=BLUE, rx=7, width=1.5)
        c.centered(x, 200, 116, 34, name, zh, 16, 700, INK, 1)
        if i:
            c.arrow(x - 20, 217, x - 2, 217, BLUE, 2, head=8)

    c.card(32, 312, 186, 78, t("Idle", "空闲"), t("open, nobody holds it", "已打开，无人持有"), zh, color=TEAL, fill=TEAL_BG, body_size=15, max_lines=1)
    c.card(422, 312, 186, 78, t("Leased", "已借出"), t("one caller holds it", "由一个调用方持有"), zh, color=AMBER, fill=AMBER_BG, body_size=15, max_lines=1)
    c.arrow(125, 250, 125, 310, BLUE)
    c.text(138, 285, t("ready", "就绪"), 15, 700, BLUE)
    c.arrow(220, 334, 420, 334, INK)
    c.text(320, 325, t("borrow, check", "借出，检查"), 15, 700, INK, "middle")
    c.arrow(420, 368, 220, 368, TEAL)
    c.text(320, 390, t("return, reset", "归还，重置"), 15, 700, TEAL, "middle")
    c.arrow(515, 250, 515, 310, BLUE)
    c.text(502, 285, t("to a waiting caller", "直接交给等待者"), 15, 700, BLUE, "end")

    c.box(152, 446, 336, 78, fill=RED_BG, stroke=RED, rx=10)
    c.centered(152, 446, 336, 78, t("Closed, and replaced if the pool needs one", "关闭，池需要时再补一条"), zh, 17, 700, RED, 2)
    c.arrow(90, 392, 172, 444, RED)
    c.arrow(550, 392, 468, 444, RED)
    c.text(32, 438, t("idle limit", "空闲上限"), 14, 700, RED)
    c.text(32, 458, t("failed check", "检查失败"), 14, 700, RED)
    c.text(608, 438, t("broken", "已损坏"), 14, 700, RED, "end")
    c.text(608, 458, t("past lifetime", "超过寿命"), 14, 700, RED, "end")
    c.text(320, 548, t("Lifetime = maximum age minus a random part, so ages do not line up.", "寿命 = 最大年龄减去随机量，避免同时到期。"), 14, 500, MUTED, "middle", max_width=FULL)

    c.section(596, t("Nothing idle and no room to grow", "没有空闲连接，也不能再增加"), AMBER)
    for i in range(4):
        c.box(32 + i * 58, 622, 48, 44, fill=AMBER_BG, stroke=AMBER, rx=8)
        c.dot(56 + i * 58, 644, 8, AMBER)
    c.text(32, 690, t("callers in line", "排队的调用方"), 14, 500, MUTED)
    c.arrow(266, 634, 352, 634, TEAL)
    c.arrow(266, 656, 352, 684, RED)
    c.box(356, 614, 252, 38, fill=TEAL_BG, stroke=TEAL, rx=8)
    c.centered(356, 614, 252, 38, t("a returned connection", "一条归还的连接"), zh, 16, 700, TEAL, 1)
    c.box(356, 664, 252, 38, fill=RED_BG, stroke=RED, rx=8)
    c.centered(356, 664, 252, 38, t("an error at the wait limit", "到达等待上限，报错"), zh, 16, 700, RED, 1)

    c.section(752, t("Six connections at low traffic", "低流量下的六条连接"))
    for k, (name, note, hot) in enumerate([
        (t("First in, first out", "先进先出"), t("all stay open", "全部保持打开"), 6),
        (t("Last in, first out", "后进先出"), t("quiet ones can close", "闲着的可以关闭"), 2),
    ]):
        px = 32 + k * 296
        color, bg = (AMBER, AMBER_BG) if k == 0 else (TEAL, TEAL_BG)
        c.box(px, 776, 280, 142, stroke=color, rx=12)
        c.text(px + 140, 804, name, 17, 700, color, "middle", max_width=260)
        for i in range(6):
            x = px + 20 + i * 41
            on = i < hot
            c.box(x, 822, 34, 44, fill=bg if on else GREY_BG, stroke=color if on else GREY, rx=6, dash=not on, width=1.6)
            if on:
                height = 12 if k == 0 else (32 if i == 0 else 10)
                c.box(x + 9, 862 - height, 16, height, fill=color, stroke=color, rx=2, width=0.5)
        c.text(px + 140, 896, note, 16, 500, INK, "middle", max_width=260)
    c.text(32, 950, t("Bars show the share of borrows that each connection serves.", "柱高表示每条连接承担的借出比例。"), 14, 500, MUTED, max_width=FULL)
    return c


# ---------------------------------------------------------------- Figure 2
def sizing(fonts, zh):
    t = pick(zh)
    title = t("Too few, too many, and too many pools", "太少、太多，以及池太多")
    c = Canvas(fonts, "sizing", title,
               t("Mean wait against pool size, throughput against client count, and connections across instances.",
                 "平均等待与池大小的关系、吞吐量与客户端数量的关系，以及多个实例的连接总数。"))
    c.frame(title, t("800 borrows per second in the first chart", "第一张图：每秒借出 800 次"), zh)

    c.section(136, t("Mean wait for a connection, ms", "等待连接的平均时间，毫秒"))
    x0, x1, y0, y1 = 76, 592, 384, 170
    sx = lambda n: x0 + (x1 - x0) * (n - 9) / 7
    sy = lambda ms: y0 - (y0 - y1) * ms / 28
    for ms in (0, 10, 20):
        c.line(x0, sy(ms), x1, sy(ms), FRAME, 1.4)
        c.text(x0 - 10, sy(ms) + 5, str(ms), 14, 500, MUTED, "end")
    for n in range(9, 17):
        c.text(sx(n), y0 + 22, str(n), 14, 500, MUTED, "middle")
    c.text(x1, y0 + 44, t("pool size", "池大小"), 14, 500, MUTED, "end")
    for hold, color, first in ((0.010, TEAL, 9), (0.012, RED, 10)):
        points = [(n, erlang_wait_ms(n, 800, hold)) for n in range(first, 17)]
        for (a, wa), (b, wb) in zip(points, points[1:]):
            c.line(sx(a), sy(wa), sx(b), sy(wb), color, 3)
        for n, wait in points:
            c.dot(sx(n), sy(wait), 5, color)
    c.text(sx(10) + 14, sy(26) + 6, t("26 ms, hold time 12 ms", "26 毫秒，持有时间 12 毫秒"), 16, 700, RED)
    c.text(sx(9) + 14, sy(6.5) - 8, t("6.5", "6.5"), 15, 700, TEAL)
    c.line(sx(12.1), sy(11.2), sx(12.1) + 26, sy(11.2), TEAL, 3)
    c.text(sx(12.1) + 34, sy(11.2) + 6, t("hold time 10 ms", "持有时间 10 毫秒"), 16, 700, TEAL)

    c.section(472, t("A read benchmark on 72 vCPUs", "72 个 vCPU 上的只读基准测试"), AMBER)
    c.text(32, 506, t("clients", "客户端"), 14, 500, MUTED)
    c.text(120, 506, t("transactions per second", "每秒事务数"), 14, 500, MUTED)
    c.text(608, 506, t("mean time", "平均耗时"), 14, 500, MUTED, "end")
    for i, (clients, tps) in enumerate(((10, 260_960), (100, 1_651_516), (1000, 1_722_917))):
        y = 518 + i * 42
        c.text(32, y + 23, f"{clients:,}", 17, 700)
        width = 300 * tps / 1_722_917
        c.box(120, y, width, 32, fill=AMBER_BG, stroke=AMBER, rx=5)
        c.text(120 + width + 10, y + 22, t(f"{tps / 1e6:.2f} million", f"{tps / 1e4:.0f} 万"), 15, 700, AMBER)
        c.text(608, y + 22, t(f"{clients / tps * 1000:.2f} ms", f"{clients / tps * 1000:.2f} 毫秒"), 16, 700, RED if clients == 1000 else INK, "end")
    c.text(32, 668, t("From 100 to 1,000 clients: 4 percent more work, nearly 10 times the latency.", "客户端从 100 到 1,000：工作量多 4%，延迟接近 10 倍。"), 15, 500, INK, max_width=FULL)

    c.section(718, t("Pool of 20 in every instance", "每个实例的池上限为 20"), BLUE)
    limit = 500
    bx = lambda n: 200 + 388 * n / 2000
    for i, (name, count) in enumerate(((t("40 instances", "40 个实例"), 800), (t("deploy, 50", "部署时 50 个"), 1000), (t("scaled, 100", "扩容到 100 个"), 2000))):
        y = 748 + i * 48
        c.text(32, y + 24, name, 16, 700, max_width=160)
        c.box(200, y, bx(limit) - 200, 34, fill=BLUE_BG, stroke=BLUE, rx=5)
        c.box(bx(limit), y, bx(count) - bx(limit), 34, fill=RED_BG, stroke=RED, rx=5)
        if count < 2000:
            c.text(bx(count) + 10, y + 23, f"{count:,}", 16, 700, RED)
        else:
            c.text(bx(count) - 12, y + 23, f"{count:,}", 16, 700, RED, "end")
    c.line(bx(limit), 738, bx(limit), 890, INK, 2.4, dash=True)
    c.text(bx(limit), 908, "max_connections = 500", 14, 700, INK, "middle", mono=False)
    c.paragraph(32, 940, t("450 usable connections divided by 50 instances leaves 9 for each.",
                           "从服务端倒推：450 条可用连接除以 50 个实例，每个实例只有 9 条。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 3
def protocols(fonts, zh):
    t = pick(zh)
    title = t("What a borrower holds", "借用者持有的是什么")
    c = Canvas(fonts, "protocols", title,
               t("How requests map to connections in a database pool, an HTTP/1.1 pool, and an HTTP/2 connection.",
                 "请求怎样对应到数据库池、HTTP/1.1 池和 HTTP/2 连接。"))
    c.frame(title, t("A session, an exchange, or a stream", "一个会话、一次交换，或者一条流"), zh)
    panels = [
        (t("Database pool: a session", "数据库池：一个会话"), AMBER, AMBER_BG, t("database", "数据库"),
         t("max_connections, then cores", "max_connections，然后是核心数"), t("one transaction", "一个事务")),
        (t("HTTP/1.1 pool: one exchange at a time", "HTTP/1.1 池：一次一个交换"), BLUE, BLUE_BG, t("one host", "一台主机"),
         t("sockets and local ports", "套接字和本地端口"), t("one exchange", "一次交换")),
        (t("HTTP/2: one stream of many", "HTTP/2：众多流中的一条"), TEAL, TEAL_BG, t("one server", "一台服务端"),
         t("streams, then that server", "流的数量，然后是那台服务端"), t("every open stream", "所有打开的流")),
    ]
    for p, (name, color, bg, server, first, lost) in enumerate(panels):
        top = 118 + p * 274
        c.box(32, top, FULL, 258, stroke=color, rx=12)
        c.text(48, top + 28, name, 18, 700, color, max_width=FULL - 32)
        lanes = [top + 62 + i * 34 for i in range(4)]
        for i, y in enumerate(lanes):
            waiting = p < 2 and i == 3
            c.box(48, y - 13, 104, 26, fill=GREY_BG if waiting else WHITE, stroke=GREY if waiting else INK, rx=6, width=1.5, dash=waiting)
            c.text(100, y + 5, t(f"request {i + 1}", f"请求 {i + 1}"), 14, 700, INK, "middle")
        c.box(488, top + 48, 104, 130, fill=bg, stroke=color, rx=10)
        c.centered(488, top + 48, 104, 130, server, zh, 16, 700, color, 2)
        if p < 2:
            for y in lanes[:3]:
                c.box(196, y - 10, 290, 20, fill=bg, stroke=color, rx=10, width=1.6)
                c.arrow(154, y, 194, y, INK, 2, head=8)
            if p == 0:
                for y, label in zip(lanes, (("BEGIN", "UPDATE", "COMMIT"), ("SELECT",), ("BEGIN", t("app code", "应用代码")))):
                    for k, word in enumerate(label):
                        c.text(214 + k * 88, y + 5, word, 13, 700, color, mono=False)
                c.text(166, lanes[3] + 5, t("waits for a whole transaction to end", "要等一个完整的事务结束"), 15, 500, MUTED, max_width=316)
            else:
                for y, label in zip(lanes, ((t("request", "请求"), t("response", "响应")), (t("request", "请求"), t("response", "响应")), (t("body never read", "响应体没有读完"),))):
                    for k, word in enumerate(label):
                        c.text(214 + k * 128, y + 5, word, 13, 700, RED if len(label) == 1 else color)
                c.text(166, lanes[3] + 5, t("waits, or opens another connection", "等待，或者另开一条连接"), 15, 500, MUTED, max_width=316)
        else:
            c.box(196, top + 48, 290, 130, fill=bg, stroke=color, rx=16, width=2)
            for i, y in enumerate(lanes):
                c.arrow(154, y, 194, y, INK, 2, head=8)
                c.line(212, y, 470, y, color, 2, dash=True)
                c.box(236 + i * 44, y - 9, 34, 18, fill=color, stroke=color, rx=3, width=1)
                c.box(236 + ((i + 3) % 5) * 44, y - 9, 34, 18, fill=WHITE, stroke=color, rx=3, width=1.4)
        c.text(48, top + 212, t("Runs out first", "最先用完"), 14, 500, MUTED)
        c.text(48, top + 236, first, 16, 700, INK, max_width=300)
        c.text(368, top + 212, t("Lost when one socket breaks", "一个套接字断开时损失"), 14, 500, MUTED, max_width=226)
        c.text(368, top + 236, lost, 16, 700, RED, max_width=226)
    c.text(32, 956, t("New servers receive work only when connections are replaced.", "只有连接被替换之后，新的服务端才会分到工作。"), 15, 500, MUTED, max_width=FULL)
    return c


# ---------------------------------------------------------------- Figure 4
def proxy(fonts, zh):
    t = pick(zh)
    title = t("Many clients, few server connections", "众多客户端，少量服务端连接")
    c = Canvas(fonts, "proxy", title,
               t("Direct pools compared with a shared pooler, and the three pooling modes on a timeline.",
                 "直连的连接池与共享连接池代理的对比，以及三种池化模式的时间线。"))
    c.frame(title, t("40 instances with 20 connections each", "40 个实例，每个 20 条连接"), zh)

    def fleet(y, color):
        for k in range(8):
            x = 32 + k * 73
            c.box(x, y, 64, 34, fill=BLUE_BG, stroke=BLUE, rx=7, width=1.5)
            c.text(x + 32, y + 22, "5 × 20", 14, 700, BLUE, "middle")
        return [64 + k * 73 for k in range(8)]

    c.section(136, t("Direct: 40 × 20 = 800", "直连：40 × 20 = 800"), RED)
    xs = fleet(154, RED)
    for k, x in enumerate(xs):
        refused = k >= 5
        end = 170 + k * 43
        c.line(x, 190, end, 236 if refused else 249, RED if refused else BLUE, 2, dash=refused)
        if refused:
            c.line(end - 6, 230, end + 6, 242, RED, 2.6)
            c.line(end - 6, 242, end + 6, 230, RED, 2.6)
    c.box(140, 250, 360, 46, fill=RED_BG, stroke=RED, rx=10)
    c.centered(140, 250, 360, 46, t("Database, limit 500", "数据库，上限 500"), zh, 18, 700, RED, 1)
    c.text(32, 322, t("Each box stands for five instances. 300 connections are refused.", "每个方框代表五个实例。有 300 条连接被拒绝。"), 14, 500, MUTED, max_width=FULL)

    c.section(370, t("Through a pooler: 800 in, 60 out", "经过连接池代理：进 800，出 60"), TEAL)
    xs = fleet(388, TEAL)
    for x in xs:
        c.line(x, 424, 196 if x < 320 else 444, 452, BLUE, 1.8)
    for x in (80, 328):
        c.box(x, 454, 232, 44, fill=TEAL_BG, stroke=TEAL, rx=10)
        c.centered(x, 454, 232, 44, t("Pooler, 30 connections", "代理，30 条连接"), zh, 17, 700, TEAL, 1)
    for k in range(3):
        c.arrow(172 + k * 24, 500, 262 + k * 14, 530, TEAL, 2, head=8)
        c.arrow(420 + k * 24, 500, 350 + k * 14, 530, TEAL, 2, head=8)
    c.box(140, 534, 360, 46, fill=GREEN_BG, stroke=GREEN, rx=10)
    c.centered(140, 534, 360, 46, t("Database, 60 in use", "数据库，使用 60 条"), zh, 18, 700, GREEN, 1)

    c.section(630, t("Who holds server connection 1", "服务端连接 1 由谁持有"))
    x0, x1 = 156, 608
    sx = lambda v: x0 + (x1 - x0) * v / 100
    c.text(32, 664, t("Client A sends", "客户端 A 发送"), 14, 700, BLUE, max_width=120)
    c.text(32, 692, t("Client B sends", "客户端 B 发送"), 14, 700, AMBER, max_width=120)
    # Client A: transaction of two statements, a pause, then another transaction. Client B works in the pause.
    a_tx, b_tx = [(4, 14), (17, 27), (70, 80), (83, 93)], [(36, 46), (49, 59)]
    for spans, y, color in ((a_tx, 652, BLUE), (b_tx, 680, AMBER)):
        c.line(x0, y + 7, x1, y + 7, FRAME, 2)
        for a, b in spans:
            c.box(sx(a), y, sx(b) - sx(a), 14, fill=color, stroke=color, rx=3, width=0.6)
    rows = [
        (t("Session", "会话"), [(2, 98, "A")], t("A keeps it while idle. B needs another one.", "A 空闲时也占着。B 需要另一条。")),
        (t("Transaction", "事务"), [(4, 27, "A"), (36, 59, "B"), (70, 93, "A")], t("It moves at COMMIT. Session settings stay behind.", "COMMIT 时易手。会话设置会留下。")),
        (t("Statement", "语句"), [(4, 14, "A"), (17, 27, "A"), (36, 46, "B"), (49, 59, "B"), (70, 80, "A"), (83, 93, "A")],
         t("It is free after each one. No BEGIN allowed.", "每条语句后都空出来。不允许 BEGIN。")),
    ]
    for i, (name, spans, note) in enumerate(rows):
        y = 716 + i * 68
        c.text(32, y + 23, name, 17, 700, max_width=120)
        c.box(x0, y, x1 - x0, 34, fill=GREY_BG, stroke=FRAME, rx=6, width=1.2)
        for a, b, who in spans:
            color, bg = (BLUE, BLUE_BG) if who == "A" else (AMBER, AMBER_BG)
            c.box(sx(a), y + 3, sx(b) - sx(a), 28, fill=bg, stroke=color, rx=5, width=1.6)
            c.text((sx(a) + sx(b)) / 2, y + 23, who, 16, 700, color, "middle")
        c.text(x0, y + 54, note, 14, 500, MUTED, max_width=x1 - x0)
    c.paragraph(32, 944, t("A shorter hold lets more clients share, and takes away more of what a session can remember.",
                           "持有时间越短，能共享的客户端越多，会话能记住的东西也越少。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


# ---------------------------------------------------------------- Figure 5
def failures(fonts, zh):
    t = pick(zh)
    title = t("Two ways to run out of connections", "耗尽连接的两种方式")
    c = Canvas(fonts, "failures", title,
               t("Slow queries with retries fill a pool, and nested borrowing makes threads wait for each other.",
                 "慢查询加上重试占满连接池，以及嵌套借用使线程相互等待。"))
    c.frame(title, t("One needs less load, the other needs different code", "一个要减轻负载，另一个要修改代码"), zh)
    lw = 280
    lx, rx = 32, 328

    c.box(lx, 112, lw, 640, stroke=RED, rx=12)
    c.text(lx + lw / 2, 140, t("Slow query and retries", "慢查询与重试"), 18, 700, RED, "middle", max_width=lw - 20)
    c.text(lx + 16, 170, t("1,000 requests per second", "每秒 1,000 个请求"), 15, 500, MUTED, max_width=lw - 30)
    c.box(lx + 16, 184, 118, 58, fill=TEAL_BG, stroke=TEAL, rx=8)
    c.text(lx + 75, 208, t("99%, 5 ms", "99%，5 毫秒"), 15, 700, TEAL, "middle", max_width=112)
    c.text(lx + 75, 230, t("need 5", "需要 5 条"), 15, 500, INK, "middle", max_width=112)
    c.box(lx + 146, 184, 118, 58, fill=RED_BG, stroke=RED, rx=8)
    c.text(lx + 205, 208, t("1%, 2 s", "1%，2 秒"), 15, 700, RED, "middle", max_width=112)
    c.text(lx + 205, 230, t("need 20", "需要 20 条"), 15, 500, INK, "middle", max_width=112)
    c.arrow(lx + 75, 244, lx + 75, 278, TEAL)
    c.arrow(lx + 205, 244, lx + 205, 278, RED)
    c.text(lx + 16, 302, t("Pool of 20", "上限 20 的池"), 15, 700, max_width=200)
    for i in range(20):
        x, y = lx + 16 + (i % 10) * 25, 312 + (i // 10) * 30
        slow = i not in (6, 13, 17)
        c.box(x, y, 21, 25, fill=RED if slow else TEAL, stroke=RED if slow else TEAL, rx=4, width=1)
    c.text(lx + 16, 396, t("slow queries hold nearly all", "慢查询几乎占满"), 15, 500, INK, max_width=lw - 30)
    c.arrow(lx + 140, 410, lx + 140, 440, AMBER)
    c.box(lx + 16, 444, lw - 32, 50, fill=AMBER_BG, stroke=AMBER, rx=8)
    c.centered(lx + 16, 444, lw - 32, 50, t("fast requests time out", "快请求等到超时"), zh, 15, 700, AMBER, 2)
    c.arrow(lx + 140, 496, lx + 140, 526, AMBER)
    c.box(lx + 16, 530, lw - 32, 50, fill=RED_BG, stroke=RED, rx=8)
    c.centered(lx + 16, 530, lw - 32, 50, t("retries: up to 3× the load", "重试：负载最高 3 倍"), zh, 15, 700, RED, 2)
    # The loop back into the pool.
    c.line(lx + 264, 555, lx + 272, 555, RED, 2.4)
    c.line(lx + 272, 555, lx + 272, 338, RED, 2.4)
    c.arrow(lx + 272, 338, lx + 266, 338, RED, 2.4, head=7)
    c.text(lx + 16, 616, t("What helps", "有用的做法"), 15, 700, GREEN)
    for i, item in enumerate((t("a statement timeout", "语句超时"), t("a short wait limit", "较短的等待上限"), t("a retry budget", "重试预算"), t("a separate pool for slow work", "慢工作使用单独的池"))):
        c.dot(lx + 22, 638 + i * 27, 4, GREEN)
        c.text(lx + 36, 643 + i * 27, item, 15, 500, INK, max_width=lw - 46)

    c.box(rx, 112, lw, 640, stroke=AMBER, rx=12)
    c.text(rx + lw / 2, 140, t("Nested borrowing", "嵌套借用"), 18, 700, AMBER, "middle", max_width=lw - 20)
    c.text(rx + 16, 170, t("10 threads, pool of 10", "10 个线程，池上限 10"), 15, 500, MUTED, max_width=lw - 30)
    c.text(rx + 56, 204, t("thread", "线程"), 14, 500, MUTED, "middle")
    c.text(rx + 208, 204, t("connection", "连接"), 14, 500, MUTED, "middle")
    ys = [236, 294, 352, 432]
    names = ["1", "2", "3", "10"]
    for i, (y, name) in enumerate(zip(ys, names)):
        c.dot(rx + 56, y, 19, BLUE_BG, BLUE)
        c.text(rx + 56, y + 6, name, 16, 700, BLUE, "middle")
        c.box(rx + 180, y - 18, 56, 36, fill=AMBER_BG, stroke=AMBER, rx=8)
        c.text(rx + 208, y + 6, name, 16, 700, AMBER, "middle")
        c.arrow(rx + 178, y - 6, rx + 78, y - 6, AMBER, 2.4, head=9)
    for i in (0, 1):
        c.arrow(rx + 76, ys[i] + 8, rx + 177, ys[i + 1] - 14, RED, 2.2, dash=True, head=9)
    c.arrow(rx + 76, ys[2] + 8, rx + 124, ys[2] + 32, RED, 2.2, dash=True, head=9)
    for k in range(3):
        c.dot(rx + 56, 382 + k * 10, 2.4, MUTED)
        c.dot(rx + 208, 382 + k * 10, 2.4, MUTED)
    c.line(rx + 74, ys[3] + 12, rx + 256, ys[3] + 38, RED, 2.2, dash=True)
    c.line(rx + 256, ys[3] + 38, rx + 256, ys[0], RED, 2.2, dash=True)
    c.arrow(rx + 256, ys[0], rx + 239, ys[0], RED, 2.2, head=9)
    c.line(rx + 18, 490, rx + 46, 490, AMBER, 2.6)
    c.text(rx + 54, 495, t("held for the outer transaction", "外层事务持有"), 14, 500, INK, max_width=lw - 62)
    c.line(rx + 18, 514, rx + 46, 514, RED, 2.6, dash=True)
    c.text(rx + 54, 519, t("wanted for the inner one", "内层事务想要"), 14, 500, INK, max_width=lw - 62)
    c.box(rx + 16, 534, lw - 32, 46, fill=RED_BG, stroke=RED, rx=8)
    c.centered(rx + 16, 534, lw - 32, 46, t("all wait, CPU is idle", "全部等待，CPU 空闲"), zh, 16, 700, RED, 1)
    c.text(rx + 16, 616, t("What helps", "有用的做法"), 15, 700, GREEN)
    for i, item in enumerate((t("one connection per task", "每个任务只用一条连接"), t("a savepoint", "保存点"), t("inner work after the outer", "外层结束后再做内层"), t("a second pool for inner work", "内层使用第二个池"))):
        c.dot(rx + 22, 638 + i * 27, 4, GREEN)
        c.text(rx + 36, 643 + i * 27, item, 15, 500, INK, max_width=lw - 46)

    c.section(800, t("Smallest pool that cannot deadlock", "不会死锁的最小池"))
    c.box(32, 824, FULL, 82, fill=BLUE_BG, stroke=BLUE, rx=12)
    c.text(WIDTH / 2, 858, t("threads × (connections per thread − 1) + 1", "线程数 ×（每线程连接数 − 1）+ 1"), 19, 700, BLUE, "middle", max_width=FULL - 20)
    c.text(WIDTH / 2, 888, "10 × (2 − 1) + 1 = 11", 18, 700, INK, "middle")
    c.paragraph(32, 938, t("With 200 request threads the answer is 201, far above what one database wants. Needing one connection at a time is the better repair.",
                           "200 个请求线程就需要 201 条，远远超过一个数据库想要的数量。更好的修复是一次只需要一条连接。"), FULL, zh, size=15, fill=MUTED, max_lines=2)
    return c


FIGURES = [lifecycle, sizing, protocols, proxy, failures]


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
