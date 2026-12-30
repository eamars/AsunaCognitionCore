#!/usr/bin/env python3
"""asuna-daily-backup 的零依赖离线自检（读头那一格要 PyYAML）。

查五件事：
1. 头：真 YAML 解析器读（yaml.safe_load，第一个 --- 到下一个 --- 之间），name 与目录名一致、值里无 ASCII「冒号＋空格」；
2. 正文要点：四步、参数（保留份数默认 2 与 7）、靶子现读、围栏六条、措辞边界；
   12-29 起另钉：NAS 主机地址取法（交接文件第一、push log 降为第二来源、旧读法断链的形状）、NAS stat 字段口径（只认 st_size／st_mtime_ns，SMBStatResult 没有 st_last_write_time）与开工星期几现读、占位符只在整参数位才被替换（驱动残留就拒跑）、每日驱动定式两格（每步日志一枚一名、NAS 地址单独裸落一枚交接文件）；旧「push log 就是第一来源」那句另有反向钉。
3. 脚本：每个都能编译（内存里 compile，只查语法）；每个都带围栏注释；不写死靶子节号、不写死设备地址
   （像 IP 的字面一律红）、不碰盘符／UNC 当路径、用内置 NTLM、删除只走 xiaoman-backups 与前缀；
   措辞：脚本里不出现「NAS 自己校验」这类说法的肯定句（只允许出现在否定围栏里）；
4. 私密名单扫描：命中只报类别与名单行号，名单配不上或 0 条记红；
5. 换行是 LF（读字节数 CR）。

用法：python3 check_skill.py；退出码 0 = 全绿。
"""
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED_NAME = os.path.basename(HERE)
SCRIPTS = ["_bk_common.py", "backup_export.py", "backup_drill.py", "backup_push.py", "backup_retain.py"]
IP_LIKE = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])")

