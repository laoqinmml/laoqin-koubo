#!/usr/bin/env node
/**
 * 发布前自查（第一道门）——把 references/config.md「交付前全量核对」变成可执行检查。
 *
 * 用法:
 *   node precheck.cjs <项目目录> [<项目目录> ...]
 *   node precheck.cjs --root "E:\自动剪辑" --match "0918_小号1*"
 *   node precheck.cjs <项目目录> --lint        # 额外跑 hyperframes lint（慢）
 *
 * 退出码: 0 = 全绿（可以进入第二道门 yxer validate / dry-run）；1 = 有 FAIL。
 *
 * 覆盖：画面与包装 / 文案 / 成片与文件 三类；发布类只做前置提醒，
 * 真正的机器校验仍在蚁小二侧：同一份 payload + 同一套通道参数
 * `yxer validate` → `yxer publish --dry-run` → 正式 `yxer publish`。
 */
const fs = require('fs');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');

const args = process.argv.slice(2);
const wantLint = args.includes('--lint');
const rootIdx = args.indexOf('--root');
const matchIdx = args.indexOf('--match');
const root = rootIdx >= 0 ? args[rootIdx + 1] : null;
const match = matchIdx >= 0 ? args[matchIdx + 1] : null;
let projects = args.filter((a, i) => !a.startsWith('--') && args[i - 1] !== '--root' && args[i - 1] !== '--match');

if (root) {
  const re = new RegExp('^' + String(match || '*').replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*') + '$');
  projects = fs.readdirSync(root, { withFileTypes: true })
    .filter((e) => e.isDirectory() && re.test(e.name))
    .map((e) => path.join(root, e.name));
}
if (!projects.length) {
  console.error('用法: node precheck.cjs <项目目录> [...] | --root <批目录> --match <通配>');
  process.exit(2);
}

const FORBIDDEN = ['WhatsApp', 'whatsapp', 'Facebook', 'facebook', 'Instagram', 'instagram', 'YouTube', 'youtube', 'Google', 'google', '谷歌', '翻墙', '必火', '稳赚', '百分百'];
const rows = [];
const add = (scope, item, ok, detail, level = 'FAIL') => rows.push({ scope, item, ok: !!ok, detail: String(detail), level });
const warn = (scope, item, ok, detail) => add(scope, item, ok, detail, 'WARN');

const ffprobe = (a) => execFileSync('ffprobe', a, { encoding: 'utf8', maxBuffer: 1 << 28 }).trim();
/**
 * 同时拿 stdout + stderr：ffmpeg 的 loudnorm JSON 写在 stderr 上，而
 * execFileSync 只回 stdout，所以这里必须用 spawnSync。
 * raw=true 时回 Buffer（用于 -f rawvideo 取像素）。
 */
const run = (cmd, a, raw = false) => {
  const r = spawnSync(cmd, a, { maxBuffer: 1 << 28, encoding: raw ? null : 'utf8' });
  if (raw) return r.stdout || Buffer.alloc(0);
  return String(r.stdout || '') + String(r.stderr || '');
};

/**
 * 判断某个像素是不是「标题墨迹」。
 * 2026-10-10 修正：旧版只看灰度 ≥215 —— **黄色高亮那半句的亮度约 199，被漏掉**，
 * 导致 3:4「两行等宽」和横屏「标题占宽 82%~92%」把正常封面判 FAIL
 * （实测 1010 批 16 条误报；肉眼看两行是等宽的，只因后半句是黄的）。
 * 现在按 RGB 判：纯白标题 **或** 模板里的黄/橙高亮色都算墨迹。
 */
function isInkPixel(r, g, b) {
  const white = r >= 205 && g >= 205 && b >= 205;
  const emphasis = r >= 190 && g >= 140 && b <= 110;
  return white || emphasis;
}

function shot(raw, w, y) {
  const xs = [];
  for (let x = 0; x < w; x += 1) {
    const i = (y * w + x) * 3;
    if (isInkPixel(raw[i], raw[i + 1], raw[i + 2])) xs.push(x);
  }
  return xs.length ? [xs[0], xs[xs.length - 1]] : null;
}

function portraitGeometry(png) {
  const W = 1080, H = 1440;
  const raw = run('ffmpeg', ['-v', 'error', '-i', png, '-vf', 'format=rgb24', '-f', 'rawvideo', '-'], true);
  if (raw.length < W * H * 3) return null;
  const bands = [];
  let cur = null;
  for (let y = 0; y < H; y += 1) {
    const ext = shot(raw, W, y);
    if (ext) cur = cur ? [cur[0], y, Math.min(cur[2], ext[0]), Math.max(cur[3], ext[1])] : [y, y, ext[0], ext[1]];
    else if (cur) { bands.push(cur); cur = null; }
  }
  if (cur) bands.push(cur);
  if (!bands.length) return null;
  const widths = bands.map((b) => b[3] - b[2] + 1);
  const top = bands[0][0], bottom = bands[bands.length - 1][1];
  return { lines: bands.length, widths, pct: widths.map((x) => (x / W) * 100), center: (top + bottom) / 2, frameCenter: H / 2 };
}

/** 横屏封面：整幅亮字的外接框（整体跨度要保持 ≤70% 画面宽）。 */
function landscapeGeometry(png) {
  const W = 1440, H = 1080;
  const raw = run('ffmpeg', ['-v', 'error', '-i', png, '-vf', 'format=rgb24', '-f', 'rawvideo', '-'], true);
  if (raw.length < W * H * 3) return null;
  let x0 = W, x1 = -1, y0 = H, y1 = -1;
  for (let y = 0; y < H; y += 1) {
    for (let x = 0; x < W; x += 1) {
      const i = (y * W + x) * 3;
      if (isInkPixel(raw[i], raw[i + 1], raw[i + 2])) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
      }
    }
  }
  if (x1 < 0) return null;
  return { x0, x1, y0, y1, pct: ((x1 - x0 + 1) / W) * 100, center: (y0 + y1) / 2, frameCenter: H / 2 };
}

