"""Render the outlined SVGs and source artwork for the API gateway share cards."""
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
GREY, GREY_BG = base.GREY, base.GREY_BG

base.HEIGHTS = {
    "edge-stack": 750,
    "data-control": 950,
    "auth-quota": 840,
    "bff-cells": 830,
    "api-gateways": 630,
}
base.DESTINATION = SITE / "public/images/field-notes/api-gateways"


def edge_stack(fonts, zh):
    t = pick(zh)
    title = t("From the public edge to a service", "从公网入口到内部服务")
    c = Canvas(fonts, "edge-stack", title,
               t("A public request crosses the edge. Workload calls stay inside.",
                 "公开请求穿过入口，工作负载之间的调用留在内部。"))
    c.frame(title, t("One possible deployment, with TLS on both sides", "一种部署方式，入口两侧均使用 TLS"), zh)
    c.section(132, t("North to south · public traffic", "南北向 · 公网流量"), BLUE)
    for y, title, body, color, bg in [
        (154, t("Browser or mobile app", "浏览器或移动应用"),
         t("Calls one public API hostname", "调用一个公开的 API 域名"), BLUE, BLUE_BG),
        (251, t("CDN and WAF", "CDN 与 WAF"),
         t("Cache eligible content and filter abuse", "缓存符合条件的内容，过滤滥用流量"), BLUE, BLUE_BG),
        (348, t("Entry load balancer", "入口负载均衡器"),
         t("Send traffic to healthy gateway replicas", "把流量分发到健康的网关实例"), BLUE, BLUE_BG),
        (445, t("API gateway", "API 网关"),
         t("Match the operation, check identity and quota", "匹配操作，检查身份和配额"), TEAL, TEAL_BG),
    ]:
        c.card(102, y, 436, 74, title, body, zh, color=color, fill=bg, title_size=22, body_size=18)
        if y > 154:
            c.arrow(320, y - 21, 320, y - 2, BLUE)
    c.box(32, 549, 576, 164, fill=WHITE, stroke=TEAL, dash=True)
    c.arrow(320, 521, 320, 546, TEAL)
    c.text(320, 580, t("East to west · workload traffic", "东西向 · 工作负载流量"),
           20, 700, TEAL, "middle", max_width=550)
    c.card(54, 608, 208, 80, t("BFF or API service", "BFF 或 API 服务"),
           t("Client response", "客户端响应"), zh, color=TEAL, fill=TEAL_BG, body_size=16)
    c.card(394, 608, 192, 80, t("Order service", "订单服务"),
           t("Resource access", "资源级授权"), zh, color=TEAL, fill=TEAL_BG, body_size=16)
    c.arrow(266, 652, 390, 652, TEAL)
    c.text(328, 633, t("Mesh mTLS", "网格 mTLS"), 16, 700, TEAL, "middle", max_width=122)
    return c


