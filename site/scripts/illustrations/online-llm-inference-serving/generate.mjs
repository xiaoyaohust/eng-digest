// Draw the six bilingual figures for the LLM inference serving article.
// Run from site/:  node scripts/illustrations/online-llm-inference-serving/generate.mjs
// Both languages share one layout. The run fails if a label would leave its box
// or if a Chinese character is missing from the embedded font subset.
import { execFileSync } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const slug = "online-llm-inference-serving";
const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const outDir = path.join(site, "public/images/system-design", slug);
const palette = {
  background: "#101b2c", panel: "#15253a", border: "#415672", title: "#f0f6ff",
  text: "#d6e0ef", muted: "#aabbd1", teal: "#72e4d6", amber: "#ffc979", blue: "#a0c6ff",
  danger: "#f9aaae", line: "#526881", dim: "#2b405c"
};
const titles = {
  architecture: ["Hot path and what stays off it", "热路径与旁路的边界"],
  generation: ["Prefill, decode, and batching", "Prefill、Decode 与批处理"],
  dataflow: ["One request in eight steps", "一次流式请求的 8 个步骤"],
  fencing: ["Slot reuse without mix-ups", "复用 slot 而不串台"],
  failures: ["Four states, three retry rules", "四种状态与重试决策"],
  admission: ["Admit by tokens and KV blocks", "按 token 和 KV block 准入"]
};
const alts = {
  architecture: [
    "The hot path runs from the client to the Inference Gateway, the Model Router and admission, and a GPU Serving Replica that contains a tokenizer, a local scheduler, continuous batching, and a paged KV cache. Tokens stream back through the gateway to the client. The hot path has no Kafka and no database write per request. Below the boundary, the Control Plane publishes models and readiness, and an optional Idempotency KV and Result Store serves only endpoints that need it.",
    "热路径从客户端到 Inference Gateway，再到 Model Router / Admission 和 GPU Serving Replica。副本内有 Tokenizer、Local Scheduler、Continuous Batching 和 Paged KV Cache。token 经 Gateway 流式返回客户端。热路径上没有 Kafka，也没有每请求的数据库写入。边界之下，Control Plane 发布模型和就绪状态，可选的 Idempotency KV / Result Store 只服务需要它的接口。"
  ],
  generation: [
    "Prefill processes many prompt tokens in parallel and is compute-bound. Decode produces one token after another and is memory-bandwidth-bound. The KV cache keeps K and V for earlier tokens, while the current token's Q is used once and dropped. For a 500-token prompt and a 100-token answer, the model processes 54,950 tokens without a cache and 599 with one. Static batching leaves slots idle until the longest request ends. Continuous batching fills freed slots at the next iteration and splits a long prefill into chunks.",
    "Prefill 并行处理大量 prompt token，瓶颈在算力。Decode 逐个生成 token，瓶颈在显存带宽。KV cache 保留历史 token 的 K 和 V，当前 token 的 Q 只用一次，不保留。500 个 token 的 prompt 加 100 个 token 的回答，没有缓存要处理 54,950 个 token，有缓存只要 599 个。Static batching 的 slot 要空等最长的请求结束。Continuous batching 在下一轮迭代就补上空位，并把长 prefill 切成小块。"
  ],
  dataflow: [
    "Eight steps. 1, the client sends an idempotency_key and a deadline. 2, the gateway creates request_id and attempt_id and runs checks. 3, the router picks a replica by cost and KV blocks. 4, the worker CPU tokenizes, admits, and creates a RequestContext with slot 27 and epoch 11. Across the CPU and GPU boundary, 5, prefill, and 6, continuous decode run as asynchronous CUDA kernels on token tensors, a KV block table, and slot indexes. 7, the CPU maps slot 27 to the request and streams the token to the client. 8, the worker waits for GPU completion, frees KV blocks, and releases the slot.",
    "8 个步骤。1，客户端发送 idempotency_key 和 deadline。2，Gateway 生成 request_id 和 attempt_id 并做校验。3，Router 按成本和 KV block 选择副本。4，worker 的 CPU 侧分词、准入，创建 RequestContext，分配 slot 27 和 epoch 11。跨过 CPU 与 GPU 边界后，5，Prefill，6，Continuous Decode 以异步 CUDA kernel 执行，只处理 token tensor、KV block table 和 slot index。7，CPU 把 slot 27 映射回请求，并把 token 流式发给客户端。8，worker 等 GPU 完成后释放 KV block，再归还 slot。"
  ],
  fencing: [
    "Without protection, slot 27 passes from canceled request A to request B while A's kernel is still running, so A's late token reaches B's user and A's kernel can overwrite B's KV blocks. With protection, the slot waits for A's kernel to finish, its epoch goes from 11 to 12, and a late callback carrying epoch 11 is dropped. On the client, an event at the expected offset 17 is rendered, offset 16 is dropped as a duplicate, offset 20 triggers a resume, and any event from the older attempt 2 is dropped.",
    "没有防护时，请求 A 取消后 slot 27 立刻交给请求 B，而 A 的 kernel 还在运行，于是 A 的迟到 token 发给了 B 的用户，A 的 kernel 还可能改写 B 的 KV block。有防护时，slot 等 A 的 kernel 结束，epoch 从 11 变为 12，带着 epoch 11 的迟到回调被丢弃。客户端收到期望的 offset 17 就渲染，offset 16 是重复，丢弃，offset 20 触发 resume，来自旧 attempt 2 的事件一律丢弃。"
  ],
  failures: [
    "Four states in order. A, never accepted, is safe to retry. B, accepted but not dispatched, can be canceled or rerouted. C, dispatched with an unknown outcome, must not be rerun blindly. D, completed, returns the result. The default synchronous API reports UNKNOWN_EXECUTION, and the high-value API keeps a durable record and commits the result. For worker failures, a failure before dispatch is retried, a process crash allows a new attempt if no output was sent, and a live worker with a kernel in flight means fence and wait.",
    "四种状态依次为：A 从未接受，可以放心重试。B 已接受但未 dispatch，可以取消或改派。C 已 dispatch 但结果未知，不能盲目重跑。D 明确完成，返回结果。默认同步 API 会返回 UNKNOWN_EXECUTION，高价值 API 则持久化记录并提交结果。worker 故障分三种：dispatch 前失败可以重试，进程崩溃且尚未输出时可以新建 attempt，worker 存活而 kernel 在途时先 fence 再等待。"
  ],
  admission: [
    "Two requests count as one each, but one costs 20 tokens and the other 24,000. Admission has three layers: tenant token quota at the edge, estimated KV blocks and time at the router, and an exact check at the replica. A replica admits a request only if its KV reservation stays below the watermark and it can meet the deadline, and otherwise returns 429 or 503. Under pressure, best-effort work is shed first and critical work last. Beside the core path are the P1 rollout with canary and drain, the P2 prefix KV cache, and the P2 durable async path with its own queue.",
    "两个请求在计数上都是 1，成本却分别是 20 个 token 和 24,000 个 token。准入分三层：入口检查租户 token 配额，Router 估算 KV block 和时间，副本做精确检查。只有 KV 预留低于水位且赶得上 deadline 时才接受，否则返回 429 或 503。压力大时先丢弃 best-effort，最后才动 critical。核心路径旁边还有 P1 的 canary 与 drain 发布流程、P2 的 Prefix KV Cache，以及自带队列的 P2 Durable Async 路径。"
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
function step(y, h, n, title, descriptions, color = "teal", x = 26, w = 330) {
  rect(x, y, w, h, "background", "border", 8);
  shape(`<circle cx="${x + 20}" cy="${y + 20}" r="12" fill="${palette[color]}" />`);
  txt(x + 20, y + 25, [String(n), String(n)], "chipTitle", "background", "middle", x + 48);
  txt(x + 40, y + 25, title, "boxTitle", color, "start", x + w);
  smallLines(x + 40, y + 45, descriptions, "text", x + w);
}
function bar(x, y, w, h, fill, values, color = "background") {
  rect(x, y, w, h, fill, "background", 3);
  if (values) txt(x + w / 2, y + h / 2 + 5, values, "chipTitle", color, "middle", x + w + 8);
}
const same = (value) => [value, value];
function diagram(name) {
  switch (name) {
    case "architecture": {
      panel(60, 512);
      heading(87, ["Hot path · synchronous", "热路径 · 同步"]);
      smallLines(28, 108, [["No Kafka. No database write per request."], ["没有 Kafka，没有每请求的数据库写入"]], "amber");
      chip(68, 124, 262, 36, ["Client", "客户端"], undefined, "title");
      arrow("M180 160V188");
      chip(68, 190, 262, 74, same("Inference Gateway"), [["Auth, limits, deadline, quota", "Owns the stream and the attempt"], ["鉴权、上限、deadline、配额", "持有输出流和当前 attempt"]]);
      arrow("M180 264V292");
      chip(68, 294, 262, 74, same("Model Router / Admission"), [["Revision, KV blocks, backlog", "Coarse choice of a replica"], ["按版本、KV block、积压量", "粗粒度选择副本"]]);
      arrow("M180 368V396");
      rect(68, 398, 262, 158, "background", "teal", 8);
      txt(76, 419, same("GPU Serving Replica"), "chipTitle", "teal", "start", 338);
      for (const [x, y, title, detail] of [
        [76, 430, same("Tokenizer"), [["exact length"], ["精确长度"]]], [201, 430, same("Local Scheduler"), [["slot, epoch"], ["slot、epoch"]]],
        [76, 492, same("Batching"), [["continuous"], ["continuous"]]], [201, 492, same("Paged KV Cache"), [["in GPU memory"], ["在 GPU 显存里"]]]
      ]) { rect(x, y, 121, 54, "panel", "border", 6); txt(x + 6, y + 22, title, "chipTitle", "text", "start", x + 129); txt(x + 6, y + 42, detail.map(d => d[0]), "small", "muted", "start", x + 129); }
      arrow("M330 470H390V240H332");
      arrow("M330 212H390V142H332");
      txt(340, 388, ["tokens", "token"], "small", "teal", "start", 396);

      shape(`<path d="M14 588H406" stroke="${palette.danger}" stroke-width="2" stroke-dasharray="3 5" fill="none" />`);
      txt(68, 606, ["Below: not on the default request path", "以下不在默认请求路径上"], "small", "danger");
      panel(618, 194);
      chip(68, 630, 324, 76, same("Control Plane"), [["Registry, weights, warm-up, canary,", "readiness, drain, autoscaling"], ["模型注册、权重、预热、canary、", "就绪状态、drain、扩缩容"]], "blue");
      arrow("M68 668H50V331H66", "blue", true);
      arrow("M50 520H66", "blue", true);
      chip(68, 722, 324, 76, ["Optional: Idempotency KV / Result Store", "可选：Idempotency KV / Result Store"], [["Only for paid, durable, resumable,", "or audited requests"], ["只用于付费、持久化、可续传", "或需要审计的请求"]], "amber");
      arrow("M68 227H32V760H66", "amber", true);
      arrow("M28 832H54", "teal", false, false);
      txt(62, 837, ["Every request", "每个请求"], "small", "teal", "start", 200);
      arrow("M214 832H240", "amber", true, false);
      txt(248, 837, ["Optional or background", "可选或后台"], "small", "muted");
      return 854;
    }
    case "generation": {
      panel(60, 104);
      heading(87, ["Prefill · all at once", "Prefill · 一次并行"]);
      for (let i = 0; i < 14; i++) rect(28 + i * 26, 100, 22, 22, "teal", "none", 3);
      txt(28, 148, ["Compute-bound. Drives TTFT.", "瓶颈在算力，决定 TTFT。"]);

      panel(178, 104);
      heading(205, ["Decode · one by one", "Decode · 逐个生成"], "amber");
      for (let i = 0; i < 7; i++) { rect(28 + i * 53, 218, 22, 22, "amber", "none", 3); if (i < 6) arrow(`M${51 + i * 53} 229H${79 + i * 53}`, "amber"); }
      txt(28, 266, ["Memory-bandwidth-bound. Drives ITL.", "瓶颈在显存带宽，决定 ITL。"]);

      panel(296, 250);
      heading(323, same("KV cache"), "blue");
      ["K1 V1", "K2 V2", "K3 V3", "…", "K99 V99"].forEach((t, i) => { const x = [28, 94, 160, 226, 262][i], w = [60, 60, 60, 30, 72][i]; rect(x, 336, w, 30, "dim", "blue", 5); txt(x + w / 2, 356, same(t), "small", "blue", "middle", x + w + 8); });
      rect(344, 336, 48, 30, "amber", "none", 5);
      txt(368, 356, same("Q100"), "chipTitle", "background", "middle", 400);
      arrow("M368 368V382H64V369", "amber");
      lines(28, 406, [["K and V are read again at every step.", "Q is used once, so it is not cached."], ["每一步都要重读历史的 K 和 V。", "Q 只用一次，所以不缓存。"]]);
      txt(28, 456, ["500-token prompt, 100-token answer", "500 token 的 prompt，100 token 的回答"], "small", "muted");
      rect(28, 466, 364, 24, "danger", "none", 4);
      txt(38, 483, ["No cache: 54,950 tokens processed", "无缓存：处理 54,950 个 token"], "chipTitle", "background");
      rect(28, 500, 4, 24, "teal", "none", 1);
      txt(42, 517, ["With cache: 599 tokens processed", "有缓存：处理 599 个 token"], "chipTitle", "teal");

      const lane = (y, n) => txt(28, y + 17, same(`slot ${n}`), "small", "muted", "start", 90);
      panel(560, 188);
      heading(587, same("Static batching"), "danger");
      [["A", 12], ["B", 4], ["C", 6], ["D", 3]].forEach(([id, len], i) => {
        const y = 600 + i * 28; lane(y, i);
        bar(76, y, len * 26, 24, "teal", same(id));
        if (len < 12) bar(76 + len * 26, y, (12 - len) * 26, 24, "dim", ["idle", "空转"], "muted");
      });
      txt(28, 734, ["New requests wait until A finishes.", "新请求要等 A 结束。"]);

      panel(762, 236);
      heading(789, ["Continuous batching", "Continuous batching"]);
      [[["A", 12, "teal"]], [["B", 4, "teal"], ["E", 8, "blue"]], [["C", 6, "teal"], ["F", 6, "blue"]], [["D", 3, "teal"], ["P1", 1.5, "amber"], ["P2", 1.5, "amber"], ["P3", 1.5, "amber"], ["G", 4.5, "blue"]]].forEach((row, i) => {
        const y = 802 + i * 28; let x = 76; lane(y, i);
        for (const [id, len, color] of row) { bar(x, y, len * 26, 24, color, same(id)); x += len * 26; }
      });
      arrow("M76 926H388", "blue");
      txt(76, 945, ["iterations", "迭代"], "small", "muted");
      smallLines(28, 966, [["Freed slots fill at the next iteration.", "P1 to P3: a long prefill, cut into chunks."], ["空出的 slot 下一轮就补上。", "P1 到 P3：切成小块的长 prefill。"]]);
      return 1014;
    }
    case "dataflow": {
      panel(60, 262);
      step(72, 68, 1, ["Client · Generate", "客户端 · Generate"], [["idempotency_key, deadline"], ["idempotency_key、deadline"]], "title");
      arrow("M180 140V158");
      step(160, 68, 2, same("Inference Gateway"), [["Creates request_id, attempt_id"], ["生成 request_id、attempt_id"]]);
      arrow("M180 228V246");
      step(248, 62, 3, same("Model-Aware Router"), [["Cost, KV blocks, queue, deadline"], ["成本、KV block、排队、deadline"]]);
      panel(334, 116);
      arrow("M180 310V354");
      step(356, 84, 4, ["Worker CPU · admit", "Worker CPU · 准入"], [["Tokenize, reserve KV blocks", "RequestContext: slot 27, epoch 11"], ["分词，预留 KV block", "RequestContext：slot 27，epoch 11"]]);
      shape(`<path d="M14 474H406" stroke="${palette.danger}" stroke-width="2" stroke-dasharray="3 5" fill="none" />`);
      arrow("M180 440V514", "amber", true);
      txt(192, 467, ["CPU: IDs and streams", "CPU：ID 与输出流"], "small", "teal");
      txt(192, 491, ["GPU: tensors and slots", "GPU：tensor 与 slot"], "small", "amber");
      rect(14, 502, 392, 232, "panel", "amber", 10);
      step(516, 68, 5, same("Prefill"), [["Whole prompt, writes K and V"], ["处理整个 prompt，写入 K、V"]], "amber");
      arrow("M180 584V602", "amber");
      step(604, 68, 6, same("Continuous Decode"), [["One token per sequence each step"], ["每轮为每个序列生成一个 token"]], "amber");
      smallLines(28, 694, [["Input: token tensor, KV block table,", "slot index. Runs as async CUDA kernels."], ["输入：token tensor、KV block table、", "slot index。以异步 CUDA kernel 执行。"]], "muted");
      shape(`<path d="M14 758H406" stroke="${palette.danger}" stroke-width="2" stroke-dasharray="3 5" fill="none" />`);
      arrow("M180 734V794", "amber", true);
      txt(192, 751, ["slot 27 → token 1024", "slot 27 → token 1024"], "small", "amber");
      panel(782, 208);
      step(796, 84, 7, ["Worker CPU · map back", "Worker CPU · 映射回请求"], [["Check slot 27, epoch 11, attempt 3", "Send output_offset 17"], ["校验 slot 27、epoch 11、attempt 3", "发送 output_offset 17"]]);
      arrow("M356 838H384V194H358");
      arrow("M356 176H384V106H358");
      arrow("M180 880V898");
      step(900, 80, 8, ["Finish and clean up", "完成与清理"], [["Wait for the CUDA completion event,", "free KV blocks, then free the slot"], ["等 CUDA completion event，", "释放 KV block，再归还 slot"]]);
      txt(28, 1012, ["The line on the right is the token stream.", "右侧连线是返回给客户端的 token 流。"], "small", "teal");
      return 1028;
    }
    case "fencing": {
      const lanes = (y) => { txt(28, y + 18, ["Slot 27", "Slot 27"], "small", "muted", "start", 98); txt(28, y + 54, same("GPU"), "small", "muted", "start", 98); };
      panel(60, 212);
      heading(87, ["Unsafe: reuse right after cancel", "危险：取消后立刻复用"], "danger");
      lanes(104);
      bar(92, 104, 92, 28, "blue", ["A", "A"]);
      bar(186, 104, 206, 28, "amber", ["B", "B"]);
      bar(92, 140, 188, 28, "blue", ["A's kernel", "A 的 kernel"]);
      arrow("M280 154H310V134", "danger");
      txt(318, 159, ["late token", "迟到 token"], "small", "danger", "start", 414);
      lines(28, 194, [["B's user sees A's token.", "A's kernel can also overwrite the KV", "blocks that now belong to B."], ["B 的用户看到 A 的 token。", "A 的 kernel 还可能改写已经分给 B 的", "KV block。"]]);

      panel(286, 262);
      heading(313, ["Safe: wait, then a new epoch", "安全：先等完成，再换 epoch"]);
      lanes(330);
      bar(92, 330, 92, 28, "blue", same("A · 11"));
      bar(186, 330, 96, 28, "dim", ["wait", "等待"], "muted");
      bar(284, 330, 108, 28, "amber", same("B · 12"));
      bar(92, 366, 188, 28, "blue", ["A's kernel", "A 的 kernel"]);
      arrow("M282 390V360", "teal");
      txt(290, 385, ["completed", "已完成"], "small", "teal", "start", 414);
      box(26, 410, 178, 62, ["Late callback", "迟到的回调"], [["epoch 11"], ["epoch 11"]], "blue");
      arrow("M204 441H226", "danger");
      box(228, 410, 166, 62, ["Slot is at 12", "slot 已是 12"], [["11 ≠ 12, drop"], ["11 ≠ 12，丢弃"]], "danger");
      lines(28, 498, [["Waiting protects the memory.", "The epoch protects the output."], ["等待保护显存。", "epoch 保护输出。"]]);

      panel(562, 268);
      heading(589, ["Client: attempt 3, expects 17", "客户端：attempt 3，期望 17"], "blue");
      for (let i = 14; i < 22; i++) { const x = 28 + (i - 14) * 46; rect(x, 602, 42, 28, i < 17 ? "teal" : "dim", i === 17 ? "amber" : "border", 4); txt(x + 21, 621, same(String(i)), "chipTitle", i < 17 ? "background" : i === 17 ? "amber" : "muted", "middle", x + 50); }
      [[["offset 17", "offset 17"], ["render, move forward", "渲染并前移"], "teal"], [["offset 16", "offset 16"], ["already shown, drop", "已显示过，丢弃"], "danger"], [["offset 20", "offset 20"], ["gap, resume from 17", "有缺口，从 17 开始 resume"], "amber"], [["attempt 2", "attempt 2"], ["old attempt, drop", "旧 attempt，丢弃"], "danger"]].forEach(([k, v, color], i) => {
        const y = 642 + i * 36; rect(28, y, 364, 30, "background", "border", 6);
        txt(40, y + 20, k, "chipTitle", "title", "start", 140); arrow(`M124 ${y + 15}H148`, color); txt(160, y + 20, v, "small", color);
      });
      txt(28, 812, ["Identity: request_id, attempt_id, offset", "依据：request_id、attempt_id、offset"], "small", "muted");
      return 846;
    }
    case "failures": {
      panel(60, 356);
      heading(87, ["Where was the request?", "请求走到了哪一步？"]);
      [[["A", "Never accepted", "Safe to retry"], ["A", "从未接受", "可以放心重试"], "teal"],
       [["B", "Accepted, not dispatched", "Cancel or reroute. Nothing has run."], ["B", "已接受，未 dispatch", "取消或改派，GPU 还没执行"], "teal"],
       [["C", "Dispatched, outcome unknown", "Keep the attempt. No blind rerun."], ["C", "已 dispatch，结果未知", "保留当前 attempt，不盲目重跑"], "danger"],
       [["D", "Completed", "Return the result or its pointer"], ["D", "明确完成", "返回结果或结果指针"], "blue"]].forEach(([en, zh, color], i) => {
        const y = 100 + i * 78;
        rect(28, y, 364, 60, "background", color, 8);
        rect(28, y, 44, 60, color, "none", 8);
        txt(50, y + 38, [en[0], zh[0]], "title", "background", "middle", 80);
        txt(84, y + 25, [en[1], zh[1]], "boxTitle", color, "start", 400);
        txt(84, y + 47, [en[2], zh[2]], "small", "text", "start", 400);
        if (i < 3) arrow(`M210 ${y + 60}V${y + 76}`, "blue");
      });

      panel(430, 176);
      heading(457, ["Two contracts", "两种 API 语义"]);
      const contract = (x, title, rows, color) => { rect(x, 470, 178, 122, "background", "border", 8); txt(x + 10, 492, title, "boxTitle", color, "start", x + 184); smallLines(x + 10, 514, rows, "text", x + 184); };
      contract(26, ["Default sync", "默认同步"], [["State in memory", "One active attempt", "May return", "UNKNOWN_EXECUTION"], ["状态只在内存", "同时只有一个 attempt", "可能返回", "UNKNOWN_EXECUTION"]], "teal");
      contract(216, ["High value", "高价值、付费"], [["Durable record first", "Result committed", "Recoverable", "Higher latency, cost"], ["先写持久化记录", "提交最终结果", "可以恢复", "延迟和成本更高"]], "amber");

      panel(620, 312);
      heading(647, ["What happened to the worker?", "worker 发生了什么？"], "amber");
      [[["Failed before dispatch", "dispatch 前失败"], [["Retry on another replica"], ["换一个副本重试"]], "teal"],
       [["Process crashed, context gone", "进程崩溃，context 已销毁"], [["New attempt, if no output was sent"], ["尚未输出时，新建 attempt"]], "teal"],
       [["Alive, kernel in flight", "worker 存活，kernel 在途"], [["1. Fence the old attempt", "2. Stop future decode steps", "3. Wait until done, or worker is dead", "4. Then decide on a new attempt"], ["1. fence 旧 attempt", "2. 停止后续 decode", "3. 等待完成，或确认 worker 已死", "4. 再决定是否新建 attempt"]], "danger"]].forEach(([title, rows, color], i) => {
        const y = [660, 726, 792][i], h = [56, 56, 126][i];
        rect(28, y, 364, h, "background", "border", 8); rect(28, y + 8, 3, h - 16, color, "none", 2);
        txt(42, y + 23, title, "boxTitle", color, "start", 400);
        smallLines(42, y + 43, rows, "text", 400);
      });
      return 948;
    }
    case "admission": {
      panel(60, 162);
      heading(87, ["Same count, different cost", "同样算 1 个请求，成本不同"], "danger");
      rect(28, 100, 3, 22, "teal", "none", 1);
      txt(40, 116, ["10 in + 10 out = 20 tokens", "10 输入 + 10 输出 = 20 token"], "small", "teal");
      rect(28, 130, 364, 22, "danger", "none", 4);
      txt(38, 146, ["20,000 in + 4,000 out = 24,000 tokens", "20,000 输入 + 4,000 输出 = 24,000 token"], "chipTitle", "background");
      lines(28, 180, [["GPU utilization misleads too: a busy", "GPU may already be out of KV memory."], ["GPU 利用率同样会误导：看起来很忙的", "GPU，可能早已没有 KV 显存。"]]);

      panel(236, 366);
      heading(263, ["Three layers of admission", "三层准入"]);
      step(276, 62, 1, ["Edge", "入口"], [["Tenant token rate and output cap"], ["租户 token 速率与输出上限"]], "teal", 26, 368);
      arrow("M180 338V354");
      step(356, 62, 2, same("Router"), [["Estimated KV blocks and queue time"], ["估算 KV block 与排队时间"]], "teal", 26, 368);
      arrow("M180 418V434");
      rect(26, 436, 368, 98, "background", "border", 8);
      step(436, 62, 3, ["Replica", "副本"], [["Exact KV reservation and deadline"], ["精确的 KV 预留与 deadline"]], "teal", 26, 368);
      rect(66, 494, 308, 14, "dim", "border", 3);
      rect(66, 494, 200, 14, "teal", "none", 3);
      rect(266, 494, 44, 14, "amber", "none", 0);
      shape(`<path d="M330 489V513" stroke="${palette.danger}" stroke-width="3" />`);
      txt(66, 526, ["KV in use", "已用 KV"], "small", "teal", "start", 200);
      txt(212, 526, ["+ this one", "+ 本请求"], "small", "amber", "start", 312);
      txt(318, 526, ["watermark", "水位线"], "small", "danger", "start", 402);
      arrow("M110 534V552");
      arrow("M300 534V552", "danger");
      rect(26, 554, 178, 34, "dim", "teal", 8);
      txt(115, 576, ["Fits: admit", "放得下：接受"], "chipTitle", "teal", "middle", 212);
      rect(216, 554, 178, 34, "dim", "danger", 8);
      txt(305, 576, ["No: 429 or 503, fast", "放不下：快速返回 429/503"], "chipTitle", "danger", "middle", 402);

      panel(616, 126);
      heading(643, ["Fair shares, in tokens", "按 token 算的公平份额"], "blue");
      [["critical", 4], ["premium", 3], ["standard", 2], ["best-effort", 1]].forEach(([tier], i) => {
        rect(26 + i * 92, 656, 88, 34, "background", ["teal", "blue", "amber", "danger"][i], 6);
        txt(70 + i * 92, 678, same(tier), "small", ["teal", "blue", "amber", "danger"][i], "middle", 122 + i * 92);
      });
      arrow("M390 706H236", "danger");
      txt(28, 726, ["Shed from the right. Weighted, never starved.", "从右侧开始丢弃。按权重分配，不会饿死。"], "small");
      txt(28, 710, ["shed first", "先丢弃"], "small", "danger", "start", 230);

      panel(756, 292);
      heading(783, ["Beside the core path", "核心路径之外"], "amber");
      box(26, 796, 368, 72, ["P1 · Rollout", "P1 · 版本发布"], [["Warm, ready, canary, grow, drain"], ["预热、就绪、canary、放量、drain"]], "blue");
      box(26, 878, 368, 72, same("P2 · Prefix KV Cache"), [["Share a prefix within its tenant scope"], ["在租户范围内共享前缀 KV block"]], "teal");
      box(26, 960, 368, 76, same("P2 · Durable Async Inference"), [["Job, queue, worker, committed result"], ["job、队列、worker、提交结果指针"]], "amber");
      return 1064;
    }
  }
}

async function embeddedFont(text) {
  const work = await mkdtemp(path.join(tmpdir(), "llm-font-"));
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
const failures = [];
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 420, height: 1250 } });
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
    @font-face { font-family: "Inference Diagram"; src: url(data:font/woff2;base64,${await embeddedFont(labels)}) format("woff2"); }` : "";
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 ${height}" width="420" height="${height}" role="img" aria-labelledby="title description" lang="${suffix === "zh" ? "zh-CN" : "en"}">
  <title id="title">${escape(label(titles[name]))}</title>
  <desc id="description">${escape(label(alts[name]))}</desc>
  <style>${font}
    text { font-family: Arial, ${lang ? '"Inference Diagram", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", ' : ""}sans-serif; }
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
        if (chinese && !document.fonts.check('16px "Inference Diagram"', chinese)) bad.push("embedded font not loaded");
        return bad;
      }, bounds);
      if (problems.length) failures.push(`${name}-${suffix}: ${problems.join(", ")}`);
      await writeFile(path.join(outDir, `${name}-${suffix}.svg`), svg);
      console.log(`${name}-${suffix}.svg 420x${height}`);
    }
  }
} finally {
  await browser.close();
}
if (failures.length) throw new Error(failures.join("\n"));
