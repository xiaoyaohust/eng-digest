// Draw the six bilingual figures for the Flight Entertainment System article.
// Run from site/:  node scripts/illustrations/flight-entertainment-system/generate.mjs
// Both languages share one layout. The run fails if a label would leave its box
// or if a Chinese character is missing from the embedded font subset.
import { execFileSync } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const slug = "flight-entertainment-system";
const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const outDir = path.join(site, "public/images/system-design", slug);
const palette = {
  background: "#101b2c", panel: "#15253a", border: "#415672", title: "#f0f6ff",
  text: "#d6e0ef", muted: "#aabbd1", teal: "#72e4d6", amber: "#ffc979", blue: "#a0c6ff",
  danger: "#f9aaae", line: "#526881"
};
const titles = {
  capacity: ["Aircraft capacity and ground update budget", "机上容量与地面更新预算"],
  architecture: ["Ground-to-aircraft edge architecture", "地面到机上的边缘架构"],
  installation: ["Content-addressed install and activation", "内容寻址安装与原子激活"],
  failover: ["Media failover and database fencing", "媒体切换与数据库 fencing"],
  security: ["Security domains and offline DRM", "安全域与离线 DRM"],
  "state-flows": ["Playback, notice, and telemetry state flows", "播放、公告与遥测状态流"]
};
const alts = {
  capacity: [
    "Typical and full-cabin throughput with headroom, the 8 TB per-node SSD budget, and the bandwidth needed for 100 GB versus the 31.5 GB a 200 Mbps link delivers in 30 minutes.",
    "常态和满舱媒体吞吐及余量、每节点 8 TB SSD 布局，以及 30 分钟传输 100 GB 所需带宽和 200 Mbps 链路仅能传输 31.5 GB 的对比。"
  ],
  architecture: [
    "A ground CMS, packager and release service publish signed deltas to the aircraft update agent. Seat and crew requests use the local app or redundant media nodes synchronously. The local durable queue drives SSE and a ground-only telemetry upload. An independent avionics domain sends approved data through a one-way gateway.",
    "地面 CMS、打包和发布服务将签名差分交给机上更新代理。座椅与机组请求同步访问应用后端或冗余媒体节点。本地持久队列驱动 SSE 和仅在地面运行的遥测上传。独立航电经单向网关提供经批准的数据。"
  ],
  installation: [
    "The update agent downloads the manifest difference, checks and persists blobs on both nodes, then swaps the active release in a ground-only SQL transaction. New flights pin the release and GC protects referenced blobs.",
    "更新代理下载差集并校验、持久化双节点的对象，然后仅在地面通过 SQL 事务更换活跃版本。新航班固定版本，GC 保留仍被引用的对象。"
  ],
  failover: [
    "The seat retries the same hash with the same grant on node B. A database standby is promoted only after fencing the old primary. Degradation progresses from loss of ground connectivity through local fallback for a cabin network outage.",
    "座椅使用同一 grant 在 B 节点重试同一哈希。数据库旧主被 fencing 后才可提升备用节点。故障降级覆盖断地面网、媒体节点故障、SQL 停写和全舱断网。"
  ],
  security: [
    "Four separated network domains, followed by device certificate authentication, local playback authorization, media token membership checks, and a separate offline DRM license.",
    "四个隔离的网络域，以及设备证书认证、本地播放授权、媒体 token 的对象归属检查和独立离线 DRM 许可。"
  ],
  "state-flows": [
    "Playback uses an epoch and increasing checkpoint sequence. Announcements commit with an outbox and replay by sequence. Telemetry is spooled locally and removed after the ground persists and acknowledges the batch.",
    "播放进度按 epoch 和递增序号提交。公告与 outbox 同事务落库，并按序号补拉。遥测写本地 spool，地面持久接收并确认后才删除。"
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
function diagram(name) {
  switch (name) {
    case "capacity":
      panel(62, 212);
      heading(89, ["Cabin media · N-1 network budget", "客舱媒体 · N-1 网络预算"]);
      txt(28, 119, ["Typical peak · 180 streams", "常态峰值 · 180 路"]);
      rect(28, 132, 109, 21, "teal");
      rect(137, 132, 33, 21, "blue", "none", 4);
      txt(183, 148, ["540 / 702 Mbps", "540 / 702 Mbps"], "boxTitle", "title");
      txt(28, 183, ["Full cabin · 300 streams", "满舱 · 300 路"]);
      rect(28, 195, 276, 21, "teal");
      rect(304, 195, 84, 21, "blue", "none", 4);
      txt(28, 241, ["1.35 / 1.76 Gbps · traffic / with headroom", "1.35 / 1.76 Gbps · 净流量 / 含余量"], "body", "title");
      txt(28, 262, ["10 GbE-class backbone · ≥250 MB/s reads", "10 GbE 级骨干 · 读取 ≥250 MB/s"], "body", "muted");
      panel(288, 119);
      heading(316, ["8 TB usable SSD on each node", "每个节点有 8 TB 可用 SSD"]);
      rect(28, 333, 135, 16, "teal", "none", 4);
      rect(163, 333, 135, 16, "blue", "none", 4);
      rect(298, 333, 90, 16, "amber", "none", 4);
      txt(28, 372, ["3 TB active", "3 TB 当前"], "body", "teal");
      txt(163, 372, ["3 TB staging", "3 TB 待激活"], "body", "blue");
      txt(303, 372, ["Headroom", "空间余量"], "body", "amber");
      txt(163, 393, ["or rollback", "或供回滚"], "body", "blue");
      panel(421, 160);
      heading(450, ["30 minutes on the ground", "地面停靠 30 分钟"], "amber");
      txt(28, 481, ["100 GB to transfer", "待传输 100 GB"], "boxTitle", "title");
      txt(28, 503, ["≈444 Mbps effective / ≈635 Mbps nominal", "≈444 Mbps 有效 / ≈635 Mbps 标称"]);
      txt(28, 542, ["31.5 GB delivered", "只能传输 31.5 GB"], "boxTitle", "title");
      txt(28, 564, ["200 Mbps airport link at 70% utilization", "200 Mbps 机场链路，利用率 70%"]);
      arrow("M210 581V609", "amber", true);
      flow(614, 98, ["Pre-stage at the airport", "在机场预置内容"], [
        ["Fetch only missing hashes.", "Resume across ground stops."],
        ["只下载缺失哈希对应的对象。", "跨停靠点断点续传。"]
      ], "amber");
      return 727;
    case "architecture":
      flow(60, 96, ["Ground control plane", "地面控制面"], [
        ["CMS → Packager → Release Service", "Ground SQL · Object Store / CDN"],
        ["CMS → 打包 → 发布服务", "地面 SQL · 对象存储 / CDN"]
      ], "amber");
      txt(56, 177, ["Signed delta · ground only", "签名差分 · 仅在地面"], "small", "amber");
      panel(192, 528);
      arrow("M42 156V230", "amber", true);
      heading(216, ["Aircraft · Private IFE LAN", "机上 · 私有 IFE LAN"], "blue", 62);
      box(26, 230, 368, 78, ["Update Agent", "更新代理"], [
        ["Verifies and writes local blobs A/B", "and release tables in Local SQL"],
        ["校验并写入机上 A/B 对象副本", "和本地 SQL 的发布表"]
      ], "amber");
      box(26, 323, 368, 44, ["Seat clients + Crew Console", "座椅终端 + 机组控制台"], [[], []], "title");
      arrow("M106 367V405");
      arrow("M305 367V405");
      txt(114, 391, ["HTTPS", "HTTPS"], "small", "teal");
      txt(313, 391, ["HTTPS/HLS", "HTTPS/HLS"], "small", "teal");
      box(26, 406, 176, 78, ["IFE App Backend", "IFE 应用后端"], [
        ["Local License", "Catalog · API · ACK"],
        ["本地许可", "目录 · API · ACK"]
      ]);
      box(214, 406, 180, 78, ["Media Server A/B", "媒体节点 A/B"], [
        ["SSD blob replicas", "Media GET"],
        ["SSD 对象副本", "媒体 GET"]
      ]);
      arrow("M106 484V510");
      box(26, 511, 302, 79, ["Local SQL · Durable queue", "本地 SQL · 持久队列"], [
        ["Release and control tables", "Outbox / telemetry spool"],
        ["发布表与控制面状态", "Outbox / 遥测 spool"]
      ]);
      arrow("M106 590V616", "amber", true);
      box(26, 617, 302, 86, ["Dispatcher / Telemetry Uploader", "事件分发器 / 遥测上传器"], [
        ["Dispatch notices to SSE clients", "Batch telemetry for the ground"],
        ["经 SSE 推送公告", "为地面批量回传遥测"]
      ], "amber");
      arrow("M328 650H401V343H394", "amber", true);
      txt(375, 630, ["SSE", "SSE"], "small", "amber", "end");
      arrow("M106 703V750", "amber", true);
      txt(114, 744, ["Ground upload", "落地批量上传"], "small", "amber");
      box(14, 753, 188, 78, ["Ground Ingest", "地面接收服务"], [
        ["Durable queue →", "Fleet Monitoring"],
        ["持久队列 →", "机队监控"]
      ], "amber");
      box(214, 753, 192, 78, ["Flight Data Gateway", "航班数据网关"], [
        ["Validate the feed", "Read-only to IFE"],
        ["校验数据", "对 IFE 只读"]
      ], "danger");
      arrow("M338 753V498H190V490", "danger");
      txt(328, 744, ["One-way data", "单向数据"], "small", "danger", "end");
      arrow("M310 880V837", "danger");
      txt(14, 859, ["No path from IFE to avionics", "IFE 没有通往航电的路径"], "small", "danger");
      box(214, 881, 192, 56, ["Avionics", "独立航电"], [
        ["Separate safety domain"],
        ["独立安全域"]
      ], "danger");
      arrow("M14 912H38", "teal", false, false);
      txt(45, 917, ["Sync HTTPS / SQL", "同步 HTTPS / SQL"], "small", "teal", "start", 214);
      arrow("M14 936H38", "amber", true, false);
      txt(45, 941, ["Async jobs / SSE", "异步任务 / SSE"], "small", "amber", "start", 214);
      return 957;
    case "installation":
      flow(60, 76, ["Signed ground manifest", "地面签名 manifest"], [
        ["Target · rights window · full hash set"],
        ["发布目标 · 版权窗口 · 完整哈希集合"]
      ], "amber");
      arrow("M40 136V152", "amber");
      flow(154, 100, ["Prepare · Compute missing objects", "准备 · 计算缺失对象"], [
        ["Manifest hashes − node VERIFIED set", "Range resume to temp file · install_job"],
        ["Manifest 哈希 − 节点 VERIFIED 集合", "Range 续传到临时文件 · install_job"]
      ]);
      arrow("M40 254V270");
      flow(272, 121, ["Persist and verify both replicas", "持久化并校验双副本"], [
        ["Check SHA-256 → fsync → atomic rename", "Persist directory entry on each node", "A + B: device_blob=VERIFIED"],
        ["校验 SHA-256 → fsync → 原子重命名", "两节点分别持久化目录项", "A + B：device_blob=VERIFIED"]
      ]);
      arrow("M40 393V409");
      flow(411, 144, ["Activate · Ground maintenance only", "激活 · 仅在地面维护窗口"], [
        ["SELECT local_config FOR UPDATE", "Require READY, valid rights, both replicas", "and no active flight or passenger session.", "Commit new active_release_id."],
        ["SELECT local_config FOR UPDATE", "须 READY、版权有效、双副本齐全，", "且无活跃航班或乘客会话。", "提交新的 active_release_id。"]
      ], "amber");
      arrow("M40 555V571", "amber");
      flow(573, 100, ["Pin new flight · Same config lock", "固定新航班版本 · 使用同一配置锁"], [
        ["Copy pointer to flight.release_id.", "Report by attempt_id."],
        ["把指针复制到 flight.release_id。", "按 attempt_id 上报。"]
      ]);
      panel(688, 125);
      heading(715, ["Rollback and garbage collection", "回滚与垃圾回收"], "blue");
      lines(28, 739, [
        ["Protect active, staged, rollback, and", "flight-pinned blobs, including in-use files.", "Recheck signature and rights on rollback."],
        ["保护当前、待激活、可回滚及航班固定", "版本引用的对象，也保留使用中的文件。", "回滚前重新验证签名和版权。"]
      ]);
      return 828;
    case "failover":
      panel(60, 201);
      heading(87, ["Media plane · Either node serves all seats", "媒体面 · 任一节点服务满舱"]);
      box(27, 103, 169, 62, ["Node A", "节点 A"], [["Primary route"], ["正常路由"]]);
      box(224, 103, 169, 62, ["Node B", "节点 B"], [["Healthy fallback"], ["健康备用"]]);
      arrow("M196 137H224", "amber");
      lines(28, 190, [
        ["Local health routing switches on A failure.", "Retry the same hash on B with the still-valid", "grant and pinned release."],
        ["A 失效后，本地健康路由切换。", "用原 grant 和航班固定版本，在 B 上", "重试同一个对象哈希。"]
      ]);
      panel(276, 185);
      heading(303, ["SQL · One writer, fenced failover", "SQL · 单主写入，fencing 后切换"], "blue");
      box(27, 319, 169, 62, ["Primary", "主库"], [["Writes"], ["负责写入"]], "blue");
      box(224, 319, 169, 62, ["Sync standby", "同步备用库"], [["Healthy RPO=0"], ["健康时 RPO=0"]], "blue");
      arrow("M196 350H224", "blue");
      lines(28, 406, [
        ["Independent arbiter or hardware fencing", "before promotion. If unfenced, stop writes."],
        ["独立仲裁或硬件 fencing 确认旧主停写，", "再提升备用库。无法确认时停止写入。"]
      ]);
      panel(476, 414);
      heading(504, ["Degradation by failure", "按故障分级降级"], "amber");
      box(27, 522, 366, 78, ["1 · Ground connection lost", "1 · 地面连接中断"], [
        ["Preloaded features keep running.", "Updates and uploads wait for the next stop."],
        ["已装载功能继续运行。", "更新与回传等到下次停靠。"]
      ]);
      box(27, 614, 366, 78, ["2 · One media node lost", "2 · 一个媒体节点失效"], [
        ["The other node serves the full cabin.", "Congestion: lower ABR, seat limits, jitter."],
        ["另一节点承载满舱。", "拥塞时 ABR 降档、每座限流、加抖动。"]
      ]);
      box(27, 706, 366, 78, ["3 · SQL writes unavailable", "3 · SQL 无法写入"], [
        ["Signed read-only catalog, valid grants only.", "Checkpoint progress on the seat."],
        ["签名只读目录，只沿用有效 grant。", "进度 checkpoint 留在终端。"]
      ], "amber");
      box(27, 798, 366, 78, ["4 · Both nodes or cabin LAN lost", "4 · 双媒体节点或客舱 LAN 失效"], [
        ["Seats play preinstalled fallback only.", "The full library is unavailable."],
        ["座椅只播放合法预装内容。", "完整内容库不可用。"]
      ], "danger");
      return 905;
    case "security":
      panel(60, 273);
      heading(87, ["Isolate four security domains", "隔离四个安全域"], "blue");
      box(26, 103, 179, 78, ["Passenger IFE LAN", "乘客 IFE LAN"], [
        ["Managed seats", "and local media"],
        ["受管座椅终端", "和本地媒体"]
      ]);
      box(215, 103, 179, 78, ["Crew admin", "机组管理"], [
        ["Separate roles", "and admin routes"],
        ["独立角色", "和管理路由"]
      ]);
      box(26, 193, 179, 78, ["Ground update", "地面更新网关"], [
        ["Signed manifests", "Ground only"],
        ["签名 manifest", "仅在地面"]
      ], "amber");
      box(215, 193, 179, 78, ["Avionics", "独立航电"], [
        ["Independent domain", "One-way data out"],
        ["经批准的", "单向数据出口"]
      ], "danger");
      arrow("M304 271V292H237", "danger");
      txt(28, 298, ["Flight Data Gateway", "航班数据网关"], "boxTitle", "danger");
      txt(28, 320, ["Read-only to IFE · no return path", "IFE 只读 · 无反向路径"], "body", "muted");
      flow(348, 77, ["Device certificate → Session", "设备证书 → 座位会话"], [
        ["Server derives flight, seat, and session."],
        ["服务端推导航班、座位和会话。"]
      ]);
      arrow("M42 425V441");
      flow(443, 100, ["POST /v1/playbacks", "POST /v1/playbacks"], [
        ["Check device, rating, and rights window.", "Issue scoped, device-bound media_token."],
        ["检查设备、分级与版权窗口。", "签发限定范围、绑定设备的 media_token。"]
      ]);
      arrow("M42 543V558H22V602H40");
      arrow("M22 602V716H40");
      box(40, 569, 366, 89, ["Media GET · Encrypted objects", "媒体 GET · 加密对象"], [
        ["Verify token and release_blob membership.", "Deliver only authorized hashes."],
        ["校验 token，核对 release_blob 归属。", "只交付获授权的哈希对象。"]
      ]);
      box(40, 681, 366, 89, ["POST /v1/licenses · Offline DRM", "POST /v1/licenses · 离线 DRM"], [
        ["Local challenge → device-bound license", "Trusted player decrypts with valid rights."],
        ["本地 challenge → 绑定设备的 license", "可信播放器在合法有效期内解密。"]
      ], "blue");
      return 794;
    case "state-flows":
      panel(60, 226);
      heading(88, ["Playback · Checkpoint ordering", "播放 · checkpoint 顺序"]);
      box(27, 103, 366, 78, ["Grant → New play_epoch", "Grant → 新 play_epoch"], [
        ["New grant: play_epoch + 1, last_seq = 0", "Same request_id: same grant and epoch"],
        ["新 grant：play_epoch + 1，last_seq = 0", "同一 request_id：沿用 grant 和 epoch"]
      ]);
      arrow("M42 181V195");
      box(27, 197, 366, 78, ["PUT progress · Conditional write", "PUT progress · 条件写入"], [
        ["Same play_epoch AND last_seq < seq", "Backward seek works. Stale writes lose."],
        ["play_epoch 匹配，且 last_seq < seq", "允许往回跳转，拒绝迟到的旧写入。"]
      ]);
      panel(300, 253);
      heading(328, ["Announcements · Outbox + SSE", "公告 · outbox + SSE"], "amber");
      box(27, 345, 366, 77, ["Commit before ACK", "先提交，再 ACK"], [
        ["Lock flight_counter, then assign seq.", "Write announcement + outbox together."],
        ["锁住 flight_counter 后分配序号。", "同一事务写公告与 outbox。"]
      ], "amber");
      arrow("M42 422V439", "amber", true);
      box(27, 441, 366, 101, ["Dispatch live, replay after reconnect", "实时推送，断线重连后补拉"], [
        ["Dispatcher → SSE · Seat ACKs receipt", "Pull after_seq, order and dedupe by seq.", "Recover gaps before advancing the cursor."],
        ["分发器 → SSE · 座椅确认收到", "按 after_seq 补拉，按 seq 排序去重。", "补齐缺口后推进游标。"]
      ], "amber");
      panel(567, 231);
      heading(596, ["Telemetry · Bounded spool", "遥测 · 有配额的 spool"], "blue");
      box(27, 613, 366, 77, ["Heartbeat updates device snapshot", "心跳更新 device 快照"], [
        ["Check heartbeat_epoch and sequence.", "Buffer diagnostic events in telemetry_spool."],
        ["校验 heartbeat_epoch 和序号。", "用 telemetry_spool 缓冲诊断事件。"]
      ], "blue");
      arrow("M42 690V707", "blue", true);
      box(27, 709, 366, 78, ["Upload a batch at a ground stop", "地面停靠时批量上传"], [
        ["Ground persists data + telemetry_receipt.", "Purge local events after durable ACK."],
        ["地面持久化数据，再记 telemetry_receipt。", "持久 ACK 后删除机上对应事件。"]
      ], "blue");
      return 813;
  }
}

const compactTitles = {
  capacity: ["Cabin and turnaround capacity", "机上容量与地面更新预算"],
  installation: ["Install and activate a release", "内容寻址安装与原子激活"],
  "state-flows": ["Onboard control plane flows", "播放、公告与遥测状态流"]
};

async function embeddedFont(text) {
  const work = await mkdtemp(path.join(tmpdir(), "ife-font-"));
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
      txt(28, 35, compactTitles[name] ?? titles[name], "title", "title");
      rect(28, 46, 48, 3, "teal", "none", 1);
      const height = diagram(name);
      const labels = content.join("\n").replace(/<[^>]+>/g, "");
      const font = suffix === "zh" ? `
    /* Noto Sans SC subset, SIL OFL 1.1. See site/scripts/fonts/OFL.txt. */
    @font-face { font-family: "IFE Diagram"; src: url(data:font/woff2;base64,${await embeddedFont(labels)}) format("woff2"); }` : "";
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 ${height}" width="420" height="${height}" role="img" aria-labelledby="title description" lang="${suffix === "zh" ? "zh-CN" : "en"}">
  <title id="title">${escape(label(titles[name]))}</title>
  <desc id="description">${escape(label(alts[name]))}</desc>
  <style>${font}
    text { font-family: Arial, ${lang ? '"IFE Diagram", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", ' : ""}sans-serif; }
    .title { font-size: ${lang ? 24 : 21}px; font-weight: 700; }
    .section { font-size: 18px; font-weight: 700; }
    .boxTitle { font-size: 16px; font-weight: 700; }
    .body { font-size: 16px; }
    .small { font-size: 14px; }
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
        if (chinese && !document.fonts.check('16px "IFE Diagram"', chinese)) bad.push("embedded font not loaded");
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
