#!/usr/bin/env node
/**
 * make-diagram.cjs — 把一份 diagram.json 渲染成带动效的示意图片段。
 *
 * 用法：
 *   node make-diagram.cjs --spec examples/pipeline-5.json
 *   node make-diagram.cjs --spec my.json --preview
 *   node make-diagram.cjs --spec my.json --insert-into "成片.mp4" --at 12.4
 *
 * 产物：
 *   <out>/build/index.html      可单独用浏览器打开检查
 *   <out>/<slug>.mp4            默认 mp4；spec.transparent=true 时输出 webm（带 alpha）
 *   <out>/<name>_diagram.mp4    插入后的成片（--insert-into）
 */

"use strict";

const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const REPO_ROOT = path.resolve(__dirname, "..", "..");

// ---------- 参数 ----------
function parseArgs(argv) {
  const args = { render: true, gpu: false, preview: false, keep: true };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    switch (a) {
      case "--spec": args.spec = next(); break;
      case "--out": args.out = next(); break;
      case "--format": args.format = next(); break;
      case "--aspect": args.aspect = next(); break;
      case "--at": args.at = Number(next()); break;
      case "--insert-into": args.insertInto = next(); break;
      case "--output": args.output = next(); break;
      case "--fonts": args.fonts = next(); break;
      case "--hyperframes": args.hyperframes = next(); break;
      case "--gpu": args.gpu = true; break;
      case "--preview": args.preview = true; args.render = false; break;
      case "--no-render": args.render = false; break;
      case "--help": case "-h": args.help = true; break;
      default:
        console.error("未知参数：" + a);
        process.exit(2);
    }
  }
  return args;
}

const args = parseArgs(process.argv);
if (args.help || !args.spec) {
  console.log(
    [
      "用法: node make-diagram.cjs --spec <diagram.json> [options]",
      "",
      "  --out <dir>           输出目录（默认 ./out/<slug>）",
      "  --format mp4|webm     覆盖输出格式（transparent 时强制 webm）",
      "  --aspect 16:9|9:16    覆盖 spec.aspect",
      "  --preview             只出 3 张快照，不渲染",
      "  --no-render           只生成 build/，不渲染",
      "  --gpu                 渲染时使用 GPU 编码",
      "  --insert-into <mp4>   渲染后整段插入到该视频",
      "  --at <sec>            插入起点（成片时间轴）",
      "  --output <mp4>        插入后的输出路径",
      "  --fonts <dir>         字体目录（默认 kbcut-style 的 founder-interview 字体）",
      "  --hyperframes <cli>   hyperframes CLI 的 cli.js 路径",
    ].join("\n")
  );
  process.exit(args.spec ? 0 : 2);
}

// ---------- 工具 ----------
const fail = (msg) => { console.error("✗ " + msg); process.exit(1); };
const log = (msg) => console.log("· " + msg);

function readJson(p) {
  try { return JSON.parse(fs.readFileSync(p, "utf8")); }
  catch (e) { fail("读取 JSON 失败：" + p + "\n" + e.message); }
}

function findFirst(cands, label) {
  for (const c of cands) if (c && fs.existsSync(c)) return c;
  fail("找不到" + label + "，尝试过：\n  " + cands.filter(Boolean).join("\n  "));
}

function resolveExe(cands, bare, label) {
  for (const c of cands) if (c && fs.existsSync(c)) return c;
  const r = spawnSync(bare, ["-version"], { stdio: "ignore" });
  if (r.status === 0) return bare;
  fail("找不到" + label + "（PATH 里也没有 " + bare + "）");
}

// ---------- spec ----------
const specPath = path.resolve(args.spec);
const spec = readJson(specPath);
if (args.aspect) spec.aspect = args.aspect;

const kind = spec.kind || "pipeline";
if (!["pipeline", "contrast"].includes(kind)) {
  fail("kind 只支持 pipeline / contrast，收到：" + kind);
}

const aspect = spec.aspect || "16:9";
if (!["16:9", "9:16"].includes(aspect)) fail("aspect 只支持 16:9 / 9:16，收到：" + aspect);

const portrait = aspect === "9:16";
if (kind === "contrast" && portrait) {
  fail("contrast 目前只支持 16:9；竖屏请先用 list / pipeline");
}

let tEnd;
let autoDuration;

