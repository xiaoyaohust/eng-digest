// Draw the six bilingual figures for the Heat Map system design article.
// Run from site/:  node scripts/illustrations/heat-map/generate.mjs
// Both languages share one layout. The run fails if a label would leave its box
// or if a Chinese character is missing from the embedded font subset.
import { execFileSync } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const slug = "heat-map";
const here = path.dirname(fileURLToPath(import.meta.url));
const site = path.resolve(here, "../../..");
const outDir = path.join(site, "public/images/system-design", slug);
// Real H3 outlines, exported by geometry.py.
const geometry = JSON.parse(await readFile(path.join(here, "geometry.json"), "utf8"));
const palette = {
  background: "#101b2c", panel: "#15253a", border: "#415672", title: "#f0f6ff",
  text: "#d6e0ef", muted: "#aabbd1", teal: "#72e4d6", amber: "#ffc979", blue: "#a0c6ff",
  danger: "#f9aaae", line: "#526881", dim: "#2b405c"
};
// Cool to warm, shared by both client-side rendering styles.
const ramp = ["#2f5fa8", "#3fa7a0", "#8ccf6b", "#f2d250", "#f39a3d", "#e8503f"];
const titles = {
  architecture: ["Write path, read path, replay", "写入、读取与离线重放链路"],
  "spatial-rollup": ["Tiles, H3 cells, four levels", "瓦片、H3 cell 与四层汇总"],
  "hot-cell": ["Splitting a hot cell", "拆开热点 cell"],
  "query-planner": ["Bounded queries", "把查询成本限制住"],
  rendering: ["From tile response to pixels", "从瓦片数据到屏幕像素"],
  "correction-sharding": ["Corrections and shards", "数据修正与分片"]
};
export const alts = {
  architecture: [
    "The write path runs from Clients and SDK in 100-event batches to the Ingestion API and Kafka, where the synchronous part ends. Flink then writes rollups to ClickHouse, and a Raw Writer stores Parquet in S3. Spark or Trino reads S3 for exact exports and rebuilds ClickHouse partitions. The read path runs from web and mobile clients through the CDN and API Gateway to the Query Service, the Redis tile cache, and on a miss the Query Planner and ClickHouse.",
    "写入链路从客户端与 SDK 每批 100 条事件开始，经 Ingestion API 到 Kafka，同步部分到此结束。Flink 把汇总写入 ClickHouse，Raw Writer 把 Parquet 存进 S3。Spark 或 Trino 读取 S3，用于精确导出和重建 ClickHouse 分区。读取链路从 Web 与移动端经 CDN 和 API Gateway 到 Query Service，再到 Redis 瓦片缓存，未命中时经 Query Planner 查询 ClickHouse。"
  ],
  "spatial-rollup": [
    "On the left, a viewport splits into XYZ tiles. Tile 12/656/1583 becomes a bounding box that covers 544 r9 cells by center. A point belongs to an r11 cell and to its r9, r7, and r5 parents, and one r7 cell has 49 r9 descendants. On the right, a pyramid of four rollup levels: L3 with r5 cells, 1-day buckets, kept 2 years, for zoom 5 and below. L2 with r7, 1 hour, 180 days, zoom 6 to 9. L1 with r9, 5 minutes, 14 days, zoom 10 to 12. L0 with r11, 1 minute, 48 hours, zoom 13 and above.",
    "左侧，视口拆成若干 XYZ 瓦片。瓦片 12/656/1583 转成边界框，按中心点计算覆盖 544 个 r9 cell。一个点属于某个 r11 cell，也属于它的 r9、r7、r5 父级，一个 r7 cell 有 49 个 r9 后代。右侧是四层汇总金字塔：L3 用 r5，1 天一桶，保留 2 年，对应 zoom 5 及以下。L2 用 r7，1 小时，180 天，zoom 6 到 9。L1 用 r9，5 分钟，14 天，zoom 10 到 12。L0 用 r11，1 分钟，48 小时，zoom 13 及以上。"
  ],
  "hot-cell": [
    "With keyBy(cell_id), one Flink task receives all 100K events per second from Times Square while other tasks idle. With two stages, 64 salts give each stage 1 task about 1.6K events per second, with event_id deduplication under a 1-hour or 24-hour TTL, and stage 2 adds 64 partial counts by cell_id. The sink then inserts 10K to 100K aggregate rows at a time into SummingMergeTree, avoiding thousands of small parts.",
    "使用 keyBy(cell_id) 时，时报广场每秒 10 万条事件全部落到一个 Flink task，其他 task 空闲。两阶段聚合用 64 个 salt，让第一阶段每个 task 每秒只处理约 1.6K 条，并按 1 小时或 24 小时 TTL 做 event_id 去重，第二阶段按 cell_id 合并 64 份局部计数。随后每次向 SummingMergeTree 写入 1 万到 10 万行汇总，避免产生大量小 part。"
  ],
  "query-planner": [
    "The planner allows at most 2,000 cells and 20,000 estimated rows. One hour at zoom 12 needs 3,600 rows and runs on L1. Twenty-four hours needs 86,400 rows and is lowered to L2. If nothing fits, the API returns 422 and points to an export. The exact range 10:07 to 12:43 is stitched from 1-minute, 5-minute, and 1-hour buckets, 25 in total. For 500 cells, Cassandra needs 500 partition reads merged in the application, while ClickHouse runs one query with partial GROUP BY and SUM on each shard.",
    "Planner 最多允许 2,000 个 cell 和 20,000 行预估扫描量。zoom 12 查 1 小时需要 3,600 行，走 L1。查 24 小时需要 86,400 行，降到 L2。都放不下时，API 返回 422 并引导到离线导出。精确范围 10:07 到 12:43 由 1 分钟、5 分钟和 1 小时的桶拼成，共 25 个。查 500 个 cell 时，Cassandra 要读 500 个分区再由应用层合并，ClickHouse 只执行一条查询，在各 shard 本地做局部 GROUP BY 与 SUM。"
  ],
  rendering: [
    "A tile response lists cell A with 120, cell B with 800, and cell C with 3,000. The client GPU can fill H3 hexagons from cool to warm, or draw a blurred circle at each cell center, add overlaps, and apply a color ramp. Both use the same data. The alternative renders PNG or WebP on the server and caches it on the CDN, which makes the client very simple but hovering and restyling hard.",
    "瓦片响应里，cell A 为 120，cell B 为 800，cell C 为 3,000。客户端 GPU 可以按冷暖色填充 H3 六边形，也可以在每个 cell 中心画模糊圆，叠加后再套用色带。两种画法用同一份数据。另一种方案在服务端生成 PNG 或 WebP 并由 CDN 缓存，客户端极简，但悬停查看和切换样式都很困难。"
  ],
  "correction-sharding": [
    "On the left, a late event for 10:01 that arrives at 10:15, after the 5-minute watermark, is appended as a delta of 3, so 100 becomes 103. A larger repair goes from S3 raw events through a batch job, a staging table, and validation to REPLACE PARTITION, then raises dataset_version. On the right, US-West, EU, and Asia each run their own ingestion, Kafka, and Flink. Aggregates go to a shard chosen by H3 parent r4 and a virtual shard salt. Dense Manhattan is spread over several virtual shards, and a Seattle query contacts only the shards of its own region.",
    "左侧，10:01 的事件在 10:15 才到达，已超过 5 分钟 watermark，于是追加一条增量 3，100 变成 103。更大的修复从 S3 原始事件经批处理、staging 表和校验，执行 REPLACE PARTITION，再把 dataset_version 加一。右侧，US-West、EU、Asia 各自运行接入、Kafka 和 Flink。汇总按 H3 父级 r4 与虚拟分片 salt 选择 shard。密集的曼哈顿分散到多个虚拟分片，西雅图的查询只访问自己区域的分片。"
  ]
};
const escape = (value) => value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
let lang, content, bounds;
const PAD = 8;
const label = (values) => values[lang];
const same = (value) => [value, value];
function rect(x, y, w, h, fill, border = "none", radius = 10) {
  content.push(`  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${radius}" fill="${palette[fill] ?? fill}" stroke="${palette[border] ?? border}" />`);
}
function txt(x, y, values, style = "body", color = "text", anchor = "start", right = 406) {
  bounds.push(right - PAD);
  content.push(`  <text x="${x}" y="${y}" class="${style}" fill="${palette[color]}" text-anchor="${anchor}">${escape(label(values))}</text>`);
}
function arrow(d, color = "teal", dashed = false, end = true) {
  content.push(`  <path d="${d}" stroke="${palette[color]}" stroke-width="2" fill="none"${dashed ? ' stroke-dasharray="5 5"' : ""}${end ? ` marker-end="url(#${color}-arrow)"` : ""} />`);
}
function heading(y, values, color = "teal", x = 28, right = 406) { txt(x, y, values, "section", color, "start", right); }
function panel(y, h) { rect(14, y, 392, h, "panel", "border"); }
function chip(x, y, w, h, title, descriptions = [[], []], color = "teal") {
  rect(x, y, w, h, "background", "border", 8);
  txt(x + 9, y + 20, title, "chipTitle", color, "start", x + w + 4);
  label(descriptions).forEach((line, i) => txt(x + 9, y + 39 + i * 18, same(line), "small", "text", "start", x + w + 4));
}
function smallLines(x, y, values, color = "text", right = 406, step = 19) {
  label(values).forEach((line, i) => txt(x, y + i * step, same(line), "small", color, "start", right));
}
function shape(markup) { content.push(`  ${markup}`); }
// Pointy-top hexagon with circumradius r.
const hexPath = (cx, cy, r) => `M${[0, 1, 2, 3, 4, 5].map(i => {
  const a = Math.PI / 180 * (60 * i - 90);
  return `${(cx + r * Math.cos(a)).toFixed(1)} ${(cy + r * Math.sin(a)).toFixed(1)}`;
}).join("L")}Z`;
// Two hotspots of different strength on a small hexagon field, values 0 to 1.
function hexField(x, y, r) {
  const cells = [], dx = r * Math.sqrt(3);
  for (let row = 0; row < 7; row++) for (let col = 0; col < (row % 2 ? 6 : 7); col++) {
    const cx = x + r + col * dx + (row % 2 ? dx / 2 : 0), cy = y + r + row * r * 1.5;
    const u = (cx - x) / (dx * 7), v = (cy - y) / (r * 11);
    const bump = (a, b, s) => Math.exp(-((u - a) ** 2 + (v - b) ** 2) / s);
    cells.push({ cx, cy, value: Math.min(1, bump(0.38, 0.58, 0.035) + 0.62 * bump(0.76, 0.24, 0.02) + 0.04) });
  }
  return cells;
}

