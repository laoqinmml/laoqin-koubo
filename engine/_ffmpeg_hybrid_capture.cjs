#!/usr/bin/env node
/* 生产版 FFmpeg 混合渲染器的静态图层采集。
 *
 * 从 make-package 生成的真实 HyperFrames package 里，只截静态文字/身份栏的
 * RGBA 图层（Chrome 启动一次、最多3张图），不允许逐帧截图循环。
 * 由 _ffmpeg_hybrid.py 调用；素材是作者的片头包装层，不上传任何地方。
 */
"use strict";
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");

function fail(msg) { throw new Error(msg); }

function loadPuppeteer() {
  const dir = process.env.DSH_HYBRID_PUPPETEER_CORE || "";
  const candidates = [];
  if (dir) candidates.push(dir);
  try { candidates.push(require.resolve("puppeteer-core")); } catch (_) {}
  const local = process.env.LOCALAPPDATA;
  if (local) {
    candidates.push(path.join(local, "hermes", "node", "node_modules",
      "hyperframes", "node_modules", "puppeteer-core"));
  }
  for (const candidate of candidates) {
    try { return require(candidate); } catch (_) { /* try next */ }
  }
  fail("找不到 puppeteer-core；请设置 DSH_HYBRID_PUPPETEER_CORE");
}

function chromePath() {
  if (process.env.DSH_CHROME_PATH && fs.existsSync(process.env.DSH_CHROME_PATH)) {
    return process.env.DSH_CHROME_PATH;
  }
  const pf = process.env.ProgramFiles || "C:/Program Files";
  const pf86 = process.env["ProgramFiles(x86)"] || "C:/Program Files (x86)";
  const local = process.env.LOCALAPPDATA || "";
  const candidates = [
    path.join(pf, "Google/Chrome/Application/chrome.exe"),
    path.join(pf86, "Google/Chrome/Application/chrome.exe"),
    path.join(local, "Google/Chrome/Application/chrome.exe"),
    path.join(pf, "Microsoft/Edge/Application/msedge.exe"),
    path.join(pf86, "Microsoft/Edge/Application/msedge.exe"),
  ];
  for (const c of candidates) if (fs.existsSync(c)) return c;
  fail("找不到 Chrome/Edge 可执行文件；请设置 DSH_CHROME_PATH");
}

async function main() {
  const [packageDir, outDir] = process.argv.slice(2);
  if (!packageDir || !outDir) fail("usage: capture <package-dir> <out-dir>");
  const htmlPath = path.join(packageDir, "index.html");
  const htmlText = fs.readFileSync(htmlPath, "utf8");
  const width = Number((htmlText.match(/data-width="(\d+)"/) || [])[1] || 0);
  const height = Number((htmlText.match(/data-height="(\d+)"/) || [])[1] || 0);
  if (!width || !height) fail("index.html 缺 data-width/data-height");
  fs.mkdirSync(outDir, { recursive: true });
  const puppeteer = loadPuppeteer();
  const browser = await puppeteer.launch({
    executablePath: chromePath(),
    headless: true,
    args: ["--no-sandbox", "--disable-gpu", "--allow-file-access-from-files",
           "--font-render-hinting=none"],
  });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width, height, deviceScaleFactor: 1 });
    await page.setRequestInterception(true);
    page.on("request", (req) => {
      // 只拿 DOM/CSS/字体；底片视频由 FFmpeg 自己读，不在 Chrome 里解码/截图。
      if (/footage\.mp4(?:\?|$)/.test(req.url())) req.abort();
      else req.continue();
    });
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: "load", timeout: 60000 });
    await page.evaluate(async () => { await document.fonts.ready; });
    const base = `
      html, body { background: transparent !important; }
      #stage-ground, #footage, #footage-audio,
      #captions-container, #caption-scrim { display: none !important; }
      #topic-lockup, #speaker-credentials {
        opacity: 1 !important; visibility: visible !important;
        transform: none !important;
      }
      * { animation: none !important; transition: none !important; }
    `;
    const variants = [
      ["all", ""],
      // 用 visibility 隐藏，不能用 display:none：landscape 的话题锁和身份栏在
      // 同一 flow column 里，display:none 会把下面的身份栏挪到上方，overlay
      // 坐标就会压字（2026-12-29 实测踩到）。
      ["topic", "#speaker-credentials { visibility: hidden !important; }"],
      ["credentials", "#topic-lockup { visibility: hidden !important; }"],
    ];
    const written = [];
    for (const [name, extra] of variants) {
      await page.evaluate((css) => {
        let s = document.getElementById("__hybrid_capture_css");
        if (!s) {
          s = document.createElement("style");
          s.id = "__hybrid_capture_css";
          document.head.appendChild(s);
        }
        s.textContent = css;
      }, base + extra);
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      });
      const out = path.join(outDir, `overlay_${name}.png`);
      await page.screenshot({ path: out, type: "png", omitBackground: true });
      written.push(out);
    }
    const loadedFonts = await page.evaluate(() =>
      Array.from(document.fonts).filter(f => f.status === "loaded").map(f => f.family));
    console.log(JSON.stringify({ width, height, files: written, fonts: loadedFonts }));
  } finally {
    await browser.close();
  }
}

main().catch(e => { console.error(e && e.stack || e); process.exit(1); });
