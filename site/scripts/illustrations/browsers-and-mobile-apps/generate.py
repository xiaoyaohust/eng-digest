"""Render the bilingual figures for the browser and mobile app field note.

Usage, from site/:

    python scripts/illustrations/browsers-and-mobile-apps/generate.py <font folder>

The canvas, outlined text, and overflow checks come from ../server-sent-events/generate.py.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("networking_figures", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/browsers-and-mobile-apps"
base.HEIGHTS = {"request-to-render": 1010, "cache-and-outbox": 1000, "radio-and-lifecycle": 1010, "client-boundary": 1020}
from_base = ("Canvas Fonts pick WIDTH INK MUTED WHITE FRAME TEAL TEAL_BG AMBER AMBER_BG RED RED_BG "
             "BLUE BLUE_BG GREEN GREEN_BG GREY GREY_BG")
globals().update({name: getattr(base, name) for name in from_base.split()})
FULL = WIDTH - 64


# ---------------------------------------------------------------- Figure 1
def request_to_render(fonts, zh):
    t = pick(zh)
    title = t("From an address to pixels", "从输入地址到出现像素")
    c = Canvas(fonts, "request-to-render", title,
               t("A page load crosses the browser process, caches, the network service, a renderer, and the GPU process.",
                 "一次页面加载依次经过浏览器进程、缓存、网络服务、渲染进程和 GPU 进程。"))
    c.frame(title, t("One page load across the browser's processes", "一次页面加载经过浏览器的多个进程"), zh)

    c.card(32, 116, FULL, 62, t("Browser process", "浏览器进程"),
           t("Handles the address, permissions, and choice of renderer", "处理地址和权限，选择渲染进程"), zh, BLUE, BLUE_BG)
    c.arrow(175, 178, 175, 212, BLUE)
    c.card(32, 213, 286, 88, t("Service worker", "Service Worker"),
           t("Optional. Startup about 50 ms, or 250 ms on mobile", "可选。启动约 50 ms，移动端 250 ms"),
           zh, TEAL, TEAL_BG, body_size=15, max_lines=2)
    c.arrow(318, 257, 338, 257, TEAL)
    c.card(339, 213, 269, 88, t("HTTP cache", "HTTP 缓存"),
           t("A fresh copy ends the trip here", "副本仍新鲜，就在这里返回"),
           zh, TEAL, TEAL_BG, body_size=15, max_lines=2)
    c.arrow(474, 301, 474, 340, BLUE)
    c.text(462, 326, t("miss", "未命中"), 15, 700, MUTED, "end")

    c.box(32, 341, FULL, 128, fill=WHITE, stroke=BLUE)
    c.text(48, 367, t("Network service", "网络服务"), 19, 700, BLUE)
    c.text(592, 367, t("6 HTTP/1.1 connections per host", "每个主机 6 条 HTTP/1.1 连接"), 15, 500, MUTED, "end", max_width=380)
    names = ["DNS", "TCP + TLS", t("Preflight", "预检"), t("Request", "请求")]
    notes = ["1 RTT", "2 RTT", t("1 RTT if needed", "需要时 1 RTT"), t("1 RTT + server", "1 RTT + 服务端")]
    for i, (name, note) in enumerate(zip(names, notes)):
        x = 48 + i * 138
        amber = i == 2
        c.box(x, 384, 128, 66, fill=AMBER_BG if amber else BLUE_BG, stroke=AMBER if amber else BLUE)
        c.text(x + 64, 411, name, 17, 700, AMBER if amber else BLUE, "middle", max_width=118)
        c.text(x + 64, 435, note, 14, 500, INK, "middle", max_width=120)
        if i < 3:
            c.arrow(x + 128, 417, x + 138, 417, BLUE, head=7, width=2)
    c.arrow(320, 469, 320, 506, TEAL)
    c.text(332, 493, t("bytes stream in", "字节陆续到达"), 15, 700, TEAL)

    c.box(32, 507, FULL, 356, fill=WHITE, stroke=GREY)
    c.text(48, 535, t("Renderer process, sandboxed", "渲染进程，运行在沙箱里"), 19, 700, INK)
    c.card(48, 556, 252, 78, t("HTML parser", "HTML 解析器"), t("builds the DOM", "构建 DOM"), zh, TEAL, TEAL_BG)
    c.card(340, 556, 252, 78, t("Preload scanner", "预加载扫描器"), t("reads ahead, starts fetches", "提前扫描并发起请求"),
           zh, TEAL, TEAL_BG)
    c.card(48, 664, 252, 78, t("Classic script", "普通脚本"), t("stops the parser", "会让解析器停下"), zh, AMBER, AMBER_BG)
    c.card(340, 664, 252, 78, t("Style sheet", "样式表"), t("CSSOM, blocks paint", "构建 CSSOM，阻塞绘制"), zh, AMBER, AMBER_BG)
    c.arrow(174, 664, 174, 635, AMBER, dash=True)
    c.arrow(340, 703, 301, 703, AMBER, dash=True)
    c.arrow(466, 634, 466, 663, TEAL)
    steps = [t("Style", "样式"), t("Layout", "布局"), t("Paint", "绘制"), t("Composite", "合成")]
    for i, step in enumerate(steps):
        x = 48 + i * 138
        own = i == 3
        c.box(x, 776, 128, 40, fill=GREEN_BG if own else BLUE_BG, stroke=GREEN if own else BLUE)
        c.text(x + 64, 802, step, 17, 700, GREEN if own else BLUE, "middle", max_width=118)
        if i < 3:
            c.arrow(x + 128, 796, x + 138, 796, BLUE, head=7, width=2)
    c.line(466, 742, 466, 759, AMBER, 2.4, dash=True)
    c.line(466, 759, 112, 759, AMBER, 2.4, dash=True)
    c.arrow(112, 759, 112, 775, AMBER, head=9)
    c.text(48, 846, t("Main thread, one task at a time", "主线程，一次只做一件事"), 15, 500, MUTED, max_width=390)
    c.text(526, 846, t("Own thread", "独立线程"), 15, 700, GREEN, "middle")
    c.arrow(526, 863, 526, 896, GREEN)
    c.card(32, 897, FULL, 62, t("GPU process presents the frame", "GPU 进程输出这一帧"),
           t("16.7 ms per frame at 60 Hz, 8.3 ms at 120 Hz", "60 Hz 每帧 16.7 ms，120 Hz 每帧 8.3 ms"), zh, GREEN, GREEN_BG)
    c.dot(40, 981, 6, AMBER)
    c.text(54, 987, t("Can delay pixels that are already downloaded", "数据已经下载，这些环节仍可能推迟出图"), 15, 700, AMBER, max_width=540)
    return c


# ---------------------------------------------------------------- Figure 2
def cache_and_outbox(fonts, zh):
    t = pick(zh)
    title = t("Reads look nearby, writes are kept", "读取就近找，写入先留底")
    c = Canvas(fonts, "cache-and-outbox", title,
               t("A ladder of read caches above a write path with a local transaction, an outbox, and three server outcomes.",
                 "上方是逐级查找的读缓存，下方是写入路径：本地事务、发件箱和服务端的三种结果。"))
    c.frame(title, t("Two paths through the same device", "同一台设备上的两条路径"), zh)

    c.section(136, t("Read path", "读取路径"), TEAL)
    c.text(48, 170, t("Where", "位置"), 15, 700, MUTED)
    c.text(300, 170, t("Typical cost", "典型耗时"), 15, 700, MUTED)
    c.text(430, 170, t("Freshness set by", "由谁决定新鲜度"), 15, 700, MUTED)
    rows = [
        (t("Memory", "内存"), t("under 1 ms", "不到 1 ms"), t("the running app", "运行中的应用"), TEAL, TEAL_BG),
        (t("Worker cache, database", "Worker 缓存、数据库"), t("1 to 10 ms", "1 到 10 ms"), t("your own code", "自己的代码"), TEAL, TEAL_BG),
        (t("HTTP cache on disk", "磁盘上的 HTTP 缓存"), t("1 to 20 ms", "1 到 20 ms"), t("response headers", "响应头"), BLUE, BLUE_BG),
        (t("CDN or server", "CDN 或服务器"), t("1 RTT or more", "至少 1 RTT"), t("the origin", "源站"), AMBER, AMBER_BG),
    ]
    for i, (name, cost, rule, color, bg) in enumerate(rows):
        y = 184 + i * 66
        c.box(32, y, FULL, 44, fill=bg, stroke=color)
        c.text(48, y + 28, name, 17, 700, color, max_width=240)
        c.text(300, y + 28, cost, 16, 500, INK, max_width=124)
        c.text(430, y + 28, rule, 16, 500, INK, max_width=168)
        if i < 3:
            c.arrow(160, y + 44, 160, y + 65, MUTED, head=8, width=2)
            c.text(174, y + 60, t("miss", "未命中"), 14, 500, MUTED)

    c.section(476, t("Write path", "写入路径"), AMBER)
    c.card(32, 502, 150, 86, t("Tap", "点击"), t("creates one operation ID", "生成一个操作 ID"), zh, BLUE, BLUE_BG, body_size=15)
    c.arrow(182, 545, 207, 545, BLUE)
    c.box(208, 502, 400, 86, fill=AMBER_BG, stroke=AMBER)
    c.text(408, 527, t("One local transaction", "一个本地事务"), 18, 700, AMBER, "middle")
    c.box(222, 538, 180, 38, fill=WHITE, stroke=AMBER, rx=7)
    c.text(312, 563, t("Record: pending", "记录：待确认"), 15, 700, INK, "middle", max_width=170)
    c.box(414, 538, 180, 38, fill=WHITE, stroke=AMBER, rx=7)
    c.text(504, 563, t("Outbox: add item", "发件箱：加一条"), 15, 700, INK, "middle", max_width=170)

    c.arrow(312, 588, 312, 622, TEAL)
    c.arrow(504, 588, 504, 622, AMBER)
    c.card(32, 623, 340, 76, t("Next frame shows the change", "下一帧就显示变化"),
           t("marked as waiting for the server", "并标明正在等服务端确认"), zh, TEAL, TEAL_BG)
    c.card(400, 623, 208, 76, t("Send", "发送"), t("when a path exists", "有可用网络时"), zh, AMBER, AMBER_BG)

    c.line(504, 699, 504, 727, AMBER, 2.4)
    c.line(123, 727, 517, 727, AMBER, 2.4)
    outcomes = [
        (t("Accepted", "接受"), t("Replace the local guess with the server's record", "用服务端记录替换本地推测"), GREEN, GREEN_BG),
        (t("Rejected", "拒绝"), t("Roll back and tell the user why", "回滚，并告诉用户原因"), RED, RED_BG),
        (t("No answer", "没有答复"), t("Keep the item. Outcome is unknown.", "保留这一条，结果未知"), AMBER, AMBER_BG),
    ]
    for i, (name, note, color, bg) in enumerate(outcomes):
        x = 32 + i * 197
        c.arrow(x + 91, 727, x + 91, 757, color)
        c.card(x, 758, 182, 104, name, note, zh, color, bg, body_size=15, max_lines=3)
    c.arrow(517, 862, 517, 892, AMBER)
    c.card(32, 893, FULL, 76, t("Wait a random time, then send the same operation ID", "随机等待，再用同一个操作 ID 发送"),
           t("The queue is on disk, so this works after a restart", "队列存在磁盘上，重启后也能继续"), zh, AMBER, WHITE, title_size=18)
    return c


# ---------------------------------------------------------------- Figure 3
def radio_and_lifecycle(fonts, zh):
    t = pick(zh)
    title = t("Three clocks under one request", "一个请求背后的三个时钟")
    c = Canvas(fonts, "radio-and-lifecycle", title,
               t("Radio power over time, a change of network, and the app lifecycle.",
                 "无线电功率随时间的变化、网络切换，以及应用生命周期。"))
    c.frame(title, t("Radio, network path, and operating system", "无线电、网络路径和操作系统"), zh)

    c.section(136, t("Radio power around one small request (LTE, 2012)", "一次小请求前后的无线电功率（LTE，2012 年）"), RED)
    x0, x1, y0 = 96, 600, 318
    sx = lambda s: x0 + (x1 - x0) * s / 16
    sy = lambda w: y0 - w * 100
    c.line(x0, y0, x1, y0, MUTED, 1.6)
    c.text(x0 - 8, sy(1.06) + 5, "1.06 W", 14, 700, MUTED, "end")
    c.text(x0 - 8, y0 + 4, "0", 14, 500, MUTED, "end")
    wake, tail, end = 1, 1.5, 13.1
    c.box(sx(wake), sy(1.21), sx(1.26) - sx(wake), y0 - sy(1.21), fill=AMBER, stroke=AMBER, rx=0, width=1)
    c.box(sx(1.26), sy(1.4), sx(tail) - sx(1.26), y0 - sy(1.4), fill=BLUE, stroke=BLUE, rx=0, width=1)
    c.box(sx(tail), sy(1.06), sx(end) - sx(tail), y0 - sy(1.06), fill=RED_BG, stroke=RED, rx=0)
    c.text(sx(tail) + 10, 192, t("wake 260 ms, then send", "唤醒 260 ms，然后发送"), 15, 700, BLUE)
    c.text((sx(tail) + sx(end)) / 2, 262, t("Tail: 11.6 s, about 12 J", "尾部：11.6 秒，约 12 J"), 19, 700, RED, "middle")
    c.text((sx(tail) + sx(end)) / 2, 288, t("the same after 1 KB or 100 KB", "发 1 KB 或 100 KB 都一样"), 15, 500, INK, "middle")
    c.text(sx(14.55), 306, t("idle", "空闲"), 15, 700, MUTED, "middle")
    for s in (0, 5, 10, 15):
        c.line(sx(s), y0, sx(s), y0 + 6, MUTED, 1.4)
        c.text(sx(s), y0 + 24, f"{s} s", 14, 500, MUTED, "middle")

    c.section(384, t("Moving from Wi-Fi to cellular", "从 Wi-Fi 切换到蜂窝网络"), BLUE)
    c.line(320, 406, 320, 480, GREY, 1.8, dash=True)
    c.line(320, 516, 320, 566, GREY, 1.8, dash=True)
    c.text(197, 422, "Wi-Fi", 16, 700, MUTED, "middle")
    c.text(468, 422, t("Cellular, new address", "蜂窝网络，新地址"), 16, 700, MUTED, "middle")
    c.text(32, 461, "TCP", 18, 700, RED)
    c.box(90, 438, 222, 32, fill=RED_BG, stroke=RED, rx=6)
    c.text(201, 460, t("bound to old address", "绑定旧地址"), 15, 700, RED, "middle", max_width=212)
    c.box(328, 438, 110, 32, fill=WHITE, stroke=RED, rx=6, dash=True)
    c.text(383, 460, t("no answer", "没有回应"), 15, 700, RED, "middle", max_width=104)
    c.box(446, 438, 72, 32, fill=AMBER_BG, stroke=AMBER, rx=6)
    c.text(482, 460, "2 RTT", 15, 700, AMBER, "middle")
    c.box(526, 438, 82, 32, fill=BLUE_BG, stroke=BLUE, rx=6)
    c.text(567, 460, t("resend", "重发"), 15, 700, BLUE, "middle", max_width=76)
    c.text(90, 499, t("New connection. The old request's outcome is unknown.", "新建连接，旧请求的结果未知。"), 15, 500, INK, max_width=518)
    c.text(32, 547, "QUIC", 18, 700, TEAL)
    c.box(90, 524, 222, 32, fill=TEAL_BG, stroke=TEAL, rx=6)
    c.text(201, 546, t("connection ID 7f3a", "连接 ID 7f3a"), 15, 700, TEAL, "middle")
    c.box(328, 524, 110, 32, fill=AMBER_BG, stroke=AMBER, rx=6)
    c.text(383, 546, t("check path", "验证路径"), 15, 700, AMBER, "middle", max_width=104)
    c.box(446, 524, 162, 32, fill=TEAL_BG, stroke=TEAL, rx=6)
    c.text(527, 546, t("same streams", "原有的流继续"), 15, 700, TEAL, "middle", max_width=154)
    c.text(90, 585, t("Needs support from client, server, and load balancer.", "需要客户端、服务端和负载均衡器都支持。"), 15, 500, INK, max_width=518)

    c.section(636, t("After the app leaves the screen", "应用离开屏幕之后"), AMBER)
    states = [
        (t("Foreground", "前台"), t("runs freely", "正常运行"), GREEN, GREEN_BG),
        (t("Background", "后台"), t("seconds to finish", "只剩几秒收尾"), AMBER, AMBER_BG),
        (t("Suspended", "挂起"), t("no code runs", "代码不再运行"), GREY, GREY_BG),
        (t("Terminated", "被终止"), t("memory is gone", "内存已释放"), RED, RED_BG),
    ]
    for i, (name, note, color, bg) in enumerate(states):
        x = 32 + i * 148
        c.card(x, 660, 132, 76, name, note, zh, color, bg, title_size=17, body_size=14, max_lines=2)
        if i < 3:
            c.arrow(x + 132, 698, x + 148, 698, MUTED, head=8, width=2)
    fates = [
        (t("Request held only in memory", "只存在内存里的请求"), 280, RED, t("lost", "丢失")),
        (t("Background transfer", "后台传输"), FULL, BLUE, t("run by a system process", "由系统进程执行")),
        (t("Outbox on disk", "磁盘上的发件箱"), FULL, TEAL, t("sent when the app runs again", "应用再次运行时发送")),
    ]
    for i, (name, width, color, note) in enumerate(fates):
        y = 756 + i * 66
        c.text(32, y + 15, name, 16, 700, color, max_width=300)
        c.box(32, y + 24, width, 24, fill=color, stroke=color, rx=5, width=1)
        if i == 0:
            c.text(32 + width + 12, y + 42, note, 16, 700, color)
        else:
            c.text(32 + width / 2, y + 41, note, 15, 700, WHITE, "middle", max_width=width - 10)
    c.text(32, 974, t("A force quit by the user also cancels background transfers on iOS.", "在 iOS 上，用户强制退出应用也会取消后台传输。"),
           15, 500, MUTED, max_width=FULL)
    return c


# ---------------------------------------------------------------- Figure 4
def client_boundary(fonts, zh):
    t = pick(zh)
    title = t("Which calls cross the slow network", "哪些调用要跨过慢速网络")
    c = Canvas(fonts, "client-boundary", title,
               t("Direct calls to seven services compared with aggregation behind two backends for frontends.",
                 "直接调用七个服务，与通过两个 BFF 聚合的对比。"))
    c.frame(title, t("Seven services, one screen, 80 ms round trips", "七个服务，一个界面，往返 80 ms"), zh)

    c.section(136, t("Direct calls", "直接调用"), RED)
    c.card(32, 158, 112, 152, t("App", "应用"), t("7 calls", "7 次调用"), zh, RED, RED_BG)
    for k, count in enumerate((1, 3, 3)):
        y = 158 + k * 54
        c.arrow(236, y + 14, 145, y + 14, RED, head=9)
        c.arrow(146, y + 30, 236, y + 30, RED, head=9)
        c.text(250, y + 28, t(f"stage {k + 1}", f"第 {k + 1} 段"), 15, 700, MUTED)
        for j in range(count):
            x = 326 + j * 96
            c.box(x, y + 2, 90, 38, fill=GREY_BG, stroke=GREY, rx=7)
            c.text(x + 45, y + 27, t("service", "服务"), 15, 500, INK, "middle")
    c.line(190, 154, 190, 318, BLUE, 2, dash=True)
    c.text(32, 342, t("Every stage crosses the public network and waits for the last.", "每一段都要跨公网，还要等上一段完成。"), 15, 500, INK, max_width=FULL)
    c.box(32, 358, 280, 54, fill=RED_BG, stroke=RED)
    c.text(172, 392, "3 × 80 = 240 ms", 20, 700, RED, "middle")
    c.box(328, 358, 280, 54, fill=RED_BG, stroke=RED)
    c.text(468, 392, t("All 7 succeed: 93.2%", "7 次全部成功：93.2%"), 20, 700, RED, "middle", max_width=268)

    c.section(452, t("Backends for frontends (BFF)", "面向前端的后端（BFF）"), TEAL)
    clients = [(t("Web", "网页"), BLUE, BLUE_BG), (t("App 2.0", "应用 2.0"), TEAL, TEAL_BG),
               (t("App 1.5", "应用 1.5"), TEAL, TEAL_BG), (t("App 1.2", "应用 1.2"), AMBER, AMBER_BG)]
    for i, (name, color, bg) in enumerate(clients):
        y = 478 + i * 58
        c.box(32, y, 116, 46, fill=bg, stroke=color)
        c.text(90, y + 29, name, 17, 700, color, "middle", max_width=106)
    c.line(194, 472, 194, 702, BLUE, 2, dash=True)
    c.text(194, 724, t("public network", "公网"), 15, 700, BLUE, "middle")
    c.card(240, 478, 132, 46, t("Web BFF", "网页 BFF"), "", zh, BLUE, BLUE_BG, title_size=17)
    c.card(240, 554, 132, 110, t("App BFF", "应用 BFF"), t("one contract for all versions", "所有版本共用一份契约"), zh, TEAL, TEAL_BG, title_size=17, body_size=14)
    c.arrow(148, 501, 239, 501, BLUE, head=9)
    for y, target in ((559, 582), (617, 612), (675, 642)):
        c.arrow(148, y, 239, target, TEAL if y < 675 else AMBER, head=9)
    c.box(412, 470, 196, 232, fill=WHITE, stroke=GREY, dash=True)
    c.text(510, 494, t("Data center, 2 ms", "数据中心，2 ms"), 15, 700, MUTED, "middle", max_width=186)
    for k in range(7):
        x = 422 + (k % 2) * 92
        y = 508 + (k // 2) * 47
        c.box(x, y, 84, 36, fill=GREY_BG, stroke=GREY, rx=7)
        c.text(x + 42, y + 24, t("service", "服务"), 15, 500, INK, "middle")
    c.arrow(372, 501, 410, 520, BLUE, head=9)
    c.arrow(372, 609, 410, 609, TEAL, head=9)
    c.box(328, 716, 280, 48, fill=TEAL_BG, stroke=TEAL)
    c.text(468, 747, "80 + 3 × 2 = 86 ms", 19, 700, TEAL, "middle")

    c.section(804, t("What the boundary has to absorb", "这条边界要承担的事"), AMBER)
    rules = [
        (t("Old versions", "旧版本"), t("Add fields and keep their meaning.", "只加字段，含义保持不变。")),
        (t("Repeated writes", "重复写入"), t("Store results by idempotency key.", "按幂等键保存结果。")),
        (t("Retry waves", "重试洪峰"), t("Send Retry-After. Clients add jitter.", "返回 Retry-After，客户端加抖动。")),
        (t("Builds beyond repair", "无法修复的版本"), t("Enforce a minimum supported version.", "设定最低支持版本。")),
    ]
    for i, (name, rule) in enumerate(rules):
        y = 826 + i * 43
        c.box(32, y, FULL, 36, fill=AMBER_BG if i % 2 == 0 else WHITE, stroke=AMBER, rx=8, width=1.4)
        c.text(46, y + 24, name, 16, 700, AMBER, max_width=190)
        c.text(240, y + 24, rule, 16, 500, INK, max_width=358)
    return c


if __name__ == "__main__":
    fonts = Fonts(sys.argv[1])
    for lang in ("en", "zh"):
        for figure in (request_to_render, cache_and_outbox, radio_and_lifecycle, client_boundary):
            figure(fonts, lang == "zh").save(lang)
