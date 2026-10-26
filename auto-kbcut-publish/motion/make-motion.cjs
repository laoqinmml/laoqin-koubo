#!/usr/bin/env node
/**
 * make-motion.cjs — 按 motion_plan.json 渲染示意图并合成进底图。
 *
 * 为什么在「包装前」合成：
 *   字幕是包装层最后叠上去的，所以图先进入底图，字幕自然压在图上面，
 *   字幕不动、不消失。包装只需要知道示意图窗口，用来让话题锁/身份栏让位。
 *
 * 用法：
 *   node make-motion.cjs --plan motion_plan.json \
 *     --base "<项目>/工作文件/xxx_口播优化版.mp4" \
 *     --out  "<项目>/工作文件/xxx_口播优化版_带图.mp4" \
 *     --choices "<项目>/工作文件/input_choices.json"
 *
 * motion_plan.json:
 *   {
 *     "items": [
 *       {
 *         "id": "contrast-1",
 *         "at": 5.6,
 *         "duration": 4.5,
 *         "source_line": "把外贸分成了十好几步啊",
 *         "reason": "口播在否定‘十几步’，用对比图接住",
 *         "spec": { "kind": "contrast", ... }
 *       }
 *     ]
 *   }
 */

"use strict";

const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const HERE = __dirname;
const DIAGRAM = path.join(HERE, "..", "diagram", "make-diagram.cjs");

function parseArgs(argv) {
  const args = { gpu: false };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    switch (a) {
      case "--plan": args.plan = next(); break;
      case "--base": args.base = next(); break;
      case "--out": args.out = next(); break;
      case "--choices": args.choices = next(); break;
      case "--work": args.work = next(); break;
      case "--gpu": args.gpu = true; break;
      case "--skip-render": args.skipRender = true; break;
      case "--help": case "-h": args.help = true; break;
      default: console.error("未知参数：" + a); process.exit(2);
    }
  }
  return args;
}

function fail(msg) {
  console.error("✗ " + msg);
  process.exit(1);
}

const args = parseArgs(process.argv);
if (args.help || !args.plan || !args.base || !args.out) {
  console.log(
    "用法: node make-motion.cjs --plan <motion_plan.json> --base <视频> --out <输出> [--choices <input_choices.json>] [--gpu] [--skip-render]"
  );
  process.exit(args.plan ? 0 : 2);
}

const planPath = path.resolve(args.plan);
const basePath = path.resolve(args.base);
const outPath = path.resolve(args.out);
if (!fs.existsSync(planPath)) fail("找不到 plan：" + planPath);
if (!fs.existsSync(basePath)) fail("找不到底图：" + basePath);

const plan = JSON.parse(fs.readFileSync(planPath, "utf8"));
const items = Array.isArray(plan.items) ? plan.items : [];
if (items.length === 0) fail("motion_plan.items 为空");

// 示意图工程目录默认放在 plan 旁边的 motion/
const workDir = path.resolve(args.work || path.join(path.dirname(planPath), "motion"));
fs.mkdirSync(workDir, { recursive: true });

function findHyperframes() {
  const local = process.env.LOCALAPPDATA || path.join(process.env.USERPROFILE || "", "AppData", "Local");
  const cands = [
    process.env.HYPERFRAMES_CLI,
    path.join(local, "hermes", "node", "node_modules", "hyperframes", "dist", "cli.js"),
  ].filter(Boolean);
  for (const c of cands) if (fs.existsSync(c)) return c;
  fail("找不到 hyperframes CLI；先装 hyperframes 或设置 HYPERFRAMES_CLI");
}

function resolveExe(cands, bare, label) {
  for (const c of cands) if (c && fs.existsSync(c)) return c;
  const r = spawnSync(bare, ["-version"], { stdio: "ignore" });
  if (r.status === 0) return bare;
  fail("找不到" + label);
}

const ffmpeg = resolveExe([process.env.FFMPEG, "C:/ffmpeg-8.1.1-full_build/bin/ffmpeg.exe"], "ffmpeg", "ffmpeg");
const ffprobe = resolveExe([process.env.FFPROBE, "C:/ffmpeg-8.1.1-full_build/bin/ffprobe.exe"], "ffprobe", "ffprobe");
const hfCli = findHyperframes();

function run(cmd, cmdArgs, label) {
  console.log("· " + label);
  const r = spawnSync(cmd, cmdArgs, { stdio: "inherit" });
  if (r.status !== 0) fail(label + " 失败（exit " + r.status + "）");
}

function probeSize(p) {
  const r = spawnSync(ffprobe, ["-v", "error", "-select_streams", "v:0",
    "-show_entries", "stream=width,height", "-of", "csv=p=0", p], { encoding: "utf8" });
  if (r.status !== 0) fail("ffprobe 读不到尺寸：" + p);
  const [w, h] = r.stdout.trim().split(",").slice(0, 2).map(Number);
  return { w, h };
}

function probeDuration(p) {
  const r = spawnSync(ffprobe, ["-v", "error", "-show_entries", "format=duration",
    "-of", "csv=p=0", p], { encoding: "utf8" });
  return Number(r.stdout.trim());
}