function diagram(name) {
  switch (name) {
    case "architecture": {
      panel(60, 118);
      heading(86, ["Write path · sync", "写入链路 · 同步"]);
      chip(22, 100, 112, 66, ["Clients / SDK", "客户端 / SDK"], [["100 events", "per batch"], ["每批 100 条", "事件"]], "title");
      arrow("M134 133H150");
      chip(152, 100, 116, 66, ["Ingestion API", "Ingestion API"], [["Validate and", "rate limit"], ["校验、限流", "发布到 Kafka"]]);
      arrow("M268 133H284");
      chip(286, 100, 112, 66, ["Kafka", "Kafka"], [["Replicate,", "then ACK"], ["副本写入后", "返回 ACK"]]);

      shape(`<path d="M14 197H406" stroke="${palette.danger}" stroke-width="2" stroke-dasharray="3 5" fill="none" />`);
      txt(24, 191, ["sync", "同步"], "small", "teal");
      txt(24, 214, ["async", "异步"], "small", "amber");
      panel(226, 236);
      arrow("M310 166V244H190V268", "amber", true);
      arrow("M368 166V268", "amber", true);
      heading(252, ["Aggregate", "聚合与存储"], "amber", 28, 184);
      chip(22, 270, 180, 66, ["Flink Aggregator", "Flink Aggregator"], [["H3 cells, time buckets,", "four rollup levels"], ["H3 cell、时间桶、", "四层汇总"]], "amber");
      chip(250, 270, 148, 66, ["Raw Writer", "Raw Writer"], [["Every raw event,", "unchanged"], ["原样保存每条", "原始事件"]], "amber");
      arrow("M112 336V370", "amber", true);
      arrow("M324 336V370", "amber", true);
      txt(122, 358, ["10K to 100K rows", "每批 1 万到 10 万行"], "small", "amber", "start", 262);
      chip(22, 372, 180, 78, ["ClickHouse", "ClickHouse"], [["Rollup Store", "heatmap_l0 to l3"], ["Rollup Store", "heatmap_l0 到 l3"]]);
      chip(250, 372, 148, 78, ["S3 / Parquet", "S3 / Parquet"], [["Raw source", "of truth"], ["原始数据的", "真相源"]], "amber");

      panel(476, 118);
      heading(502, ["Offline", "离线链路"], "blue", 62, 172);
      arrow("M324 450V512", "blue", true);
      chip(250, 514, 148, 66, ["Spark / Trino", "Spark / Trino"], [["Exact export,", "batch rebuild"], ["精确导出、", "批量重算"]], "blue");
      arrow("M250 547H170V452", "blue", true);
      smallLines(62, 530, [["REPLACE", "PARTITION", "for backfill"], ["回溯时用", "REPLACE", "PARTITION"]], "blue", 176);

      panel(608, 236);
      heading(634, ["Read path · sync", "读取链路 · 同步"], "teal", 62);
      chip(22, 650, 180, 66, ["Query Planner", "Query Planner"], [["Pick a level, cap", "cells and rows"], ["选择层级，限制", "cell 数和行数"]]);
      arrow("M44 650V452");
      chip(250, 650, 148, 66, ["Redis Tile Cache", "Redis 瓦片缓存"], [["Fixed z/x/y keys,", "80 to 95% hits"], ["固定 z/x/y key，", "命中 80% 到 95%"]]);
      arrow("M250 683H204");
      txt(226, 675, ["miss", "未命中"], "small", "muted", "middle", 262);
      arrow("M342 766V718");
      chip(22, 768, 112, 66, ["Web / Mobile", "Web / 移动端"], [["10 to 20 tiles", "per view"], ["每个视口 10", "到 20 张瓦片"]], "title");
      arrow("M134 801H150");
      chip(152, 768, 116, 66, ["CDN / API GW", "CDN / API GW"], [["Edge tile", "cache"], ["边缘缓存", "瓦片"]]);
      arrow("M268 801H284");
      chip(286, 768, 112, 66, ["Query Service", "Query Service"], [["Viewport", "to tiles"], ["视口拆成", "瓦片"]]);
      arrow("M14 866H40", "teal", false, false);
      txt(48, 871, ["Synchronous", "同步"], "small", "teal", "start", 200);
      arrow("M160 866H186", "amber", true, false);
      txt(194, 871, ["Asynchronous", "异步"], "small", "amber", "start", 306);
      arrow("M306 866H332", "blue", true, false);
      txt(340, 871, ["Offline", "离线"], "small", "blue");
      return 888;
    }
    case "spatial-rollup": {
      rect(14, 60, 190, 774, "panel", "border");
      rect(216, 60, 190, 774, "panel", "border");
      txt(26, 86, ["Screen to cells", "从屏幕到 cell"], "columnTitle", "teal", "start", 212);
      txt(228, 86, ["Rollup pyramid", "汇总金字塔"], "columnTitle", "amber", "start", 412);

      txt(26, 110, ["1. Viewport to tiles", "1. 视口拆成瓦片"], "small", "title", "start", 212);
      for (let row = 0; row < 3; row++) for (let col = 0; col < 4; col++) rect(34 + col * 38, 120 + row * 32, 38, 32, "background", "line", 0);
      rect(110, 152, 38, 32, "teal", "none", 0);
      shape(`<rect x="48" y="129" width="121" height="78" rx="5" fill="none" stroke="${palette.amber}" stroke-width="2.5" />`);
      txt(26, 236, ["z=12 x=656 y=1583", "z=12 x=656 y=1583"], "small", "teal", "start", 212);
      arrow("M109 243V259");
      txt(26, 278, ["2. BBOX to H3 cells", "2. BBOX 转 H3 cell"], "small", "title", "start", 212);
      shape(`<svg x="34" y="288" width="150" height="150" viewBox="0 0 150 150"><rect width="150" height="150" fill="${palette.background}" /><path d="${geometry.tile.path}" fill="${palette.teal}" fill-opacity=".13" stroke="${palette.teal}" stroke-width=".7" /></svg>`);
      shape(`<rect x="34" y="288" width="150" height="150" fill="none" stroke="${palette.teal}" stroke-width="2" />`);
      smallLines(26, 458, [
        [`${geometry.tile.count} r9 cells have their`, "center in this tile."],
        [`中心落在瓦片内的`, `r9 cell 共 ${geometry.tile.count} 个`]
      ], "text", 212);

      shape(`<path d="M26 492H192" stroke="${palette.border}" stroke-width="1" fill="none" />`);
      txt(26, 514, ["3. Point to H3 cell", "3. 点归入 H3 cell"], "small", "title", "start", 212);
      shape(`<g transform="translate(43 520) scale(1.1)"><path d="${geometry.family.children}" fill="${palette.blue}" fill-opacity=".1" stroke="${palette.blue}" stroke-width=".8" /><path d="${geometry.family.focus}" fill="${palette.teal}" /><path d="${geometry.family.parent}" fill="none" stroke="${palette.amber}" stroke-width="2.2" /></g>`);
      const point = geometry.family.point.map((v, i) => [43, 520][i] + v * 1.1);
      shape(`<circle cx="${point[0].toFixed(1)}" cy="${point[1].toFixed(1)}" r="2.6" fill="${palette.background}" />`);
      smallLines(26, 672, [
        [`One r7 cell (amber)`, `has ${geometry.family.count} r9 cells.`],
        [`一个 r7 cell（黄线）`, `含 ${geometry.family.count} 个 r9 cell`]
      ], "text", 212);
      txt(26, 722, ["(lat, lon)", "(lat, lon)"], "small", "title", "start", 212);
      ["r11", "r9", "r7", "r5"].forEach((r, i) => {
        rect(26 + i * 43, 736, 33, 28, "background", ["teal", "blue", "amber", "danger"][i], 6);
        txt(42.5 + i * 43, 755, same(r), "small", ["teal", "blue", "amber", "danger"][i], "middle", 212);
        if (i) arrow(`M${16 + i * 43 + 1} 750H${26 + i * 43 - 1}`, "teal", false, false);
      });
      smallLines(26, 788, [["Each child has", "exactly one parent."], ["每个子 cell 只有", "一个父 cell"]], "muted", 212);

      const levels = [
        ["L3", "r5", "danger", ["1-day bucket", "Keep 2 years", "zoom <= 5", "City, ~253 km²"], ["1 天一桶", "保留 2 年", "zoom <= 5", "城市，~253 km²"]],
        ["L2", "r7", "amber", ["1-hour bucket", "Keep 180 days", "zoom 6 to 9", "Area, ~5.16 km²"], ["1 小时一桶", "保留 180 天", "zoom 6 到 9", "片区，~5.16 km²"]],
        ["L1", "r9", "blue", ["5-minute bucket", "Keep 14 days", "zoom 10 to 12", "Blocks, ~0.105 km²"], ["5 分钟一桶", "保留 14 天", "zoom 10 到 12", "街区，~0.105 km²"]],
        ["L0", "r11", "teal", ["1-minute bucket", "Keep 48 hours", "zoom >= 13", "Building, ~2,150 m²"], ["1 分钟一桶", "保留 48 小时", "zoom >= 13", "楼宇，~2,150 m²"]]
      ];
      levels.forEach(([level, r, color], i) => {
        const top = 40 + i * 32, bottom = 40 + (i + 1) * 32 - 4, y = 100 + i * 32;
        shape(`<path d="M${311 - top / 2} ${y}H${311 + top / 2}L${311 + bottom / 2} ${y + 28}H${311 - bottom / 2}Z" fill="${palette[color]}" fill-opacity=".28" stroke="${palette[color]}" />`);
        txt(311, y + 19, same(level), "chipTitle", "title", "middle", 412);
      });
      txt(311, 248, ["fewer rows at the top", "越往上行数越少"], "small", "muted", "middle", 414);
      levels.forEach(([level, r, color, en, zh], i) => {
        const y = 262 + i * 141;
        rect(224, y, 174, 130, "background", "border", 8);
        rect(224, y + 12, 3, 106, color, "none", 2);
        txt(236, y + 25, same(`${level} · H3 ${r}`), "columnTitle", color, "start", 404);
        smallLines(236, y + 50, [en, zh], "text", 404, 21);
      });
      return 850;
    }
    case "hot-cell": {
      panel(60, 178);
      heading(87, ["One key: keyBy(cell_id)", "单一 key：keyBy(cell_id)"], "danger");
      chip(24, 110, 118, 66, ["Times Square", "时报广场"], [["one H3 cell", "100K events/s"], ["一个 H3 cell", "100K 事件/s"]], "danger");
      const tasks = (y, load) => [0, 1, 2, 3].forEach(i => {
        rect(232, y + i * 27, 160, 21, "background", i === 1 ? "danger" : "border", 4);
        if (i === 1) rect(232, y + i * 27, 160, 21, "#8e3b45", "danger", 4);
        txt(242, y + 15 + i * 27, i === 1 ? load : [`Task ${i + 1}: idle`, `Task ${i + 1}：空闲`], "small", i === 1 ? "title" : "muted");
      });
      tasks(100, ["Task 2: 100K/s", "Task 2：100K/s"]);
      arrow("M142 143H190V137H230", "danger");
      txt(28, 224, ["More machines cannot split one key.", "加再多机器，也拆不开同一个 key。"], "body", "title");

      panel(252, 318);
      heading(279, ["Two-stage salted aggregation", "两阶段加盐聚合"]);
      chip(20, 380, 112, 66, ["Times Square", "时报广场"], [["one H3 cell", "100K/s"], ["同一个 cell", "100K/s"]], "danger");
      txt(158, 304, ["Stage 1: cell_id + salt", "阶段 1：cell_id + salt"], "small", "amber", "start", 330);
      [[":0", 316], [":1", 354], [":2", 392], [":63", 454]].forEach(([salt, y]) => {
        arrow(`M132 413C144 413 142 ${y + 15} 155 ${y + 15}`, "amber");
        rect(158, y, 112, 30, "background", "amber", 6);
        txt(167, y + 20, same(salt), "small", "amber", "start", 200);
        txt(262, y + 20, same("~1.6K/s"), "small", "text", "end", 278);
        arrow(`M270 ${y + 15}C284 ${y + 15} 278 413 292 413`, "teal");
      });
      txt(214, 443, same("· · ·"), "small", "muted", "middle", 278);
      chip(295, 380, 102, 66, ["Stage 2", "阶段 2"], [["by cell_id:", "add 64 rows"], ["按 cell_id", "合并 64 份"]]);
      smallLines(28, 510, [
        ["salt = hash(event_id) in 0..63, so a retry meets", "its original. Dedup by event_id with a TTL of", "1 h or 24 h. Parent cells use stage 1 output."],
        ["salt = hash(event_id)，范围 0..63，重试会落到同一", "task。按 event_id 去重，TTL 1 小时或 24 小时。", "父级 cell 由第一阶段的结果继续汇总。"]
      ], "text");

      panel(584, 236);
      heading(611, ["Batch sink to ClickHouse", "批量写入 ClickHouse"], "blue");
      rect(24, 626, 180, 108, "background", "border", 8);
      rect(216, 626, 180, 108, "background", "border", 8);
      txt(34, 647, ["1 row per insert", "每次写 1 行"], "chipTitle", "danger", "start", 212);
      for (let row = 0; row < 4; row++) for (let col = 0; col < 12; col++) rect(35 + col * 13, 658 + row * 12, 8, 8, "danger", "none", 1);
      txt(34, 724, ["Small parts pile up", "小 part 越积越多"], "small", "text", "start", 212);
      txt(226, 647, ["10K to 100K rows", "每次写 1 万到 10 万行"], "chipTitle", "teal", "start", 408);
      rect(227, 658, 74, 44, "teal", "none", 3);
      rect(309, 658, 74, 44, "teal", "none", 3);
      txt(226, 724, ["Few large parts", "少量大 part"], "small", "text", "start", 404);
      smallLines(28, 758, [
        ["Each row is a delta since the last flush.", "SummingMergeTree adds rows that share a key,", "and queries use sum(count) with GROUP BY."],
        ["每一行都是上次 flush 以来的增量。", "SummingMergeTree 会把相同 key 的行相加，", "查询时用 sum(count) 配合 GROUP BY。"]
      ], "text");
      return 836;
    }
    case "query-planner": {
      panel(60, 252);
      heading(87, ["Estimate before querying", "先估算，再查询"]);
      rect(28, 100, 364, 28, "dim", "teal", 6);
      txt(38, 119, ["max_cells <= 2,000 · est. rows <= 20,000", "max_cells <= 2,000 · 预估行数 <= 20,000"], "small", "teal");
      const verdict = (y, need, sum, fits, result, color, width) => {
        txt(28, y, need, "small", "title", "start", 240);
        rect(28, y + 9, 196, 12, "background", "border", 3);
        rect(28, y + 9, width, 12, color, "none", 3);
        txt(28, y + 38, sum, "small", "text", "start", 246);
        arrow(`M232 ${y + 15}H256`, color);
        chip(258, y - 12, 136, 52, fits, result, color);
      };
      verdict(154, ["Zoom 12, last 1 hour", "zoom 12，最近 1 小时"], ["300 × 12 = 3,600 rows", "300 × 12 = 3,600 行"], ["Within budget", "预算以内"], [["Run on L1"], ["直接查 L1"]], "teal", 35);
      verdict(218, ["Zoom 12, last 24 hours", "zoom 12，最近 24 小时"], ["300 × 288 = 86,400 rows", "300 × 288 = 86,400 行"], ["Over budget", "超出预算"], [["Lower to L2"], ["自动降到 L2"]], "amber", 196);
      shape(`<path d="M28 270H392" stroke="${palette.border}" fill="none" />`);
      txt(28, 294, ["Nothing fits: 422, then offline export", "都放不下：返回 422，转离线导出"], "body", "danger");

      panel(326, 228);
      heading(353, ["Exact 10:07 to 12:43", "精确查询 10:07 到 12:43"], "amber");
      const at = minute => 28 + minute * 364 / 180;
      for (const [i, hour] of ["10:00", "11:00", "12:00", "13:00"].entries()) {
        shape(`<path d="M${at(i * 60).toFixed(1)} 380V432" stroke="${palette.line}" stroke-dasharray="3 4" fill="none" />`);
        txt(i === 0 ? 28 : i === 3 ? 392 : at(i * 60), 374, same(hour), "small", "muted", i === 0 ? "start" : i === 3 ? "end" : "middle");
      }
      rect(28, 390, 364, 32, "background", "border", 3);
      [[7, 10, "danger"], [10, 60, "amber"], [60, 120, "teal"], [120, 160, "amber"], [160, 163, "danger"]].forEach(([a, b, color]) =>
        rect(at(a).toFixed(1), 390, (at(b) - at(a) - 1).toFixed(1), 32, color, "none", 1));
      [["danger", ["L0: 3 + 3 one-minute buckets", "L0：3 + 3 个 1 分钟桶"]], ["amber", ["L1: 10 + 8 five-minute buckets", "L1：10 + 8 个 5 分钟桶"]], ["teal", ["L2: 1 one-hour bucket", "L2：1 个 1 小时桶"]]].forEach(([color, text], i) => {
        rect(28, 442 + i * 22, 12, 12, color, "none", 2);
        txt(48, 453 + i * 22, text, "small", "text");
      });
      smallLines(28, 521, [
        ["25 buckets in place of 156. Raise all levels to", "r7 before adding. Unfilled ends are left out."],
        ["共 25 个桶，逐分钟查要 156 个。相加前先统一", "到 r7 父级，两端未填色的部分不计入。"]
      ], "text", 406, 18);

      rect(14, 568, 190, 268, "panel", "border");
      rect(216, 568, 190, 268, "panel", "border");
      txt(26, 594, ["Cassandra", "Cassandra"], "columnTitle", "danger", "start", 212);
      txt(228, 594, ["ClickHouse", "ClickHouse"], "columnTitle", "teal", "start", 412);
      txt(26, 616, ["500 partition reads", "500 次分区范围读"], "small", "text", "start", 212);
      txt(228, 616, ["1 distributed query", "1 条分布式查询"], "small", "text", "start", 412);
      for (let i = 0; i < 9; i++) {
        rect(30 + i * 18, 630, 13, 30, "background", "danger", 2);
        shape(`<path d="M${36.5 + i * 18} 662L109 722" stroke="${palette.danger}" stroke-width="1.2" fill="none" />`);
      }
      rect(28, 724, 162, 30, "#8e3b45", "danger", 6);
      txt(109, 744, ["App merges all rows", "应用层合并所有行"], "small", "title", "middle", 206);
      smallLines(26, 778, [["Up to 30,000 rows", "cross the network", "for 60 buckets."], ["查 60 个桶时，最多", "30,000 行经过网络", "回到应用层。"]], "text", 212);
      for (let i = 0; i < 3; i++) {
        const x = 226 + i * 58;
        rect(x, 630, 52, 58, "background", "teal", 5);
        txt(x + 26, 648, same("shard"), "small", "teal", "middle", x + 60);
        txt(x + 26, 665, same("group"), "small", "text", "middle", x + 60);
        txt(x + 26, 681, same("+ sum"), "small", "text", "middle", x + 60);
        shape(`<path d="M${x + 26} 690L311 722" stroke="${palette.teal}" stroke-width="2" fill="none" />`);
      }
      rect(230, 724, 162, 30, "dim", "teal", 6);
      txt(311, 744, ["Merge partial sums", "合并局部结果"], "small", "title", "middle", 408);
      smallLines(228, 778, [["Reads 3 columns and", "returns only compact", "aggregates."], ["只读 3 列，只返回", "紧凑的聚合结果，", "fanout 在库内完成。"]], "text", 412);
      return 852;
    }
    case "rendering": {
      panel(60, 128);
      heading(87, ["The backend returns numbers", "后端只返回数字"]);
      chip(24, 100, 154, 72, ["ClickHouse", "ClickHouse"], [["Query Service,", "Redis, CDN"], ["Query Service、", "Redis、CDN"]]);
      arrow("M178 136H202");
      rect(204, 100, 192, 72, "background", "teal", 8);
      txt(214, 120, same("/tiles/12/656/1583"), "chipTitle", "teal", "start", 404);
      [["A", "120"], ["B", "800"], ["C", "3,000"]].forEach(([cell, value], i) => {
        txt(214 + i * 58, 142, same(`cell ${cell}`), "small", "muted", "start", 404);
        txt(214 + i * 58, 161, same(value), "small", "title", "start", 404);
      });

      arrow("M300 188V204");
      panel(206, 330);
      heading(233, ["Client GPU draws them", "前端 GPU 负责绘制"], "amber");
      rect(22, 246, 182, 180, "background", "border", 8);
      rect(216, 246, 182, 180, "background", "border", 8);
      const r = 14.2, field = hexField(27, 256, r);
      const color = value => ramp[Math.min(ramp.length - 1, Math.floor(value * ramp.length))];
      for (const { cx, cy, value } of field)
        shape(`<path d="${hexPath(cx, cy, r - 0.8)}" fill="${color(value)}" fill-opacity="${(0.35 + 0.65 * value).toFixed(2)}" />`);
      // The same field as a density surface: nested blurred layers, one per ramp step.
      const peak = (cx, cy, s) => ramp.map((fill, i) => {
        const size = s * (1 - i * 0.155);
        return `<ellipse cx="${cx}" cy="${cy}" rx="${(size * 1.05).toFixed(1)}" ry="${size.toFixed(1)}" fill="${fill}" fill-opacity="${(0.55 + i * 0.07).toFixed(2)}" />`;
      }).join("");
      shape(`<defs><filter id="blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="7" /></filter><clipPath id="surface"><rect x="217" y="247" width="180" height="178" rx="7" /></clipPath></defs>`);
      shape(`<g clip-path="url(#surface)"><g filter="url(#blur)">${peak(351, 293, 40).split("/>").slice(0, 4).join("/>")}/>${peak(289, 346, 70)}</g></g>`);
      txt(28, 446, ["H3 hexagons", "H3 六边形"], "chipTitle", "teal", "start", 212);
      txt(222, 446, ["Density surface", "连续渐变"], "chipTitle", "teal", "start", 412);
      smallLines(28, 465, [["cell_id to polygon,", "fill by value"], ["cell_id 转多边形，", "按数值上色"]], "text", 212, 18);
      smallLines(222, 465, [["Blur each center,", "add, apply ramp"], ["中心点画模糊圆，", "叠加后套用色带"]], "text", 412, 18);
      ramp.forEach((fill, i) => rect(92 + i * 40, 502, 40, 12, fill, "none", 0));
      txt(84, 513, ["Low", "低"], "small", "muted", "end");
      txt(340, 513, ["High", "高"], "small", "muted");

      panel(550, 128);
      heading(577, ["Alternative: server images", "另一种方案：服务端出图"], "blue");
      chip(24, 592, 104, 70, ["Aggregates", "聚合结果"], [["H3 cells", "and values"], ["H3 cell", "与数值"]], "blue");
      arrow("M128 627H148", "blue");
      chip(150, 592, 108, 70, ["Renderer", "渲染服务"], [["Draws PNG", "or WebP"], ["生成 PNG", "或 WebP"]], "blue");
      arrow("M258 627H278", "blue");
      chip(280, 592, 116, 70, ["CDN", "CDN"], [["1583.png", "to browser"], ["1583.png", "发给浏览器"]], "blue");

      rect(14, 692, 190, 158, "panel", "border");
      rect(216, 692, 190, 158, "panel", "border");
      txt(26, 718, ["Vector (chosen)", "矢量数据（首选）"], "columnTitle", "amber", "start", 212);
      txt(228, 718, ["PNG / WebP", "PNG / WebP"], "columnTitle", "blue", "start", 412);
      const mark = (x, y, good, text, right) => {
        shape(good ? `<path d="M${x} ${y - 5}l4 4 7-8" stroke="${palette.teal}" stroke-width="2.2" fill="none" />` : `<path d="M${x + 1} ${y - 9}l8 8m0-8l-8 8" stroke="${palette.danger}" stroke-width="2.2" fill="none" />`);
        txt(x + 18, y, text, "small", "text", "start", right);
      };
      [[true, ["Hover for counts", "悬停看数值"]], [true, ["Restyle instantly", "即时切换样式"]], [true, ["Small cached tiles", "小体积数据可缓存"]], [false, ["Needs client GPU", "依赖客户端 GPU"]]].forEach(([good, text], i) => mark(28, 745 + i * 26, good, text, 212));
      [[true, ["Simplest client", "客户端最简单"]], [true, ["Best CDN caching", "CDN 缓存最友好"]], [false, ["Hover is difficult", "难以悬停查看"]], [false, ["New style, new image", "换样式要重新出图"]]].forEach(([good, text], i) => mark(230, 745 + i * 26, good, text, 412));
      return 866;
    }
    case "correction-sharding": {
      const step = (x, y, h, title, descriptions, color) => {
        rect(x, y, 174, h, "background", "border", 8);
        txt(x + 10, y + 21, title, "chipTitle", color, "start", x + 178);
        label(descriptions).forEach((line, i) => txt(x + 10, y + 41 + i * 18, same(line), "small", "text", "start", x + 178));
      };
      rect(14, 60, 190, 310, "panel", "border");
      rect(14, 382, 190, 424, "panel", "border");
      rect(216, 60, 190, 746, "panel", "border");
      txt(26, 86, ["Late events", "迟到事件"], "columnTitle", "amber", "start", 212);
      txt(26, 408, ["Large repairs", "大范围修复"], "columnTitle", "blue", "start", 212);
      txt(228, 86, ["Regions and shards", "多区域与分片"], "columnTitle", "teal", "start", 412);

      shape(`<path d="M28 124H192" stroke="${palette.line}" stroke-width="2" fill="none" />`);
      shape(`<circle cx="44" cy="124" r="5" fill="${palette.amber}" /><path d="M104 112V136" stroke="${palette.danger}" stroke-width="2" /><circle cx="174" cy="124" r="5" fill="${palette.amber}" />`);
      shape(`<path d="M46 117C80 98 140 98 171 116" stroke="${palette.amber}" stroke-width="1.5" stroke-dasharray="3 3" fill="none" />`);
      txt(28, 154, same("10:01"), "small", "amber", "start", 80);
      txt(192, 154, same("10:15"), "small", "amber", "end", 208);
      txt(106, 154, same("+5 min"), "small", "danger", "middle", 150);
      smallLines(26, 176, [["Past the watermark,", "so state is gone."], ["已超过 watermark，", "Flink 状态已清除。"]], "text", 212);
      arrow("M109 202V218", "amber");
      step(22, 220, 62, ["Append a delta", "追加一条增量"], [["cell A, 10:01, +3"], ["cell A，10:01，+3"]], "amber");
      arrow("M109 282V298", "amber");
      step(22, 300, 62, ["SUM(count)", "SUM(count)"], [["100 + 3 = 103"], ["100 + 3 = 103"]], "teal");

      const repair = [
        [["S3 raw events", "S3 原始事件"], [["Parquet"], ["Parquet"]], "blue"],
        [["Spark / Flink batch", "Spark / Flink 批处理"], [["Recompute rollups"], ["重新计算汇总"]], "blue"],
        [["Staging table", "Staging 表"], [["Validate counts"], ["校验计数"]], "blue"],
        [["REPLACE PARTITION", "REPLACE PARTITION"], [["Atomic per shard"], ["每个 shard 原子替换"]], "teal"],
        [["dataset_version++", "dataset_version++"], [["Old keys expire"], ["旧缓存自动失效"]], "teal"]
      ];
      repair.forEach(([title, text, color], i) => {
        step(22, 420 + i * 76, 60, title, text, color);
        if (i) arrow(`M109 ${420 + i * 76 - 16}V${420 + i * 76 - 2}`, "blue", true);
      });

      [["US-West", "US-West"], ["EU", "EU"], ["Asia", "Asia"]].forEach((region, i) => {
        const y = 100 + i * 58;
        rect(224, y, 174, 50, "background", "border", 8);
        txt(234, y + 20, region, "chipTitle", "teal", "start", 402);
        txt(234, y + 39, ["API, Kafka, Flink", "API、Kafka、Flink"], "small", "text", "start", 402);
      });
      arrow("M311 266V284");
      step(224, 286, 80, ["Shard key", "分片 key"], [["H3 parent r4", "+ virtual shard salt"], ["H3 父级 r4", "+ 虚拟分片 salt"]], "amber");
      arrow("M311 366V384", "amber");

      const cluster = (y, name, hot, note) => {
        rect(224, y, 174, 150, "background", "border", 8);
        txt(234, y + 21, name, "chipTitle", hot ? "danger" : "blue", "start", 402);
        shape(`<path d="${hexPath(262, y + 65, 30)}" fill="${palette[hot ? "danger" : "blue"]}" fill-opacity="${hot ? ".45" : ".18"}" stroke="${palette[hot ? "danger" : "blue"]}" stroke-width="2" />`);
        txt(262, y + 70, same("r4"), "small", "title", "middle", 300);
        for (let i = 0; i < 4; i++) {
          const sy = y + 34 + i * 17;
          shape(`<path d="M292 ${y + 65}C308 ${y + 65} 304 ${sy + 6} 318 ${sy + 6}" stroke="${palette[hot ? "danger" : "blue"]}" stroke-width="1.5" fill="none" />`);
          rect(320, sy, 66, 12, hot ? "danger" : "blue", "none", 2);
        }
        smallLines(234, y + 120, note, "text", 402, 18);
      };
      cluster(386, ["Manhattan", "曼哈顿"], true, [["Load spread over", "virtual shards"], ["负载分散到多个", "虚拟分片"]]);
      cluster(546, ["Seattle", "西雅图"], false, [["A query contacts", "only these shards"], ["查询只访问", "这几个分片"]]);
      smallLines(226, 722, [["Geography keeps", "queries local. The salt", "keeps one dense city", "off a single shard."], ["地理分区让查询留在", "本地，salt 避免一座", "密集的城市压在", "单个分片上。"]], "muted", 414, 20);
      return 822;
    }
  }
}

