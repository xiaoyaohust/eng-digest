"""Draw the bilingual web and application server figures with outlined type."""

import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = importlib.util.spec_from_file_location("field_note_canvas", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

Canvas, Fonts, pick = base.Canvas, base.Fonts, base.pick
INK, MUTED, FRAME, WHITE = base.INK, base.MUTED, base.FRAME, base.WHITE
BLUE, BLUE_BG = base.BLUE, base.BLUE_BG
TEAL, TEAL_BG = base.TEAL, base.TEAL_BG
AMBER, AMBER_BG = base.AMBER, base.AMBER_BG
RED, RED_BG = base.RED, base.RED_BG
SLUG = "web-and-application-servers"

base.HEIGHTS = {"request-path": 652, "concurrency": 732, "upstream": 772, "drain": 772, SLUG: 630}
base.DESTINATION = SITE / "public/images/field-notes" / SLUG


def request_path(fonts, zh):
    t = pick(zh)
    title = t("Separate the connection from the work", "把连接占用与应用执行分开")
    sub = t("One public socket, two possible response paths", "一条公网连接，两条响应路径")
    c = Canvas(fonts, "request-path", title, sub)
    c.frame(title, sub, zh)
    c.card(106, 120, 428, 75, t("Mobile client", "移动客户端"),
           t("Slow upload or download", "在公网缓慢上传或下载"), zh,
           color=BLUE, fill=BLUE_BG, body_size=17)
    c.arrow(320, 200, 320, 228, BLUE)
    c.card(57, 233, 526, 108, t("Web server", "Web 服务器"),
           t("Terminate TLS and parse HTTP\nLimit headers, body size and read time",
             "终止 TLS，解析 HTTP\n限制请求头、请求体大小与读取时间"), zh,
           color=TEAL, fill=TEAL_BG, title_size=22, body_size=18)
    c.line(320, 343, 320, 366, TEAL)
    c.line(169, 366, 471, 366, TEAL)
    c.arrow(169, 366, 169, 392, TEAL)
    c.arrow(471, 366, 471, 392, TEAL)
    c.card(32, 396, 274, 107, t("Dynamic route", "动态路由"),
           t("Buffer the upload\nForward over a fast hop", "缓冲上传内容\n通过快速连接转发完整请求体"),
           zh, color=TEAL, fill=TEAL_BG, body_size=17)
    c.card(334, 396, 274, 107, t("Static route", "静态路由"),
           t("Set cache headers\nUse sendfile where supported", "设置缓存头\n条件允许时走 sendfile"),
           zh, color=AMBER, fill=AMBER_BG, body_size=17)
    c.arrow(169, 508, 169, 536, TEAL)
    c.arrow(471, 508, 471, 536, AMBER)
    c.card(32, 540, 274, 80, t("Application worker", "应用工作单元"),
           t("Validate and write the record", "校验并写入记录"), zh,
           color=TEAL, fill=TEAL_BG, body_size=17)
    c.card(334, 540, 274, 80, t("Socket to client", "通过套接字回传"),
           t("Static bytes bypass the worker", "静态字节绕过应用工作单元"), zh,
           color=AMBER, fill=AMBER_BG, body_size=17)
    return c


def concurrency(fonts, zh):
    t = pick(zh)
    title = t("Waiting with 10,000 connections", "10,000 条连接怎样等待")
    sub = t("Illustrative costs for established sockets", "用已建立连接估算资源开销")
    c = Canvas(fonts, "concurrency", title, sub)
    c.frame(title, sub, zh)
    for x, label in [(32, t("SYN queue", "SYN 队列")), (234, t("Accept queue", "accept 队列")), (436, "accept()")]:
        c.box(x, 123, 172, 53, fill=BLUE_BG, stroke=BLUE)
        c.centered(x, 123, 172, 53, label, zh, size=19, weight=700, fill=BLUE)
    c.arrow(208, 150, 230, 150, BLUE, head=6)
    c.arrow(410, 150, 432, 150, BLUE, head=6)
    c.section(216, t("After accept · 39 MiB of base state in every row", "accept 之后 · 各模型的基础状态均为 39 MiB"), BLUE)
    rows = [
        (t("Process per socket", "每连接一个进程"), t("+9.77 GiB private memory", "另加 9.77 GiB 私有内存"),
         t("Waiting holds a process slot", "等待时占用一个进程槽"), AMBER, AMBER_BG),
        (t("Blocking threads", "阻塞线程"), t("+4.88 GiB virtual stacks", "另预留 4.88 GiB 虚拟栈"),
         t("Waiting holds a thread slot", "等待时占用一个线程槽"), BLUE, BLUE_BG),
        (t("Event loops on epoll or kqueue", "基于 epoll 或 kqueue 的事件循环"), t("Example: 8 loop stacks", "示例：8 个循环线程栈"),
         t("Blocking code stalls its loop", "阻塞代码会卡住整个循环"), TEAL, TEAL_BG),
        (t("M:N runtime tasks", "M:N 运行时任务"), t("+78 MiB of task state", "另加 78 MiB 任务状态"),
         t("Suspended tasks can free a carrier", "任务可挂起并释放载体线程"), TEAL, TEAL_BG),
    ]
    for i, (label, cost, effect, color, bg) in enumerate(rows):
        y = 241 + 105 * i
        c.box(32, y, 576, 90, fill=bg, stroke=color)
        c.text(52, y + 30, label, 22, 700, color, max_width=535)
        c.text(52, y + 64, cost, 16, 700, INK, max_width=244)
        c.line(306, y + 47, 306, y + 70, color, 1)
        c.text(322, y + 64, effect, 16, 500, INK, max_width=266)
    c.text(32, 693, t("Kernel sockets, TLS and body buffers are additional.", "内核套接字、TLS 和请求体缓冲另计。"),
           17, 500, MUTED, max_width=576)
    return c


def upstream(fonts, zh):
    t = pick(zh)
    title = t("Buffering and the idle close race", "上游缓冲与空闲连接关闭竞态")
    sub = t("Byte delivery and connection reuse have separate clocks", "字节转发与连接复用各有自己的计时")
    c = Canvas(fonts, "upstream", title, sub)
    c.frame(title, sub, zh)
    c.section(130, t("When bytes reach the reader", "字节何时到达读取方"), TEAL)
    c.card(32, 153, 274, 142, t("Buffered", "缓冲"),
           t("Proxy reads ahead\nMemory or disk holds bytes\nWorker can finish earlier",
             "代理提前读入\n用内存或磁盘吸收速率差\n工作单元可先结束"), zh,
           color=TEAL, fill=TEAL_BG, title_size=21, body_size=17)
    c.card(334, 153, 274, 142, t("Streaming", "流式透传"),
           t("Forward each chunk\nSSE can deliver each event\nSlow readers hold the stream",
             "分片到达即转发\nSSE 可以逐条送达事件\n慢客户端会继续占用流"), zh,
           color=BLUE, fill=BLUE_BG, title_size=21, body_size=17)
    c.section(342, t("Two messages cross on the same socket", "两条消息在同一套接字上交错"), RED)
    c.card(41, 367, 241, 64, t("Web server", "Web 服务器"), t("Idle budget: 60 s", "空闲超时：60 秒"),
           zh, color=BLUE, fill=BLUE_BG, body_size=16)
    c.card(358, 367, 241, 64, t("Application server", "应用服务器"), t("Idle budget: 5 s", "空闲超时：5 秒"),
           zh, color=TEAL, fill=TEAL_BG, body_size=16)
    for x in (161, 479):
        c.line(x, 438, x, 641, FRAME, 2, dash=True)
    c.arrow(475, 467, 165, 467, TEAL)
    c.text(320, 458, t("Previous response ends", "上一条响应结束"), 16, 500, INK, "middle", max_width=300)
    c.arrow(475, 506, 166, 569, RED, dash=True)
    c.arrow(165, 510, 475, 574, BLUE)
    c.text(490, 506, t("At 5 s", "第 5 秒"), 15, 700, RED, max_width=110)
    c.text(490, 531, t("Starts close", "开始关闭"), 15, 500, RED, max_width=110)
    c.text(150, 510, t("Reuses", "代理复用"), 15, 700, BLUE, "end", max_width=112)
    c.text(150, 535, t("before notice", "尚未看到关闭"), 15, 500, BLUE, "end", max_width=112)
    c.arrow(475, 625, 165, 625, RED)
    c.text(320, 614, t("Reset or end of file before headers", "收到响应头前遇到重置或流结束"), 16, 500, INK,
           "middle", max_width=314)
    c.card(48, 664, 544, 76, t("Possible 502", "可能返回 502"),
           t("Retire pooled sockets before the peer's idle deadline", "在对端空闲超时之前回收池中的套接字"),
           zh, color=RED, fill=RED_BG, body_size=17)
    return c


def drain(fonts, zh):
    t = pick(zh)
    title = t("Reload workers and drain Pods", "工作进程重载与 Pod 排空")
    sub = t("Local process generations and asynchronous routing", "本机进程代际与异步路由更新")
    c = Canvas(fonts, "drain", title, sub)
    c.frame(title, sub, zh)
    c.section(131, t("Local reload · listener survives", "本机重载 · 保留监听套接字"), TEAL)
    c.card(33, 155, 574, 70, t("Master validates HUP configuration", "主进程收到 HUP 后验证配置"),
           t("New and old workers briefly overlap", "新旧工作进程短暂并存"), zh,
           color=TEAL, fill=TEAL_BG, body_size=17)
    c.arrow(168, 228, 168, 249, TEAL)
    c.arrow(472, 228, 472, 249, TEAL)
    c.card(33, 254, 270, 88, t("New generation", "新一代工作进程"),
           t("Accept and serve new work", "接收并处理新请求"), zh,
           color=TEAL, fill=TEAL_BG, body_size=17)
    c.card(337, 254, 270, 88, t("Old generation", "旧一代工作进程"),
           t("Stop accepting and finish", "停止接收，完成在途请求"), zh,
           color=BLUE, fill=BLUE_BG, body_size=17)

    c.section(394, t("Pod deletion · example with a 30 s budget", "删除 Pod · 以 30 秒预算为例"), BLUE)
    c.card(33, 422, 574, 102, t("t = 0 · Two actions start", "t = 0 · 两项操作并行开始"),
           t("Routing: mark endpoint and propagate\nKubelet: preStop hook runs inside the grace period",
             "路由侧：标记端点正在终止，再传播更新\nkubelet：在宽限期内运行 preStop 钩子"),
           zh, color=BLUE, fill=BLUE_BG, title_size=21, body_size=17)
    c.arrow(320, 529, 320, 552, BLUE)
    c.card(33, 556, 574, 76, t("t = 5 s · SIGTERM", "t = 5 秒 · SIGTERM"),
           t("Stop taking work and drain up to 20 s", "停止接收新请求，最多排空 20 秒"), zh,
           color=TEAL, fill=TEAL_BG, body_size=17)
    c.arrow(320, 637, 320, 660, TEAL)
    c.card(33, 664, 574, 76, t("t = 30 s · Grace period ends", "t = 30 秒 · 宽限期用尽"),
           t("Allow 5 s for cleanup before forced stop", "强制终止前给清理预留 5 秒"), zh,
           color=RED, fill=RED_BG, body_size=17)
    return c


def share_card(fonts, zh):
    t = pick(zh)
    c = Canvas(fonts, SLUG, t("Web Servers and Application Servers in Production", "Web 服务器与应用服务器的生产实践"),
               t("A public connection becomes bounded business work", "公网连接交给有容量上限的应用工作单元"))
    c.add('<defs><radialGradient id="background" cx="80%" cy="40%" r="88%">'
          '<stop stop-color="#16394a"/><stop offset="1" stop-color="#081322"/>'
          '</radialGradient></defs><rect width="1200" height="630" fill="url(#background)"/>')
    for x in range(0, 1200, 42):
        c.line(x, 7, x, 629, "#1c3144", 0.8)
    for y in range(41, 630, 42):
        c.line(0, y, 1199, y, "#1c3144", 0.8)

    aqua, gold, pale, muted, border = "#5ce1cf", "#e9b96e", "#eff6fd", "#bacddd", "#416275"
    c.box(0, 0, 278, 6, fill=aqua, stroke=aqua, rx=0)
    c.box(278, 0, 49, 6, fill=gold, stroke=gold, rx=0)
    c.text(72, 116, t("ENGINEERING FIELD NOTES", "工程札记"), 20, 700, aqua, max_width=555)
    for y, label in [
        (231, t("Web Servers and", "Web 服务器与")),
        (306, t("Application Servers", "应用服务器")),
        (381, t("in Production", "的生产实践")),
    ]:
        c.text(72, y, label, 57 if zh else 54, 700, pale, max_width=586)
    c.text(75, 452, t("Connections, buffers and workers", "连接、缓冲与工作进程"), 25, 500, muted, max_width=590)

    c.box(695, 100, 431, 393, fill="#102338", stroke=border, rx=24)
    nodes = [
        (t("Slow client", "慢客户端"), "#17344e", "#4a7191"),
        (t("Web server buffer", "Web 服务器缓冲"), "#1a4650", aqua),
        (t("Application worker", "应用工作单元"), "#3b342d", gold),
    ]
    for i, (label, fill, stroke) in enumerate(nodes):
        y = 149 + 113 * i
        c.box(757, y, 307, 60, fill=fill, stroke=stroke, rx=10)
        c.centered(757, y, 307, 60, label, zh, size=25, weight=700, fill=pale, max_lines=1)
        if i:
            c.arrow(911, y - 46, 911, y - 6, aqua if i == 1 else gold)

    c.line(72, 535, 1128, 535, border, 1.2)
    c.text(72, 575, "SYSTEMCRAFTLAB.COM", 17, 700, muted, max_width=525)
    return c


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python generate.py /path/to/noto-sans-sc/fonts")
    fonts = Fonts(sys.argv[1])
    for figure in (request_path, concurrency, upstream, drain):
        for lang in ("en", "zh"):
            figure(fonts, lang == "zh").save(lang)

    with TemporaryDirectory(prefix=f"{SLUG}-social-") as directory:
        base.DESTINATION = Path(directory)
        base.WIDTH = 1200
        for lang, suffix in (("en", ""), ("zh", ".zh-CN")):
            share_card(fonts, lang == "zh").save(lang)
            source = base.DESTINATION / f"{SLUG}-{lang}.svg"
            output = SITE / "public/social" / f"{SLUG}{suffix}.png"
            subprocess.run(["node", str(HERE.parent / "api-gateways/render-social.mjs"), str(source), str(output)],
                           check=True)


if __name__ == "__main__":
    main()
