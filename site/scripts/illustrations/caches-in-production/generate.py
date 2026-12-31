"""Draw the bilingual cache figures and outline all visible text.

Run from site/ with the Fontsource font directory described next to this script.
Article figures go to public/. Temporary SVG artwork for the PNGs goes to .cache/.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = importlib.util.spec_from_file_location("figure_canvas", HERE.parent / "server-sent-events/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

from_canvas = ("Canvas Fonts pick INK MUTED WHITE FRAME TEAL TEAL_BG AMBER AMBER_BG "
               "RED RED_BG BLUE BLUE_BG GREY GREY_BG")
globals().update({name: getattr(base, name) for name in from_canvas.split()})
base.HEIGHTS = {"read-path": 790, "write-paths": 900, "stale-refill": 672, "hot-key": 634, "social": 627}


def read_path(fonts, zh):
    t = pick(zh)
    title = t("Where a miss goes next", "未命中后，请求去哪一层")
    c = Canvas(fonts, "read-path", title,
               t("HTTP responses, application objects, and database pages along one read path.",
                 "一条读路径上的 HTTP 响应、应用对象和数据库数据页。"))
    c.frame(title, t("A hit stops the descent at that layer", "在哪一层命中，就在哪一层停止下探"), zh)
    tiers = [
        (t("Browser", "浏览器"), t("Private HTTP response", "私有 HTTP 响应"), BLUE, BLUE_BG),
        (t("CDN edge", "CDN 边缘"), t("Shareable HTTP response", "可共用的 HTTP 响应"), BLUE, BLUE_BG),
        (t("Reverse proxy", "反向代理"), t("HTTP response near the app", "应用前的 HTTP 响应"), BLUE, BLUE_BG),
        (t("Local app cache", "应用本地缓存"), t("Object in one process", "单个进程里的对象"), TEAL, TEAL_BG),
        (t("Shared app cache", "共享应用缓存"), t("Encoded object for the fleet", "供全部实例复用的编码对象"), TEAL, TEAL_BG),
        (t("Database", "数据库"), t("Buffer pool holds pages", "缓冲池保存数据页"), AMBER, AMBER_BG),
    ]
    for index, (name, body, color, bg) in enumerate(tiers):
        y = 121 + index * 94
        c.card(32, y, 344, 66, name, body, zh, color, bg, title_size=22, body_size=18, max_lines=1)
        if index < len(tiers) - 1:
            c.arrow(201, y + 67, 201, y + 92, color)
    c.line(392, 125, 392, 373, BLUE, 3)
    c.text(408, 224, t("HTTP caching", "HTTP 缓存"), 21, 700, BLUE, max_width=190)
    c.paragraph(408, 254, t("Origin directives and validation", "由源站指令和验证规则管理"), 188, zh, size=18, max_lines=3)
    c.line(392, 408, 392, 554, TEAL, 3)
    c.text(408, 454, t("Application scope", "本文范围"), 21, 700, TEAL, max_width=190)
    c.paragraph(408, 484, t("App owns keys and invalidation", "应用负责键设计和失效"), 188, zh, size=18, max_lines=3)
    c.line(392, 595, 392, 653, AMBER, 3)
    c.paragraph(408, 614, t("Engine owns page lifetime", "存储引擎负责数据页管理"), 188, zh, size=18, max_lines=2)
    c.arrow(201, 659, 201, 703, AMBER)
    c.text(215, 689, t("page miss", "数据页未命中"), 17, 500, AMBER, max_width=150)
    c.card(32, 704, 344, 54, t("Storage", "存储"), "", zh, GREY, GREY_BG, title_size=22)
    return c


def triplet(c, y, labels, zh, colors):
    for i, (label, (color, bg)) in enumerate(zip(labels, colors)):
        x = 32 + i * 201
        c.box(x, y, 174, 68, fill=bg, stroke=color)
        c.centered(x, y, 174, 68, label, zh, size=21, weight=700, fill=INK, max_lines=2)
        if i < 2:
            c.arrow(x + 175, y + 34, x + 199, y + 34, color, head=8)


def write_paths(fonts, zh):
    t = pick(zh)
    title = t("Who loads, who commits, who waits", "谁回源，谁提交，谁等待")
    c = Canvas(fonts, "write-paths", title,
               t("Cache aside and read through reads, plus three paths for database writes.",
                 "旁路缓存、读穿的读路径，以及三种数据库写入路径。"))
    c.frame(title, t("Steps run left to right within each row", "每行按从左到右的顺序执行"), zh)
    app, cache, db, fail = (BLUE, BLUE_BG), (TEAL, TEAL_BG), (AMBER, AMBER_BG), (RED, RED_BG)

    c.section(133, t("Cache aside", "旁路缓存"), BLUE)
    triplet(c, 155, [t("App misses", "应用查缓存\n未命中"), t("App reads DB", "应用查数据库"),
                     t("App fills cache", "应用回填缓存")], zh, (app, db, cache))
    triplet(c, 244, [t("DB commits", "数据库提交"), t("Delete fails", "缓存删除失败"),
                     t("Old hit lasts to TTL", "旧值可命中\n直到 TTL 到期")], zh, (db, fail, fail))
    c.text(32, 340, t("The failed delete leaves the cached copy readable.", "删除失败，旧副本仍可被读到。"),
           18, 500, RED, max_width=576)

    c.section(389, t("Read through", "读穿"), TEAL)
    triplet(c, 412, [t("Interface misses", "缓存接口\n未命中"), t("Loader reads DB", "加载器\n查数据库"),
                     t("Fill and return", "回填并返回")], zh, (cache, db, cache))
    c.text(32, 508, t("The loader runs behind the cache interface.", "加载器在缓存接口内部执行。"),
           18, 500, MUTED, max_width=576)

    c.section(554, t("Write through", "直写"), TEAL)
    triplet(c, 577, [t("DB commits", "数据库提交"), t("Publish to cache", "发布到缓存"),
                     t("Acknowledge", "确认成功")], zh, (db, cache, app))
    c.text(32, 673, t("A crash after commit can leave a stale copy.", "提交后崩溃，缓存副本可能仍是旧值。"),
           18, 500, MUTED, max_width=576)

    c.section(718, t("Write behind", "异步回写"), AMBER)
    triplet(c, 741, [t("Accept and queue", "接受写入并入队"), t("Acknowledge", "确认成功"),
                     t("DB commits later", "稍后提交数据库")], zh, (cache, app, db))
    c.text(32, 842, t("A durable queue preserves accepted writes.", "持久队列保留已接受的写入。"),
           18, 500, MUTED, max_width=576)
    return c


def stale_refill(fonts, zh):
    t = pick(zh)
    title = t("An old read tries to refill the cache", "旧读请求尝试回填缓存")
    c = Canvas(fonts, "stale-refill", title,
               t("A late version 7 fill arrives after a version 8 invalidation.",
                 "版本 8 触发失效后，版本 7 的回填才到。"))
    c.frame(title, t("The cache retains a minimum acceptable version", "缓存保留最低可接受版本"), zh)
    for x, name, color in [(122, t("Reader A", "读者 A"), BLUE), (320, t("Writer", "写入者"), AMBER),
                           (518, t("Cache", "缓存"), TEAL)]:
        c.text(x, 149, name, 22, 700, color, "middle", max_width=175)
        c.line(x, 164, x, 509, FRAME, 2, dash=True)

    c.card(40, 178, 164, 83, t("Read DB", "读数据库"), t("Version 7", "版本 7"), zh, BLUE, BLUE_BG,
           title_size=21, body_size=19, max_lines=1)
    c.card(238, 270, 164, 83, t("Commit", "提交"), t("Version 8", "版本 8"), zh, AMBER, AMBER_BG,
           title_size=21, body_size=19, max_lines=1)
    c.arrow(402, 311, 434, 311, AMBER, head=8)
    c.card(436, 270, 164, 83, t("Delete value", "删掉旧值"), t("Min version 8", "最低版本 8"), zh, TEAL, TEAL_BG,
           title_size=20, body_size=19, max_lines=1)

    c.line(122, 260, 122, 412, BLUE, 2, dash=True)
    c.dot(122, 412, 5, BLUE)
    c.arrow(122, 412, 517, 412, BLUE)
    c.text(320, 397, t("Late fill carries version 7", "迟到的回填携带版本 7"), 20, 700, BLUE, "middle", max_width=374)
    c.card(436, 434, 164, 75, t("Reject fill", "拒绝回填"), "7 < 8", zh, RED, RED_BG,
           title_size=21, body_size=19, max_lines=1)
    c.box(32, 550, 576, 84, fill=TEAL_BG, stroke=TEAL)
    c.centered(32, 550, 576, 84, t("Compare and fill in one cache operation, even when the value slot is empty.",
                                  "即使值为空，也要在一次缓存操作内比较版本并决定是否回填。"),
               zh, size=21, weight=700, fill=INK, max_lines=2)
    return c


def hot_key(fonts, zh):
    t = pick(zh)
    title = t("One hot key, 1,000 concurrent misses", "一个热键，1,000 个并发未命中")
    c = Canvas(fonts, "hot-key", title,
               t("A burst after expiry reaches the database directly or shares one load in a singleflight group.",
                 "到期后的一批请求可以各自打到数据库，也可以在一个单飞组里共用一次回源。"))
    c.frame(title, t("All lookups miss before the first refill completes", "第一个回填完成前，所有查找均未命中"), zh)
    c.section(142, t("Independent refills", "各自回填"), RED)
    triplet(c, 166, [t("1,000 misses", "1,000 个\n未命中"), t("Each calls DB", "各自查数据库"),
                     t("Up to 1,000 reads", "最多 1,000 次\n数据库读取")], zh,
            ((BLUE, BLUE_BG), (RED, RED_BG), (RED, RED_BG)))
    for y in (264, 278, 292):
        c.arrow(90, y, 552, y, RED, head=8, width=1.8)

    c.section(342, t("One singleflight group", "同一个单飞组"), TEAL)
    triplet(c, 366, [t("1,000 misses", "1,000 个\n未命中"), t("One loader", "一个加载者"),
                     t("One DB read", "一次数据库读取")], zh,
            ((BLUE, BLUE_BG), (TEAL, TEAL_BG), (AMBER, AMBER_BG)))
    c.arrow(320, 435, 320, 473, TEAL)
    c.box(102, 475, 436, 60, fill=TEAL_BG, stroke=TEAL)
    c.centered(102, 475, 436, 60, t("999 waiters share the result", "其余 999 个等待者共用结果"), zh,
               size=22, weight=700, fill=TEAL, max_lines=1)
    c.paragraph(34, 578, t("One load per group. Each caller keeps its own deadline.", "每个组只回源一次。调用者各自保留截止时间。"),
                572, zh, size=20, fill=MUTED, max_lines=2)
    return c


def social(fonts, zh):
    t = pick(zh)
    title = t("Caches in Production", "缓存的生产实践")
    c = Canvas(fonts, "social", title,
               t("One thousand concurrent misses combine into one database read.",
                 "上千个并发未命中合并为一次数据库读取。"))
    teal, muted, border = "#7cd8cf", "#a9c0d5", "#29455d"
    c.add('<rect width="1200" height="627" fill="#081725"/>')
    for x in range(0, 1200, 40):
        c.line(x, 0, x, 627, "#102638", width=1)
    for y in range(0, 627, 40):
        c.line(0, y, 1200, y, "#102638", width=1)
    c.box(27, 27, 1146, 573, fill="none", stroke=border, rx=24, width=2)
    c.line(72, 91, 119, 91, teal, width=3)
    c.text(137, 100, t("Engineering Field Notes", "工程随记"), 26, 700, teal, max_width=470)

    for index, line in enumerate(t(["Caches in", "Production"], ["缓存的", "生产实践"])):
        c.text(70, 234 + 98 * index, line, 90, 700, WHITE, max_width=548)
    for index, line in enumerate(t(["Read reuse, invalidation,", "and protecting the database"],
                                  ["读复用、缓存失效", "与数据库保护"])):
        c.text(74, 414 + 50 * index, line, 35, 500, muted, max_width=525)
    c.text(74, 551, "SYSTEMCRAFTLAB.COM", 20, 700, muted, max_width=420)

    c.line(628, 92, 628, 535, border, width=2)
    for index, (amount, name, color, fill) in enumerate([
        ("1,000", t("Concurrent misses", "并发未命中"), "#f2b778", "#2b2430"),
        ("1", t("Shared loader", "共享加载者"), teal, "#102d39"),
        ("1", t("Database read", "数据库读取"), "#b7cff5", "#172b46"),
    ]):
        y = 107 + index * 144
        c.box(676, y, 443, 111, fill=fill, stroke=color, rx=17, width=2.3)
        c.text(713, y + 74, amount, 56, 700, color, max_width=160)
        c.text(884, y + 64, name, 23, 700, WHITE, max_width=214)
        if index < 2:
            c.arrow(895, y + 113, 895, y + 142, color, width=3, head=12)
    return c


def main():
    fonts = Fonts(sys.argv[1])
    base.DESTINATION = SITE / "public/images/field-notes/caches-in-production"
    for lang in ("en", "zh"):
        for figure in (read_path, write_paths, stale_refill, hot_key):
            figure(fonts, lang == "zh").save(lang)
    # Match the shared social generator's canvas without changing its layout.
    base.WIDTH = 1200
    base.DESTINATION = SITE / ".cache/caches-in-production"
    for lang in ("en", "zh"):
        social(fonts, lang == "zh").save(lang)


if __name__ == "__main__":
    main()
