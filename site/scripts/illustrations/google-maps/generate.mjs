// Draw the six bilingual figures for the Google Maps system design article.
// Run from site/:  node scripts/illustrations/google-maps/generate.mjs
// Both languages share one layout. The run fails if a label would leave its box
// or if a Chinese character is missing from the embedded font subset.
import { execFileSync } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const slug = "google-maps";
const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const outDir = path.join(site, "public/images/system-design", slug);
const palette = {
  background: "#101b2c", panel: "#15253a", border: "#415672", title: "#f0f6ff",
  text: "#d6e0ef", muted: "#aabbd1", teal: "#72e4d6", amber: "#ffc979", blue: "#a0c6ff",
  danger: "#f9aaae", line: "#526881", dim: "#2b405c"
};
const titles = {
  capacity: ["Load at one billion daily users", "10 亿 DAU 的规模推演"],
  architecture: ["Three paths, one sync boundary", "三条链路与同步边界"],
  tiles: ["Tiles, layers, and rollout", "瓦片网格、图层与版本切换"],
  routing: ["Multi-level routing", "多层算路与双缓冲路况"],
  traffic: ["GPS points to road speeds", "从 GPS 点到道路速度"],
  navigation: ["Trips, closures, releases", "导航成本、封路与地图发布"]
};
const alts = {
  capacity: [
    "Peak load at one billion daily users. 3.5M tile requests per second at 88 GB/s fall to 35K at the origin after a 99% CDN hit rate. 10.5M GPS points per second become 700K uploads in 15-second batches. 175K ETA refreshes per second are five times the 35K route requests. Vector tiles take 1 TB against 100 PB of images, the 123 GB road graph fits in a 256 GB machine, and a 1 GB weight set changes by 25 MB per minute.",
    "10 亿 DAU 的峰值负载。每秒 350 万次瓦片请求、88 GB/s 带宽，经 99% CDN 命中后源站只剩 35K/s。每秒 1,050 万个 GPS 点按 15 秒一批变成 700K 次上报。ETA 刷新 175K/s，是算路 35K/s 的 5 倍。矢量瓦片 1 TB，图片 100 PB。123 GB 路网装进 256 GB 单机，1 GB 全量权重每分钟只变 25 MB。"
  ],
  architecture: [
    "Three paths. Map viewing goes from the client to the CDN and object storage. Routing and search go through the API Gateway to the Routing Service with its in-memory graph and Redis session, or to the Search Service and OpenSearch. GPS uploads go through Location Ingest, cross the asynchronous boundary into Kafka, Flink, and a traffic file in object storage that the Routing Service loads. A weekly Map Build Pipeline reads PostgreSQL and writes new tiles and graphs.",
    "三条链路。看地图从客户端到 CDN 和对象存储。算路与搜索经 API Gateway 到达带内存路网和 Redis 会话的 Routing Service，或 Search Service 与 OpenSearch。GPS 上报经 Location Ingest 跨过异步边界，进入 Kafka、Flink 和对象存储中的路况文件，再由 Routing Service 加载。每周运行的 Map Build Pipeline 读取 PostgreSQL，写出新版瓦片和路网。"
  ],
  tiles: [
    "Tile 11/328/715 splits into four children, including Seattle tile 12/656/1430, and is scaled up as a placeholder until they load. Lookups go from memory to disk, CDN, and object storage. The base map caches for one year and the traffic layer for 60 seconds. A new version rolls out at 1, 5, 20, and 100 percent with cache warming and ETag 304 responses.",
    "瓦片 11/328/715 分成四张子瓦片，其中包括西雅图的 12/656/1430。子瓦片到达前，先放大上一级垫底。查找顺序为内存、磁盘、CDN、对象存储。底图缓存 1 年，路况图层缓存 60 秒。新版本按 1%、5%、20%、100% 分批切换，配合热门预热和 ETag 304。"
  ],
  routing: [
    "The search explores small cells near the start and end and crosses large cells with one clique lookup each. In the benchmark on 4.19M nodes, Dijkstra took 349 ms, A* 134 ms, and MLD 4.7 ms. Traffic updates fill a spare copy of weight and clique, then switch one pointer. The live speed share alpha is 1 up to 30 minutes ahead, falls linearly, and reaches 0 at 90 minutes.",
    "起点和终点附近在小 cell 内精细搜索，中间的大 cell 各查一次 clique 直接跨过。419 万点实测中 Dijkstra 349 ms，A* 134 ms，MLD 4.7 ms。路况更新写入备用的 weight 和 clique，再切换一个指针。实时速度权重 alpha 在 30 分钟内为 1，随后线性下降，90 分钟时降到 0。"
  ],
  traffic: [
    "Phones upload a batch every 15 seconds and receive 202. Kafka holds points by trip across 512 partitions. Flink matches tracks to roads with an HMM and Viterbi, aggregates one-minute event-time windows with 30 seconds of lateness, smooths and applies privacy filters, and writes a 25 MB file each minute. The delay budget adds 15, 5, 60, 30, 15, and 30 seconds for a maximum of about 2.6 minutes.",
    "手机每 15 秒上报一批并收到 202。Kafka 按行程把点放进 512 个分区。Flink 用 HMM 和 Viterbi 贴路，按 1 分钟事件时间窗汇总并等待 30 秒迟到数据，再做平滑和隐私过滤，每分钟写出 25 MB 文件。延迟预算依次为 15、5、60、30、15、30 秒，最多约 2.6 分钟。"
  ],
  navigation: [
    "On the left, three navigation operations by frequency and cost: a local off-route check every second at no server cost, an ETA refresh every 60 seconds at about 0.1 ms, and a reroute at about 20 ms when off route or more than 10 percent slower. On the right, a closure confirmed by officials or three users becomes a CLOSED flag in the traffic file, and an immutable map release passes 10,000 test routes before one PostgreSQL transaction activates it.",
    "左侧是导航三种操作的频率与成本：每秒在本地判断偏航，服务端开销为 0。每 60 秒刷新 ETA，约 0.1 ms。偏航或变差超过 10% 时重新算路，约 20 ms。右侧是官方或三名用户确认的封路变成路况文件里的 CLOSED 标记，以及不可变地图版本通过 1 万条测试路线后，由一个 PostgreSQL 事务切换生效。"
  ]
};
const escape = (value) => value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
let lang, content, bounds;
const PAD = 8;
const label = (values) => values[lang];
function rect(x, y, w, h, fill, border = "none", radius = 10) {
  content.push(`  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${radius}" fill="${palette[fill]}" stroke="${palette[border] ?? border}" />`);
}
function txt(x, y, values, style = "body", color = "text", anchor = "start", right = 406) {
  bounds.push(right - PAD);
  content.push(`  <text x="${x}" y="${y}" class="${style}" fill="${palette[color]}" text-anchor="${anchor}">${escape(label(values))}</text>`);
}
function lines(x, y, values, color = "text", right = 406) {
  label(values).forEach((line, i) => txt(x, y + i * 23, [line, line], "body", color, "start", right));
}
function arrow(d, color = "teal", dashed = false, end = true) {
  content.push(`  <path d="${d}" stroke="${palette[color]}" stroke-width="2" fill="none"${dashed ? ' stroke-dasharray="5 5"' : ""}${end ? ` marker-end="url(#${color}-arrow)"` : ""} />`);
}
function heading(y, values, color = "teal", x = 28) { txt(x, y, values, "section", color); }
function panel(y, h) { rect(14, y, 392, h, "panel", "border"); }
function box(x, y, w, h, title, descriptions, color = "teal") {
  rect(x, y, w, h, "background", "border", 8);
  txt(x + 12, y + 23, title, "boxTitle", color, "start", x + w);
  lines(x + 12, y + 45, descriptions, "text", x + w);
}
function flow(y, h, title, descriptions, color = "teal") {
  panel(y, h);
  rect(14, y + 12, 3, h - 24, color, "none", 2);
  heading(y + 26, title, color);
  lines(28, y + 51, descriptions);
}
// A small box whose text uses the 14px size, for rows of three or four boxes.
function chip(x, y, w, h, title, descriptions = [[], []], color = "teal") {
  rect(x, y, w, h, "background", "border", 8);
  txt(x + 8, y + 20, title, "chipTitle", color, "start", x + w + 4);
  label(descriptions).forEach((line, i) => txt(x + 8, y + 39 + i * 18, [line, line], "small", "text", "start", x + w + 4));
}
function smallLines(x, y, values, color = "text", right = 406, step = 19) {
  label(values).forEach((line, i) => txt(x, y + i * step, [line, line], "small", color, "start", right));
}
function shape(markup) { content.push(`  ${markup}`); }
function diagram(name) {
  switch (name) {
    case "capacity": {
      panel(60, 122);
      heading(87, ["Map tiles · peak", "地图瓦片 · 峰值"]);
      rect(28, 100, 364, 18, "teal", "none", 4);
      txt(28, 137, ["3.5M req/s · 88 GB/s (~700 Gbps)", "3.5M 请求/s · 88 GB/s（约 700 Gbps）"], "body", "title");
      rect(28, 150, 4, 18, "amber", "none", 1);
      txt(42, 165, ["35K/s at the origin, 99% CDN hits", "源站 35K/s，CDN 命中 99%"], "body", "amber");

      panel(196, 122);
      heading(223, ["GPS uploads · peak", "GPS 上报 · 峰值"]);
      rect(28, 236, 364, 18, "teal", "none", 4);
      txt(28, 273, ["10.5M points/s sampled", "采样 10.5M 点/s"], "body", "title");
      rect(28, 286, 24, 18, "amber", "none", 3);
      txt(62, 301, ["700K req/s in 15-second batches", "15 秒一批，700K 请求/s"], "body", "amber");

      panel(332, 122);
      heading(359, ["ETA refresh vs. routing · peak", "刷新 ETA 与算路 · 峰值"], "blue");
      rect(28, 372, 364, 18, "blue", "none", 4);
      txt(28, 409, ["175K/s ETA refreshes", "刷新 ETA 175K/s"], "body", "title");
      rect(28, 422, 73, 18, "amber", "none", 4);
      txt(111, 437, ["35K/s routes, one fifth", "算路 35K/s，只有五分之一"], "body", "amber");

      panel(468, 262);
      heading(495, ["Storage and memory", "存储与内存"]);
      box(26, 508, 178, 58, ["1 TB vector", "矢量 1 TB"], [["all styles share it"], ["所有样式共用"]]);
      box(216, 508, 178, 58, ["100 PB images", "图片 100 PB"], [["one copy per style"], ["每种样式一份"]], "danger");
      txt(28, 592, ["Road graph in one 256 GB machine", "全球路网装进 256 GB 单机"], "body", "title");
      rect(28, 602, 364, 18, "dim", "border", 4);
      rect(28, 602, 175, 18, "teal", "none", 4);
      txt(213, 616, ["~123 GB used", "占用约 123 GB"], "small", "text");
      txt(28, 652, ["Weights: 1 GB full, 25 MB per minute", "通行时间：全量 1 GB，每分钟 25 MB"], "body", "title");
      rect(28, 662, 364, 18, "dim", "border", 4);
      rect(28, 662, 9, 18, "amber", "none", 2);
      txt(47, 676, ["2.5% changes each minute", "每分钟变化 2.5%"], "small", "amber");
      txt(28, 711, ["Bars share a scale within each group.", "同组条形按同一比例绘制。"], "small", "muted");
      return 746;
    }
    case "architecture": {
      panel(60, 104);
      heading(86, ["View the map · sync", "看地图 · 同步"]);
      chip(26, 98, 94, 52, ["Client", "客户端"], [["App / Web"], ["App / Web"]], "title");
      arrow("M120 124H148");
      chip(149, 98, 94, 52, ["CDN", "CDN"], [["99% hits"], ["命中 99%"]]);
      arrow("M243 124H271");
      chip(272, 98, 122, 52, ["Object Storage", "对象存储"], [["tiles/"], ["tiles/"]]);

      panel(178, 276);
      heading(204, ["Routes, search, uploads · sync", "算路、搜索、上报 · 同步"]);
      chip(26, 216, 94, 34, ["Client", "客户端"], [[], []], "title");
      arrow("M120 233H148");
      chip(149, 216, 245, 34, ["API Gateway", "API Gateway"]);
      arrow("M184 250V262H100V275");
      arrow("M210 250V275");
      arrow("M339 250V275");
      chip(20, 277, 126, 76, ["Routing Service", "Routing Service"], [["Road graph", "in memory"], ["整区路网", "常驻内存"]]);
      chip(150, 277, 120, 76, ["Search Service", "Search Service"], [["Places and", "addresses"], ["地点和", "地址"]]);
      chip(274, 277, 126, 76, ["Location Ingest", "Location Ingest"], [["202 once Kafka", "accepts it"], ["Kafka 收下后", "返回 202"]]);
      arrow("M100 353V385");
      arrow("M210 353V385");
      chip(54, 387, 92, 56, ["Redis", "Redis"], [["nav session"], ["导航会话"]]);
      chip(150, 387, 120, 56, ["OpenSearch", "OpenSearch"], [["places"], ["places"]]);

      shape(`<path d="M14 482H406" stroke="${palette.danger}" stroke-width="2" stroke-dasharray="3 5" fill="none" />`);
      txt(62, 474, ["sync", "同步"], "small", "teal", "start", 160);
      txt(62, 500, ["async", "异步"], "small", "amber", "start", 160);
      panel(512, 210);
      arrow("M337 353V545", "amber", true);
      heading(536, ["Collect traffic", "收集路况"], "amber", 62);
      chip(214, 547, 180, 56, ["Kafka", "Kafka"], [["location-points, 24 h"], ["location-points，24 h"]], "amber");
      arrow("M304 603V633", "amber", true);
      chip(214, 635, 180, 74, ["Flink Traffic Pipeline", "Flink Traffic Pipeline"], [["Match and aggregate", "every minute"], ["贴路并汇总", "每分钟一批"]], "amber");
      arrow("M214 672H188", "amber", true);
      chip(26, 635, 160, 74, ["Object Storage", "对象存储"], [["traffic/*.bin", "tiles/ and graph/"], ["traffic/*.bin", "tiles/ 与 graph/"]], "amber");
      arrow("M37 635V355", "amber", true);
      txt(62, 598, ["load every minute", "每分钟加载"], "small", "amber", "start", 214);

      panel(736, 112);
      heading(762, ["Map build · weekly", "地图构建 · 每周"], "blue", 128);
      arrow("M100 774V711", "blue", true);
      chip(26, 776, 160, 58, ["Map Build Pipeline", "Map Build Pipeline"], [["New tiles and graph"], ["新版瓦片和路网"]], "blue");
      arrow("M214 805H188", "blue", true);
      chip(214, 776, 180, 58, ["PostgreSQL", "PostgreSQL"], [["Source of truth"], ["地点与版本的真相源"]], "blue");
      arrow("M14 868H40", "teal", false, false);
      txt(48, 873, ["Synchronous", "同步"], "small", "teal", "start", 200);
      arrow("M214 868H240", "amber", true, false);
      txt(248, 873, ["Asynchronous", "异步"], "small", "amber");
      return 890;
    }
    case "tiles": {
      const road = (x, y, s, width, opacity) => shape(`<g transform="translate(${x} ${y}) scale(${s})" fill="none" stroke-linecap="round" opacity="${opacity}"><path d="M0 34C30 30 44 52 60 60S96 84 120 78" stroke="${palette.amber}" stroke-width="${width}" /><path d="M78 0C74 28 62 44 60 60S40 100 44 120M0 92H48M78 20H120" stroke="${palette.blue}" stroke-width="${width * 0.6}" /></g>`);
      panel(60, 258);
      heading(87, ["Slippy grid · (z, x, y)", "瓦片网格 · (z, x, y)"]);
      rect(28, 102, 130, 130, "dim", "border", 2);
      road(33, 107, 1, 9, 0.45);
      txt(28, 252, ["z-1 · 11/328/715", "z-1 · 11/328/715"], "small", "text", "start", 210);
      arrow("M170 167H226");
      txt(175, 157, ["× 4", "× 4"], "small", "teal", "start", 240);
      for (const [x, y] of [[236, 102], [302, 102], [236, 168], [302, 168]]) rect(x, y, 64, 64, "background", "border", 2);
      road(241, 107, 1, 4, 1);
      shape(`<rect x="236" y="102" width="64" height="64" fill="none" stroke="${palette.teal}" stroke-width="2.5" />`);
      txt(236, 252, ["z · 12/656/1430", "z · 12/656/1430"], "small", "teal");
      lines(28, 280, [
        ["The parent, scaled 2×, fills the screen", "until its children arrive. No blank map."],
        ["子瓦片到达前，先把上一级放大 2 倍", "垫底。先模糊后清晰，不会白屏。"]
      ]);

      panel(332, 134);
      heading(359, ["Lookup order", "查找顺序"]);
      chip(24, 372, 78, 34, ["Memory", "内存"]);
      arrow("M102 389H115");
      chip(117, 372, 58, 34, ["Disk", "磁盘"]);
      arrow("M175 389H188");
      chip(190, 372, 56, 34, ["CDN", "CDN"]);
      arrow("M246 389H259");
      chip(261, 372, 135, 34, ["Object Storage", "对象存储"]);
      lines(28, 430, [
        ["Each step runs only on a miss. The CDN", "merges identical misses into one fetch."],
        ["上一层未命中才查下一层。CDN 中间层", "把相同的回源请求合并成一次。"]
      ]);

      panel(480, 116);
      heading(507, ["Two layers, two lifetimes", "两个图层，两种缓存时间"]);
      rect(28, 520, 364, 28, "dim", "teal", 6);
      txt(38, 539, ["Base map · versioned URL · 1 year", "底图 · URL 带版本号 · 缓存 1 年"], "small", "teal");
      rect(28, 556, 364, 28, "dim", "amber", 6);
      txt(38, 575, ["Traffic · separate tiles · 60 s TTL", "路况 · 独立瓦片层 · TTL 60 秒"], "small", "amber");

      panel(610, 238);
      heading(637, ["Switch without a stampede", "切换版本不打爆源站"], "amber");
      [[1, 1], [5, 3.6], [20, 14.4], [100, 72]].forEach(([percent, h], i) => {
        rect(28 + i * 94, 742 - h, 82, h, "amber", "none", 2);
        txt(69 + i * 94, 760, [`${percent}%`, `${percent}%`], "small", "text", "middle");
      });
      lines(28, 787, [
        ["1. Staged rollout over 1 to 2 days", "2. Hot tiles pushed to the CDN first", "3. ETag match returns 304, saving data"],
        ["1. 用一两天分批切换", "2. 提前把热门瓦片推到 CDN", "3. ETag 相同返回 304，节省流量"]
      ]);
      return 864;
    }
    case "routing": {
      panel(60, 200);
      heading(87, ["Fine at the ends, coarse between", "两端精细，中间大步跨过"]);
      const small = (x) => {
        rect(x, 118, 62, 62, "background", "teal", 4);
        shape(`<path d="M${x + 6} 149L${x + 20} 132L${x + 36} 140L${x + 56} 149M${x + 6} 149L${x + 22} 166L${x + 40} 160L${x + 56} 149M${x + 20} 132L${x + 22} 166M${x + 36} 140L${x + 40} 160" stroke="${palette.teal}" stroke-width="1.6" fill="none" />`);
        for (const [dx, dy] of [[6, 31], [20, 14], [36, 22], [22, 48], [40, 42], [56, 31]]) shape(`<circle cx="${x + dx}" cy="${118 + dy}" r="3" fill="${palette.teal}" />`);
      };
      const big = (x) => {
        rect(x, 104, 100, 90, "background", "blue", 4);
        shape(`<path d="M${x + 6} 149H${x + 93}" stroke="${palette.blue}" stroke-width="3" fill="none" />`);
        for (const dx of [4, 96]) shape(`<circle cx="${x + dx}" cy="149" r="4" fill="${palette.blue}" />`);
        txt(x + 50, 137, ["clique", "clique"], "small", "blue", "middle", x + 108);
        txt(x + 50, 173, ["1 lookup", "查表一次"], "small", "text", "middle", x + 108);
      };
      small(24); arrow("M86 149H97"); big(100); arrow("M200 149H215"); big(218); arrow("M318 149H331"); small(334);
      txt(24, 215, ["Start cell", "起点小 cell"], "small", "teal", "start", 150);
      txt(396, 215, ["End cell", "终点小 cell"], "small", "teal", "end");
      txt(28, 244, ["Skip every small road inside a big cell.", "大 cell 内部的小路一条都不看。"]);

      panel(274, 164);
      heading(301, ["Measured on 4.19M nodes", "419 万点实测"], "amber");
      [["Dijkstra", 349, "349 ms · 1.98M nodes", "349 ms · 198 万点"], ["A*", 134, "134 ms · 700K nodes", "134 ms · 70 万点"], ["MLD", 4.7, "4.7 ms · 3,700 nodes", "4.7 ms · 3,700 点"]].forEach(([algorithm, ms, en, zh], i) => {
        const y = 314 + i * 40;
        txt(28, y + 15, [algorithm, algorithm], "boxTitle", "title", "start", 110);
        rect(108, y + 2, Math.max(4, ms * 0.8), 14, ms < 5 ? "teal" : "line", "none", 2);
        txt(108, y + 32, [en, zh], "small", ms < 5 ? "teal" : "text");
      });

      panel(452, 194);
      heading(479, ["Double-buffered traffic", "双缓冲更新路况"], "blue");
      box(26, 492, 172, 78, ["Copy A · in use", "A 份 · 使用中"], [["weight[]", "clique[]"], ["weight[]", "clique[]"]]);
      box(222, 492, 172, 78, ["Copy B · writing", "B 份 · 写入中"], [["weight[] first,", "then clique[]"], ["先写 weight[]，", "再算 clique[]"]], "amber");
      arrow("M198 531H220", "amber", true);
      txt(28, 594, ["One pointer switches both together.", "一个指针同时切换两者。"], "body", "title");
      smallLines(28, 616, [
        ["Switching weight alone broke 21 of 40", "test queries. Old queries finish on A."],
        ["只换 weight 时，40 次查询错了 21 次。", "进行中的查询继续用 A，直到结束。"]
      ], "text");

      panel(660, 208);
      heading(687, ["Live share alpha by time ahead", "实时路况权重 alpha"], "teal");
      shape(`<path d="M60 706V812H388" stroke="${palette.line}" stroke-width="1.5" fill="none" />`);
      shape(`<path d="M60 716H150L330 812H60Z" fill="${palette.teal}" opacity="0.16" />`);
      shape(`<path d="M60 716H150L330 812H388" stroke="${palette.teal}" stroke-width="3" fill="none" />`);
      shape(`<path d="M150 716V812" stroke="${palette.line}" stroke-width="1" stroke-dasharray="3 4" fill="none" />`);
      txt(50, 721, ["1", "1"], "small", "text", "end");
      txt(50, 816, ["0", "0"], "small", "text", "end");
      txt(72, 770, ["Live", "实时"], "small", "teal", "start", 150);
      txt(166, 790, ["Blend", "混合"], "small", "text", "start", 260);
      txt(300, 760, ["Historical", "历史速度"], "small", "amber");
      txt(60, 832, ["0", "0"], "small", "muted", "middle");
      txt(150, 832, ["30 min", "30 分钟"], "small", "muted", "middle");
      txt(330, 832, ["90 min", "90 分钟"], "small", "muted", "middle");
      txt(28, 856, ["speed = alpha × live + (1 - alpha) × typical", "速度 = alpha × 实时 + (1 - alpha) × 历史"], "small", "text");
      return 884;
    }
    case "traffic": {
      flow(60, 76, ["Phone · 1 point per second", "手机 · 每秒一个点"], [
        ["Upload every 15 s, get 202"], ["每 15 秒上报一批，收到 202"]
      ]);
      arrow("M40 136V152", "amber", true);
      flow(154, 99, ["Kafka · location-points", "Kafka · location-points"], [
        ["key=trip_id · acks=1 · 512 partitions", "Raw points kept for 24 hours"],
        ["key=trip_id · acks=1 · 512 分区", "原始点只留 24 小时"]
      ], "amber");
      arrow("M40 253V269", "amber", true);
      panel(271, 176);
      rect(14, 283, 3, 152, "amber", "none", 2);
      heading(297, ["Flink · Match with HMM + Viterbi", "Flink · HMM + Viterbi 贴路"], "amber");
      shape(`<path d="M30 330H390" stroke="${palette.blue}" stroke-width="7" stroke-linecap="round" fill="none" />`);
      shape(`<path d="M30 372H390" stroke="${palette.line}" stroke-width="5" stroke-linecap="round" fill="none" />`);
      [[52, 338], [104, 326], [156, 346], [208, 334], [260, 349], [312, 327], [364, 337]].forEach(([x, y]) => shape(`<circle cx="${x}" cy="${y}" r="4.5" fill="${palette.amber}" stroke="${palette.background}" stroke-width="1.5" />`));
      txt(390, 318, ["Highway", "高速"], "small", "blue", "end");
      txt(390, 392, ["Frontage road, 15 m away", "辅路，相距 15 米"], "small", "muted", "end");
      smallLines(28, 414, [
        ["Changing roads needs a 2 km detour, so the", "whole track settles on the highway."],
        ["换到另一条路要绕行 2 公里，得分极低，", "整段轨迹因此稳定在高速上。"]
      ], "text");
      arrow("M40 447V463", "amber", true);
      flow(465, 168, ["Flink · Aggregate and filter", "Flink · 汇总与过滤"], [
        ["1-minute event-time window", "Wait 30 s for late data", "Smooth: (n × obs + 5 × typ) / (n + 5)", "Privacy: n ≥ 3 distinct trips,", "first and last 200 m removed"],
        ["1 分钟事件时间窗", "迟到数据最多等 30 秒", "平滑：(n × obs + 5 × typ) / (n + 5)", "隐私：至少 3 个不同行程，", "去掉首尾各 200 米"]
      ], "amber");
      arrow("M40 633V649", "amber", true);
      flow(651, 99, ["Traffic file · 25 MB per minute", "路况文件 · 每分钟 25 MB"], [
        ["traffic/{region}/{minute}.bin", "Loaded by every Routing Service"],
        ["traffic/{region}/{minute}.bin", "每台 Routing Service 都加载"]
      ]);
      panel(766, 222);
      heading(793, ["Freshness budget · max ~2.6 min", "新鲜度预算 · 最多约 2.6 分钟"], "blue");
      const stages = [[15, "teal", "Fill a batch", "凑满一批"], [5, "danger", "Kafka, match", "Kafka 与贴路"], [60, "amber", "Window", "1 分钟窗口"], [30, "blue", "Late data", "等迟到数据"], [15, "title", "Write, fetch", "写文件、下载"], [30, "line", "Clique, swap", "重算并切换"]];
      let x = 28;
      stages.forEach(([seconds, color, en, zh], i) => {
        const w = seconds * 364 / 155;
        rect(x.toFixed(1), 806, (w - 1.5).toFixed(1), 26, color, "none", 2);
        x += w;
        const column = i % 2, row = Math.floor(i / 2);
        rect(28 + column * 188, 848 + row * 27, 12, 12, color, "none", 2);
        txt(47 + column * 188, 859 + row * 27, [`${en} ${seconds} s`, `${zh} ${seconds} 秒`], "small", "text", "start", column ? 406 : 214);
      });
      txt(28, 945, ["15 + 5 + 60 + 30 + 15 + 30 = 155 s", "15 + 5 + 60 + 30 + 15 + 30 = 155 秒"], "body", "title");
      txt(28, 970, ["Target: P95 within 3 minutes", "目标：P95 不超过 3 分钟"], "small", "muted");
      return 1004;
    }
    case "navigation": {
      const column = (x, y, w, h, title, descriptions, color, tall) => {
        rect(x, y, w, h, "background", "border", 8);
        txt(x + 10, y + 21, title, "chipTitle", color, "start", x + w + 4);
        label(descriptions).forEach((line, i) => txt(x + 10, y + 42 + i * 19, [line, line], "small", "text", "start", x + w + 4));
        if (tall) rect(x, y + 10, 3, h - 20, color, "none", 2);
      };
      rect(14, 60, 190, 632, "panel", "border");
      rect(216, 60, 190, 290, "panel", "border");
      rect(216, 362, 190, 330, "panel", "border");
      txt(26, 86, ["Cost during a trip", "导航中的成本"], "columnTitle", "teal", "start", 212);
      txt(228, 86, ["Closure", "事故与封路"], "columnTitle", "danger", "start", 412);
      txt(228, 388, ["Map release", "地图发布"], "columnTitle", "blue", "start", 412);

      column(22, 100, 174, 122, ["Every second", "每秒一次"], [["Off-route check", "on the phone", "Server cost: 0"], ["手机本地判断偏航", "路线已在手机上", "服务端开销：0"]], "teal", true);
      rect(32, 204, 4, 8, "teal", "none", 1);
      arrow("M109 222V242", "teal");
      column(22, 244, 174, 142, ["Every 60 seconds", "每 60 秒一次"], [["GET /eta", "Sum the weights of", "remaining segments", "Cost: ~0.1 ms"], ["GET /eta", "累加剩余路段的", "weight", "成本：约 0.1 ms"]], "blue", true);
      rect(32, 368, 20, 8, "blue", "none", 1);
      arrow("M109 386V406", "amber");
      column(22, 408, 174, 162, ["Only when needed", "必要时才触发"], [["POST /reroute, or", "ETA worse by >10%", "Full route search", "in memory", "Cost: ~20 ms"], ["POST /reroute，或", "ETA 变差超过 10%", "在内存中完整", "重新算路", "成本：约 20 ms"]], "amber", true);
      rect(32, 552, 152, 8, "amber", "none", 1);
      label([["Less frequent work", "may cost more.", "Bars are not to scale."], ["频率越低，", "单次成本可以越高。", "条形仅作示意。"]]).forEach((line, i) => txt(26, 598 + i * 20, [line, line], "small", "muted", "start", 212));

      column(224, 100, 174, 82, ["Two sources", "两种来源"], [["Official: at once", "Users: 3 people"], ["官方：立即生效", "用户：3 人确认"]], "danger");
      arrow("M311 182V194", "danger", true);
      column(224, 196, 174, 62, ["incidents", "incidents"], [["status=CONFIRMED"], ["status=CONFIRMED"]], "danger");
      arrow("M311 258V270", "danger", true);
      column(224, 272, 174, 66, ["CLOSED flag", "CLOSED 标记"], [["Edge weight = ∞"], ["边权设为无穷大"]], "danger");

      column(224, 402, 174, 62, ["Immutable files", "不可变文件"], [["graph g42, tiles"], ["路网 g42 与瓦片"]], "blue");
      arrow("M311 464V476", "blue", true);
      column(224, 478, 174, 82, ["10,000 test routes", "1 万条测试路线"], [["Compare old and new", "then 1% trial"], ["对比新旧版本", "再放 1% 流量试运行"]], "blue");
      arrow("M311 560V572", "blue", true);
      column(224, 574, 174, 104, ["One transaction", "一个事务切换"], [["ACTIVE → RETIRED", "CANARY → ACTIVE", "releases_one_active"], ["ACTIVE → RETIRED", "CANARY → ACTIVE", "releases_one_active"]], "teal");
      return 708;
    }
  }
}

