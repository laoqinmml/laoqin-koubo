# -*- coding: utf-8 -*-
"""发布前重复/定时/失效门禁（防「同一作品被发两遍」）。

这是**发布前必须跑的门**，不是事后审计。判定不过就**不准提交 publish**。

    python _precheck_publish.py --batch 1012 --steps E:\\DSH\\自动剪辑DS\\_pub_1012\\_steps.json
    python _precheck_publish.py --batch 1012 --steps <steps.json> --only "T2|大号|抖音"
    python _precheck_publish.py --batch 1012 --steps <steps.json> --platform 抖音
    python _precheck_publish.py --batch 1012 --steps <steps.json> --now 2026-10-12T18:12:30   # 复现历史场景

退出码：
    0 = 通过，可继续 validate → dry-run → publish
    2 = 有「可疑幽灵」，必须先去平台确认作品到底有没有，确认后再加 --ack-ghost=<taskSetId> 重跑
    3 = 有「确定重复」，禁止发布；先去平台后台删掉多余那份，再重跑本门
    4 = 逐条检查未过（本地已成功还在重发 / 定时不合法 / 旧任务已有 publishId）
    5 = 定时不合法（小于平台下限，或提交时已过点）
    9 = 输入/环境错误

为什么需要这道门（2026-10-12 事故，详见 config.md「fail 后自行成功」一节）：
    抖音 T2 大号 17:44 提交返回「啊哦，服务器打瞌睡了」、fail、**无 publishId**，
    但平台侧其实已经收下并排了期；清掉本地步骤记录后 18:12 重发，
    抖音里就出现**两条一模一样、定时同为 10-13 10:33** 的作品（用户截图确认）。
    三条铁律：① 先回查旧 taskSetId；② 必须重算 scheduledTime；③ 不确定就先问 / 先看后台。
"""
from __future__ import annotations

import argparse
import collections
import datetime
import json
import os
import subprocess
import sys

# 2026-11-20：本机控制台是 GBK(936)，脚本末尾打印「✅ 通过」时会抛
# UnicodeEncodeError（'gbk' codec can't encode '\u2705'）→ 退出码 1，
# 被 `_0923_publish.py` 的门禁当成「判重未通过」而终止发布（1118 那次「偶发失败」也是这个）。
# 在入口处把 stdout/stderr 固定成 UTF-8 就彻底消掉了这个假失败。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:      # noqa: BLE001  —— 老 Python / 非 tty 环境忽略
    pass

YXER = os.environ.get("YXER_BIN") or r"C:\Users\NBAMA\AppData\Local\hermes\node\yxer.cmd"
TZ = datetime.timezone(datetime.timedelta(hours=8))

# 平台定时下限（小时）。抖音 2h、快手 1h 是实测硬约束；其余平台没有强制下限，给 0。
MIN_LEAD_HOURS = {"抖音": 2.0, "快手": 1.0}
DEFAULT_MIN_LEAD = 0.0
# 提交时刻起算的余量：抖音那个 2h 是按平台收到的那一刻算，本机排队/上传要时间，多留一点。
SAFETY_MINUTES = 20.0

# 平台侧「未找到此作品」= 本项目记载的假失败（有 publishId，不重发）。默认不拦。
BENIGN_NOTFOUND_PLATFORMS = {"快手"}


def run_yxer(*args):
    o = subprocess.run([YXER, *args], capture_output=True)
    so = o.stdout.decode("utf-8", "replace")
    if not so.strip():
        raise RuntimeError(
            "yxer 返回空输出：%s\nstderr: %s" % (list(args), o.stderr.decode("utf-8", "replace")[:400])
        )
    j = json.loads(so)
    if not j.get("ok"):
        raise RuntimeError(
            "yxer 调用失败：%s\n%s" % (list(args), json.dumps(j, ensure_ascii=False)[:400])
        )
    return j


def fmt_ms(v):
    if isinstance(v, (int, float)) and v > 1e11:
        return datetime.datetime.fromtimestamp(v / 1000, TZ).strftime("%m-%d %H:%M")
    return str(v)


def get_tasks(task_set_id):
    return run_yxer("query", "details", task_set_id, "--json")["data"].get("tasks", [])


