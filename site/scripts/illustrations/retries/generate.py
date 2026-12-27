"""Render the retry figures with the networking notes' outlined text canvas."""
import importlib.util
from pathlib import Path
from random import Random
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("networking_figures", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/field-notes/retries"
base.HEIGHTS = {"amplification": 650, "idempotency": 710, "jitter": 660, "recovery": 640}
from_base = "Canvas Fonts pick INK MUTED FRAME TEAL TEAL_BG AMBER AMBER_BG RED RED_BG BLUE BLUE_BG GREY"
globals().update({name: getattr(base, name) for name in from_base.split()})


def amplification(fonts, zh):
    t = pick(zh)
    title = t("Where retries multiply", "重试在哪里放大")
    subtitle = t("One request through three call boundaries", "一个请求经过三个调用边界")
    c = Canvas(fonts, "amplification", title, subtitle)
    c.frame(title, subtitle, zh)
    labels = [t("Original", "原始请求"), t("Gateway", "网关"), t("Service", "服务"), t("Storage", "存储")]
    rows = [
        (t("Three layers retry", "三层都重试"), [1, 4, 16, 64], ["×4", "×4", "×4"], RED, RED_BG),
        (t("Only the service retries", "只有服务层重试"), [1, 1, 1, 4], ["×1", "×1", "×4"], TEAL, TEAL_BG),
    ]
    for i, (label, counts, factors, color, fill) in enumerate(rows):
        top = 136 + i * 174
        c.section(top, label, color)
        for j, (node, count) in enumerate(zip(labels, counts)):
            x, y = 32 + j * 150, top + 54
            c.box(x, y, 126, 80, fill=fill, stroke=color)
            c.text(x + 63, y + 26, node, 20, 700, color, "middle", max_width=112)
            c.text(x + 63, y + 62, str(count), 30, 700, INK, "middle")
            if j < len(factors):
                c.arrow(x + 129, y + 39, x + 147, y + 39, color, head=7)
                c.text(x + 138, y - 12, factors[j], 19, 700, color, "middle")
    c.section(486, t("At storage with a shared 10% budget", "存储调用共用 10% 的重试预算"), TEAL)
    c.box(32, 520, 514, 23, fill=TEAL_BG, stroke=TEAL, rx=6)
    c.box(546, 520, 51.4, 23, fill=AMBER_BG, stroke=AMBER, rx=6)
    c.dot(42, 576, 6, TEAL)
    c.text(58, 583, t("100 first attempts", "100 次首次尝试"), 22, 700, TEAL, max_width=235)
    c.dot(321, 576, 6, AMBER)
    c.text(337, 583, t("Up to 10 retries", "最多 10 次重试"), 22, 700, AMBER, max_width=260)
    c.text(32, 616, t("Up to 4 per request, up to 110 across this window.", "单个请求最多尝试 4 次，整个窗口最多尝试 110 次。"),
           20, 500, MUTED, max_width=576)
    return c


def idempotency(fonts, zh):
    t = pick(zh)
    title = t("One key, one reservation", "一个键对应一次预留")
    subtitle = t("The reply can disappear after the commit", "业务提交后，响应仍可能丢失")
    c = Canvas(fonts, "idempotency", title, subtitle)
    c.frame(title, subtitle, zh)
    c.card(32, 117, 576, 77, t("POST with a new key", "POST 带来新键"),
           t("Scope the key and record the request fingerprint", "限定键的作用域，记录请求参数指纹"),
           zh, BLUE, BLUE_BG, title_size=22, body_size=20)
    c.arrow(180, 194, 180, 233, BLUE)
    c.card(32, 234, 296, 92, t("PENDING", "处理中"),
           t("Atomically claim the key", "原子地占用这个键"),
           zh, AMBER, AMBER_BG, title_size=22, body_size=20)
    c.arrow(328, 280, 367, 280, AMBER)
    c.card(367, 234, 241, 92, t("Same key in flight", "同一键并发到达"),
           t("Wait or report pending", "等待或返回处理中"),
           zh, AMBER, AMBER_BG, title_size=21, body_size=19)
    c.arrow(180, 326, 180, 374, TEAL)
    c.card(32, 375, 296, 92, t("COMMITTED", "已提交"),
           t("Save effect and result", "一起保存业务变更和结果"),
           zh, TEAL, TEAL_BG, title_size=22, body_size=20)
    c.arrow(328, 421, 367, 421, RED, dash=True)
    c.card(367, 375, 241, 92, t("Response lost", "回复丢失"),
           t("Client sees no result", "客户端没有收到结果"),
           zh, RED, RED_BG, title_size=21, body_size=19)
    c.arrow(488, 467, 488, 508, RED, dash=True)
    c.arrow(180, 508, 180, 467, TEAL)
    c.card(32, 509, 576, 84, t("Retry with the same key", "使用同一个键重试"),
           t("Return the stored result without applying the write again", "返回保存的结果，写入只生效一次"),
           zh, TEAL, TEAL_BG, title_size=22, body_size=20)
    c.box(32, 618, 576, 56, fill=RED_BG, stroke=RED)
    c.text(320, 654, t("Same key with different parameters: reject", "键相同、参数不同：拒绝"),
           21, 700, RED, "middle", max_width=550)
    return c


def jitter(fonts, zh):
    t = pick(zh)
    title = t("How jitter changes arrival times", "抖动怎样改变到达时间")
    subtitle = t("120 clients, 3 retries, 50 ms base, 400 ms cap", "120 个客户端，重试 3 次，基准 50 毫秒，上限 400 毫秒")
    c = Canvas(fonts, "jitter", title, subtitle)
    c.frame(title, subtitle, zh)
    c.text(41, 124, t("Retry starts per 10 ms bin", "每 10 毫秒发起的重试数"), 18, 700, MUTED)
    x0, x1, chart_ms, bucket_ms = 94, 586, 1000, 10
    xscale = (x1 - x0) / chart_ms
    strategies = (
        (t("No jitter", "无抖动"), RED, lambda rng, limit, previous: limit),
        ("Full Jitter", TEAL, lambda rng, limit, previous: rng.uniform(0, limit)),
        ("Equal Jitter", BLUE, lambda rng, limit, previous: limit / 2 + rng.uniform(0, limit / 2)),
        ("Decorrelated Jitter", AMBER, lambda rng, limit, previous: min(400, rng.uniform(50, 3 * previous))),
    )
    for row, (label, color, next_delay) in enumerate(strategies):
        rng = Random(125)
        bins = [0] * (chart_ms // bucket_ms)
        for _ in range(120):
            elapsed, last_sleep = 0, 50
            for attempt in range(3):
                last_sleep = next_delay(rng, min(400, 50 * 2 ** attempt), last_sleep)
                elapsed += last_sleep
                bins[int(elapsed // bucket_ms)] += 1
        top = 150 + row * 112
        baseline = top + 84
        c.text(x0, top, label, 22, 700, color)
        for value in (0, 60, 120):
            y = baseline - value * 0.49
            c.line(x0, y, x1, y, FRAME, 1)
            c.text(x0 - 11, y + 4, str(value), 14, 500, MUTED, "end")
        for index, count in enumerate(bins):
            if count:
                x = x0 + index * bucket_ms * xscale
                c.add(f'<rect x="{x:.2f}" y="{baseline - count * 0.49:.2f}" width="{bucket_ms * xscale:.2f}" '
                      f'height="{count * 0.49:.2f}" fill="{color}"/>')
    for ms in range(0, chart_ms + 1, 200):
        x = x0 + ms * xscale
        c.line(x, 570, x, 576, MUTED, 1)
        c.text(x, 600, f"{ms:,}", 16, 500, MUTED, "middle")
    c.text(340, 638, t("Milliseconds after the shared failure", "从共同故障发生起算的毫秒数"),
           19, 700, INK, "middle", max_width=492)
    return c


def recovery(fonts, zh):
    t = pick(zh)
    title = t("The trigger ends. The load can stay.", "故障解除后，过量负载可能持续")
    subtitle = t("Illustrative load in attempts per second", "示例：每秒尝试次数")
    c = Canvas(fonts, "recovery", title, subtitle)
    c.frame(title, subtitle, zh)
    axis_left, axis_right = 111, 603
    trigger, restored = 173, 322

    def y(rate):
        return 430 - (rate - 600) * 0.43

    c.box(trigger, 148, restored - trigger, 282, fill=AMBER_BG, stroke=AMBER_BG, rx=3)
    c.text((trigger + restored) / 2, 137, t("Capacity dip", "容量下降"), 19, 700, AMBER, "middle")
    for rate in (600, 800, 1000, 1200):
        c.line(axis_left, y(rate), axis_right, y(rate), FRAME, 1)
        c.text(98, y(rate) + 5, f"{rate:,}", 16, 500, MUTED, "end")
    c.line(restored, 148, restored, 430, GREY, 1.3, dash=True)

    def trace(points, color, dash=False):
        for (x1, rate1), (x2, rate2) in zip(points, points[1:]):
            c.line(x1, y(rate1), x2, y(rate2), color, 3, dash)

    trace([(111, 1000), (trigger, 1000), (trigger, 720), (restored, 720), (restored, 1000), (599, 1000)], BLUE, True)
    trace([(111, 850), (238, 850), (295, 935), (599, 935)], TEAL)
    trace([(111, 850), (238, 850), (298, 1200), (599, 1200)], RED)
    c.text(586, y(1200) - 13, t("1,200 without a budget", "无预算：1,200"), 20, 700, RED, "end")
    c.text(586, y(1000) - 12, t("1,000 restored capacity", "恢复后容量：1,000"), 19, 700, BLUE, "end")
    c.text(586, y(935) + 27, t("935 with a 10% budget", "有 10% 的预算：935"), 20, 700, TEAL, "end")
    c.text(322, 463, t("Capacity restored", "容量恢复"), 18, 700, MUTED, "middle")
    c.arrow(435, 453, 589, 453, MUTED, head=9)
    c.text(597, 481, t("Time", "时间"), 17, 500, MUTED, "end")
    c.card(32, 499, 272, 96, t("Backlog keeps growing", "积压继续增长"),
           t("850 originals plus 350 retries", "850 次原始请求加 350 次重试"),
           zh, RED, RED_BG, title_size=20, body_size=18)
    c.card(320, 499, 288, 96, t("Backlog can drain", "有余力消化积压"),
           t("850 originals plus up to 85 retries", "850 次原始请求加最多 85 次重试"),
           zh, TEAL, TEAL_BG, title_size=20, body_size=18)
    c.text(32, 623, t("Server pushback can suppress retries sooner.", "服务端的过载反馈可以更早抑制重试。"),
           19, 700, MUTED, max_width=576)
    return c


if __name__ == "__main__":
    fonts = Fonts(sys.argv[1])
    for lang in ("en", "zh"):
        for figure in (amplification, idempotency, jitter, recovery):
            figure(fonts, lang == "zh").save(lang)