BODY_PINS = [
    ("pin_four_steps", "## 三、四步"),
    ("pin_keep_defaults", "--keep-local 2 --keep-nas 7"),
    ("pin_drill_live_pick", "现读，不写死"),
    ("pin_drill_not_equal_timestamps", "不能写成「两者相等」"),
    ("pin_fence_mongo_readonly", "Mongo 只读"),
    ("pin_fence_nas_subdir", "NAS 只在 `xiaoman-backups` 这个子目录里动"),
    ("pin_fence_check_before_delete", "删本机旧份之前，先核 NAS 上有同一天、同字节数、同 sha 的那份"),
    ("pin_fence_lan_only", "NAS 只认局域网那台"),
    ("pin_fence_user_space_smb", "用户态 SMB"),
    ("pin_fence_no_drive_unc", "不走盘符、不走系统 UNC"),
    ("pin_fence_credential_name", "`nas-smb`"),
    ("pin_wording_smb_readback", "措辞只到「SMB 读回一致」"),
    ("pin_wording_no_nas_self_check", "不许写「NAS 自己校验过」"),
    ("pin_path_from_base_directory", "`Base directory` 为准，现读，不抄旧号"),
    # 11-23 第二趟：第六节按现场更正，跟着重命名两枚钉（旧钉钉的是已被现场推翻的断言）
    # 11-25：NAS 首删落地，旧两枚钉（钉旧事实）换成钉新事实
    ("pin_nas_first_delete_date_in_sec6", "NAS 首删＝2026-11-25（`retain --do`）"),
    ("pin_nas_delete_two_way_confirm", "删后新进程列目录双向确认无孤儿"),
    ("pin_nas_seven_rolling", "从明天起 NAS 日份稳定在 7 枚滚动"),
    # 12-29 改：NAS 地址取法换成「交接文件第一、push log 降为第二来源」——旧钉 pin_nas_host_read_from_push_log
    # 钉的是「没交代就从上一跑的 push 日志现读」那句（已被 12-24、12-28 两趟盘上占位符现场推翻），按收尾三格③换字面、不留旧钉报绿。
    ("pin_nas_host_handoff_first", "首选上一趟留下的交接文件"),
    ("pin_nas_host_push_log_second_source", "push log 降为第二来源"),
    ("pin_nas_host_placeholder_break", "自写占位符 `<NAS-HOST>`"),
    ("pin_nas_host_sha_crosscheck_before_use", "逐一对照确认同一枚才用"),
    ('pin_nas_host_stop_and_ask_no_invent', '就停下要地址，**不许自己造**'),
    # 11-25 第二趟：NAS 地址取法换成 UNC 行首锚点，拆掉那半格要红这枚
    ("pin_nas_host_unc_line_anchor", r"行首 `路径: \\`"),
    ("pin_weekly_cap_four_script_no_clear", "最多 4 份（我这侧的规矩）。脚本不清它。"),
    ("pin_probe_not_cleared", "`probe-<日期>.txt` 不清"),
    # 11-23 加：三格新口径各一枚（拆掉对应段要能红）
    ("pin_weekly_rename_steps_written", "星期日那一份怎么变成 `-weekly`"),
    # 11-30 加：改名那一步的新口径两格（死规定＋逐字一致）、历史账不回改、命令里真带两栏重写，各一枚钉；拆对应段红在这里
    ("pin_weekly_rename_rewrites_sidecar_fields", "改名＝同拍重写 sidecar 里"),
    ("pin_sidecar_fields_verbatim_after_rename", "与改名后的实际文件名**逐字一致**"),
    ("pin_sidecar_history_not_rewritten", "仍照实存在，**不回改**"),
    ("pin_weekly_rename_command_rewrites_fields", "u['file']=j"),
    # 12-01 加：第七节「周日那一格」四格新口径各一枚钉（拆掉对应那段，红要落在这些钉上）
    ("pin_sunday_ruler_local_calendar", "判周日一律按本地日历日（`datetime.now().weekday()==6` 那一类），不按 UTC"),
    ("pin_drill_never_after_rename", "drill 一律不许在改名之后跑"),
    ("pin_sidecar_readback_prove_and_log", "必须当场把那份 sidecar 的字节读回来"),
    ("pin_rename_stdout_to_log", "改名那一发的 stdout 必须落成一枚日志"),
    ("pin_rename_log_filename", "`_bkMMDD_rename_log.txt`"),
    ("pin_readout_name_follows_body_frozen", "readout 的名字跟着改、正文一个字不改"),
    ("pin_interpreter_from_sys_executable", "解释器只认 `sys.executable`"),
    ("pin_delete_report_shape_named", "删除段的报法"),
    ("pin_nas_sidecar_goes_with_snapshot", "不留孤儿 sidecar"),
    # 12-06 加：第一节「腿的禁写区」那一格一枚（照 BODY_PINS 现成体例整本扫词，不新开节内定位体例；挪段不红——局限写进交回）
    ("pin_leg_no_write_candidate_root", "不许往 xiaoman 候选根写任何东西"),
    # 12-06 第二趟：pylibs 格后新增的「/task 字面不重写」通则两枚钉（拆新增段要红在这里；照 BODY_PINS 现成体例整本扫词）
    ("pin_task_literal_sandbox_rule", "沙箱 Python 字符串里 `/task/…` 字面不重写"),
    ("pin_task_glob_relative_rule", "glob.glob(r'/task/_bk*')"),
    # 12-21 加：NAS/SMB 读文件「每轮重开句柄的迭代器」坑两枚钉（通则＋改法各一枚；拆新增段要红在这里；照 BODY_PINS 现成整本扫词体例，不为这一格新开节内定位体例）
    ('pin_smb_iter_reopen_never_empty', 'NAS/SMB 读文件别用 `iter(lambda: smb_file.read(n), b"")` 这类每轮重开句柄的迭代器'),
    ('pin_smb_read_whole_or_size_loop', '一次 read 到底，或按已知 size 循环带字节数上限退出'),
    # 12-29 加：第三节新格「NAS stat 字段口径」三枚（拆那一整块只红这三枚；照 BODY_PINS 现成整本扫词体例，不为新格开节内定位）
    ('pin_nas_stat_only_size_and_mtime_ns', '只认 `smbclient.stat(...)` 返回的 `st_size`／`st_mtime_ns`'),
    ('pin_nas_stat_no_last_write_time', 'SMBStatResult 没有 `st_last_write_time`'),
    ('pin_weekday_from_paper_must_verify_calendar', '要与盘上日历现读核对一行再用'),
    # 12-29 加：第三节 /task 通则后面补的占位符格两枚（拆那半格红这里）
    ('pin_placeholder_only_whole_argument', '只在整参数等于它时才被替换'),
    ('pin_driver_refuses_resolved_placeholder', '参数里残留占位符字面就拒跑'),
    # 12-29 加：第三节新格「每日驱动定式」两枚
    ('pin_driver_one_log_per_step', '每步日志一枚一名'),
    ('pin_driver_nas_host_bare_handoff_file', 'NAS 地址单独裸落一枚'),
    # 12-30 加：第三节新写的两行各一枚钉（① smbclient 入口名；② 取证枚统一命名＋旧样不追溯，合并一枚不硬拆）；照 BODY_PINS 现成整本扫词体例，不为这两格新开节内定位——局限同 12-06 那条：整本扫词不认节，挪段不红
    ('pin_smbclient_entry_is_open_file', '读远端文件的入口是 `smbclient.open_file`，没有 `smbclient.open`'),
    ('pin_gate_evidence_log_unified_name_no_backfill', '并入统一命名 `_bkMMDD_gate_log.txt`，旧样不追溯改名'),
]
SCRIPT_PINS = {
    "backup_push.py": ["require_lan_host", "--verify-only", "SMB 读回"],
    "backup_retain.py": ["--keep-local", "--keep-nas", "default=2", "default=7", "weekly"],
    "backup_drill.py": ["pick_seq", "revision", "json_util.loads"],
    "backup_export.py": ["CANONICAL_JSON_OPTIONS", "count_documents", ".find(",
                         "条数不变", "导出中有新增", "全局写计数器 Δinsert"],
    "_bk_common.py": ["use_ntlm", "is_private", "nas_file"],
}
FENCE_WORDS = ["Mongo 只读", "xiaoman-backups", "NAS 只认局域网", "nas-smb", "SMB 读回一致"]


