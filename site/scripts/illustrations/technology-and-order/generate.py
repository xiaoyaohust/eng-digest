"""Render the bilingual figures for the essay on technology and political order.

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the 500 and 700 weights of the Fontsource Noto
Sans SC 5.3.1 chinese-simplified subset (see README.md).
Requires fonttools and brotli.
"""
from pathlib import Path
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/technology-and-order"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, CARD, SAND = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0", "#efe6d2"
WIDTH = 720


class Fonts:
    def __init__(self, folder):
        self.faces = {}
        for weight in (500, 700):
            self.faces[weight] = []
            for subset in ("chinese-simplified",):
                font = TTFont(Path(folder) / f"noto-sans-sc-{subset}-{weight}-normal.woff2")
                self.faces[weight].append((font.getGlyphSet(), font.getBestCmap(), font["hmtx"]))

    def glyph(self, weight, char):
        for glyphs, cmap, hmtx in self.faces[weight]:
            if ord(char) in cmap:
                name = cmap[ord(char)]
                return name, glyphs, hmtx[name][0]
        raise SystemExit(f"Missing glyph {char!r} (U+{ord(char):04X}) at weight {weight}")

    def width(self, text, size, weight):
        return sum(self.glyph(weight, c)[2] for c in text) * size / 1000


class Canvas:
    def __init__(self, fonts, height, title, desc, zh):
        self.fonts, self.height, self.title, self.desc, self.zh = fonts, height, title, desc, zh
        self.defs, self.body = {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size=18, weight=500, fill=INK, anchor="start"):
        if anchor != "start":
            w = self.fonts.width(text, size, weight)
            x -= w / 2 if anchor == "middle" else w
        uses, advance = [], 0
        for char in text:
            name, glyphs, adv = self.fonts.glyph(weight, char)
            key = f"g{weight}_{ord(char):x}"
            if char != " ":
                if key not in self.defs:
                    pen = SVGPathPen(glyphs)
                    glyphs[name].draw(pen)
                    self.defs[key] = pen.getCommands()
                if self.defs[key]:
                    uses.append(f'<use href="#{key}" x="{advance:.1f}"/>')
            advance += adv
        scale = size / 1000
        self.add(f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({scale:.4f} {-scale:.4f})">{"".join(uses)}</g>')

    def wrap(self, text, size, weight, width):
        zh = self.zh
        lines, line = [], ""
        tokens = list(text) if zh else text.split(" ")
        joiner = "" if zh else " "
        for token in tokens:
            trial = token if not line else line + joiner + token
            if self.fonts.width(trial, size, weight) <= width:
                line = trial
            elif zh and token in "，。、：”）》！":
                line = trial  # keep closing punctuation on the line it closes
            elif zh and line and line[-1] in "《“（":
                lines.append(line[:-1])  # an opening mark moves down with its text
                line = line[-1] + token
            else:
                lines.append(line)
                line = token
        if line:
            lines.append(line)
        return lines

    def paragraph(self, x, y, text, width, size=17, weight=500, fill=INK, leading=1.4, anchor="start"):
        lines = self.wrap(text, size, weight, width)
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, weight, fill, anchor)
        return len(lines)

    def lines_height(self, text, size, weight, width, leading=1.4):
        return len(self.wrap(text, size, weight, width)) * size * leading

    def frame(self, heading, subtitle):
        self.add(f'<rect x="0" y="0" width="{WIDTH}" height="{self.height}" rx="16" fill="{PAPER}" stroke="none"/>')
        self.add(f'<rect x="14" y="14" width="{WIDTH - 28}" height="{self.height - 28}" rx="9" fill="none" stroke="{FRAME}"/>')
        if self.fonts.width(heading, 28 if self.zh else 26, 700) > 640:
            raise SystemExit(f"Heading too wide: {heading}")
        self.text(36, 66, heading, 28 if self.zh else 26, 700)
        if self.paragraph(36, 98, subtitle, 648, size=16, fill=MUTED) > 1:
            raise SystemExit(f"Subtitle wraps: {subtitle}")
        self.add(f'<path d="M34 118H686" fill="none" stroke="{FRAME}" stroke-width="2" stroke-linecap="round"/>')

    def box(self, x, y, w, h, fill=CARD, stroke=FRAME, rx=12, dash=False, width=1):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{extra}/>')

    def arrow(self, x1, y1, x2, y2, color, width=3):
        self.add(f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>')
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        a = (x2 - ux * 12 + px * 7, y2 - uy * 12 + py * 7)
        b = (x2 - ux * 12 - px * 7, y2 - uy * 12 - py * 7)
        self.add(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{x2} {y2}L{b[0]:.1f} {b[1]:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')

    def save(self, name):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img"><title>{self.title}</title><desc>{self.desc}</desc>\n'
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{name}-{'zh' if self.zh else 'en'}.svg").write_text(svg)


GREEN, GREEN_BG, AMBER, AMBER_BG = "#3f6b3a", "#e2ebdc", "#8a6420", "#f4e8cb"


def icon(c, kind, x, y, color):
    """Small line drawings on a 44 by 36 grid whose top left corner is (x, y)."""
    shapes = {
        "ship": "M2 24H42L36 34H9ZM12 24V15H30V24M19 15V4H25V15M27 6C31 2 35 7 40 3",
        "gin": "M4 34V12H40V34M4 22H40M22 12A7 7 0 1 0 22.1 12M22 5V0M22 22V28M12 28H32",
        "train": "M4 26V12H24V26ZM24 26V17H38V26ZM30 17V9H34V17M2 26H42M11 26A4 4 0 1 0 11.1 26M31 26A4 4 0 1 0 31.1 26M9 16H18",
        "atom": "M22 15A3 3 0 1 0 22.1 15M4 18C4 9 40 9 40 18C40 27 4 27 4 18ZM12 3C20 -2 40 28 32 33C24 38 4 8 12 3ZM32 3C24 -2 4 28 12 33C20 38 40 8 32 3Z",
        "net": "M22 4A14 14 0 1 0 22.1 4M8 18H36M22 4C13 12 13 24 22 32M22 4C31 12 31 24 22 32",
    }
    c.add(f'<path transform="translate({x} {y})" d="{shapes[kind]}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')


def pick(zh, chinese, english):
    return chinese if zh else english


def uses(fonts, zh):
    rows = [
        (BLUE, "ship", pick(zh, "汽船、奎宁、后膛枪", "Steamboats, quinine, rifles"), pick(zh, "十九世纪", "19th century"),
         pick(zh, "深入过去难以控制的非洲内陆，扩大殖民统治，强迫居民劳动。", "Entering African interiors once hard to control, widening colonial rule, and forcing people to work."),
         pick(zh, "海外殖民早于工业革命，不能说是工业化造成的。", "Overseas colonies came before the Industrial Revolution, so industry did not cause them.")),
        (AMBER, "gin", pick(zh, "轧棉机", "Cotton gin"), pick(zh, "1793年", "1793"),
         pick(zh, "棉花更赚钱，种植园主要更多土地和奴隶。美国奴隶从1800年近90万增至1860年395万。", "Cotton paid better and planters wanted more land and more enslaved people: about 900,000 in 1800, 3.95 million in 1860."),
         pick(zh, "人数增长里也有自然繁衍的部分。", "Part of the growth in numbers was natural increase.")),
        (RED, "train", pick(zh, "铁路与飞机", "Railways and aircraft"), pick(zh, "1914年、1945年", "1914 and 1945"),
         pick(zh, "按时刻表运送军队，轰炸后方城市，在广岛和长崎投下原子弹。", "Moving armies by timetable, bombing cities behind the front, and dropping atomic bombs on Hiroshima and Nagasaki."),
         pick(zh, "它们是战争的工具，不能当作失灵的和平装置。", "They were tools of war, and should not be judged as a peace machine that failed.")),
        (GREEN, "atom", pick(zh, "核武器", "Nuclear weapons"), pick(zh, "1945年以后", "since 1945"),
         pick(zh, "用来威慑。核大国之间没有全面战争，1969年和1999年仍有有限冲突。", "Deterrence. The nuclear powers have fought no all out war, and had limited conflicts in 1969 and 1999."),
         pick(zh, "大战没有发生的原因，学者仍有争议。", "Why no great war came is still disputed.")),
        (INK, "net", pick(zh, "互联网", "The internet"), pick(zh, "二十世纪末以后", "late 20th century"),
         pick(zh, "信息变便宜，民族认同也在网上延续和变形。", "Information became cheap, and national identity went online and changed form."),
         pick(zh, "影响因国家而异，几项研究的方向不同。", "Effects vary by country, and studies point in different directions.")),
    ]
    probe = Canvas(fonts, 0, "", "", zh)
    xs, ws, gap = [36, 220, 478], [176, 250, 206], 8
    size, lead = (15.5, 1.45) if zh else (14.5, 1.4)
    name_size = 16 if zh else 17
    hs = []
    for _, _, name, when, use, limit in rows:
        left = 62 + probe.lines_height(name, name_size, 700, ws[0] - 28, 1.25) + 24
        hs.append(round(max(left, probe.lines_height(use, size, 500, ws[1] - 28, lead) + 30, probe.lines_height(limit, size, 500, ws[2] - 28, lead) + 30)))
    top = 188
    height = round(top + sum(hs) + gap * (len(rows) - 1) + 36)
    c = Canvas(fonts, height, pick(zh, "五种能力被拿去做什么", "Five powers and what they were used for"),
               pick(zh, "汽船、轧棉机、铁路与飞机、核武器和互联网各自的用途，以及每一格的限度。", "Steamboats, the cotton gin, railways and aircraft, nuclear weapons, and the internet, with their uses and the limits of each claim."), zh)
    c.frame(pick(zh, "工具被拿去做什么", "What the tools were used for"),
            pick(zh, "作者整理。右栏写明每一格不能推出什么", "Compiled by the author. The right column says what each row does not prove"))
    for x, w, t in zip(xs, ws, pick(zh, ("新的能力", "被拿去做什么", "限度"), ("New power", "What it was used for", "Limits"))):
        c.box(x, 136, w, 40, fill=SAND, stroke=FRAME, rx=8)
        c.text(x + w / 2, 162, t, 15.5, 700, INK, "middle")
    y = top
    for (color, kind, name, when, use, limit), h in zip(rows, hs):
        c.box(xs[0], y, ws[0], h, fill=color, stroke=color)
        icon(c, kind, xs[0] + 14, y + 14, CARD)
        n = c.paragraph(xs[0] + 14, y + 76, name, ws[0] - 28, size=name_size, weight=700, fill=CARD, leading=1.25)
        c.text(xs[0] + 14, y + 76 + (n - 1) * 21.25 + 22, when, 13.5, 500, CARD)
        c.box(xs[1], y, ws[1], h, fill=CARD, stroke=color, width=1.5)
        c.paragraph(xs[1] + 14, y + 30, use, ws[1] - 28, size=size, leading=lead)
        c.box(xs[2], y, ws[2], h, fill=PAPER, stroke=MUTED, dash=True)
        c.paragraph(xs[2] + 14, y + 30, limit, ws[2] - 28, size=size, fill=MUTED, leading=lead)
        y += h + gap
    c.save("uses")
    return height


def atlantic(fonts, zh):
    rows = [
        (pick(zh, "消息单程", "Messages, one way"),
         pick(zh, "以周计。1770年一例，将近七周", "Weeks. Almost seven in one case of 1770"),
         pick(zh, "同样靠帆船，以周计", "Also by sail, in weeks"),
         pick(zh, "电波最多约二十分钟，人和货慢得多", "Signals, about 20 minutes at most. People and cargo, far slower")),
        (pick(zh, "本地机构", "Local bodies"),
         pick(zh, "弗吉尼亚1619年起有民选议会", "Elected assembly in Virginia from 1619"),
         pick(zh, "1664年起有议会", "Assembly from 1664"),
         pick(zh, "没有定居者。1967年条约禁止各国主张主权", "No settlers. The treaty of 1967 bars claims of sovereignty")),
        (pick(zh, "财政与管辖", "Money and authority"),
         pick(zh, "1765年抗议印花税，只认本地议会征税", "Stamp Act protest of 1765: only local assemblies may tax"),
         pick(zh, "也抗议英国议会的无限管辖", "Also protested against unlimited power in Parliament"),
         pick(zh, "谁征税、谁管辖，没有答案", "Who taxes and who governs is unanswered")),
        (pick(zh, "安全与补给", "Security and supplies"),
         pick(zh, "本地能生产粮食和物资，1778年得到法国结盟", "Produced food and goods at home, allied with France in 1778"),
         pick(zh, "种植园主害怕奴隶起义，依赖英军", "Planters feared slave revolt and relied on the British army"),
         pick(zh, "空气和水都靠设备", "Air and water depend on machines")),
        (pick(zh, "结果", "Outcome"),
         pick(zh, "1776年宣布独立", "Independent in 1776"),
         pick(zh, "留在帝国之内", "Stayed in the empire"),
         pick(zh, "只能推测", "Conjecture only")),
    ]
    heads = [(BLUE, pick(zh, "北美十三州", "Thirteen colonies")), (GREEN, pick(zh, "牙买加", "Jamaica")), (MUTED, pick(zh, "火星（推测）", "Mars (conjecture)"))]
    probe = Canvas(fonts, 0, "", "", zh)
    xs, ws, gap = [36, 150, 330, 510], [106, 172, 172, 174], 8
    size, lead = (15, 1.42) if zh else (14, 1.38)
    hs = [round(max(probe.lines_height(t, size, 500, w - 24, lead) for t, w in zip(row, ws)) + 28) for row in rows]
    sea_top, sea_h = 138, 262
    head = sea_top + sea_h + 22
    top = head + 48
    height = round(top + sum(hs) + gap * (len(rows) - 1) + 36)
    c = Canvas(fonts, height, pick(zh, "宗主国与边缘社会", "A ruling country and its remote societies"),
               pick(zh, "伦敦与北美十三州、牙买加隔大西洋相望，并与推测中的火星比较。", "London faces the thirteen colonies and Jamaica across the Atlantic, compared with a conjectural Mars."), zh)
    c.frame(pick(zh, "隔着一片海，管辖权怎样分开", "Across one ocean, how authority came apart"),
            pick(zh, "示意图，方位与距离不按比例。火星一栏只是推测", "Schematic, not to scale. The Mars column is conjecture"))
    c.box(36, sea_top, 648, sea_h, fill="#dbe7ea", stroke=FRAME)
    for wy in range(sea_top + 30, sea_top + sea_h - 50, 34):
        for wx in range(262, 470, 52):
            c.add(f'<path d="M{wx} {wy}q8 -7 16 0t16 0" fill="none" stroke="#a9c3cb" stroke-width="2" stroke-linecap="round"/>')
    c.add(f'<path d="M37 {sea_top + 12}Q37 {sea_top + 1} 48 {sea_top + 1}H232C214 {sea_top + 40} 250 {sea_top + 70} 224 {sea_top + 104}C210 {sea_top + 126} 180 {sea_top + 128} 150 {sea_top + 150}C110 {sea_top + 160} 70 {sea_top + 150} 37 {sea_top + 166}Z" fill="{SAND}" stroke="{FRAME}"/>')
    c.add(f'<path d="M683 {sea_top + 12}Q683 {sea_top + 1} 672 {sea_top + 1}H520C502 {sea_top + 50} 536 {sea_top + 90} 512 {sea_top + 140}C520 {sea_top + 200} 560 {sea_top + 220} 580 {sea_top + sea_h - 1}H672Q683 {sea_top + sea_h - 1} 683 {sea_top + sea_h - 12}Z" fill="{SAND}" stroke="{FRAME}"/>')
    c.add(f'<ellipse cx="150" cy="{sea_top + 212}" rx="104" ry="36" fill="{SAND}" stroke="{FRAME}"/>')
    c.box(58, sea_top + 34, 144, 62, fill=BLUE, stroke=BLUE)
    c.text(130, sea_top + 60, heads[0][1], 17 if zh else 15.5, 700, CARD, "middle")
    c.text(130, sea_top + 82, pick(zh, "1776年独立", "left in 1776"), 13.5, 500, CARD, "middle")
    c.box(84, sea_top + 186, 132, 52, fill=GREEN, stroke=GREEN)
    c.text(150, sea_top + 208, heads[1][1], 17, 700, CARD, "middle")
    c.text(150, sea_top + 228, pick(zh, "留在帝国", "stayed"), 13.5, 500, CARD, "middle")
    c.box(546, sea_top + 78, 124, 72, fill=INK, stroke=INK)
    c.text(608, sea_top + 108, pick(zh, "伦敦", "London"), 18, 700, CARD, "middle")
    c.text(608, sea_top + 132, pick(zh, "国王与议会", "King, Parliament"), 13, 500, CARD, "middle")
    c.arrow(540, sea_top + 98, 208, sea_top + 58, RED, 2.8)
    c.arrow(208, sea_top + 82, 540, sea_top + 120, BLUE, 2.8)
    c.arrow(540, sea_top + 142, 222, sea_top + 206, GREEN, 2.8)

    def tag(x, y, label, color):
        w = fonts.width(label, 13.5, 700) + 16
        c.box(x - w / 2, y - 17, w, 25, fill=PAPER, stroke=color, rx=6)
        c.text(x, y, label, 13.5, 700, color, "middle")
    tag(384, sea_top + 62, pick(zh, "征税法案、驻军", "taxes and troops"), RED)
    tag(364, sea_top + 121, pick(zh, "只认本地议会", "only our assemblies"), BLUE)
    tag(396, sea_top + 188, pick(zh, "派兵保护", "military protection"), GREEN)
    c.text(384, sea_top + 244, pick(zh, "大西洋，约三千英里", "Atlantic, about 3,000 miles"), 14, 500, MUTED, "middle")
    for (color, label), x, w in zip(heads, xs[1:], ws[1:]):
        c.box(x, head, w, 40, fill=color, stroke=color, rx=8)
        c.text(x + w / 2, head + 26, label, 15.5 if zh else 14.5, 700, CARD, "middle")
    y = top
    for n, (row, h) in enumerate(zip(rows, hs)):
        last = n == len(rows) - 1
        c.box(xs[0], y, ws[0], h, fill=SAND, stroke=FRAME)
        c.paragraph(xs[0] + 12, y + 27, row[0], ws[0] - 20, size=size, weight=700, leading=lead)
        for (color, _), x, w, t in zip(heads, xs[1:], ws[1:], row[1:]):
            c.box(x, y, w, h, fill=CARD if color != MUTED else PAPER, stroke=color, dash=color == MUTED, width=1.8 if last else 1)
            c.paragraph(x + 12, y + 27, t, w - 24, size=size, weight=700 if last else 500, fill=color if last or color == MUTED else INK, leading=lead)
        y += h + gap
    c.save("atlantic")
    return height


def legitimacy(fonts, zh):
    def tracks(z):
        return [
            (RED, RED_BG, pick(z, "奴隶制", "Slavery"),
             [pick(z, ("六世纪", "法学家说它违反自然，仍属合法"), ("6th century", "Against nature, say jurists, yet lawful")),
              pick(z, ("1807年", "英国禁止贩奴"), ("1807", "Britain bans the slave trade")),
              pick(z, ("1833年", "英国立法废奴"), ("1833", "Britain passes abolition")),
              pick(z, ("1865年", "美国宪法废奴"), ("1865", "Thirteenth Amendment")),
              pick(z, ("1888年", "巴西废奴"), ("1888", "Brazil abolishes slavery"))],
             pick(z, "限度：1833年法案不含锡兰等地，1944年德国仍在大规模强迫劳动", "Limits: Ceylon and others left out in 1833. Mass forced labor in Germany in 1944")),
            (AMBER, AMBER_BG, pick(z, "君主专断", "Absolute monarchy"),
             [pick(z, ("1689年", "英国：未经议会同意征税非法"), ("1689", "England: no taxes without Parliament")),
              pick(z, ("1789年", "法国：主权归于国民"), ("1789", "France: sovereignty lies in the nation")),
              pick(z, ("1906年", "俄国：皇帝与议会分享权力"), ("1906", "Russia: the emperor shares power with a parliament"))],
             pick(z, "限度：各国早晚不同，从来没有全球统一的形态", "Limits: dates differ by country, and it was never one worldwide form")),
            (BLUE, BLUE_BG, pick(z, "殖民统治", "Colonial rule"),
             [pick(z, ("1885年", "柏林会议商定占领规则"), ("1885", "Berlin sets rules for occupation")),
              pick(z, ("1908年", "比利时政府接管刚果自由邦"), ("1908", "Belgium takes over the Congo Free State")),
              pick(z, ("1960年", "联合国：外来统治剥夺人权"), ("1960", "UN: alien rule denies human rights"))],
             pick(z, "限度：1960年表决时九国弃权，包括英国和法国", "Limits: nine states abstained in 1960, Britain and France among them")),
        ]
    probe = {z: Canvas(fonts, 0, "", "", z) for z in (True, False)}
    # Both languages share track heights, so one share card crop fits either file.
    label_h = []
    for a, b in zip(tracks(True), tracks(False)):
        label_h.append(max(probe[z].lines_height(t, 14, 500, 600 / len(tr[3]) - 14, 1.32) for z, tr in ((True, a), (False, b)) for _, t in tr[3]))
    top, gap = 138, 10
    hs = [round(104 + h + 30) for h in label_h]
    cards = [
        (pick(zh, "官职", "Office"), pick(zh, "威尼斯变富以后，大议会的席位反而成了世袭。", "As Venice grew rich, seats in its Great Council became hereditary.")),
        (pick(zh, "荣誉", "Honor"), pick(zh, "人人都有的荣誉，也就不再是荣誉。", "An honor that everyone holds is no longer an honor.")),
        (pick(zh, "安全", "Security"), pick(zh, "有了核武器，1969年和1999年仍有边境交火。", "Even with nuclear weapons, border fighting broke out in 1969 and 1999.")),
        (pick(zh, "规则制定权", "Making the rules"), pick(zh, "1766年，英国议会宣称可以约束殖民地的一切事务。", "In 1766 Parliament claimed power over the colonies in all cases.")),
    ]
    card_w, size = 156, 14.5 if zh else 14
    card_h = round(max(probe[zh].lines_height(t, size, 500, card_w - 24, 1.42) for _, t in cards) + 58)
    second = top + sum(hs) + gap * 2 + 40
    note = pick(zh, "从殖民、独立、联盟走到联邦的四步设想，属于推测，不能当作历史规律。", "The four steps from colonies to independence, union, and federation are conjecture and not a law of history.")
    note_h = round(probe[zh].lines_height(note, 14, 500, 612, 1.4) + 22)
    height = round(second + 14 + card_h + 14 + note_h + 34)
    c = Canvas(fonts, height, pick(zh, "失去正当性的制度与仍然稀缺的东西", "Institutions that lost legitimacy and things that stay scarce"),
               pick(zh, "奴隶制、君主专断和殖民统治的年代线，以及官职、荣誉、安全和规则制定权。", "Timelines of slavery, absolute monarchy, and colonial rule, with office, honor, security, and the power to make rules."), zh)
    c.frame(pick(zh, "什么失去了正当性，什么仍然稀缺", "What lost legitimacy, what stays scarce"),
            pick(zh, "作者选取的节点，间距不按年代比例", "Points chosen by the author. Spacing does not follow the years"))
    y = top
    for (color, bg, name, nodes, limit), h in zip(tracks(zh), hs):
        c.box(36, y, 648, h, fill=bg, stroke=color, width=1.5)
        c.text(56, y + 32, name, 19, 700, color)
        step = 608 / len(nodes)
        xs = [56 + step * i for i in range(len(nodes))]
        ly = y + 56
        c.add(f'<path d="M{xs[0] + 7:.1f} {ly}H{xs[-1] + 7:.1f}" stroke="{color}" stroke-width="5"/>')
        c.add(f'<path d="M{xs[-1] + 7:.1f} {ly}H666" stroke="{color}" stroke-width="3" stroke-dasharray="4 7"/>')
        for x, (year, label) in zip(xs, nodes):
            c.add(f'<circle cx="{x + 7:.1f}" cy="{ly}" r="8" fill="{color}" stroke="{PAPER}" stroke-width="3"/>')
            c.text(x, ly + 28, year, 15.5, 700, INK)
            c.paragraph(x, ly + 49, label, 600 / len(nodes) - 14, size=14, leading=1.32)
        if fonts.width(limit, 13.5, 500) > 612:
            raise SystemExit(f"Limit line too wide: {limit}")
        c.text(56, y + h - 14, limit, 13.5, 500, MUTED)
        y += h + gap
    c.text(36, second, pick(zh, "产量增加也不会变多的东西", "Things that more output does not multiply"), 18, 700)
    for i, (name, text) in enumerate(cards):
        x = 36 + i * (card_w + 8)
        c.box(x, second + 14, card_w, card_h, fill=CARD, stroke=GREEN, width=1.5)
        c.text(x + 12, second + 42, name, 16.5 if zh else 15.5, 700, GREEN)
        c.paragraph(x + 12, second + 67, text, card_w - 24, size=size, leading=1.42)
    ny = second + 14 + card_h + 14
    c.box(36, ny, 648, note_h, fill=PAPER, stroke=MUTED, dash=True)
    c.paragraph(54, ny + 24, note, 612, size=14, fill=MUTED, leading=1.4)
    c.save("legitimacy")
    return height


def main():
    fonts = Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (uses, atlantic, legitimacy):
            print(figure.__name__, "zh" if zh else "en", figure(fonts, zh))


if __name__ == "__main__":
    main()
