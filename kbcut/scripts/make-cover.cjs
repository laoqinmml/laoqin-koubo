#!/usr/bin/env node
"use strict";

/**
 * Generate the cover composition from a style's cover.html.
 *
 * The mirror of make-package.cjs: same contract, same layout cascade, same
 * style ownership. A style owns how its videos look from the inside
 * (template.html) and from the outside (cover.html); neither script carries
 * any style-specific visual knowledge.
 *
 * Usage:
 *   node make-cover.cjs \
 *     --input-choices <work>/input_choices.json \
 *     --video <work>/<stem>_口播优化版.mp4 --at 52.5 \
 *     --output <work>/hyperframes/cover \
 *     --png <work>/交付文件/<stem>_3x4_封面.png
 *
 * Pass --background <file.png> instead of --video/--at to use a still you
 * already picked.
 */

const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");

const { parseFrameMd } = require("./lib/frame_md.cjs");
const {
  anchorToPosition,
  buildLayoutCss,
  copyFonts,
  escapeHtml,
  fail,
  fillTemplate,
  parseArgs,
  probeDimensions,
  probeDuration,
  readJson,
  resolveLayoutVars,
  resolveStyleFiles,
  syncFile,
  toNumber,
  validateContract,
} = require("./lib/common.cjs");

const COMPOSITION_ID = "kbcut-cover";
const DURATION_SECONDS = "1.000";
const TITLE_LINES = 3;

/**
 * Split a 6-8 character title across three lines as evenly as possible.
 *
 * frame.md wants the core idea in three short lines; an explicit array in
 * input_choices always wins, because a human breaking on meaning beats an even
 * split on count.
 */
function splitTitle(title) {
  const chars = [...String(title)];
  const base = Math.floor(chars.length / TITLE_LINES);
  const extra = chars.length % TITLE_LINES;

  const lines = [];
  let cursor = 0;
  for (let i = 0; i < TITLE_LINES; i += 1) {
    const size = base + (i < extra ? 1 : 0);
    if (size === 0) continue;
    lines.push(chars.slice(cursor, cursor + size).join(""));
    cursor += size;
  }
  return lines;
}

/**
 * Derive the largest title size that still fits the safe area.
 *
 * frame.md asks for the title to be "as large as the safe area allows", which
 * is a computation, not a constant. Two bounds apply:
 *
 *   width  — the longest line must fit `title-max-width`. CJK glyphs are ~1em
 *            wide, so the bound is simply that width divided by the character
 *            count.
 *   height — all lines plus their gaps must fit `title-block-max-height`.
 *
 * Sizes are cqw (a share of composition width) while the height budget is cqh
 * (a share of composition height), so the vertical bound is resolved in pixels
 * and converted back. Deriving this is also what removes the old contradiction
 * between "12-16 characters total" and a fixed per-line count: the line length
 * follows from the title, and the size follows from the line length.
 */
function deriveTitleSize(lines, vars, width, height) {
  const maxWidthCqw = toNumber(vars["--title-max-width"]) ?? 86;
  const maxHeightCqh = toNumber(vars["--title-block-max-height"]) ?? 62;
  const lineHeight = toNumber(vars["--title-line-height"]) ?? 1.02;
  const gapCqh = toNumber(vars["--title-line-gap"]) ?? 1.1;
  const capCqw = toNumber(vars["--title-size-max"]) ?? 30;

  const longest = Math.max(...lines.map((line) => [...line].length), 1);
  const byWidth = (maxWidthCqw / longest) * 0.98;

  const budgetPx = (maxHeightCqh / 100) * height;
  const gapPx = (gapCqh / 100) * height;
  const perLinePx = (budgetPx - (lines.length - 1) * gapPx) / (lines.length * lineHeight);
  const byHeight = (perLinePx / width) * 100;

  const chosen = Math.min(byWidth, byHeight, capCqw);
  return {
    size: `${Math.max(4, chosen).toFixed(2)}cqw`,
    bound: chosen === capCqw ? "cap" : byWidth < byHeight ? "width" : "height",
  };
}

function extractStill(video, at, target) {
  fs.mkdirSync(path.dirname(target), { recursive: true });
  try {
    execFileSync(
      "ffmpeg",
      [
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        String(at),
        "-i",
        video,
        "-frames:v",
        "1",
        "-y",
        target,
      ],
      { stdio: "inherit" },
    );
  } catch (error) {
    fail(`could not extract a cover still at ${at}s from ${video}`, error.message);
  }
}