function checkProject(project) {
  const scope = path.basename(project);
  const deliv = path.join(project, '交付文件');
  const work = path.join(project, '工作文件');
  const choicesPath = path.join(work, 'input_choices.json');

  // ★ 2026-09-30 用户规则：「一旦成功发布后，删除 工作文件 整个文件夹」。
  // 这里当**防回归门**用：processed.json 里这条已标 published → 工作文件必须已经不在了。
  // 反过来，已发布且工作文件已删是**正常终态**，不能再把「缺 input_choices.json」当 FAIL。
  let pub = null;
  try {
    const procPath = 'C:\\Users\\NBAMA\\Documents\\自动剪辑\\processed.json';
    if (fs.existsSync(procPath)) {
      const proc = JSON.parse(fs.readFileSync(procPath, 'utf8').replace(/^\uFEFF/, ''));
      const key = Object.keys(proc.videos || {}).find(
        (k) => path.resolve(String((proc.videos[k] || {}).project || '\\'))
          .toLowerCase() === path.resolve(project).toLowerCase());
      if (key) pub = proc.videos[key];
    }
  } catch (e) { /* processed.json 读不到就不做这一门 */ }
  const isPublished = pub && String(pub.status || '').startsWith('published');
  const hasWork = fs.existsSync(work);
  if (isPublished) {
    add(scope, '已发布 → 工作文件整个文件夹已删（2026-09-30 用户规则）', !hasWork,
      hasWork ? `processed.json 状态 ${pub.status}，但 工作文件/ 还在 —— 必须整个删掉`
              : `processed.json 状态 ${pub.status}，工作文件已删`);
  }
  if (!hasWork && isPublished) return;      // 已清理的终态：工作文件相关的检查项不再适用

  if (!fs.existsSync(choicesPath)) { add(scope, 'input_choices.json 存在', false, choicesPath); return; }
  const ch = JSON.parse(fs.readFileSync(choicesPath, 'utf8'));
  // stem 解析（2026-09-18 加固）：优先用交付物料，其次用成片/SRT 文件名，
  // 最后从项目目录名推断。旧版只认 `交付文件\*_发布物料.md`，导致剪辑阶段
  // （发布物料还没写）stem 为空、成片/SRT/封面三项被静默误报为「缺失」。
  const listDir = (d, suffix) => {
    try { return (fs.readdirSync(d).find((f) => f.endsWith(suffix)) || '').replace(suffix, ''); } catch (e) { return ''; }
  };
  const stem =
    listDir(deliv, '_发布物料.md') ||
    listDir(work, '_口播优化版.mp4') ||
    listDir(path.join(work, '复核转写'), '_口播优化版.srt') ||
    path.basename(project).replace(/^\d{4}_[^_]+_/, '').replace(/_KBcut.*$/, '');
  // 2026-09-18 修复：大号（9:16）交付名是 `{stem}_9-16_包装版.mp4`，旧版只认
  // `_16-9_包装版.mp4`，导致 9:16 项目永远报「成片存在 / 交付文件 6 件齐全」FAIL。
  const pickFinal = () => {
    const a = `${stem}_9-16_包装版.mp4`;
    const b = `${stem}_16-9_包装版.mp4`;
    if (fs.existsSync(path.join(deliv, a))) return a;
    if (fs.existsSync(path.join(deliv, b))) return b;
    return ch.width > ch.height ? b : a;
  };
  const finalName = pickFinal();
  const final = path.join(deliv, finalName);
  const srtPath = path.join(work, '复核转写', `${stem}_口播优化版.srt`);
  const materialPath = path.join(deliv, `${stem}_发布物料.md`);
  const landscape = ch.width > ch.height;
  const capBudget = landscape ? 24 : 13;

  // ---- 一、画面与包装 ----
  add(scope, '成片存在', fs.existsSync(final), stem ? path.basename(final) : '未找到 *_发布物料.md');
  if (fs.existsSync(final)) {
    const wh = ffprobe(['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', final]).replace(/[,\r\n]+$/, '');
    add(scope, `成片画幅 ${ch.width}x${ch.height}`, wh === `${ch.width},${ch.height}`, wh);
    const streams = ffprobe(['-v', 'error', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', final]).split(/\r?\n/).map((s) => s.replace(/[+,]/g, '').trim()).filter(Boolean);
    add(scope, '成片含 video + audio', streams.includes('video') && streams.includes('audio'), streams.join('+'));
    // 2026-10-10 用户定档：交付成片 **4 Mbps**（原 8M，用户看样片后改）。
    // 目的有二：① 发布端 25 个任务的数据量减半（41 分钟 → ~22 分钟）；
    // ② 防止改参数时悄悄退回 8M（当年 8M 就是默认值）。
    // 判据用「总码率含音频」，4 Mbps 视频 + 192k 音频 ≈ 4.2 Mbps，所以上限放到 4.6。
    try {
      // 注意：ffprobe 的 csv 输出**不保证按请求字段的顺序**（实测 `format=bit_rate,duration,size`
      // 返回的是 duration,size,bit_rate），所以不能按下标硬取 —— 只认 duration/size 自己算总码率。
      const fmt = ffprobe(['-v', 'error', '-show_entries', 'format=duration,size', '-of', 'csv=p=0', final]).split(',');
      const durS = parseFloat(fmt[0]) || 0;
      const sizeB = parseFloat(fmt[1]) || 0;
      const mbps = durS > 0 && sizeB > 0 ? (sizeB * 8) / durS / 1e6 : 0;
      add(scope, '成片码率 ≈ 4 Mbps（2026-10-10 定档）', mbps > 0 && mbps <= 4.6,
        `${mbps.toFixed(2)} Mbps（上限 4.6，含 192k 音频；超了说明用了旧的 8M 档）`);
    } catch (e) {
      add(scope, '成片码率 ≈ 4 Mbps（2026-10-10 定档）', false, `ffprobe 失败：${String(e.message).slice(0, 80)}`);
    }
    let ln = '';
    try { ln = run('ffmpeg', ['-hide_banner', '-nostats', '-i', final, '-af', 'loudnorm=I=-23:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-']); } catch (e) { ln = String((e.stderr && e.stderr.toString()) || e.stdout || e.message); }
    const m = ln.match(/\{[^{}]*"input_i"[^{}]*\}/s);
    if (m) {
      const i = parseFloat(JSON.parse(m[0]).input_i);
      add(scope, '成片响度 ≈ −23 LUFS', Math.abs(i + 23) <= 1.5, `${i} LUFS`);
    } else add(scope, '成片响度 ≈ −23 LUFS', false, 'loudnorm 解析失败');
  }

  const lo = ch.layout_overrides || {};
  // 2026-09-18 用户反馈：横屏左上角话题锁 + IP 介绍太大、有的挡脸 → 整体缩 25%；
  // 再追加「太长要换行」：话题锁最宽收到 32cqw，模板里按语义段换行（span 保持 nowrap，
  // 不切半句），所以每个语义段本身必须放得下：线 1 ≤10 字（3.15cqw×10=31.5）、线 2 ≤15 字。
  // 现口径：话题锁 --title-size 2.1cqw（首行由 CSS ×1.5 = 3.15cqw）、最宽 32cqw、
  // 字幕 2.8cqw、介绍名 1.75cqw、介绍详情 1.35cqw、介绍间距 1.4cqh。竖屏不显示话题锁，不受影响。
  if (landscape) add(scope, '横屏字号覆盖（话题锁 2.1/32cqw、字幕 2.8、介绍 1.75+1.35cqw）',
    lo['--title-size'] === '2.1cqw' && lo['--caption-size'] === '2.8cqw'
    && lo['--speaker-name-size'] === '1.75cqw' && lo['--speaker-detail-size'] === '1.35cqw'
    && lo['--title-max-width'] === '32cqw',
    JSON.stringify(lo));
  {
    const pc = ch.package_content || {};
    const spans = (v, lim, label) => (v || []).map((x) => (x && x.text) || '')
      .filter((t) => t.length > lim).map((t) => `${label}「${t}」${t.length}字`);
    const over = [...spans(pc.topic_line_1, 10, '线1'), ...spans(pc.topic_line_2, 15, '线2')];
    add(scope, '话题锁每个语义段放得下（线1 ≤10 字 / 线2 ≤15 字）', over.length === 0,
      over.length ? over.join(' ') : '超长会在语义段之间换行，不会顶到人脸');
    // 2026-09-23 用户要求：「横屏的标题，不要加分隔符」——片内左上角话题锁的语义段里
    // 不许出现 · • ‧ ・ | 这类分隔符（旧写法一直是「口语太好 · 老外反而怕」）。
    // 只管片内话题锁；封面标题的两段并排空隙是 2026-09-21 定版口径，用户确认过没问题。
    const SEP = /[·•‧・|｜]/;
    const sep = [...(pc.topic_line_1 || []), ...(pc.topic_line_2 || [])]
      .map((x) => (x && x.text) || '').filter((t) => SEP.test(t));
    add(scope, '话题锁不带分隔符（2026-09-23 用户要求）', sep.length === 0,
      sep.length ? sep.join(' ') : '两段直接相接，靠 weight 区分层级');
  }
  add(scope, '关闭关键词高亮 ["__none__"]', JSON.stringify((ch.package_content || {}).caption_emphasis) === '["__none__"]', JSON.stringify((ch.package_content || {}).caption_emphasis));

  // 随片示意图：只有 motion_graphics=auto 才要求窗口；窗口由 make-motion 写回。
  if ((ch.motion_graphics || 'none') === 'auto') {
    const wins = Array.isArray(ch.diagram_windows) ? ch.diagram_windows : [];
    add(scope, '随片示意图窗口已写回（motion_graphics=auto）', wins.length > 0,
      wins.length ? wins.map((w) => `${w.start}-${w.end}`).join(' / ') : '缺 diagram_windows，先跑 --stage motion');
  }

  // 2026-10-26：动效版 / 静态版必须与模板对得上，防止 init 写了 motion 却发静态模板。
  {
    const mode = ch.packaging_mode || 'static';
    const tpl = path.basename(ch.template_source || '');
    add(scope, '包装版本与模板一致（motion ↔ template-motion.html）',
      (mode === 'motion') === (tpl === 'template-motion.html'),
      `${mode} / ${tpl || '模板缺失'}`);
    const reportPath = path.join(work, 'hyperframes', 'package', 'build-report.json');
    if (mode === 'motion' && fs.existsSync(reportPath)) {
      let rp = {};
      try { rp = JSON.parse(fs.readFileSync(reportPath, 'utf8')); } catch (e) { rp = {}; }
      add(scope, '动效版成片包记录 packaging_mode=motion',
        rp.packaging_mode === 'motion', rp.packaging_mode || '未记录');
    }
  }

  // 2026-09-21 用户规范（最高优先）：字幕一律「白色填充 + 半透明投影」，禁止任何黑色描边。
  // 只看**生效的 CSS**：先剥掉 HTML 注释与内嵌的 frame.md 文档块，
  // 否则 frame.md 里描述规范的示例文本（含 "-webkit-text-stroke: ..." 字样）会误报。
  {
    // frame.md 是对外规范文档（会引用历史条款，含 `-webkit-text-stroke` 字样），
    // 因此**只检查真正参与渲染的两个文件**：样式模板与其渲染副本；
    // frame.md 只查「是否还留着 caption-stroke-width 参数」。
    const renderFiles = [
      path.join(work, 'template.html'),
      path.join(work, 'hyperframes', 'package', 'index.html'),
    ].filter((f) => fs.existsSync(f));
    const frameFile = path.join(work, 'frame.md');
    const strip = (t) => t
      .replace(/<!--[\s\S]*?-->/g, '')                 // HTML 注释
      .replace(/\/\*[\s\S]*?\*\//g, '')                // JS/CSS 块注释
      .replace(/```[\s\S]*?```/g, '')                  // markdown 代码块
      .replace(/`[^`\n]*`/g, '');                      // 行内代码
    const hits = [];
    for (const f of renderFiles) {
      const t = strip(fs.readFileSync(f, 'utf8'));
      const strokeRe = /-webkit-text-stroke\s*:\s*([^;{}\n]*)/g;
      let m;
      while ((m = strokeRe.exec(t)) !== null) {
        const v = m[1].trim();
        if (v && !/^0(\s|$|[;}])/.test(v)) hits.push(`${path.basename(f)}: text-stroke(${v.slice(0, 18)})`);
      }
      if (/paint-order\s*:\s*stroke/.test(t)) hits.push(`${path.basename(f)}: paint-order stroke`);
    }
    if (fs.existsSync(frameFile) && /caption-stroke-width\s*:\s*"?\s*[1-9]/.test(
      fs.readFileSync(frameFile, 'utf8').replace(/```[\s\S]*?```/g, '').replace(/`[^`\n]*`/g, ''))) {
      hits.push('frame.md: caption-stroke-width');
    }
    add(scope, '字幕无黑色描边（只用半透明投影）', hits.length === 0,
      hits.length ? hits.join(' / ') : '白色填充 + text-shadow 投影，无描边');
  }

  if (fs.existsSync(srtPath)) {
    const lines = fs.readFileSync(srtPath, 'utf8').split(/\r?\n/).filter((l) => l.trim() && !/^\d+$/.test(l.trim()) && !l.includes(' --> '));
    const maxLen = Math.max(...lines.map((l) => l.length));
    // 2026-09-21：拉丁/英文缩写是不可切分的整体（ComputerUse=11、Codex、AccessToken…）。
    // 当某行超限的唯一原因是「放不下一个 ≥5 字符的拉丁词」时，允许到 cap+2；
    // 纯中文行一律按 cap 硬判。
    const longLatin = lines.filter((l) => /[A-Za-z]{5,}/.test(l));
    const overByLatin = longLatin.filter((l) => l.length > capBudget && l.length <= capBudget + 2);
    const hardOver = lines.filter((l) => l.length > capBudget
      && !(overByLatin.includes(l)));
    add(scope, `字幕每行 ≤ ${capBudget} 字（含拉丁词不可切时 ≤${capBudget + 2}）`,
      hardOver.length === 0,
      `最长 ${maxLen} 字 / ${lines.length} 段`
      + (overByLatin.length ? `；其中 ${overByLatin.length} 段因英文整词不可切为 ${capBudget + 2} 字` : ''));

    // 2026-09-21 事故门（字幕与声音对不上）：SRT 时间轴必须是「成片时间轴」。
    // 判据：末条结束时间应≈成片时长（差 >1.5s = 用了源素材时间轴，字幕会提前）。
    //
    // 2026-10-16 修 bug：旧正则 `/(\d\d):(\d\d):(\d\d),(\d\d\d)\s*-->/g` 捕获的是
    // **每块的开始时间**（`开始 --> 结束`），却在后面当「末条结束时间」用
    // `Math.max(...stamps)` —— 于是永远少算最后一块的时长。
    // 1016 企业号 MVI_4458 就因此误报「SRT 末条 219.50s / 成片 225.67s（差 6.17s）」，
    // 真实末条结束是 223.30s，只差 2.37s（完全正常）。
    // 现在改成捕获 `--> 结束` 那一侧的时间戳。
    const stamps = [...fs.readFileSync(srtPath, 'utf8')
      .matchAll(/-->\s*(\d\d):(\d\d):(\d\d),(\d\d\d)/g)]
      .map((m) => Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]) + Number(m[4]) / 1000);
    const srtEnd = stamps.length ? Math.max(...stamps) : -1;
    const finalDur = (() => {
      const p = path.join(deliv, finalName);
      if (!fs.existsSync(p)) return -1;
      const o = ffprobe(['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p]);
      return parseFloat(o) || -1;
    })();
    if (srtEnd > 0 && finalDur > 0) {
      const diff = Math.abs(finalDur - srtEnd);
      // 2026-09-21 修订：本门降级为「粗筛」，不能按「末条 ≈ 片长」严格判。
      // 成片尾部常见无语音的静音或已删语气词，字幕自然早于片尾结束（实测差 2.6~3.3s 属正常）。
      // 真正的字声一致校验放在**渲染后自查**：对成片重新转写，再比 SRT 与真实发音的偏置
      // （`_0921_postcheck.py`，通过标准 |偏差| 中位 ≤0.5s）。
      // 这里只拦「整条时间轴跑偏」量级的问题。
      add(scope, '字幕与成片同尺度（粗筛 ≤6s，精测见渲染后自查）', diff <= 6.0,
        `SRT 末条 ${srtEnd.toFixed(2)}s / 成片 ${finalDur.toFixed(2)}s（差 ${diff.toFixed(2)}s）`);
    } else {
      warn(scope, '字幕时间轴可校验', false, 'SRT 或成片缺失');
    }
  } else add(scope, '成片 SRT 存在', false, srtPath);

  // 回归门（2026-09-18）：edit_plan.json 里手写的 drop_ranges 是「成片输出时间轴」坐标，
  // 写错坐标会在成片里删掉好内容（MVI_4418 因此白丢 8.2 秒）。出现即 WARN，须用
  // scripts/check_cut_integrity.py 做字级核对确认。
  const planFileForDrops = path.join(work, 'edit_plan.json');
  if (fs.existsSync(planFileForDrops)) {
    try {
      const pl = JSON.parse(fs.readFileSync(planFileForDrops, 'utf8').replace(/^\uFEFF/, ''));
      const dr = pl.drop_ranges || [];
      if (dr.length) {
        warn(scope, 'edit_plan 无手写 drop_ranges（或用字级核对确认过）', false,
          `${dr.length} 个：${JSON.stringify(dr)}（render_recut 按成片时间轴处理，务必跑 check_cut_integrity.py）`);
      } else {
        add(scope, 'edit_plan 无手写 drop_ranges', true, '删除全部由 --drop 体现在 segments 空档');
      }
    } catch (e) { warn(scope, 'edit_plan 可读', false, String(e.message)); }
  }

  // 回归门（**2026-10-13 用户改口径**：原话「不要金句提前。以后都不要。」）：
  // **所有账号**（含小号）都必须保留拍摄原始开头 —— edit_plan 第一条 segment 的
  // note 里**不能**出现「前置金句」。
  // 旧门（2026-09-30「小号都要金句提前」）已作废；`_hook_override.json` 那套
  // 「一源多版时企业号可授权提前」的例外也一并作废。
  const isXiao = /小号/.test(scope);
  if (fs.existsSync(planFileForDrops)) {
    try {
      const pl = JSON.parse(fs.readFileSync(planFileForDrops, 'utf8').replace(/^\uFEFF/, ''));
      const seg0 = (pl.segments || [])[0] || {};
      const hooked = String(seg0.note || '').includes('前置金句');
      add(scope, '一律保留原始开头顺序（2026-10-13 取消金句提前）', !hooked,
        hooked ? `第一条 segment note=「${seg0.note || ''}」→ 出现了前置金句，违反现行规则`
               : `第一条 segment note=「${seg0.note || ''}」start=${seg0.start}，按原顺序`);
      // 顺带留档：如果还有历史遗留的授权文件，提示一下（不再放行）
      if (fs.existsSync(path.join(work, '_hook_override.json'))) {
        warn(scope, '_hook_override.json 已作废', false,
          '2026-10-13 起不再允许金句提前，该文件无效，可删除');
      }
    } catch (e) { warn(scope, '金句门 可读 edit_plan', false, String(e.message)); }
  } else if (isXiao) {
    warn(scope, '金句门（工作文件已清理）', false,
      'edit_plan.json 已随工作文件删除，无法回查；如需复核请在有工作文件时跑');
  }

  // 回归门（2026-10-09 实拍发现）：**金句接缝处的字幕必须换行**。
  // 金句被搬到片头后，金句尾与正文头之间没有停顿（gap≈0.1s，低于断行阈值 0.55s），
  // 断行器会把两句话粘成一行（实测「…沟通效率是非常低的做外贸啊」）。
  // 做法：接缝秒 = 片头那几个「前置金句」段的时长之和；再取金句的最后 4 个词做尾巴，
  // 要求 SRT 里**含这段尾巴的那一行以它结尾**（粘贴成一句时尾巴会落在行中间）。
  if (fs.existsSync(planFileForDrops)) {
    try {
      const pl = JSON.parse(fs.readFileSync(planFileForDrops, 'utf8').replace(/^\uFEFF/, ''));
      let seam = 0;
      for (const s of (pl.segments || [])) {
        if (!String(s.note || '').startsWith('前置金句')) break;
        seam += Math.max(0, Number(s.end) - Number(s.start));
      }
      const wfFile = path.join(work, '_wordfix', 'fix.words.tsv');
      const srtFile = (fs.existsSync(path.join(work, '复核转写'))
        ? fs.readdirSync(path.join(work, '复核转写')).find((f) => f.endsWith('.srt')) : null);
      if (seam === 0) {
        // 大号等「保留原始开头」的条目没有前置金句，跳过本门（明确记录，不静默）
        add(scope, '金句接缝处字幕换行（2026-10-09）', true, '本条没有前置金句，跳过');
      } else if (fs.existsSync(wfFile) && srtFile) {
        const wrows = fs.readFileSync(wfFile, 'utf8').replace(/^\uFEFF/, '')
          .split('\n').slice(1).map((l) => l.split('\t'))
          .filter((c) => c.length >= 4 && !Number.isNaN(Number(c[0])))
          .map((c) => ({ s: Number(c[0]), t: c[3] }));
        const srtTxt = fs.readFileSync(path.join(work, '复核转写', srtFile), 'utf8');
        const lineTxts = srtTxt.split(/\r?\n/)
          .filter((l) => l.trim() && !/^\d+$/.test(l.trim()) && !l.includes('-->'))
          .map((l) => l.replace(/[^\u4e00-\u9fa5A-Za-z0-9]/g, ''))
          .filter(Boolean);
        // 2026-10-12 重写这个门（第三版，前两版都在「猜接缝位置」，会误报）。
        // 事实：`seam` 是 edit_plan 的段长之和，与成片实际接缝有 ±0.7s 漂移；
        // 靠时间戳猜「接缝在第几个词」必然出错（实测报出「昨天这个」「一个问题」
        // 「做外贸01」这些**正文的词**，把完全正确的断行判 FAIL）。
        // 真正要守的规则只有一条：**金句最后一个字必须是一行的行尾**。
        // 所以改成「按字数定位」：
        //   ① 把词表在 seam 处切开（时间戳够用，只用来分词，不再定位行）；
        //   ② 金句部分的字符前缀 = SRT 所有行文本的顺序拼接前缀（同源，长度对齐）；
        //   ③ 找到「前缀正好在行尾结束」的那一行 → 该行必须存在，且它的下一行
        //      必须以正文首字开头。
        const clean = (s) => String(s || '').replace(/[^\u4e00-\u9fa5A-Za-z0-9]/g, '');
        const head = wrows.filter((r) => r.s < seam - 0.05);
        const tail = wrows.filter((r) => r.s >= seam - 0.05);
        let ok = false;
        let detail = '';
        if (!head.length || !tail.length) {
          detail = '金句/正文词表为空，跳过';
          ok = true;
        } else {
          const tailChar = clean(head[head.length - 1].t).slice(-1);
          const headChar = clean(tail[0].t).charAt(0);
          // 只取金句的**尾部**若干字做锚（前缀里可能有 ASR 与原句的少量出入）
          const tailSeq = head.slice(-4).map((r) => clean(r.t)).join('');
          if (!tailChar || !headChar) {
            detail = '金句末字/正文首字解析为空，跳过';
            ok = true;
          } else {
            // 行尾必须以金句末字结束：优先匹配「整段尾序列」正好落在行尾
            let ti = lineTxts.findIndex((l) => l.endsWith(tailSeq));
            if (ti < 0) ti = lineTxts.findIndex((l) => l.endsWith(tailChar));
            // 兜底：词表里最后一个词是**被合并过的长 token**（如
            // 「用DHS DeepSeek Harness」），它自己就跨了字幕行 → 退一步只要求
            // 「含金句尾部最后一小段的那一行」后面紧接着的那一行以正文首字开头。
            if (ti < 0) {
              const seg = tailSeq.slice(-3);
              if (seg) {
                const k = lineTxts.findIndex((l) => l.includes(seg)
                  || (l + (lineTxts[lineTxts.indexOf(l) + 1] || '')).includes(seg));
                if (k >= 0) ti = k;
              }
            }
            if (ti < 0) {
              detail = `找不到以金句结尾独立成行的那一行（字幕前几行：`
                + `${lineTxts.slice(0, 6).join(' | ')}）`;
            } else if (ti + 1 < lineTxts.length && !lineTxts[ti + 1].startsWith(headChar)) {
              detail = `下一行「${lineTxts[ti + 1]}」不是以正文首字「${headChar}」开头`;
            } else {
              detail = `金句末行「…${lineTxts[ti]}」，下一行以「${headChar}」开头（接缝 ${seam.toFixed(2)}s）`;
              ok = true;
            }
          }
        }
        add(scope, '金句接缝处字幕换行（2026-10-09）', seam === 0 ? true : ok,
          seam === 0 ? '本条没有前置金句，跳过' : detail);
      }
    } catch (e) { warn(scope, '金句接缝断行门 可读 edit_plan', false, String(e.message)); }
  }

  // 回归门（2026-09-30 用户要求「后面大号的封面生图指令里面人物的动作可以换一换」）：
  // 大号 3:4 生图封面落下来的提示词必须 ① 没有没替换的 {{占位符}}；
  // ② 【人物动作】那一行用的是「动作库」里的条目（不是随手现写的）。
  const poseFile = path.join(work, '生图提示词.txt');
  if (fs.existsSync(poseFile)) {
    const ptxt = fs.readFileSync(poseFile, 'utf8').replace(/^\uFEFF/, '');
    const leftover = ptxt.match(/\{\{[^}]+\}\}/g) || [];
    add(scope, '生图提示词无未替换占位符', leftover.length === 0,
      leftover.length ? leftover.join(' ') : '全部 {{...}} 都已替换');
    const libPath = path.join(__dirname, '..', 'references', 'cover-prompt-photography.md');
    let poses = [];
    try {
      const lib = fs.readFileSync(libPath, 'utf8');
      const tail = lib.split('## 动作库').pop() || '';   // 取最后一次出现
      poses = (tail.match(/^\s*\d+\.[ \t]*(.+?)[ \t]*\r?$/gm) || [])
        .map((l) => l.replace(/^\s*\d+\.[ \t]*/, '').trim());
    } catch (e) { /* 动作库读不到就只查占位符 */ }
    const m = ptxt.match(/【人物动作】(.+)/);
    if (poses.length && m) {
      const used = poses.find((p) => m[1].startsWith(p));
      add(scope, '3:4 生图人物动作来自动作库', Boolean(used),
        used ? `#${poses.indexOf(used) + 1} ${used.slice(0, 20)}…`
             : `提示词里的动作不在动作库：${m[1].slice(0, 30)}…`);
    }
    // 交付目录里那张 3:4 封面，必须就是生图出来的那张（防「生图成功、交付被模板覆盖」）。
    // 依据 `工作文件/_cover3x4_gen.json`（imagegen_cover 成功时写的：png 名 + 字节数）。
    const genMark = path.join(work, '_cover3x4_gen.json');
    const c34 = path.join(deliv, `${stem}_3-4_封面.png`);
    if (fs.existsSync(genMark) && fs.existsSync(c34)) {
      try {
        const g = JSON.parse(fs.readFileSync(genMark, 'utf8').replace(/^\uFEFF/, ''));
        const diff = Math.abs((g.size || 0) - fs.statSync(c34).size);
        add(scope, '交付的 3:4 封面 = 生图那张（字节数一致）', diff < 4096,
          `生图 ${Math.round((g.size || 0) / 1024)}KB / 交付 ${Math.round(fs.statSync(c34).size / 1024)}KB`
          + `（差 ${diff}B，${g.at || ''}）`);
      } catch (e) { warn(scope, '交付的 3:4 封面 = 生图那张', false, String(e.message)); }
    }
  } else if (String(ch.cover_3x4_mode || '').toLowerCase() === 'imagegen') {
    // ★ 2026-10-12 用户规则（原话：「国内视频转英文出海，声音克隆这套流程 大号的这个视频
    //   封面没有用AI做图」）：**大号 3:4 封面必须是 gpt-image-2 生图**。
    //   旧口径是「没有 生图提示词.txt 就当成 spec 里 cover3x4=template、放行」——
    //   这正是 1012 大号 T6 漏网的原因：生图失败 → 引擎静默回退模板封面 → 一路绿灯发到平台。
    const failed = path.join(work, '_cover3x4_failed.json');
    add(scope, '大号 3:4 封面走 gpt-image-2 生图（2026-10-12 用户规则）', false,
      fs.existsSync(failed)
        ? '生图失败标记存在：' + fs.readFileSync(failed, 'utf8').replace(/\s+/g, ' ').slice(0, 140)
        : 'input_choices.cover_3x4_mode=imagegen，但工作文件里没有 生图提示词.txt'
          + '（生图没跑 / 已回退模板封面）');
  } else {
    add(scope, '大号 3:4 封面走 gpt-image-2 生图（2026-10-12 用户规则）', true,
      '非生图路线（cover3x4=template 或非大号），跳过');
  }

  // 回归门（2026-09-30 用户规则）：**大号不加背景音乐；其他组必须加对应分组的 BGM**。
  // 音量档：2026-09-30 定 −24 dB；**2026-10-13 用户听完 1013 批次说「太大」，改 −28 dB**。
  // 依据 `工作文件/_bgm.json`（stage_bgm 写的），并交叉核对「成品 − 无BGM备份」的残差不为零。
  const BGM_EXPECT_DB = -28;
  const bgmMarker = path.join(work, '_bgm.json');
  const isDahaoAcct = /大号/.test(scope);
  if (fs.existsSync(bgmMarker)) {
    try {
      const b = JSON.parse(fs.readFileSync(bgmMarker, 'utf8').replace(/^\uFEFF/, ''));
      if (isDahaoAcct) {
        add(scope, '大号不加背景音乐（2026-09-30 用户规则）', b.applied !== true,
          b.applied ? '标记显示加了 BGM，大号不该加' : `未加：${b.reason || '大号不加 BGM'}`);
      } else {
        const ok = b.applied === true && Number(b.level_db) === BGM_EXPECT_DB;
        add(scope, `非大号必须加对应分组 BGM ${BGM_EXPECT_DB}dB（2026-10-13 定档）`, ok,
          ok ? `${b.bgm_name} ${b.level_db}dB（成品 ${b.lufs_after} LUFS）`
             : `applied=${b.applied} level=${b.level_db}，应为 true / ${BGM_EXPECT_DB}`);
        const bak = b.no_bgm_backup;
        const fin = path.join(deliv, `${stem}_16-9_包装版.mp4`);
        const fin2 = path.join(deliv, `${stem}_9-16_包装版.mp4`);
        const useFin = fs.existsSync(fin) ? fin : (fs.existsSync(fin2) ? fin2 : null);
        if (ok && bak && fs.existsSync(bak) && useFin) {
          const out = run('ffmpeg', ['-hide_banner', '-nostats', '-i', bak, '-i', useFin,
            '-filter_complex', '[1:a]volume=-1.0[inv];[0:a][inv]amix=inputs=2:normalize=0[d];[d]volumedetect',
            '-f', 'null', '-']);
          const mv = (out.match(/mean_volume:\s*(-?[\d.]+)/) || [])[1];
          add(scope, 'BGM 残差检验（成品 − 无BGM备份）', mv !== undefined && Number(mv) > -60,
            mv === undefined ? '取不到 mean_volume' : `残差 mean_volume = ${mv} dB`);
        }
      }
    } catch (e) { warn(scope, 'BGM 门 可读 _bgm.json', false, String(e.message)); }
  } else if (!isDahaoAcct) {
    add(scope, `非大号必须加对应分组 BGM ${BGM_EXPECT_DB}dB（2026-10-13 定档）`, false,
      '工作文件里没有 _bgm.json —— 先跑 `--stage bgm`（大号不需要加）');
  }

  const c16 = path.join(deliv, `${stem}_4-3_封面.png`);
  const c34 = path.join(deliv, `${stem}_3-4_封面.png`);
  const dim = (p) => (fs.existsSync(p) ? ffprobe(['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', p]).replace(/[,\r\n]+$/, '') : '缺失');
  // 2026-09-21 用户确认：不再产出「与成片同比例」的封面（蚁小二没有对应平台字段，无平台会用它）。
  // 只保留平台真正会用的两版，并按平台对照表校验尺寸：
  //   3:4  → 抖音 / 小红书 / 视频号
  //   16:9 → 大号组 B站 / YouTube（快手 2026-09-30 起改用 3:4）
  add(scope, '封面 3:4 = 1080x1440（抖音/小红书/视频号/快手）', dim(c34) === '1080,1440', dim(c34));
  add(scope, '封面 4:3 = 1440x1080（横屏：大号组B站/YouTube）', dim(c16) === '1440,1080', dim(c16));
  const legacyNativePath = path.join(deliv, `${stem}_9-16_封面.png`);
  add(scope, '无多余的 9-16 封面（无平台使用）', !fs.existsSync(legacyNativePath),
    fs.existsSync(legacyNativePath) ? '存在，应删除' : '仅 3:4 与 4:3');

  // 2026-09-20：新增第二个风格（knowledge-sharing）。封面门从「必须是 founder-interview-dark」
  // 改成「必须是当前 style_id 预设自带的 cover.html」；founder 家族仍强制 dark 版。
  const coverSrc = String(ch.cover_source || '');
  const styleId = String(ch.style_id || '');
  const founderCover = !styleId || styleId === 'founder-interview' || styleId === 'founder-interview-dark';
  if (styleId && styleId !== 'founder-interview' && styleId !== 'founder-interview-dark') {
    add(scope, `封面模板 = ${styleId} 预设自带 cover.html`,
      coverSrc.includes('frame-presets') && coverSrc.includes(styleId) && /cover\.html$/.test(coverSrc),
      path.basename(path.dirname(coverSrc)));
  } else {
    add(scope, '封面模板 = founder-interview-dark', coverSrc.includes('founder-interview-dark'), path.basename(path.dirname(coverSrc)));
  }

  if (fs.existsSync(c34)) {
    // 2026-09-18：3:4 封面有两条路线 —— ①模板版（founder-interview-dark 排字）适用下面三条几何门；
    // ②生图版（gpt-image-2 图生图，大号有单独人像照片时按 config.md 走这条）标题由模型画进画面，
    // 位置/宽度不受 cover.html 控制，那三条模板几何门对它天然不成立（还会把明亮背景误判成亮字）。
    // 因此按 input_choices.cover_3x4_mode 分流：生图只校验尺寸，并提示人工核验标题文字与身份。
    const imagegen = ['imagegen', 'aibase'].includes(String(ch.cover_3x4_mode || '').toLowerCase());
    if (imagegen) {
      add(scope, '3:4 封面走生图/共用底图（几何门跳过，需人工核验标题文字/身份）', true,
        `cover_3x4_mode=${ch.cover_3x4_mode}；` + (() => { const g = portraitGeometry(c34); return g ? `亮带启发式实测 ${g.pct.map((p) => p.toFixed(1) + '%').join('/')}（仅供参考）` : '未识别到亮字'; })());
    } else if (founderCover) {
      const g = portraitGeometry(c34);
      if (!g) add(scope, '3:4 封面标题几何', false, '未识别到亮字');
      else {
        const w = g.pct, spread = Math.max(...g.widths) - Math.min(...g.widths);
        const off = Math.abs(g.center - g.frameCenter);
        // 2026-10-12 重定标：模板按「88cqw ÷ 每行字数」给字号，**墨迹宽随字形变化**
        // （实测 13 张 3:4 封面落 78.2%~83.8%）。用户口径「两行等宽」的真实含义是
        // **两行字数一样**（都是 4/5/6 字，视觉才齐），而墨迹 ±4% 是字形差异、不是缺陷。
        // 所以：主门改成「两行字数相等」，宽度差放到 ≤45px（≈4% 画幅）兜住排版跑飞。
        const titleLines = (Array.isArray(ch.package_content && ch.package_content.cover_title)
          ? ch.package_content.cover_title : []).map((s) => String(s));
        const units = titleLines.map((s) => s.replace(/[^\u4e00-\u9fa5A-Za-z0-9]/g, '').length);
        add(scope, '3:4 两行撑满 ≈80% 宽', w.every((p) => p >= 78 && p <= 84), w.map((p) => p.toFixed(1) + '%').join(' / '));
        add(scope, '3:4 两行宽度一致（差 ≤45px）', spread <= 45, `${spread}px`);
        // 2026-10-12 更正：**「两行等宽」是软口径**，不是 precheck 该拦的硬门。
        // 实测两行各 6–8 字、墨迹差 ≤4% 画面宽（≤45px）时视觉完全一致；
        // 各条标题字数本来就会略有差异（1 个汉字宽度），按硬门判会把正常封面判 FAIL。
        if (units.length === 2 && units[0] !== units[1]) {
          warn(scope, '3:4 两行字数一致（等宽排版口径）', false,
            `${units[0]} 字 / ${units[1]} 字；两行各 6–8 字即可，字数相同更齐`);
        }
        add(scope, '3:4 标题块垂直居中（偏差 ≤15px）', off <= 15, `中心 ${g.center.toFixed(0)} vs ${g.frameCenter}`);
      }
    } else {
      // 2026-09-20：knowledge-sharing 的 3:4 封面是「上贴顶 / 下贴底」两行，
      // 第二行压在中灰 T 恤上，亮字启发式只认得出第一行 → 上面三条 founder 几何门不成立。
      // 该风格改为：硬门只要求「识别到足够醒目的标题墨迹」，三条几何门降级为 WARN 供人工看。
      const g = portraitGeometry(c34);
      const ink = g ? g.pct.filter((p) => p >= 25).length : 0;
      add(scope, '3:4 封面标题墨迹存在（新风格走自定义几何）', ink >= 1,
        g ? `亮带 ${g.pct.map((p) => p.toFixed(1) + '%').join('/')}` : '未识别到亮字');
      if (g) {
        const w = g.pct, spread = Math.max(...g.widths) - Math.min(...g.widths);
        warn(scope, '3:4 两行撑满 ≈80% 宽（该风格上顶下底，仅参考）', w.filter((p) => p >= 25).every((p) => p >= 78 && p <= 82), w.map((p) => p.toFixed(1) + '%').join(' / '));
        warn(scope, '3:4 两行宽度一致（差 ≤15px）', spread <= 15, `${spread}px`);
        warn(scope, '3:4 标题块垂直居中（偏差 ≤15px）', Math.abs(g.center - g.frameCenter) <= 15, `中心 ${g.center.toFixed(0)} vs ${g.frameCenter}`);
      }
    }
  }

  if (fs.existsSync(c16)) {
    const g = landscapeGeometry(c16);
    if (!g) add(scope, '4:3 封面标题几何', false, '未识别到亮字');
    else if (founderCover) {
      // 2026-09-21 用户改版式：横版封面改为**一行两句、中间空开、水平居中**，
      // 整行墨迹天然横跨约 90% 画面宽 —— 旧的「≤70%（两行左右分栏）」门已不适用。
      // 新门：宽度落在 82%~92%（够醒目、又不贴边），且标题块垂直居中。
      // 2026-10-13：用户要求「封面图都要 AI 出」，并且标题要**融合进画面**（由模型连字带光影一起画）。
      // 与 3:4 生图版同一个道理：标题宽度不受模板控制，且**明亮背景 + 合成的白色图标**都会
      // 被亮字启发式当成墨迹（实测把正常封面量成 94.8%、x0=0）——像素几何门对它不成立。
      // 因此 `cover_4x3_mode === 'imagegen'` 时：宽度门与居中门都降级为 WARN（读数留作参考），
      // 硬门改成「生图路线 + 需人工核验标题文字与人物身份」（与 3:4 生图版一模一样的口径）。
      const ig43 = ['imagegen', 'aibase'].includes(String(ch.cover_4x3_mode || '').toLowerCase());
      add(scope, '4:3 标题没有偏小（≥60%）', g.pct >= 60, `${g.pct.toFixed(1)}%`, 'WARN');
      if (ig43) {
        warn(scope, '4:3 单行标题宽度 82%~92% 画面宽（生图版仅参考）',
          g.pct >= 82 && g.pct <= 92, `整体 ${g.pct.toFixed(1)}%（x ${g.x0}..${g.x1}）`);
        add(scope, '4:3 封面走生图/共用底图（几何门跳过，需人工核验标题文字/人物身份）', true,
          `cover_4x3_mode=${ch.cover_4x3_mode}`);
        warn(scope, '4:3 标题块垂直居中（生图版标题落顶部标题带，仅参考）',
          Math.abs(g.center - g.frameCenter) <= 20, `中心 ${g.center.toFixed(0)} vs ${g.frameCenter}`);
      } else {
        add(scope, '4:3 单行标题宽度 82%~92% 画面宽', g.pct >= 82 && g.pct <= 92,
          `整体 ${g.pct.toFixed(1)}%（x ${g.x0}..${g.x1}）`);
        add(scope, '4:3 标题块垂直居中（偏差 ≤20px）', Math.abs(g.center - g.frameCenter) <= 20, `中心 ${g.center.toFixed(0)} vs ${g.frameCenter}`);
      }
    } else {
      // 2026-09-20：knowledge-sharing 的横屏封面是「左半 + 右半」两行，
      // 亮字包围盒天然横跨 ~85% 画面宽、且每行会折成两行 —— 旧三条门（居中块 / ≤70%）对它不成立。
      // 该风格三条全部降级为 WARN，硬门只要求「识别到标题墨迹」。
      warn(scope, '16:9 标题块垂直居中（该风格左右分栏，仅参考）', Math.abs(g.center - g.frameCenter) <= 20, `中心 ${g.center.toFixed(0)} vs ${g.frameCenter}`);
      warn(scope, '16:9 整体宽度 ≤70% 画面宽（该风格为左右分栏，仅参考）', g.pct <= 70, `整体 ${g.pct.toFixed(1)}%（x ${g.x0}..${g.x1}）`);
      warn(scope, '16:9 标题没有偏小（≥60%）', g.pct >= 60, `${g.pct.toFixed(1)}%`);
    }
  }

  const prev = fs.existsSync(path.join(work, '预览截图')) ? fs.readdirSync(path.join(work, '预览截图')).filter((f) => f.startsWith(stem)) : [];
  add(scope, '批次级预览齐（2 封面 + 4 截图）', prev.length >= 6, `${prev.length} 张`);

  // ---- 剪辑计划：气口保留规则（≤1.2s 不许剪，2026-09-18 用户规则）----
  const planPath = path.join(work, 'edit_plan.json');
  if (fs.existsSync(planPath)) {
    const plan = JSON.parse(fs.readFileSync(planPath, 'utf8'));
    const segs = (plan.segments || []).slice().sort((a, b) => a.start - b.start);
    const tdir = path.join(work, 'transcript');
    const wt = fs.existsSync(tdir) ? fs.readdirSync(tdir).filter((f) => f.endsWith('.words.tsv')) : [];
    if (wt.length && segs.length) {
      const words = fs.readFileSync(path.join(tdir, wt[0]), 'utf8').split('\n')
        .map((l) => l.split('\t'))
        .filter((p) => p.length >= 4 && !Number.isNaN(parseFloat(p[0])))
        .map((p) => [parseFloat(p[0]), parseFloat(p[1]), p[3]]);
      if (words.length) {
        const removed = [['片头静音', words[0][0], segs[0].start]];
        for (let i = 0; i < segs.length - 1; i += 1) removed.push(['段间', segs[i].end, segs[i + 1].start]);
        removed.push(['片尾静音', segs[segs.length - 1].end, words[words.length - 1][1]]);
        const info = removed.filter(([, a, b]) => b > a).map(([kind, a, b]) => {
          // 2026-09-21：ASR 逐词时间戳与剪辑计划之间存在 ±0.2s 级的边界漂移，
          // 会把「故意删掉的口误字（呃/啊/呢…）」误判成「被剪短的纯气口」。
          // 判定时给两侧各 0.25s 容差：容差内只要碰到词，就算「删的是字」，不是「剪气口」。
          const TOL = 0.25;
          const spoke = words.filter((w) => w[1] > a - TOL && w[0] < b + TOL);
          return { kind, a, b, dur: b - a, spoke: spoke.length, text: spoke.map((w) => w[2]).join('').slice(0, 20) };
        });
        const pure = info.filter((r) => r.kind === '段间' && r.spoke === 0);
        const tooShort = pure.filter((r) => r.dur <= 1.2);
        add(scope, '纯气口只剪 >1.2s（≤1.2s 必须保留）', tooShort.length === 0,
          tooShort.length ? tooShort.map((r) => `${r.a.toFixed(2)}-${r.b.toFixed(2)}=${r.dur.toFixed(2)}s`).join(', ')
            : `${pure.length} 处纯气口，最短 ${pure.length ? Math.min(...pure.map((r) => r.dur)).toFixed(2) : '-'}s`);
        const cuts = info.filter((r) => r.kind === '段间' && r.spoke > 0);
        const span = segs[segs.length - 1].end - segs[0].start;
        add(scope, '剪辑不碎片化（片段数）', segs.length <= Math.max(6, Math.ceil(span / 15)),
          `${segs.length} 段 / 跨度 ${span.toFixed(0)}s；删掉带语音的重复 ${cuts.length} 处${cuts.length ? '：' + cuts.map((c) => c.text).join(' | ') : ''}`, 'WARN');
      }
    }
  }

  // ---- 二、文案 ----
  // 2026-09-18：发布物料缺失时**不再提前 return**（旧版会连带跳过第 3 节的字体门禁等
  // 必须 PASS 项，造成「剪辑阶段永远只报 4 个 FAIL、其余门禁静默不执行」）。
  const coverTitle = ((ch.package_content || {}).cover_title || []).join('');
  const md = fs.existsSync(materialPath) ? fs.readFileSync(materialPath, 'utf8') : '';
  add(scope, '发布物料存在', !!md, materialPath);
  if (md) {
    const platforms = ['小红书', '抖音', '视频号', '哔哩哔哩', '快手'];
    const present = platforms.filter((p) => md.includes(`## ${p}文案`));
    for (const p of present) {
      const block = md.split(`## ${p}文案`)[1].split(/\n## /)[0];
      const titles = (block.match(/\*\*标题（最终[^*]*）\*\*\n\n?(.+)/) || [])[1];
      const body = (block.match(/\*\*正文（(\d+) 字）\*\*/) || [])[1];
      const tags = (block.match(/\*\*标签（(\d+) 个）\*\*/) || [])[1];
      add(scope, `${p}：只 1 个最终标题`, !!titles && !/^\d\.\s/m.test(block.split('**正文')[0]), titles ? titles.trim().slice(0, 24) : '缺失');
      // 2026-10-15 用户改口径：正文不再强制「含核心关键词」，改成「复述片中原话、
      // 一到两句就够，不用写太长」。所以下限从 100 字放宽到 40 字，上限仍是 160。
      add(scope, `${p}：正文 40–160 字`, body && Number(body) >= 40 && Number(body) <= 160, body ? body + ' 字' : '缺失');
      add(scope, `${p}：10 个标签`, tags === '10' || (block.match(/#[^\s#]+/g) || []).length === 10, tags ? tags + ' 个' : '缺失');
      // 2026-10-28 用户：「检测一下短标题，是不是有些太短了，少于6个字」→ 视频号的短标题
      // 是独立字段（`short_title`，只有 sph 用），太短在视频号那边展示会显得空，卡 ≥6 字（≤16）。
      if (p === '视频号') {
        // 物料里的写法是 `**短标题（6 字）** 不是救命稻草`，要取**粗体标记后面**那句
        const st = (block.match(/\*\*短标题(?:（[^）]*）)?\*\*\s*(.+)/) || [])[1];
        const stLen = st ? st.trim().length : 0;
        add(scope, '视频号：短标题 6–16 字', stLen >= 6 && stLen <= 16,
          st ? `${st.trim()}（${stLen} 字）` : '缺失');
      }
    }
    add(scope, '至少一个平台文案块', present.length > 0, present.join('/'));

    const bodyOnly = md.split('## 红线自查')[0];
    const hit = FORBIDDEN.filter((w) => bodyOnly.includes(w));
    add(scope, '标题/正文/标签无违禁原词', hit.length === 0, hit.length ? hit.join(',') : '无');

    const rec = md.match(/## 推荐标题（最终[^\n]*\n\n\*\*(.+?)\*\*/);
    add(scope, '推荐标题只有 1 个', !!rec && !/^\d\./m.test(rec[1]), rec ? rec[1].slice(0, 30) : '缺失');

    add(scope, '无 make-publish 机械草稿残留', !md.includes('本段为 SRT 提炼草稿') && !md.includes('标题 / 简介 / tag 为草稿'), md.includes('本段为 SRT 提炼草稿') ? '仍有视频简介草稿' : '无');
    add(scope, '不交付 发布文案.md', !fs.existsSync(path.join(deliv, `${stem}_发布文案.md`)), '');
    add(scope, '封面标题与 input_choices 一致', !!coverTitle && md.includes(coverTitle), coverTitle);
  }

  // ---- 三、成片与文件 ----
  const need = [finalName, `${stem}_4-3_封面.png`, `${stem}_3-4_封面.png`, `${stem}_发布物料.md`, `${stem}_发布物料.json`, `${stem}_dbs-文稿底稿.md`];
  const missing = need.filter((f) => !fs.existsSync(path.join(deliv, f)));
  add(scope, '交付文件 6 件齐全', missing.length === 0, missing.length ? '缺 ' + missing.join(',') : `6 件`);

  const renamed = /^\d{4}_[^_]+_.+_KBcut_.+/.test(path.basename(project));
  add(scope, '项目目录已改名（含封面标题）', renamed && coverTitle && path.basename(project).includes(coverTitle), path.basename(project));

  // 交付文件里出现的项目路径必须是「当前这个项目」，出现别的 _KBcut 项目名就是没同步旧路径
  const otherProjectPaths = [...md.matchAll(/[A-Z]:\\[^\s`）)]*?_KBcut[^\s`）)]*/g)]
    .map((m) => m[0])
    .filter((p) => !p.startsWith(project));
  add(scope, '交付文件内无旧项目名', otherProjectPaths.length === 0, otherProjectPaths.length ? otherProjectPaths[0] : '路径均指向本项目');

  // Windows 上 Junction 的 Dirent.isDirectory() 为 false，必须用 statSync 跟进链接。
  const fontDirs = [];
  (function walk(d) {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      let isDir = e.isDirectory();
      if (!isDir && e.isSymbolicLink()) {
        try { isDir = fs.statSync(p).isDirectory(); } catch { isDir = false; }
      }
      if (!isDir) continue;
      if (e.name === 'fonts') { fontDirs.push(p); continue; }
      if (e.name === 'node_modules' || e.name === 'snapshots') continue;
      if (!e.isSymbolicLink()) walk(p);
    }
  })(work);
  const realFonts = fontDirs.filter((p) => !fs.lstatSync(p).isSymbolicLink());
  const rootFonts = fontDirs.filter((p) => path.dirname(p) === work);
  add(scope, '无实体字体副本（生成目录里的 fonts 必须是 Junction）', realFonts.length === 0,
    `${fontDirs.length} 个 fonts 目录，实体 ${realFonts.length} 个` + (realFonts.length ? `：${realFonts.map((p) => path.relative(work, p)).join(', ')}` : ''));
  add(scope, '工作文件下不生成 fonts 目录', rootFonts.length === 0,
    rootFonts.length ? '工作文件\\fonts 又出现了' : '仅生成目录内各一个 Junction');

  const leftovers = [];
  (function walk2(d) {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) { if (e.name !== 'fonts') walk2(p); continue; }
      if (/^_salvage|_source_copy|_口播优化版_ln\.mp4$|^footage\.mp4$/.test(e.name)) leftovers.push(path.relative(work, p));
    }
  })(work);
  add(scope, '中间产物已清理', leftovers.length === 0, leftovers.length ? leftovers.join(', ') : '无', 'WARN');

  if (wantLint) {
    const pkg = path.join(work, 'hyperframes', 'package');
    if (fs.existsSync(pkg)) {
      let out = '';
      try { out = execFileSync('npx', ['--yes', 'hyperframes', 'lint', pkg], { encoding: 'utf8', shell: true, maxBuffer: 1 << 28 }); } catch (e) { out = String(e.stdout || e.message); }
      const m = out.match(/(\d+)\s+errors?,\s*(\d+)\s+warnings?/);
      add(scope, 'hyperframes lint 0 error', m ? Number(m[1]) === 0 : /0 errors/.test(out), m ? `${m[1]} errors / ${m[2]} warnings` : '未解析');
    }
  }
}

for (const p of projects) checkProject(p);

const pad = (s, n) => s + ' '.repeat(Math.max(0, n - [...s].reduce((a, c) => a + (c.charCodeAt(0) > 255 ? 2 : 1), 0)));
let scope = '';
for (const r of rows) {
  if (r.scope !== scope) { scope = r.scope; console.log(`\n=== ${scope} ===`); }
  const mark = r.ok ? 'PASS' : r.level;
  console.log(`${mark === 'PASS' ? '  ✓' : r.level === 'WARN' ? '  !' : '  ✗'} ${pad(r.item, 46)} ${r.detail}`);
}

const fails = rows.filter((r) => !r.ok && r.level === 'FAIL');
const warns = rows.filter((r) => !r.ok && r.level === 'WARN');
console.log(`\n合计 ${rows.length} 项：FAIL ${fails.length}，WARN ${warns.length}`);
if (fails.length) {
  console.log('\n必须先修掉：');
  for (const f of fails) console.log(`  ✗ [${f.scope}] ${f.item} — ${f.detail}`);
}
console.log('\n第二道门（发布时必过，本脚本不代替）：同一份 payload + 同一套通道参数跑');
console.log('  yxer validate <平台> video <payload> --publish-channel local --client-id <id>');
console.log('  yxer publish  <平台> video <payload> --publish-channel local --client-id <id> --dry-run');
console.log('  两步都通过、且提交那一刻蚁小二客户端在线，才允许正式 publish；提交后回查 publishId。');

process.exit(fails.length ? 1 : 0);