def is_alive(t):
    """任务是否「已经交给平台且平台侧确实存在」。"""
    if not t.get("publishId"):
        return False
    if (t.get("stages") or "") == "notfound":
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default="1012", help="批次前缀，按 desc 过滤（如 1012）")
    ap.add_argument("--steps", required=True, help="_steps.json 路径")
    ap.add_argument("--limit", type=int, default=500, help="记录查询条数")
    ap.add_argument("--only", default=None, help="只检查某个 key（精确匹配 steps 的键），如 T2|大号|抖音")
    ap.add_argument("--platform", default=None, help="只检查某个平台")
    ap.add_argument(
        "--scope-all",
        action="store_true",
        help="判重范围放大到整批（默认只看本次检查的这些任务所在组）；整批体检建议用 _audit_dupes.py",
    )
    ap.add_argument("--ack-ghost", action="append", default=[], help="已人工确认平台侧没有作品的 taskSetId")
    ap.add_argument(
        "--supersede",
        default="",
        help="已声明作废的旧 taskSetId（逗号分隔）。用于**换版重发**：声明后这些旧副本不再判为重复，"
        "但必须在批次记录里写下旧作品删除清单",
    )
    ap.add_argument("--now", default=None, help="调试用：覆盖当前时间（ISO，如 2026-10-12T18:12:30）")
    a = ap.parse_args()

    now = (
        datetime.datetime.fromisoformat(a.now).replace(tzinfo=TZ)
        if a.now
        else datetime.datetime.now(TZ)
    )

    steps = json.load(open(a.steps, encoding="utf-8"))
    items = []
    for key, v in steps.items():
        if not isinstance(v, dict) or "steps" not in v:
            continue  # 跳过 _retry_archive 之类的非任务键
        if a.only and key != a.only:
            continue
        if a.platform and v.get("platform") != a.platform:
            continue
        items.append((key, v))

    if not items:
        print("没有匹配的任务（检查 --only / --platform / --steps 路径）")
        return 9

    print(
        "门禁对象：%d 条任务；批次前缀 %s；现在 %s（+08:00）"
        % (len(items), a.batch, now.strftime("%m-%d %H:%M:%S"))
    )

    # 1) 拉蚁小二记录（权威判据：以 query details 的 stages / publishId 为准，不看本地步骤文件）
    recs = run_yxer("query", "records", "--limit", str(a.limit), "--json")["data"]["data"]
    batch_recs = [(r["id"], r.get("desc") or "") for r in recs if (r.get("desc") or "").startswith(a.batch)]
    # 本次要提交/重发的任务，在蚁小二侧对应的 taskSetId 集合。
    # 判重只关心「这些任务所在的重复组」——否则单查一条会被整批里别的重复淹没，输出没法用；
    # 要看全批重复用 `_audit_dupes.py`（事后审计）或 --scope-all。
    own_task_sets = {v.get("taskSetId") for _k, v in items if v.get("taskSetId")}
    scope_all = getattr(a, "scope_all", False)
    print(
        "蚁小二侧本批次 taskSet：%d 个（查询窗口 %d 条）；判重范围：%s"
        % (len(batch_recs), len(recs), "整批" if scope_all else "本次检查的 %d 条任务" % len(items))
    )

    seen = collections.defaultdict(list)
    by_account_title = collections.defaultdict(list)  # (平台, 账号, 标题) -> 该批次所有相关任务
    for tid, desc in batch_recs:
        for t in get_tasks(tid):
            key4 = (t.get("platformName"), t.get("platformAccountName"), t.get("title"), t.get("isTimed"))
            info = {
                "desc": desc,
                "taskSet": tid,  # 必须是完整 ID：要和 steps.json 里的 taskSetId 精确比对
                "taskId": t.get("id"),
                "status": t.get("stageStatus"),
                "stages": t.get("stages"),
                "pid": t.get("publishId"),
                "ts": t.get("isTimed"),
                "err": (t.get("errorMessage") or "")[:44],
            }
            seen[key4].append(info)
            by_account_title[(t.get("platformName"), t.get("platformAccountName"), t.get("title"))].append(info)

    # 2) 判重
    #    判重键是 **(平台, 账号, 标题)**，不含定时。2026-10-12 实测教训：换版重发的旧副本与新副本
    #    `isTimed` 不同（旧 17:04 / 新 21:31），按「同定时」判重会把这 10 组双份全部漏掉。
    #    另有一个更强的判据：**同一个 publishId 出现在两条不同任务上**，说明是同一份作品被提交两次。
    def in_scope(task_set_id):
        return scope_all or (task_set_id in own_task_sets)

    dup_by_pid = collections.defaultdict(list)
    for k, v in seen.items():
        for x in v:
            if x["pid"] and in_scope(x["taskSet"]):
                dup_by_pid[x["pid"]].append(x)
    pid_clash = {p: v for p, v in dup_by_pid.items() if len({x["taskSet"] for x in v}) > 1}

    by_content = collections.defaultdict(list)
    for k, v in seen.items():
        by_content[(k[0], k[1], k[2])].extend(v)
    # ★ 关键顺序：先把同一内容的所有成员（含不同 isTimed 的旧副本）合成一组，
    #   再判断这一组是否与「本次检查的任务」相关。若先按 isTimed 拆组再判范围，
    #   换版重发的旧副本（定时不同）会被整组过滤掉 → 漏报（2026-10-12 实测踩到）。
    content_scope = {
        ck: (scope_all or any(x["taskSet"] in own_task_sets for x in cv))
        for ck, cv in by_content.items()
    }
    by_content = collections.defaultdict(list, {ck: cv for ck, cv in by_content.items() if content_scope[ck]})

    supersede = {x.strip() for x in a.supersede.split(",") if x.strip()}
    hard, ghost, superseded = [], [], []
    for k, v in by_content.items():
        if len(v) < 2:
            continue
        old_declared = [x for x in v if x["taskSet"] in supersede]
        live = [x for x in v if x["stages"] != "notfound"]
        if (k[0] in BENIGN_NOTFOUND_PLATFORMS) and len([x for x in live if x["pid"]]) <= 1:
            continue  # 快手 notfound 是假失败，不参与判重
        if old_declared and len([x for x in live if x["pid"]]) > len(old_declared):
            superseded.append((k, v))
            continue
        alive = [x for x in v if is_alive(x)]
        if len(alive) > 1 or len([x for x in live if x["pid"]]) > 1:
            hard.append((k, v))
        elif any(x["status"] == "fail" and not x["pid"] for x in v) and alive:
            ghost.append((k, v))

    # 3) 逐条检查：本地已记成功 / 同平台同标题已有活的一份 / 定时不合法
    #    判据顺序很重要：已经交给平台的任务只报「不准重发」，不再对它报定时问题
    #    （它的 scheduledTime 描述的是过去那一刻，拿现在去比必然「不合法」，那是噪音不是问题）。
    problems = []
    for key, v in items:
        platform = v.get("platform")
        title = v.get("title")
        st = v.get("steps", {})
        pub = st.get("publish") or {}
        tid = v.get("taskSetId")
        sched = v.get("scheduledTime")
        lead = MIN_LEAD_HOURS.get(platform, DEFAULT_MIN_LEAD)
        already_live = False

        # 3a 本地已记成功，且平台侧确实还在 → 直接跳过，不准重发
        if pub.get("ok") and tid:
            for t in get_tasks(tid):
                if is_alive(t):
                    already_live = True
                    problems.append(
                        (
                            "REPUBLISH",
                            "%-24s 本地已记成功，平台侧 publishId=%s 仍在 → 跳过，不准重发"
                            % (key, t.get("publishId")),
                        )
                    )
                    break

        # 3b 本地没记成功，但同平台+同标题在本批次里已经有活着的一份 → 重发就是制造重复
        if not pub.get("ok") and title:
            same = [
                info
                for (pl, _acct, ttl), infos in by_account_title.items()
                if pl == platform and ttl == title
                for info in infos
            ]
            for info in same:
                if is_alive(info):
                    already_live = True
                    problems.append(
                        (
                            "OLD_ALIVE",
                            "%-24s 同平台同标题已有一份在平台（publishId=%s, stages=%s, taskSet=%s）→ 先确认再决定"
                            % (key, info["pid"], info["stages"], info["taskSet"][:8]),
                        )
                    )
                    break

        if already_live:
            continue  # 已经交给平台，定时问题与它无关

        # 3c 定时必须按「提交那一刻」重算。
        #     scheduledTime 在 payload 里是 int 毫秒，pipeline 写进 steps.json 时可能存成字符串。
        if sched and lead:
            sched_ms = None
            if isinstance(sched, (int, float)) and sched > 1e11:
                sched_ms = int(sched)
            else:
                for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M"):
                    try:
                        sched_ms = int(
                            datetime.datetime.strptime(str(sched), f).replace(tzinfo=TZ).timestamp() * 1000
                        )
                        break
                    except ValueError:
                        continue
            if sched_ms is None:
                problems.append(
                    ("SCHEDULE", "%-24s scheduledTime 无法解析为时间：%r" % (key, sched))
                )
            else:
                earliest = now + datetime.timedelta(hours=lead, minutes=SAFETY_MINUTES)
                if sched_ms / 1000 < earliest.timestamp():
                    problems.append(
                        (
                            "SCHEDULE",
                            "%-24s 定时 %s 距提交不足 %sh（+%s 分钟余量，最早只能 %s）→ 必须重算 scheduledTime"
                            % (key, fmt_ms(sched_ms), lead, int(SAFETY_MINUTES), earliest.strftime("%m-%d %H:%M")),
                        )
                    )

    # 4) 输出去重后的 problems
    problems = list(dict.fromkeys(problems))

    print()
    if pid_clash:
        print("=== [同 publishId 两条任务] 同一份作品被提交了两次，必须去平台确认并删掉一份 ===")
        for p, v in pid_clash.items():
            print("!!! publishId=%s 出现在 %d 条任务上" % (p, len(v)))
            for x in v:
                print("      %-22s status=%-8s stages=%-9s taskSet=%s" % (x["desc"], x["status"], x["stages"], x["taskSet"][:8]))
        print("    → 这类通常意味着「提交成功但本地又发了一遍」，去平台创作后台按标题找，删掉多余那份。")

    print()
    if hard:
        print("=== [确定重复] 同平台+同账号+同标题有 >=2 份已交给平台，禁止发布 ===")
        for k, v in hard:
            print("!!! %s | %s | %s" % (k[0], k[1], k[2]))
            for x in v:
                print(
                    "      定时 %-12s status=%-8s stages=%-9s pid=%s taskSet=%s"
                    % (fmt_ms(x["ts"]), x["status"], x["stages"], x["pid"], x["taskSet"][:8])
                )
        print("    → 去平台创作后台删掉多余那份，再重跑本门。")
        print("    → 如果是**有意换版重发**（成片变了），加 --supersede <旧taskSetId> 重跑，")
        print("      并在批次记录里写下旧作品删除清单。")
    else:
        print("=== [确定重复] 无 ===")

    print()
    if superseded:
        print("=== [换版重发·已声明] 旧副本不判重复，但**必须去平台后台删掉旧的** ===")
        for k, v in superseded:
            print(">>> %s | %s | %s" % (k[0], k[1], k[2]))
            for x in v:
                mark = "← 已声明作废，需删除" if x["taskSet"] in supersede else "← 本次的新的"
                print(
                    "      定时 %-12s status=%-8s stages=%-9s pid=%s taskSet=%s %s"
                    % (fmt_ms(x["ts"]), x["status"], x["stages"], x["pid"], x["taskSet"][:8], mark)
                )
        print("    → 删除清单要写进批次记录；删完之前这条待办不能销。")
        print("      蚁小二侧的「重发」不会覆盖平台上的旧作品，换版 = 新发一条 + 人工删旧一条。")

    print()
    ack = set(a.ack_ghost)
    ghost_open = []
    if ghost:
        print("=== [可疑幽灵] 有 fail 记录占了同账号/同标题，平台侧可能多一份 ===")
        for k, v in ghost:
            tids = [x["taskSet"] for x in v]
            if all(t in ack for t in tids):
                print("??? %s | %s | %s → 已人工确认（--ack-ghost），放行" % (k[0], k[1], k[2]))
                continue
            ghost_open.append((k, v))
            print("??? %s | %s | %s" % (k[0], k[1], k[2]))
            for x in v:
                print(
                    "      定时 %-12s status=%-8s stages=%-9s pid=%s err=%s"
                    % (fmt_ms(x["ts"]), x["status"], x["stages"], x["pid"], x["err"])
                )
            print("      taskSet 列表: %s" % ", ".join(tids))
        if ghost_open:
            print("    → 先到平台创作后台确认这一条到底有几份：")
            print("      · 有 2 份 → 手动删掉多余那份（幽灵任务 CLI 删不掉，会返回 403「任务不是发布状态」）")
            print("      · 只有 1 份 → 确认后加 --ack-ghost=<taskSetId> 重跑本门")
    else:
        print("=== [可疑幽灵] 无 ===")

    print()
    if problems:
        print("=== [逐条检查] ===")
        for tag, msg in problems:
            print("[%s] %s" % (tag, msg))
    else:
        print("=== [逐条检查] 无异常 ===")

    print()
    if hard or pid_clash:
        print("结论：❌ 禁止发布（确定重复）")
        return 3
    if ghost_open:
        print("结论：⛔ 暂缓（可疑幽灵未确认）")
        return 2
    if any(t == "SCHEDULE" for t, _ in problems):
        print("结论：❌ 禁止发布（定时不合法，重算 scheduledTime 后重跑）")
        return 5
    if problems:
        print("结论：❌ 禁止发布（逐条检查未过）")
        return 4
    print("结论：✅ 通过，可继续 validate → publish --dry-run → publish")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print("环境/输入错误：%s" % e)
        sys.exit(9)