function main() {
  const args = parseArgs(process.argv);

  if (!args["input-choices"]) fail("--input-choices is required");
  if (!args.output) fail("--output is required");
  if (!args.video && !args.background) {
    fail("provide --video (with --at) or --background");
  }

  const choicesPath = path.resolve(args["input-choices"]);
  const choices = readJson(choicesPath);

  const { framePath, templatePath, fontDir } = resolveStyleFiles(choices, args, "cover", "cover.html");
  const frame = parseFrameMd(fs.readFileSync(framePath, "utf8"));
  const template = fs.readFileSync(templatePath, "utf8");

  validateContract(frame, template, "cover");

  const width = choices.width;
  const height = choices.height;
  if (!width || !height) fail("input_choices.json is missing width/height");

  const outputDir = path.resolve(args.output);
  fs.mkdirSync(outputDir, { recursive: true });

  /* --- background still --- */
  const backgroundName = "cover-background.png";
  const backgroundTarget = path.join(outputDir, backgroundName);
  let backgroundAt = null;

  if (args.background) {
    syncFile(path.resolve(args.background), backgroundTarget);
  } else {
    const video = path.resolve(args.video);
    if (!fs.existsSync(video)) fail(`video not found: ${video}`);
    const duration = probeDuration(video);
    backgroundAt = args.at !== undefined ? Number(args.at) : (duration ?? 2) / 2;
    if (!Number.isFinite(backgroundAt)) fail(`--at must be a number of seconds, got ${args.at}`);
    extractStill(video, backgroundAt, backgroundTarget);
  }

  const backgroundSize = probeDimensions(backgroundTarget);

  /* --- title --- */
  const content = choices.package_content || {};
  const rawTitle = content.cover_title;
  if (!rawTitle) {
    fail(
      "input_choices.package_content.cover_title is missing",
      "Provide a cover title string or array of lines before building the cover.",
    );
  }

  // Prefer explicit line arrays from the style/content. Only fall back to the
  // 3-line even split helper when the caller passed a single string and the
  // active style still wants that behaviour. Character count is advisory.
  const lines = Array.isArray(rawTitle)
    ? rawTitle.map((line) => String(line ?? "").trim()).filter(Boolean)
    : String(rawTitle).includes("\n")
      ? String(rawTitle)
          .split(/\n+/)
          .map((line) => line.trim())
          .filter(Boolean)
      : splitTitle(rawTitle);
  const titleLength = Array.isArray(rawTitle)
    ? rawTitle.join("").length
    : [...String(rawTitle).replace(/\n/g, "")].length;

  const coverRules = ((frame.components || {})["cover-design"] || {});
  // Styles may declare freeform cover titles in frame.md (no hard 6-8 char
  // ceiling). Detect from the style rules only — never hardcode a private
  // style id here.
  const freeformCover = /no hard character-count|no hard count|字数.*放开|不限字数/i.test(
    String(coverRules.title || "") + String(coverRules.verification || ""),
  );

  // 2026-11-03 用户口径：整块 12-16 字（两行各 6-8 字、三行各 4-6 字），两行字数尽量相等。
  // 上限从 8 放到 16 —— 8 字是风格预设的原始设定，实测撑不满 80% 宽度，
  // 参考账号（印心道源）的成片封面是 12-16 字，按 8 字卡会天天告警。
  if (!freeformCover && (titleLength < 12 || titleLength > 16)) {
    console.warn(
      `⚠ 封面标题 ${titleLength} 字，frame.md 规定 12-16 字。` +
        `字数超出会挤压安全区，请回到核心观点重新提炼。`,
    );
  }
  if (!freeformCover && lines.length > TITLE_LINES) {
    console.warn(`⚠ 封面标题 ${lines.length} 行，frame.md 规定 3 行。`);
  }
  if (freeformCover) {
    console.log(`  封面字数规则  已放开（${titleLength} 字 / ${lines.length} 行）`);
  }

  const coverEmphasis = (content.cover_emphasis || []).slice().sort((a, b) => b.length - a.length);
  function emphasize(line) {
    let html = escapeHtml(line);
    for (const term of coverEmphasis) {
      const esc = escapeHtml(term);
      if (esc && html.includes(esc)) html = html.split(esc).join(`<span class="title-yellow">${esc}</span>`);
    }
    return html;
  }
  /* titleHtml 在下方 lineUnits() / cjk 初始化之后构建（见 --line-size 注入处）。 */

  /* --- layout cascade --- */
  const coverChoices = choices.cover || {};
  const anchorLayer = {};
  if (coverChoices.anchor) {
    anchorLayer["cover-anchor-y"] = anchorToPosition(coverChoices.anchor, coverChoices.offset_y);
  }
  if (coverChoices.offset_x) anchorLayer["cover-anchor-x"] = coverChoices.offset_x;
  if (coverChoices.scale) anchorLayer["cover-scale"] = String(coverChoices.scale);

  const variants = frame["cover-aspect-variants"] || {};
  if (!variants[choices.aspect_ratio]) {
    console.warn(
      `make-cover: frame.md declares no cover-aspect-variant for ${choices.aspect_ratio}; ` +
        `using the style baseline.`,
    );
  }

  const vars = resolveLayoutVars([
    frame["cover-spacing"],
    variants[choices.aspect_ratio],
    anchorLayer,
    coverChoices.layout_overrides,
  ]);

  // Derived after the cascade so it respects any overridden budget, but before
  // an explicit --title-size override, which still wins if the caller set one.
  const derived = deriveTitleSize(lines, vars, width, height);
  // Landscape crowd sizing: keep short lines at the derived size; when a line
  // grows to roughly five CJK-width units (or a mix with latin/digits), squeeze
  // the title to 7cqw so the side text stays clear of the face zone.
  const cjk = new RegExp('[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]');
  // ASCII 字符的**墨迹宽度**（除以汉字墨迹 0.92 归一成「汉字宽」单位）。
  // 2026-11-03 重标定：旧版把大写一律按 0.79 估，但 I / J / L / T 这类窄字母实际只有
  // 0.37~0.64，于是「AI先筛」「只对接A级」这种行字号被算大、墨迹只有 71%~74%，
  // 3:4 两行等宽门判 FAIL。这里改成逐字符实测表（优设标题黑，1000px 下量 getbbox 宽）。
  const ASCII_UNITS = {
    A: 0.813, B: 0.839, C: 0.825, D: 0.839, E: 0.739, F: 0.760, G: 0.830, H: 0.839,
    I: 0.401, J: 0.583, K: 0.817, L: 0.697, M: 0.964, N: 0.839, O: 0.822, P: 0.812,
    Q: 0.783, R: 0.817, S: 0.797, T: 0.776, U: 0.839, V: 0.807, W: 0.974, X: 0.816,
    Y: 0.785, Z: 0.816,
    a: 0.655, b: 0.692, c: 0.692, d: 0.707, e: 0.682, f: 0.438, g: 0.724, h: 0.692,
    i: 0.379, j: 0.450, k: 0.670, l: 0.379, m: 0.859, n: 0.692, o: 0.672, p: 0.727,
    q: 0.682, r: 0.628, s: 0.650, t: 0.494, u: 0.692, v: 0.649, w: 0.722, x: 0.638,
    y: 0.660, z: 0.597,
    0: 0.803, 1: 0.420, 2: 0.795, 3: 0.766, 4: 0.750, 5: 0.803, 6: 0.795, 7: 0.683,
    8: 0.804, 9: 0.799,
  };
  function lineUnits(text) {
    let units = 0;
    for (const ch of String(text)) {
      if (cjk.test(ch)) units += 1;
      else if (/\s/.test(ch)) units += 0.35;
      else if (ASCII_UNITS[ch] !== undefined) units += ASCII_UNITS[ch];
      else if (/[A-Z]/.test(ch)) units += 0.80;
      else if (/[0-9a-z]/.test(ch)) units += 0.67;
      else units += 0.45;
    }
    return units;
  }
  const maxUnits = Math.max(...lines.map(lineUnits));
  const explicitSize = (coverChoices.layout_overrides || {})['--title-size'];
  if (!explicitSize && width > height && maxUnits >= 4.8) {
    vars['--title-size'] = '7cqw';
    console.log('  landscape crowd title -> 7cqw (line units ' + maxUnits.toFixed(1) + ')');
  }
  if (!vars["--title-size"]) vars["--title-size"] = derived.size;

  // 本地定制（2026-09-18）：每行按字数算一个「撑满 80% 画面宽」的字号，以
  // --line-size 注入——用**字号**撑满，而不是用 text-align:justify 拉大字间距。
  // 必须放在 lineUnits()/cjk 初始化之后调用（函数声明会提升，但 cjk 是 const）。
  // 88 而不是 80：汉字有 side bearing，布局宽 88cqw 时**墨迹**宽度才落在 80% 左右
  // （实测 4 字行 88cqw → 墨迹 870px/1080 = 80.6%）。
  const COVER_LINE_FILL_CQW = 88;
  const coverLineSize = (text) =>
    `${Math.min(COVER_LINE_FILL_CQW / lineUnits(text), 30).toFixed(2)}cqw`;
  // 横屏（2026-09-21 用户定版）：两行并排、中间留空隙、整体墨迹 **82%~92%** 画面宽。
  // 按两行总字数反推字号：ink ≈ INK_RATIO × 行宽之和 + 行间距（汉字 side bearing），
  // 行间距取模板里的 3cqw。目标 86.5cqw（实测换算后落在 87.5% 左右）。
  // 2026-09-22 修正：旧值 69cqw 实测只到 69.5%，低于 82% 的下限门。
  const LANDSCAPE_INK_CQW = 86.5;
  const LANDSCAPE_GAP_CQW = 3;
  const INK_RATIO = 0.91;
  const totalUnits = lines.reduce((sum, line) => sum + lineUnits(line), 0);
  const landscapeSize = `${Math.min((LANDSCAPE_INK_CQW - LANDSCAPE_GAP_CQW) / (INK_RATIO * totalUnits), 20).toFixed(2)}cqw`;
  const titleHtml = lines
    .map(
      (line) =>
        `<div class="cover-title-line" style="--line-units: ${lineUnits(line).toFixed(2)}; --line-size: ${coverLineSize(line)}; --line-size-landscape: ${landscapeSize}">${emphasize(line)}</div>`,
    )
    .join("\n        ");

  /* --- fonts --- */
  const fontFiles = copyFonts(frame, fontDir, outputDir, {
    "cover-title": "FONT_COVER_TITLE",
  });

  // Bundle a local GSAP copy beside the cover template for offline rendering.
  const templateDir = path.dirname(templatePath);
  const gsapSource = path.join(templateDir, "gsap.min.js");
  if (fs.existsSync(gsapSource)) {
    syncFile(gsapSource, path.join(outputDir, "gsap.min.js"));
  }

  /* --- write --- */
  const html = fillTemplate(template, {
    COMPOSITION_ID,
    COMPOSITION_WIDTH: String(width),
    COMPOSITION_HEIGHT: String(height),
    DURATION_SECONDS,
    COVER_BACKGROUND_SRC: backgroundName,
    COVER_TITLE_LINES: titleHtml,
    LAYOUT_VARS: buildLayoutCss(vars),
    ...fontFiles,
  });

  fs.writeFileSync(path.join(outputDir, "index.html"), html, "utf8");
  syncFile(framePath, path.join(outputDir, "frame.md"));

  const report = {
    generated_from: {
      input_choices: choicesPath,
      frame: framePath,
      template: templatePath,
      background: args.background ? path.resolve(args.background) : path.resolve(args.video),
      background_at: backgroundAt,
    },
    composition: { width, height },
    background_size: backgroundSize,
    title: {
      lines,
      characters: titleLength,
      size: vars["--title-size"],
      size_bound: vars["--title-size"] === derived.size ? derived.bound : "override",
    },
    layout_vars: vars,
  };
  fs.writeFileSync(
    path.join(outputDir, "build-report.json"),
    JSON.stringify(report, null, 2),
    "utf8",
  );

  console.log(`✓ ${path.join(outputDir, "index.html")}`);
  console.log(`  画幅      ${width}×${height} (${choices.aspect_ratio})`);
  console.log(`  标题      ${lines.join(" / ")}  (${titleLength} 字，${lines.length} 行)`);
  console.log(
    `  字号      ${vars["--title-size"]}` +
      (vars["--title-size"] === derived.size
        ? `（按安全区推导，受${{ width: "行宽", height: "块高", cap: "上限" }[derived.bound]}约束）`
        : "（layout_overrides 指定）"),
  );
  console.log(`  背景      ${backgroundName}${backgroundAt !== null ? ` @ ${backgroundAt}s` : ""}`);
  console.log(`  裁切锚点  ${vars["--cover-anchor-x"]} ${vars["--cover-anchor-y"]}`);

  /* --- optional PNG --- */
  if (args.png) {
    const png = path.resolve(args.png);
    fs.mkdirSync(path.dirname(png), { recursive: true });
    const staging = path.join(outputDir, ".snapshot");
    try {
      execFileSync(
        "npx",
        ["hyperframes", "snapshot", outputDir, "--at", "0.5s", "-o", staging],
        { stdio: "inherit" },
      );
    } catch (error) {
      fail("hyperframes snapshot failed", error.message);
    }
    const produced = fs
      .readdirSync(staging)
      .filter((name) => name.startsWith("frame-") && name.endsWith(".png"));
    if (produced.length === 0) fail(`snapshot produced no PNG in ${staging}`);
    fs.copyFileSync(path.join(staging, produced[0]), png);
    console.log(`\n✓ 封面 PNG  ${png}`);
    console.log("  交付前请检查：标题完整落在安全区内、白色大字、12-16 字、背景明亮无蒙版。");
    console.log("  标题压住人物是预期效果，不算失败。");
  } else {
    console.log(`\n下一步：npx hyperframes snapshot ${outputDir} --at 0.5s -o <目录>`);
  }
}

main();
