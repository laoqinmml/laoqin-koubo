#!/usr/bin/env node
/**
 * plan-motion.cjs — 从逐字稿里找「值得配图」的时刻，给出候选窗口。
 *
 * 它只做筛选，不写图上的文案。文案和图型由编导（Agent）按上下文决定：
 * 流程配 pipeline、对比配 contrast、清单配 list、数字配 contrast/stat。
 *
 * 用法：
 *   node plan-motion.cjs --srt "<项目>/复核转写/xxx.srt" [--max 2] [--out candidates.json]
 */

"use strict";

const fs = require("fs");
const path = require("path");

function parseArgs(argv) {
  const args = { max: 2 };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    switch (a) {
      case "--srt": args.srt = next(); break;
      case "--max": args.max = Number(next()); break;
      case "--out": args.out = next(); break;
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
if (args.help || !args.srt) {
  console.log("用法: node plan-motion.cjs --srt <字幕.srt> [--max 2] [--out candidates.json]");
  process.exit(args.srt ? 0 : 2);
}

const srtPath = path.resolve(args.srt);
if (!fs.existsSync(srtPath)) fail("找不到 SRT：" + srtPath);

function toSeconds(s) {
  const [h, m, rest] = s.trim().split(":");
  const [sec, ms] = rest.split(",");
  return Number(h) * 3600 + Number(m) * 60 + Number(sec) + Number(ms) / 1000;
}

function parseSrt(text) {
  return text
    .replace(/\r/g, "")
    .split(/\n\n+/)
    .map((block) => {
      const m = block.match(/(\d\d:\d\d:\d\d,\d+)\s*-->\s*(\d\d:\d\d:\d\d,\d+)/);
      if (!m) return null;
      const lines = block.split("\n").slice(block.indexOf(m[0]) >= 0 ? 0 : 0);
      const textLines = lines.filter((l) => !/^\d+$/.test(l.trim()) && !l.includes("-->"));
      return {
        start: toSeconds(m[1]),
        end: toSeconds(m[2]),
        text: textLines.join("").trim(),
      };
    })
    .filter((c) => c && c.text);
}

const cues = parseSrt(fs.readFileSync(srtPath, "utf8"));
if (cues.length === 0) fail("SRT 里没有解析到字幕");

const PATTERNS = {
  pipeline: /(三步|三点|三件事|两步|第一步|第二步|第三步|首先|其次|最后|先.{0,8}再.{0,8}最后)/,
  contrast: /(不是.{0,12}而是|其实|反而|区别|对比|别人|很多人|十几步|几十|看起来|听上去)/,
  list: /(几种|两类|三类|分成|分为|四种|五个|几个点)/,
  stat: /(\d+[%倍万亿]|百分之|十几|几十|一半|三成)/,
};

const TYPE_LABEL = {
  pipeline: "流程/步骤",
  contrast: "对比/反常识",
  list: "清单/分类",
  stat: "数字/比例",
};

function detect(text) {
  const hits = [];
  for (const [type, re] of Object.entries(PATTERNS)) {
    if (re.test(text)) hits.push(type);
  }
  return hits;
}

const candidates = [];
for (let i = 0; i < cues.length; i++) {
  const cue = cues[i];
  const types = detect(cue.text);
  if (types.length === 0) continue;
  if (cue.start < 3) continue; // 前 3 秒是钩子区，不插图

  // 往后并到同一段话结束：相邻间隔 <0.45s，且总长不超过 10s
  let end = cue.end;
  let j = i;
  while (j + 1 < cues.length && cues[j + 1].start - cues[j].end < 0.45 && end - cue.start < 9.5) {
    j += 1;
    end = cues[j].end;
  }
  if (end - cue.start < 2.5) end = Math.min(cue.start + 3, cues[cues.length - 1].end);

  const type = types.includes("pipeline") ? "pipeline"
    : types.includes("contrast") ? "contrast"
    : types.includes("stat") ? "stat" : "list";

  const score = types.length * 2 + (end - cue.start >= 3 ? 1 : 0) + (cue.text.length >= 8 ? 1 : 0);
  candidates.push({
    at: Number(cue.start.toFixed(2)),
    end: Number(end.toFixed(2)),
    type,
    type_label: TYPE_LABEL[type],
    score,
    text: cues.slice(i, j + 1).map((c) => c.text).join(""),
    reason: `命中 ${types.map((t) => TYPE_LABEL[t]).join(" / ")}，${(end - cue.start).toFixed(1)}s`,
  });
}

// 高分优先，且两张图之间至少隔 8 秒
const picked = [];
for (const c of candidates.sort((a, b) => b.score - a.score)) {
  if (picked.length >= args.max) break;
  if (picked.some((p) => c.at < p.end + 8 && p.at < c.end + 8)) continue;
  picked.push(c);
}
picked.sort((a, b) => a.at - b.at);

const result = {
  srt: srtPath,
  duration: cues[cues.length - 1].end,
  candidates: picked,
  note: "这只是候选。图上的文案、节点数、左右两侧内容必须由编导按上下文写；不要直接把字幕整句搬上图。",
};

const out = args.out ? path.resolve(args.out) : path.join(path.dirname(srtPath), "motion_candidates.json");
fs.writeFileSync(out, JSON.stringify(result, null, 2), "utf8");

console.log(`✓ ${picked.length} 个候选 → ${out}`);
for (const c of picked) {
  console.log(`  ${c.at}s–${c.end}s  [${c.type_label}]  ${c.text.slice(0, 28)}`);
}
