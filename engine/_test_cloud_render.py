#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线验证 _cloud_render.py：不登录 HeyGen、不花积分、不碰真实项目。

用临时伪造的 `hyperframes` CLI 模拟官方云命令的 JSON 形状、幂等提交、
排队/完成/失败轮询与短时签名下载地址；全部素材都是几 KB 的合成测试片。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
import uuid

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.abspath(__file__))
WRAPPER = os.path.join(ROOT, "_cloud_render.py")
sys.path.insert(0, ROOT)
import _cloud_render as cr  # noqa: E402


FAKE_CLI = r'''
import json, os, sys
from pathlib import Path

state_path = Path(os.environ["FAKE_CLOUD_STATE"])
def load():
    if state_path.exists():
        return json.loads(state_path.read_text(encoding="utf-8"))
    return {"jobs": {}, "calls": [], "polls": {}, "failed_used": 0}
def save(s):
    state_path.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")

args = sys.argv[1:]
s = load()
if args[:2] == ["cloud", "render"]:
    key = args[args.index("--idempotency-key") + 1]
    s["calls"].append("render")
    mode = os.environ.get("FAKE_CLOUD_SUBMIT_FAIL_ONCE", "")
    marker = state_path.with_suffix(".marker")
    if mode == "before" and not marker.exists():
        marker.write_text("1"); save(s)
        print("simulated submit rejected", file=sys.stderr); sys.exit(1)
    if key not in s["jobs"]:
        rid = "fake_%d" % (len(s["jobs"]) + 1)
        s["jobs"][key] = {"render_id": rid, "attempt": len(s["jobs"]) + 1}
    rid = s["jobs"][key]["render_id"]
    if mode == "after" and not marker.exists():
        marker.write_text("1"); save(s)
        print("simulated lost submit response", file=sys.stderr); sys.exit(1)
    save(s)
    print(json.dumps({"render": {"render_id": rid, "status": "queued"}}))
    sys.exit(0)
if args[:2] == ["cloud", "get"]:
    rid = args[2]
    s["calls"].append("get:" + rid)
    n = s["polls"].get(rid, 0)
    s["polls"][rid] = n + 1
    before = int(os.environ.get("FAKE_CLOUD_POLLS_BEFORE_DONE", "1"))
    fail_count = int(os.environ.get("FAKE_CLOUD_RENDER_FAIL_COUNT", "0"))
    if n < before:
        detail = {"render_id": rid, "status": "rendering"}
    elif s.get("failed_used", 0) < fail_count:
        s["failed_used"] = s.get("failed_used", 0) + 1
        detail = {"render_id": rid, "status": "failed",
                  "failure_message": "simulated provider failure"}
    else:
        detail = {"render_id": rid, "status": "completed",
                  "video_url": Path(os.environ["FAKE_CLOUD_VIDEO"]).as_uri(),
                  "duration": 0.3, "quality": "high", "resolution": "1080p",
                  "fps": 30, "format": "mp4"}
    save(s)
    print(json.dumps({"render": detail}))
    sys.exit(0)
print("unexpected fake CLI args: %r" % (args,), file=sys.stderr)
sys.exit(2)
'''


def _ffmpeg():
    return (shutil.which("ffmpeg")
            or r"C:\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe")


def _mkdir(prefix):
    # 不用 tempfile.mkdtemp：它在 Windows 建的 0700 目录会让本机沙箱里的
    # ffmpeg 子进程写不进去。os.makedirs 的默认 ACL 可写；放工作区不依赖提权。
    path = os.path.join(ROOT, prefix + uuid.uuid4().hex[:10])
    os.makedirs(path)
    return path


class CloudRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared_path = _mkdir("_tmp_cloud_fixture_")
        cls.fixture = os.path.join(cls.shared_path, "footage.mp4")
        subprocess.run([
            _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=1920x1080:r=30",
            "-t", "0.4", "-pix_fmt", "yuv420p", "-c:v", "libx264",
            "-preset", "ultrafast", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", cls.fixture,
        ], check=True, timeout=120)
        cls.fake = os.path.join(cls.shared_path, "fake_hyperframes.py")
        with open(cls.fake, "w", encoding="utf-8", newline="\n") as f:
            f.write(FAKE_CLI)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.shared_path, ignore_errors=True)

    def setUp(self):
        tmp_path = _mkdir("_tmp_cloud_test_")
        self.addCleanup(lambda: shutil.rmtree(tmp_path, ignore_errors=True))
        self.pkg = os.path.join(tmp_path, "package")
        os.makedirs(self.pkg)
        shutil.copyfile(self.fixture, os.path.join(self.pkg, "footage.mp4"))
        with open(os.path.join(self.pkg, "index.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><title>fake kbcut package</title>")
        self.out = os.path.join(tmp_path, "raw.mp4")
        self.ledger_path = self.out + cr.LEDGER_SUFFIX
        self.state_path = os.path.join(tmp_path, "fake_state.json")
        self.times_path = os.path.join(tmp_path, "times.jsonl")

    def env(self, **extra):
        env = os.environ.copy()
        env.update({
            "DSH_HYPERFRAMES_CLI_JSON": json.dumps(
                [sys.executable, self.fake], ensure_ascii=False),
            "FAKE_CLOUD_STATE": self.state_path,
            "FAKE_CLOUD_VIDEO": self.fixture,
            "DSH_CLOUD_TIMES_JSONL": self.times_path,
            "DSH_CLOUD_POLL_INTERVAL": "0.01",
            "DSH_CLOUD_MAX_WAIT_MIN": "1",
            "PYTHONIOENCODING": "utf-8",
        })
        env.update(extra)
        return env

    def run_wrapper(self, *extra, env=None, expect=0):
        proc = subprocess.run(
            [sys.executable, WRAPPER, self.pkg, self.out,
             "--aspect-ratio", "16:9", "--quality", "high", *extra],
            env=env or self.env(), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=90,
        )
        if expect is not None:
            self.assertEqual(proc.returncode, expect,
                             msg=(proc.stdout or "") + "\n" + (proc.stderr or ""))
        return proc

    def ledger(self):
        with open(self.ledger_path, encoding="utf-8") as f:
            return json.load(f)

    def state(self):
        with open(self.state_path, encoding="utf-8") as f:
            return json.load(f)

    def test_eligibility_rejects_resolution_hdr_and_10bit(self):
        base = {"width": 1920, "height": 1080, "pix_fmt": "yuv420p",
                "color_transfer": "bt709", "side_data": "[]"}
        self.assertTrue(cr.eligibility(base, "16:9")["ok"])
        portrait = dict(base, width=1080, height=1920)
        self.assertEqual(cr.eligibility(portrait, "9:16")["natural_aspect"], "9:16")
        self.assertFalse(cr.eligibility(portrait, "16:9")["ok"])
        self.assertFalse(cr.eligibility(dict(base, width=1280, height=720), "16:9")["ok"])
        self.assertFalse(cr.eligibility(dict(base, color_transfer="arib-std-b67"), "16:9")["ok"])
        self.assertFalse(cr.eligibility(dict(base, color_transfer="smpte2084"), "16:9")["ok"])
        self.assertFalse(cr.eligibility(dict(base, side_data='["DOVI"]'), "16:9")["ok"])
        self.assertFalse(cr.eligibility(dict(base, pix_fmt="yuv420p10le"), "16:9")["ok"])

    def test_dry_run_does_not_submit_or_download(self):
        proc = subprocess.run(
            [sys.executable, WRAPPER, "--dry-run", self.pkg, self.out,
             "--aspect-ratio", "16:9", "--quality", "high"],
            env=self.env(), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertTrue(result["eligible"])
        self.assertGreater(result["estimated_credits"], 0)
        self.assertFalse(os.path.exists(self.state_path))
        self.assertFalse(os.path.exists(self.ledger_path))
        self.assertFalse(os.path.exists(self.out))

    def test_success_is_idempotent_and_resumable_without_resubmit(self):
        proc = self.run_wrapper()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(self.out, "rb") as f:
            got = f.read()
        with open(self.fixture, "rb") as f:
            want = f.read()
        self.assertEqual(got, want)
        led = self.ledger()
        self.assertEqual(led["status"], "downloaded")
        self.assertEqual(led["render_id"], "fake_1")
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.assertEqual(self.state()["calls"].count("render"), 1)
        with open(self.out + ".render.json", encoding="utf-8") as f:
            rec = json.load(f)
        self.assertEqual(rec["backend"], "heygen-hyperframes-cloud")
        self.assertEqual(rec["render_id"], "fake_1")
        self.assertTrue(os.path.isfile(self.times_path))

        calls_before = len(self.state()["calls"])
        self.run_wrapper()
        self.assertEqual(len(self.state()["calls"]), calls_before,
                         "已有 raw 时应直接命中账本，不再调用云 CLI")

        os.remove(self.out)
        # stage_preview 会重写 footage 的 snapshots 预览缓存；它不参与成片渲染，
        # 不能让一次等待超时后的续查误判成新包再开一份计费任务。
        snaps = os.path.join(self.pkg, "snapshots")
        os.makedirs(snaps, exist_ok=True)
        with open(os.path.join(snaps, "frame-00-at-1s.png"), "wb") as f:
            f.write(b"changed preview cache after submission")
        self.run_wrapper()
        self.assertTrue(os.path.isfile(self.out))
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.assertEqual(self.state()["calls"].count("render"), 1)
        self.assertEqual(self.ledger()["render_id"], "fake_1")

    def test_lost_submit_response_retries_with_same_key_and_one_job(self):
        env = self.env(FAKE_CLOUD_SUBMIT_FAIL_ONCE="after")
        proc = self.run_wrapper(env=env, expect=3)
        self.assertTrue("simulated lost submit response" in proc.stdout)
        self.assertFalse(os.path.exists(self.out))
        self.assertEqual(len(self.state()["jobs"]), 1, "假服务端已收下，只是回包丢了")
        first_key = self.ledger()["idempotency_key"]

        proc = self.run_wrapper(env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(self.state()["jobs"]), 1, "同幂等键不能再开新计费任务")
        self.assertEqual(self.ledger()["idempotency_key"], first_key)
        self.assertEqual(self.ledger()["render_id"], "fake_1")

    def test_timeout_then_rerun_resumes_same_render(self):
        slow = self.env(FAKE_CLOUD_POLLS_BEFORE_DONE="1000",
                        DSH_CLOUD_MAX_WAIT_MIN="0.001")
        self.run_wrapper(env=slow, expect=4)
        led = self.ledger()
        self.assertEqual(led["status"], "wait_timeout")
        rid = led["render_id"]
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.run_wrapper()  # 正常等待；重跑只续查旧 id
        self.assertEqual(self.ledger()["render_id"], rid)
        self.assertEqual(self.state()["calls"].count("render"), 1)
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.assertEqual(self.ledger()["status"], "downloaded")

    def test_failed_render_is_not_resubmitted_without_explicit_retry(self):
        env = self.env(FAKE_CLOUD_RENDER_FAIL_COUNT="1")
        self.run_wrapper(env=env, expect=5)
        led = self.ledger()
        self.assertEqual(led["status"], "failed")
        self.assertIn("simulated provider failure", led["failure_message"])
        first_rid = led["render_id"]
        self.assertEqual(len(self.state()["jobs"]), 1)

        self.run_wrapper(env=env, expect=5)
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.assertEqual(self.state()["calls"].count("render"), 1)

        self.run_wrapper("--retry-failed", env=env)
        led = self.ledger()
        self.assertEqual(led["attempt"], 2)
        self.assertNotEqual(led["render_id"], first_rid)
        self.assertEqual(led["retry_of_render_id"], first_rid)
        self.assertEqual(len(self.state()["jobs"]), 2)
        self.assertEqual(self.state()["calls"].count("render"), 2)
        self.assertEqual(led["status"], "downloaded")


if __name__ == "__main__":
    unittest.main(verbosity=2)