def data_control(fonts, zh):
    t = pick(zh)
    title = t("Configuration and the live request", "配置下发与实时请求")
    c = Canvas(fonts, "data-control", title,
               t("Configuration rolls out in stages while requests run installed rules.",
                 "配置分阶段发布，请求执行已经安装的规则。"))
    c.frame(title, t("The publish path and the request path have different failure modes",
                     "发布配置与处理请求有各自的故障模式"), zh)
    c.section(132, t("Control plane", "控制面"), AMBER)
    for i, (title, body) in enumerate([
        (t("Desired state", "期望状态"), t("Routes, policies and endpoints", "路由、策略和端点")),
        (t("Validation", "配置校验"), t("Schema, owners and replay", "结构、归属与回放")),
        (t("Canary", "金丝雀发布"), t("Compare results before expanding", "比较指标，再扩量")),
    ]):
        x = 32 + 198 * i
        c.card(x, 155, 180, 98, title, body, zh, color=AMBER, fill=AMBER_BG, body_size=17)
        if i:
            c.arrow(x - 16, 204, x - 2, 204, AMBER, head=7)
    c.arrow(457, 257, 457, 312, AMBER)
    c.arrow(580, 312, 580, 257, BLUE)
    c.text(443, 287, t("xDS updates", "xDS 更新"), 17, 700, AMBER, "end", max_width=225)
    c.text(568, 287, "ACK / NACK", 17, 700, BLUE, "end", max_width=104)
    c.box(32, 315, 576, 54, fill=BLUE_BG, stroke=BLUE)
    c.centered(32, 315, 576, 54, t("Installed route and policy snapshot", "代理中已安装的路由和策略快照"),
               zh, size=20, weight=700, fill=BLUE, max_lines=1)

    c.section(405, t("Data plane · one request", "数据面 · 一次请求"), TEAL)
    steps = [
        (t("1   TLS and HTTP", "1   TLS 与 HTTP"), t("Terminate TLS and parse the stream", "终止 TLS，解析请求流")),
        (t("2   Route lookup", "2   匹配路由"), t("Host, method, path and headers", "检查域名、方法、路径和请求头")),
        (t("3   Identity and access", "3   认证与鉴权"), t("Verify JWT or call a policy service", "校验 JWT 或调用策略服务")),
        (t("4   Validation and quota", "4   校验与配额"), t("Bound input and charge the tenant", "限制输入并扣减租户配额")),
        (t("5   Conversion", "5   协议转换"), t("Translate HTTP JSON to gRPC", "把 HTTP JSON 转成 gRPC")),
        (t("6   Upstream pool", "6   上游连接池"), t("Borrow a stream with a deadline", "在截止时间内获取请求流")),
    ]
    for i, (title, body) in enumerate(steps):
        y = 431 + 72 * i
        c.box(64, y, 512, 60, fill=TEAL_BG, stroke=TEAL)
        c.text(83, y + 25, title, 19, 700, TEAL, max_width=470)
        c.text(83, y + 48, body, 17, 500, INK, max_width=470)
        if i:
            c.arrow(320, y - 12, 320, y, TEAL, head=7)
    c.arrow(320, 852, 320, 875, BLUE, dash=True, head=8)
    c.box(49, 877, 542, 48, fill=BLUE_BG, stroke=BLUE)
    c.centered(49, 877, 542, 48, t("Async export · access logs, metrics and spans", "异步导出 · 访问日志、指标和追踪 span"),
               zh, size=19, weight=700, fill=BLUE, max_lines=1)
    return c


def auth_quota(fonts, zh):
    t = pick(zh)
    title = t("Local checks and shared decisions", "本地检查与集中决策")
    c = Canvas(fonts, "auth-quota", title,
               t("Authentication and quotas move different state to the request path.",
                 "身份检查与配额使用不同的状态。"))
    c.frame(title, t("An extra call changes both latency and failure behavior", "多一次远程调用，就多一项延迟与故障来源"), zh)
    c.section(132, t("Identity check", "身份核验"), BLUE)
    c.card(32, 155, 278, 118, t("Cached JWKS", "已缓存的 JWKS"),
           t("Verify a JWT locally\n0 extra RTT on a key hit", "在本地验 JWT\n密钥命中时额外 RTT 为 0"), zh,
           color=BLUE, fill=BLUE_BG, title_size=21, body_size=17)
    c.card(330, 155, 278, 118, t("Introspection", "令牌内省"),
           t("Ask the token issuer\nCaching delays revocation", "询问令牌签发方\n缓存时间影响撤销生效速度"), zh,
           color=BLUE, fill=BLUE_BG, title_size=21, body_size=17)

    c.section(320, t("Tenant quota · ten gateway replicas", "租户配额 · 10 个网关实例"), TEAL)
    rows = [
        (t("Local", "本地"), t("Debit a local bucket", "在本地桶扣减"),
         t("0 extra RTT · 100/s per replica · up to 1,000/s", "额外 RTT 为 0 · 每实例 100/s · 合计最多 1,000/s"),
         TEAL, TEAL_BG),
        (t("Shared", "集中"), t("Ask one quota owner", "查询共享配额服务"),
         t("Assume 1 to 3 ms · one shared limit of 100/s", "假设耗时 1 到 3 毫秒 · 总上限 100/s"),
         BLUE, BLUE_BG),
        (t("Hybrid", "混合"), t("Spend locally and refill in batches", "本地扣减，批量补充"),
         t("At 20 each, up to 200 tokens are leased", "每实例预领 20，最多占用 200 个令牌"),
         AMBER, AMBER_BG),
    ]
    for i, (label, title, body, color, bg) in enumerate(rows):
        y = 344 + 96 * i
        c.box(32, y, 114, 78, fill=bg, stroke=color)
        c.centered(32, y, 114, 78, label, zh, size=21, weight=700, fill=color, max_lines=1)
        c.arrow(151, y + 39, 175, y + 39, color, head=8)
        c.box(181, y, 427, 78, fill=bg, stroke=color)
        c.text(200, y + 30, title, 20, 700, color, max_width=388)
        c.text(200, y + 56, body, 16, 500, INK, max_width=388)

    c.section(665, t("Quota owner is unavailable", "配额服务不可用"), RED)
    c.card(32, 690, 278, 113, t("Fail open", "故障时放行"),
           t("Low risk read\nRetain a local safety cap", "低风险读取\n保留本地保护上限"), zh,
           color=AMBER, fill=AMBER_BG, title_size=21, body_size=17)
    c.card(330, 690, 278, 113, t("Fail closed", "故障时拒绝"),
           t("Protected paid write\nReturn a temporary failure", "受保护的付费写入\n返回临时故障"), zh,
           color=RED, fill=RED_BG, title_size=21, body_size=17)
    return c