async function embeddedFont(text) {
  const work = await mkdtemp(path.join(tmpdir(), "maps-font-"));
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
    @font-face { font-family: "Maps Diagram"; src: url(data:font/woff2;base64,${await embeddedFont(labels)}) format("woff2"); }` : "";
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 ${height}" width="420" height="${height}" role="img" aria-labelledby="title description" lang="${suffix === "zh" ? "zh-CN" : "en"}">
  <title id="title">${escape(label(titles[name]))}</title>
  <desc id="description">${escape(label(alts[name]))}</desc>
  <style>${font}
    text { font-family: Arial, ${lang ? '"Maps Diagram", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", ' : ""}sans-serif; }
    .title { font-size: ${lang ? 24 : 21}px; font-weight: 700; }
    .section { font-size: 18px; font-weight: 700; }
    .boxTitle { font-size: 16px; font-weight: 700; }
    .body { font-size: 16px; }
    .small { font-size: 14px; }
    .chipTitle { font-size: 14px; font-weight: 700; }
    .columnTitle { font-size: 16px; font-weight: 700; }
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
        const bad = texts.filter((node, i) => node.getBBox().x + node.getBBox().width > limits[i] || node.getBBox().x < 14)
          .map(node => `overflow: ${node.textContent}`);
        const chinese = [...new Set(texts.map(node => node.textContent).join("").match(/[\u3000-\u9fff]/g) ?? [])].join("");
        if (chinese && !document.fonts.check('16px "Maps Diagram"', chinese)) bad.push("embedded font not loaded");
        return bad;
      }, bounds);
      if (problems.length) throw new Error(`${name}-${suffix}: ${problems.join(", ")}`);
      await writeFile(path.join(outDir, `${name}-${suffix}.svg`), svg);
      console.log(`${name}-${suffix}.svg 420x${height}`);
    }
  }
} finally {
  await browser.close();
}
