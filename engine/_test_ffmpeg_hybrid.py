#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_ffmpeg_hybrid 的纯逻辑单测（不启动 Chrome/FFmpeg、不渲染整片）。

真实包的横/竖屏端到端回归另见 _bench_ffmpeg/ 下的生产化验收记录。
"""
import os
import sys
import tempfile
import unittest

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import _ffmpeg_hybrid as h  # noqa: E402


class HybridLogicTests(unittest.TestCase):
    def test_target_frames_uses_ceil_at_30fps(self):
        self.assertEqual(h._target_frames(178.82), 5365)
        self.assertEqual(h._target_frames(182.39), 5472)

    def test_fb_split_across_caption_events_is_hard_text_gate(self):
        segs = [
            {"start": 18.14, "end": 20.137, "lines": [[{"text": "会比较高一点但是做f"}]]},
            {"start": 20.137, "end": 21.5, "lines": [[{"text": "B也真的哈"}]]},
        ]
        issues = h.caption_token_boundary_issues(segs)
        self.assertEqual(len(issues), 1)
        self.assertIn("「f」+「B」", issues[0])
        self.assertIn("FB", issues[0])
        # 不误伤：中文→英文、英文→中文、标点边界、正常空格。
        ok = [
            {"start": 0, "end": 1, "lines": [[{"text": "做"}, {"text": "FB"}]]},
            {"start": 1, "end": 2, "lines": [[{"text": "又做FB真的哈"}]]},
            {"start": 2, "end": 3, "lines": [[{"text": "用 FB 做"}, {"text": "投放"}]]},
        ]
        self.assertEqual(h.caption_token_boundary_issues(ok), [])

    def test_ass_time(self):
        self.assertEqual(h._ass_time(0.08), "0:00:00.08")
        self.assertEqual(h._ass_time(182.39), "0:03:02.39")

    def test_multiline_caption_is_one_dialogue_not_two_overlaps(self):
        html = """<!doctype html><style>
        :root { --caption-size: 2.8cqw; --caption-zone-bottom: 84cqh; }
        </style><div data-width="1920" data-height="1080"></div>
        <script>
        const captionSegments = [{"start":0.1,"end":2.2,"lines":[
          [{"text":"第一行","emphasis":false}],
          [{"text":"第二行","emphasis":false}]
        ]},{"start":3,"end":4,"lines":[[{"text":"单行","emphasis":false}]]}];
        const diagramWindows = [];
        </script>"""
        with tempfile.TemporaryDirectory(prefix="hybrid-ass-test-") as d:
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
                f.write(html)
            out = os.path.join(d, "x.ass")
            info = h.build_ass(d, out)
            with open(out, encoding="utf-8-sig") as f:
                text = f.read()
        self.assertEqual(info["multiline_segments"], 1)
        self.assertEqual(info["segments"], 2)
        self.assertEqual(info["fontsize"], 66)
        # 两段：每段 shadow大 + shadow小 + 白字 = 6 个 Dialogue（多行段也只算一个）。
        self.assertEqual(text.count("Dialogue:"), 6)
        self.assertIn("第一行\\N第二行", text)
        self.assertNotIn("第一行\\N第二行\\N第一行", text)
        self.assertIn("PlayResX: 1920", text)
        self.assertIn(h.CAPTION_FONT_NAME, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