def bff_cells(fonts, zh):
    t = pick(zh)
    title = t("Separate releases and failures", "拆开发布周期与故障范围")
    c = Canvas(fonts, "bff-cells", title,
               t("BFFs own client views. Cells own capacity and rollout.",
                 "BFF 负责各端视图，单元各自负责容量与发布。"))
    c.frame(title, t("Give each public contract a known owner", "为每份公开契约明确归属"), zh)
    c.section(132, t("One deployment shares the failure", "同一部署共享故障边界"), RED)
    for x, label in [(32, "Web"), (229, t("Mobile", "移动端")), (426, t("Partner API", "合作方 API"))]:
        c.box(x, 155, 182, 58, fill=RED_BG, stroke=RED)
        c.centered(x, 155, 182, 58, label, zh, size=20, weight=700, fill=RED, max_lines=1)
        c.arrow(x + 91, 217, x + 91, 240, RED, head=8)
    c.card(68, 242, 504, 96, t("Shared gateway", "共享网关"),
           t("All routes, business workflows and database lookups", "所有路由、业务流程和数据库查询"),
           zh, color=RED, fill=RED_BG, title_size=23, body_size=18)
    c.box(60, 355, 520, 52, fill=RED_BG, stroke=RED, dash=True)
    c.centered(60, 355, 520, 52, t("A bad policy update can affect every client", "一次错误的策略更新可能影响所有客户端"),
               zh, size=19, weight=700, fill=RED, max_lines=1)

    c.section(457, t("Two cells with independent rollouts", "两个单元独立发布"), TEAL)
    c.box(32, 484, 340, 264, fill=WHITE, stroke=TEAL, dash=True)
    c.box(388, 484, 220, 264, fill=WHITE, stroke=BLUE, dash=True)
    c.card(47, 501, 310, 79, t("Order gateway", "订单网关"),
           t("Order routes and policies", "订单路由与策略"), zh, color=TEAL, fill=TEAL_BG, body_size=17)
    c.card(403, 501, 190, 79, t("Partner gateway", "合作方网关"),
           t("Partner policies", "合作方策略"), zh, color=BLUE, fill=BLUE_BG, body_size=17)
    for x, w, label, color, bg in [
        (47, 148, "Web BFF", TEAL, TEAL_BG),
        (209, 148, t("Mobile BFF", "移动端 BFF"), TEAL, TEAL_BG),
        (403, 190, t("Partner API", "合作方 API"), BLUE, BLUE_BG),
    ]:
        c.arrow(x + w / 2, 582, x + w / 2, 612, color, head=8)
        c.box(x, 615, w, 62, fill=bg, stroke=color)
        c.centered(x, 615, w, 62, label, zh, size=20, weight=700, fill=color, max_lines=1)
    c.text(202, 714, t("Client response assembly", "组装各端的响应"), 18, 500, TEAL, "middle", max_width=306)
    c.text(498, 714, t("Separate contract", "独立的契约"), 18, 500, BLUE, "middle", max_width=194)
    c.text(320, 789, t("Test shared dependencies separately.", "共用依赖的故障需单独验证。"),
           18, 500, MUTED, "middle", max_width=550)
    return c