async function embeddedFont(text) {
  const work = await mkdtemp(path.join(tmpdir(), "heat-map-font-"));
  try {
    const output = path.join(work, "subset.woff2");
    execFileSync(process.env.PYTHON ?? "python3", ["-m", "fontTools.subset", path.join(site, "scripts/fonts/NotoSansSC-Regular.ttf"),
      `--text=${[...new Set(text)].sort().join("")}`, "--flavor=woff2", "--layout-features=", `--output-file=${output}`]);
    return (await readFile(output)).toString("base64");
  } finally {
    await rm(work, { recursive: true, force: true });
  }
}

await mkdir(outDir, { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 420, height: 1050 } });
  for (const [index, suffix] of ["en", "zh"].entries()) {
    lang = index;
    for (const name of Object.keys(titles)) {
      content = [];
      bounds = [];
      txt(28, 35, titles[name], "title", "title");
      rect(28, 46, 48, 3, "teal", "none", 1);
      const height = diagram(name);
      const labels = content.join("\n").replace(/<[^>]+>/g, "");
      const font = suffix === "zh" ? `
    /* Noto Sans SC subset, SIL OFL 1.1. See site/scripts/fonts/OFL.txt. */
    @font-face { font-family: "Heat Map Diagram"; src: url(data:font/woff2;base64,${await embeddedFont(labels)}) format("woff2"); }` : "";
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 ${height}" width="420" height="${height}" role="img" aria-labelledby="title description" lang="${suffix === "zh" ? "zh-CN" : "en"}">
  <title id="title">${escape(label(titles[name]))}</title>
  <desc id="description">${escape(label(alts[name]))}</desc>
  <style>${font}
    text { font-family: Arial, ${lang ? '"Heat Map Diagram", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", ' : ""}sans-serif; }
    .title { font-size: ${lang ? 24 : 22}px; font-weight: 700; }
    .section { font-size: 18px; font-weight: 700; }
    .columnTitle { font-size: 16px; font-weight: 700; }
    .body { font-size: 16px; }
    .small { font-size: 14px; }
    .chipTitle { font-size: 14px; font-weight: 700; }
  </style>
  <defs>
${["teal", "amber", "blue", "danger"].map(color => `    <marker id="${color}-arrow" viewBox="0 0 6 6" refX="5.5" refY="3" markerWidth="4" markerHeight="4" orient="auto"><path fill="${palette[color]}" d="M0 0L6 3 0 6Z" /></marker>`).join("\n")}
  </defs>
  <rect width="420" height="${height}" rx="13" fill="${palette.background}" />
${content.join("\n")}
</svg>
`;
      await page.setContent(svg);
      const problems = await page.evaluate(async limits => {
        await document.fonts.ready;
        const texts = [...document.querySelectorAll("svg > text")];
        if (texts.length !== limits.length) return ["label count mismatch"];
        const boxes = texts.map(node => node.getBBox());
        const bad = texts.filter((_, i) => boxes[i].x + boxes[i].width > limits[i] || boxes[i].x < 14)
          .map(node => `overflow: ${node.textContent}`);
        boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b, j) => {
          const w = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x), h = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
          if (w > 1 && h > 5) bad.push(`overlap: ${texts[i].textContent} / ${texts[i + 1 + j].textContent}`);
        }));
        const chinese = [...new Set(texts.map(node => node.textContent).join("").match(/[\u3000-\u9fff]/g) ?? [])].join("");
        if (chinese && !document.fonts.check('16px "Heat Map Diagram"', chinese)) bad.push("embedded font not loaded");
        return bad;
      }, bounds);
      if (problems.length) { console.error(`${name}-${suffix}: ${problems.join("\n   ")}`); process.exitCode = 1; }
      await writeFile(path.join(outDir, `${name}-${suffix}.svg`), svg);
      console.log(`${name}-${suffix}.svg 420x${height}`);
    }
  }
} finally {
  await browser.close();
}