def private_list():
    named = os.environ.get("ASUNA_PRIVATE_WORDS")
    cands = [named] if named else []
    data = os.environ.get("ASUNA_DATA_ROOT")
    if data:
        cands.append(os.path.join(data, "private", "personal-words.txt"))
    here = HERE
    for _ in range(12):
        here = os.path.dirname(here)
        if not here:
            break
        cands.append(os.path.join(here, ".runtime", "private", "personal-words.txt"))
    for path in cands:
        if path and os.path.isfile(path):
            entries = []
            with open(path, encoding="utf-8") as h:
                for n, line in enumerate(h, 1):
                    parts = line.strip().split("|", 2)
                    if line.strip() and not line.startswith("#") and len(parts) == 3 and parts[1].strip():
                        entries.append((n, parts[0].strip(), parts[1].strip()))
            return path, entries
    return None, None


def listed_hits(entries, text):
    hits = []
    for n, cat, word in entries:
        if all(c.isascii() for c in word):
            found = re.search(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])", text, re.I)
        else:
            found = word in text
        if found:
            hits.append("%s（名单第 %d 行）" % (cat, n))
    return hits


def main():
    results, notes = [], []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    skill_path = os.path.join(HERE, "SKILL.md")
    with open(skill_path, "rb") as h:
        raw = h.read()
    check("skill_lf", b"\r" not in raw, "SKILL.md 有 CR 字节")
    text = raw.decode("utf-8")
    head, body = None, text
    if text.startswith("---") and text.find("\n---", 3) != -1:
        end = text.find("\n---", 3)
        head, body = text[3:end].strip("\n"), text[end + 4:]
    check("frontmatter_delimited", head is not None)
    fields = {}
    try:
        import yaml
        try:
            fields = yaml.safe_load(head or "")
            check("frontmatter_real_yaml_parses", isinstance(fields, dict), "解析结果不是映射")
        except Exception as exc:  # noqa: BLE001
            check("frontmatter_real_yaml_parses", False, "%s: %s" % (type(exc).__name__, str(exc)[:200]))
    except ImportError:
        check("frontmatter_real_yaml_parses", False, "没有 PyYAML——没真查，不是过了")
    fields = fields if isinstance(fields, dict) else {}
    check("name_matches_directory", fields.get("name") == EXPECTED_NAME, "name=%r dir=%r" % (fields.get("name"), EXPECTED_NAME))
    desc = fields.get("description")
    check("description_specific_enough", isinstance(desc, str) and len(desc) >= 120)
    vals = [ln.split(":", 1)[1] for ln in (head or "").splitlines() if re.match(r"^[A-Za-z_][\w-]*:", ln)]
    check("no_ascii_colon_space_in_values", not any(": " in v.strip() for v in vals))
    for name, token in BODY_PINS:
        check(name, token in body, token)
    check("old_nas_delete_never_run_gone", "NAS 侧删除至今没真跑过" not in body and "第一次真删 NAS 的那趟" not in body, "旧事实又回来了")
    check("old_nas_host_flag_gone", "找 `--nas-host`" not in body, "旧取法（在 push 日志里找 `--nas-host` 那一段）又回来了")
    # 12-29 反向钉：旧口径「没有交接文件这一层、push log 就是第一来源」的原句被抄回正文即红
    check("old_nas_host_first_source_gone", "没交代就从上一跑的 push 日志现读" not in body, "旧取法（push log 当第一来源、sha 不对照就用）又回来了")
    check("no_ip_like_in_skill", not IP_LIKE.search(text), "SKILL.md 里不写设备地址")

    all_text = text
    for script in SCRIPTS:
        p = os.path.join(HERE, script)
        if not os.path.isfile(p):
            check("script_exists_" + script, False, "不在")
            continue
        with open(p, "rb") as h:
            src = h.read()
        s = src.decode("utf-8")
        all_text += "\n" + s
        check("script_lf_" + script, b"\r" not in src, "有 CR 字节")
        try:
            compile(src, script, "exec")
            check("compiles_" + script, True)
        except Exception as exc:  # noqa: BLE001
            check("compiles_" + script, False, "%s: %s" % (type(exc).__name__, exc))
        check("fence_comment_" + script, all(w in s for w in FENCE_WORDS), "围栏注释缺字面")
        check("no_ip_like_" + script, not IP_LIKE.search(s), "脚本里写了像 IP 的字面")
        check("no_hardcoded_target_seq_" + script, not re.search(r"\b1699\b", s), "写死了旧靶子节号")
        for token in SCRIPT_PINS.get(script, []):
            check("pin_%s_%s" % (script, token), token in s, token)
        if re.search(r"NAS 自己校验过", s):
            ok = all("不" in ln or "没" in ln for ln in s.splitlines() if "NAS 自己校验过" in ln)
            check("no_positive_nas_self_check_" + script, ok, "出现了肯定句")
    check("retain_deletes_only_prefix", "bk.PREFIX" in open(os.path.join(HERE, "backup_retain.py"), encoding="utf-8").read())
    check("push_never_removes_except_own_partial",
          open(os.path.join(HERE, "backup_push.py"), encoding="utf-8").read().count("smbclient.remove(") == 1,
          "push 里的 remove 只许有一处（自己刚写的半成品）")
    _exp = open(os.path.join(HERE, "backup_export.py"), encoding="utf-8").read()
    _ret = open(os.path.join(HERE, "backup_retain.py"), encoding="utf-8").read()
    check("old_export_write_zero_wording_gone", "导出中写入" not in _exp,
          "导出那一步的印句又回到旧说法（它量的是逐表条数差，读起来像没人写过库）")
    check("old_retain_no_original_rule_gone", "没有原文可照" not in _ret,
          "backup_retain.py 又自称「没有原文可照」——SKILL.md 第七节那七条就是原文")
    check("old_weekly_deviation_wording_gone", "一处已知的走样" not in body,
          "第七节又把改名写成「已知的走样」（11-30 起它是死规定，走样那半句作废）")

    lp, entries = private_list()
    if entries is None:
        check("leak_scan_ran", False, "私密名单没配上——没真查，不是跑过了")
    elif not entries:
        check("leak_scan_ran", False, "名单 0 条——没真查")
    else:
        found = listed_hits(entries, all_text)
        check("no_listed_words", not found, "、".join(found))
        notes.append("泄露检查扫过（名单 %d 条，命中只报类别与行号）" % len(entries))

    total = len(results)
    failed = [n for n, ok, _ in results if not ok]
    for n, ok, d in results:
        if not ok and d:
            print("FAIL %s  <- %s" % (n, d))
    for line in notes:
        print("NOTE", line)
    if failed:
        print("%d/%d 通过，失败：%s" % (total - len(failed), total, ", ".join(failed)))
        return 1
    print("%d/%d 通过：围栏、参数、靶子现读都在，脚本无写死的地址和节号。" % (total, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