if (kind === "pipeline") {
  if (!Array.isArray(spec.steps) || spec.steps.length < 2) fail("steps 至少 2 个");
  if (spec.steps.length > 6) fail("steps 最多 6 个，多了在画面上读不完");
  for (const [i, s] of spec.steps.entries()) {
    if (!s || !s.name) fail("steps[" + i + "] 缺少 name");
  }
  const startAt = portrait ? 0.9 : 0.95;
  const gap = 0.5;
  const itemCount = spec.steps.length + (spec.end ? 1 : 0);
  tEnd = startAt + (itemCount - 1) * gap;
  autoDuration = Math.max(5, Math.ceil((tEnd + (spec.end ? 2.1 : 1.1)) * 2) / 2);
} else {
  // contrast：左右两个大数字/标签的对比，4.5 秒足够读完
  if (!spec.left || !spec.right) fail("contrast 需要 left / right 两个对象");
  if (!spec.left.label || !spec.right.label) fail("contrast 的 left/right 都需要 label");
  tEnd = 2.2;
  autoDuration = 4.5;
}

const duration = Number(spec.duration || autoDuration);
if (!(duration >= 3)) fail("duration 至少 3 秒");

// ---------- 路径 ----------
const slug = String(spec.slug || "diagram").replace(/[^\w.\-\u4e00-\u9fa5]+/g, "-");
const outDir = path.resolve(args.out || path.join(process.cwd(), "out", slug));
const buildDir = path.join(outDir, "build");
fs.mkdirSync(path.join(buildDir, "fonts"), { recursive: true });

// ---------- 资源 ----------
const fontCandidates = [
  args.fonts,
  process.env.KBCUT_FONTS_DIR,
  path.join(REPO_ROOT, "kbcut-style", "assets", "frame-presets", "founder-interview", "fonts"),
  "C:/Users/NBAMA/.agents/skills/kbcut-style/assets/frame-presets/founder-interview/fonts",
  "C:/Users/NBAMA/.codex/skills/kbcut-style/assets/frame-presets/founder-interview/fonts",
  "C:/Users/NBAMA/.agents/skills/kbcut-style/assets/frame-presets/founder-interview/fonts",
];
const fontsDir = findFirst(fontCandidates, "字体目录");
const fontFiles = ["NotoSansSC-VF.ttf", "ChillDuanHeiSongBold.otf"];
for (const f of fontFiles) {
  if (!fs.existsSync(path.join(fontsDir, f))) fail("字体缺失：" + path.join(fontsDir, f));
  fs.copyFileSync(path.join(fontsDir, f), path.join(buildDir, "fonts", f));
}

const gsap = findFirst(
  [
    path.join(path.dirname(fontsDir), "gsap.min.js"),
    path.join(REPO_ROOT, "kbcut-style", "assets", "frame-presets", "founder-interview", "gsap.min.js"),
  ],
  "gsap.min.js"
);
fs.copyFileSync(gsap, path.join(buildDir, "gsap.min.js"));

// ---------- 模板 ----------
const templateName =
  kind === "contrast"
    ? "contrast-landscape.html"
    : (portrait ? "pipeline-portrait.html" : "pipeline-landscape.html");
const templatePath = path.join(__dirname, "templates", templateName);
if (!fs.existsSync(templatePath)) fail("模板缺失：" + templatePath);

let html = fs.readFileSync(templatePath, "utf8");
const json = JSON.stringify(spec)
  .replace(/</g, "\\u003c")
  .replace(/\u2028/g, "\\u2028")
  .replace(/\u2029/g, "\\u2029");
html = html.replace("__DURATION__", duration.toFixed(1)).replace("__DIAGRAM_JSON__", json);
fs.writeFileSync(path.join(buildDir, "index.html"), html, "utf8");

log("build: " + path.join(buildDir, "index.html"));
log("画幅 " + aspect + "，时长 " + duration.toFixed(1) + "s");

// ---------- HyperFrames CLI ----------
function findHyperframes() {
  if (args.hyperframes) return args.hyperframes;
  const local = process.env.LOCALAPPDATA || path.join(process.env.USERPROFILE || "", "AppData", "Local");
  return findFirst(
    [
      process.env.HYPERFRAMES_CLI,
      path.join(local, "hermes", "node", "node_modules", "hyperframes", "dist", "cli.js"),
      path.join(REPO_ROOT, "node_modules", "hyperframes", "dist", "cli.js"),
    ],
    "hyperframes CLI"
  );
}
const cli = findHyperframes();

function run(cmd, cmdArgs, label) {
  log(label);
  const r = spawnSync(cmd, cmdArgs, { stdio: "inherit" });
  if (r.status !== 0) fail(label + " 失败（exit " + r.status + "）");
}