const baseSize = probeSize(basePath);
const baseDuration = probeDuration(basePath);
if (!baseSize.w || !baseSize.h) fail("底图尺寸读取失败");

// ---------- 1. 准备每个示意图片段 ----------
const prepared = [];
for (const [i, item] of items.entries()) {
  const id = String(item.id || "item-" + (i + 1)).replace(/[^\w.\-\u4e00-\u9fa5]+/g, "-");
  const at = Number(item.at);
  if (!Number.isFinite(at) || at < 0) fail(id + " 缺少合法的 at");

  let clip = item.clip ? path.resolve(path.dirname(planPath), item.clip) : null;
  let duration = Number(item.duration);

  if (!clip) {
    if (!item.spec) fail(id + " 既没有 clip 也没有 spec");
    const itemDir = path.join(workDir, id);
    fs.mkdirSync(itemDir, { recursive: true });
    const specPath = path.join(itemDir, "spec.json");
    const spec = { ...item.spec, slug: item.spec.slug || id };
    fs.writeFileSync(specPath, JSON.stringify(spec, null, 2), "utf8");

    if (args.skipRender) {
      fail(id + " 传了 --skip-render 但没有 clip");
    }

    const renderArgs = [DIAGRAM, "--spec", specPath, "--out", itemDir];
    if (args.gpu) renderArgs.push("--gpu");
    run(process.execPath, renderArgs, `渲染 ${id}`);

    const mp4s = fs.readdirSync(itemDir).filter((f) => f.endsWith(".mp4"));
    if (mp4s.length !== 1) fail(id + " 渲染产物不唯一：" + mp4s.join(", "));
    clip = path.join(itemDir, mp4s[0]);
  }

  if (!fs.existsSync(clip)) fail(id + " 的片段不存在：" + clip);
  if (!Number.isFinite(duration) || duration <= 0) duration = probeDuration(clip);
  if (!Number.isFinite(duration) || duration <= 0) fail(id + " 的时长读取失败");

  const end = Math.min(baseDuration, at + duration);
  if (end - at < 1) fail(id + " 的窗口太短");
  prepared.push({ id, at, end, duration: end - at, clip, item });
}

// ---------- 2. 合成 ----------
prepared.sort((a, b) => a.at - b.at);
for (let i = 1; i < prepared.length; i++) {
  if (prepared[i].at < prepared[i - 1].end - 0.001) {
    fail(`示意图窗口重叠：${prepared[i - 1].id} 到 ${prepared[i - 1].end}s，${prepared[i].id} 从 ${prepared[i].at}s 开始`);
  }
}

const W = baseSize.w;
const H = baseSize.h;
const filters = [];
prepared.forEach((p, i) => {
  filters.push(
    `[${i + 1}:v]setpts=PTS-STARTPTS+${p.at}/TB,` +
      `scale=${W}:${H}:force_original_aspect_ratio=decrease,` +
      `pad=${W}:${H}:(ow-iw)/2:(oh-ih)/2:color=0xf2efe9[d${i}]`
  );
});
let current = "[0:v]";
prepared.forEach((p, i) => {
  const next = i === prepared.length - 1 ? "[v]" : `[v${i}]`;
  filters.push(
    `${current}[d${i}]overlay=0:0:enable='between(t,${p.at},${p.end})':eof_action=pass${next}`
  );
  current = `[v${i}]`;
});

const ffArgs = ["-y", "-v", "error", "-nostats", "-i", basePath];
prepared.forEach((p) => ffArgs.push("-i", p.clip));
ffArgs.push("-filter_complex", filters.join(";"), "-map", "[v]", "-map", "0:a?",
  "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
  "-c:a", "copy", "-movflags", "+faststart", outPath);

run(ffmpeg, ffArgs, `合成 ${prepared.length} 张示意图`);

// ---------- 3. 写回 diagram_windows ----------
if (args.choices) {
  const choicesPath = path.resolve(args.choices);
  if (!fs.existsSync(choicesPath)) fail("找不到 input_choices：" + choicesPath);
  const choices = JSON.parse(fs.readFileSync(choicesPath, "utf8"));
  choices.diagram_windows = prepared.map((p) => ({
    start: Number(p.at.toFixed(3)),
    end: Number(p.end.toFixed(3)),
  }));
  choices.diagram_plan = planPath;
  fs.writeFileSync(choicesPath, JSON.stringify(choices, null, 2), "utf8");
  console.log("· 已写回 diagram_windows → " + choicesPath);
}

const manifest = {
  base: basePath,
  output: outPath,
  width: W,
  height: H,
  duration: baseDuration,
  items: prepared.map((p) => ({
    id: p.id,
    at: p.at,
    end: p.end,
    clip: p.clip,
    reason: p.item.reason || "",
    source_line: p.item.source_line || "",
  })),
};
const manifestPath = path.join(path.dirname(outPath), path.basename(outPath, path.extname(outPath)) + ".motion.json");
fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2), "utf8");
console.log("· manifest: " + manifestPath);
console.log(JSON.stringify(manifest, null, 2));