def share_card(fonts, zh):
    t = pick(zh)
    base.WIDTH = 1200
    title = t("API Gateways in Production", "API 网关的生产实践")
    c = Canvas(fonts, "api-gateways", title, t("From client through policy to service", "客户端经过策略检查到达服务"))
    c.add('<defs><radialGradient id="background" cx="82%" cy="36%" r="88%">'
          '<stop stop-color="#15364a"/><stop offset="1" stop-color="#081322"/>'
          '</radialGradient></defs><rect width="1200" height="630" fill="url(#background)"/>')
    for x in range(0, 1200, 40):
        c.line(x, 7, x, 629, "#182b3e", 0.8)
    for y in range(39, 630, 40):
        c.line(0, y, 1199, y, "#182b3e", 0.8)
    c.box(0, 0, 276, 6, fill="#5ce1cf", stroke="#5ce1cf", rx=0)
    c.box(276, 0, 48, 6, fill="#e9b96e", stroke="#e9b96e", rx=0)

    c.text(72, 119, t("ENGINEERING FIELD NOTES", "工程札记"), 20, 700, "#5ce1cf", max_width=525)
    c.text(72, 256, t("API Gateways", "API 网关的"), 66, 700, "#eff6fd", max_width=525)
    c.text(72, 336, t("in Production", "生产实践"), 66, 700, "#eff6fd", max_width=525)
    c.text(75, 406, t("Routes, identity and quotas", "路由、身份与配额"), 28, 500, "#b8cadd", max_width=522)

    c.box(663, 98, 465, 391, fill="#102338", stroke="#3c5a70", rx=24)
    panel = [
        (t("Client request", "客户端请求"), "#17344e", "#335670"),
        (t("API gateway", "API 网关"), "#194650", "#5ce1cf"),
        (t("Order service", "订单服务"), "#17344e", "#335670"),
    ]
    for i, (label, bg, edge) in enumerate(panel):
        y = 149 + 115 * i
        c.box(749, y, 293, 60, fill=bg, stroke=edge, rx=11)
        c.centered(749, y, 293, 60, label, zh, size=26, weight=700, fill="#eff6fd", max_lines=1)
        if i:
            c.arrow(895, y - 50, 895, y - 5, "#5ce1cf")
    c.text(915, 358, t("admitted", "放行"), 17, 500, "#b8cadd", max_width=160)
    c.line(72, 535, 1128, 535, "#3c5a70", 1.2)
    c.text(72, 575, "SYSTEMCRAFTLAB.COM", 17, 700, "#b8cadd", max_width=525)
    return c


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python generate.py /path/to/noto-sans-sc/fonts")
    fonts = Fonts(sys.argv[1])
    for figure in (edge_stack, data_control, auth_quota, bff_cells):
        for lang in ("en", "zh"):
            figure(fonts, lang == "zh").save(lang)

    with TemporaryDirectory(prefix="api-gateway-social-") as directory:
        base.DESTINATION = Path(directory)
        for lang, png in (("en", "api-gateways.png"), ("zh", "api-gateways.zh-CN.png")):
            share_card(fonts, lang == "zh").save(lang)
            subprocess.run(
                ["node", str(HERE / "render-social.mjs"),
                 str(base.DESTINATION / f"api-gateways-{lang}.svg"), str(SITE / "public/social" / png)],
                check=True,
            )


if __name__ == "__main__":
    main()