// ---------- 预览 ----------
if (args.preview) {
  const times = [1.2, Math.min(duration - 0.4, tEnd + 0.9)].map((n) => n.toFixed(1)).join(",");
  run(process.execPath, [cli, "snapshot", buildDir, "--at", times, "--describe", "false"], "快照");
  // snapshot 固定写到 <build>/snapshots，这里再挪到 out/preview，避免混进渲染目录
  const snapDir = path.join(buildDir, "snapshots");
  const previewDir = path.join(outDir, "preview");
  fs.rmSync(previewDir, { recursive: true, force: true });
  fs.mkdirSync(previewDir, { recursive: true });
  // 不用 fs.cpSync：本机 Node 22.22.3 在中文路径上复制目录会直接 0xC0000409 崩溃
  for (const f of fs.readdirSync(snapDir)) {
    const from = path.join(snapDir, f);
    if (fs.statSync(from).isFile()) fs.copyFileSync(from, path.join(previewDir, f));
  }
  log("preview: " + previewDir);
  process.exit(0);
}

// ---------- 渲染 ----------
const transparent = spec.transparent === true;
const format = transparent ? "webm" : (args.format || "mp4");
const clipPath = path.join(outDir, slug + "." + format);

if (args.render) {
  const renderArgs = [cli, "render", buildDir, "-o", clipPath, "-f", "30", "-q", "high"];
  if (format === "webm") renderArgs.push("--format", "webm");
  if (args.gpu) renderArgs.push("--gpu");
  run(process.execPath, renderArgs, "渲染 " + path.basename(clipPath));
  const mb = (fs.statSync(clipPath).size / 1024 / 1024).toFixed(1);
  log("clip: " + clipPath + "（" + mb + " MB）");
}

// ---------- 插入 ----------
if (args.insertInto) {
  if (!args.at && args.at !== 0) fail("--insert-into 需要同时给 --at <秒>");
  if (!fs.existsSync(clipPath)) fail("找不到渲染产物：" + clipPath);
  const base = path.resolve(args.insertInto);
  if (!fs.existsSync(base)) fail("找不到要插入的视频：" + base);

  const ffmpeg = resolveExe([process.env.FFMPEG, "C:/ffmpeg-8.1.1-full_build/bin/ffmpeg.exe"], "ffmpeg", "ffmpeg");
  const ffprobe = resolveExe([process.env.FFPROBE, "C:/ffmpeg-8.1.1-full_build/bin/ffprobe.exe"], "ffprobe", "ffprobe");

  const probe = spawnSync(ffprobe, ["-v", "error", "-select_streams", "v:0",
    "-show_entries", "stream=width,height", "-of", "csv=p=0", base], { encoding: "utf8" });
  if (probe.status !== 0) fail("ffprobe 读不到画面尺寸：" + probe.stderr);
  const [baseW, baseH] = probe.stdout.trim().split(",").slice(0, 2).map(Number);

  const start = Math.max(0, args.at);
  const end = start + duration - 0.05;
  const out = args.output
    ? path.resolve(args.output)
    : path.join(path.dirname(base), path.basename(base, path.extname(base)) + "_diagram" + path.extname(base));

  const bg = (spec.background || "#f2efe9").replace("#", "0x");
  // overlay 按 PTS 对齐：不把示意图的时间轴整体平移到插入点，
  // 它会从自己的第 4 秒开始播（等于直接跳到结尾）。
  const shift = "setpts=PTS-STARTPTS+" + start + "/TB";
  const filter = transparent
    ? "[1:v]" + shift + ",scale=" + baseW + ":-1[d];" +
      "[0:v][d]overlay=0:0:enable='between(t," + start + "," + end + ")':eof_action=pass[v]"
    : "[1:v]" + shift + ",scale=" + baseW + ":" + baseH + ":force_original_aspect_ratio=decrease," +
      "pad=" + baseW + ":" + baseH + ":(ow-iw)/2:(oh-ih)/2:color=" + bg + "[d];" +
      "[0:v][d]overlay=0:0:enable='between(t," + start + "," + end + ")':eof_action=pass[v]";

  run(ffmpeg, ["-y", "-v", "error", "-nostats", "-i", base, "-i", clipPath,
    "-filter_complex", filter,
    "-map", "[v]", "-map", "0:a?",
    "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
    "-c:a", "copy", "-movflags", "+faststart", out], "插入示意图");

  log("output: " + out);
  console.log(JSON.stringify({
    clip: clipPath, output: out, at: start, end: Number(end.toFixed(2)),
    duration, aspect,
  }, null, 2));
}
