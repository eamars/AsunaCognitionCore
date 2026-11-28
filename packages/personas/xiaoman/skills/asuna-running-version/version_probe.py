#!/usr/bin/env python3
"""asuna-running-version 的探针：只读，回答「现在跑的是哪版」。

四段，全是读，不写任何东西：

1. 监工那次重启记下的实况（<data>/restart/last.json）：result、checkout、loaded
2. 发布选择（<adr008>/activation.json）：每个 project 的 state／candidate／published_at／changed_files，
   以及 active（上次真跑起来的那份）
3. 内容比对：把检出的源码和在跑那份（selection 的 workerPath／packageRoot）逐文件比 sha256
4. git 事实：HEAD、本机记的 origin/main、GitHub 上的 main、落后／超前几笔、有没有未提交的改动

用法：
    python3 version_probe.py                      # 自动找（asuna.config 的 ROOT／DATA，或环境变量）
    python3 version_probe.py --repo <检出根> --data <数据根> --project core
退出码 0 = 四段都跑到了（内容不同、落后几笔都不算错，是要我读的数）；
1 = 该找到的东西没找到（会说清哪一段缺）。

第五步（2026-10-21 加，按内容判活包，只读）：
    python3 version_probe.py --package xiaoman --file skills/asuna-running-version/version_probe.py --needle part_package
只跑这一步、不跑上面四段。输入一个包名（project：xiaoman／core／napcat-qq／dsh-peer／agent-line），
输出三行读数＋读的时刻（UTC 原始值＋ +13／+8 两种换算）：
  1. activation.json 的 active.<项目>：sha256、state、activated_at
  2. 运行时那份文件（active 的 packageRoot 下的 --file）：sha256、字节数
     --file 两种写法都试（2026-10-27 修）：包内相对 packageRoot（skills/<技能>/SKILL.md），或仓库相对
     （packages/cognition-core/skills/<技能>/SKILL.md）。packageRoot 本身已经指到包自己那一层，仓库相对
     那条照拼会成双层目录、报「找不到」（当天实测 rc=1）；两种都读不到时把试过的两条全打出来。
  3. --needle 字面在不在（可重复传；字面按 UTF-8 字节匹配）
退出码：0 = 三行都读到（needle 在，或没传）；1 = 该读的没读到（没 activation／没这个项目／文件不在）；
3 = 都读到了但某个 needle 不在（这是读数，不是故障）。

第六步（加 --receipt，只读）：「判这次发布生效没」的三样并成一条命令：
    python3 version_probe.py --receipt --package xiaoman --file skills/<技能>/SKILL.md --needle <只有新版才带的字面> [--expect-sha <改后的 sha 前缀>]
一次打出：
  1. activation.json 该项目的 candidate／previous（selection 与 active 并排，两边 candidate 一致才算落到 ACTIVE）；
  2. 最近一次 self-publish 回执（receipt_id、published_at、changed_files、origin、content_check、boot_probe、
     reason 前段），读的是 activation.json 里 selection 那格自带的那份；
  3. 运行时那份 --file 的内容 sha256／字节数，needle 在不在，--expect-sha 对得上对不上。
末尾一行三样各写「通过／不通过／没给」，缺一样不算判过。退出码：0 = 三样都读到且都通过；1 = 该读的没读到；
3 = 都读到了但 needle 不在或 sha 对不上或 selection 与 active 不一致（读数，不是故障）。没给 --file 时第三样写「没给」，
退出码仍按前两样算，但文字里明说这不算判过。
判据来源（读数时别读错，同样写在 SKILL.md 第五节）：
  - launch.json 的 installed（loaded.packages 就读它）报的是「该装的那档」，不是在跑的那档；
  - 被退回（supervisor 退回上一档）的重启不进 audit_events，只落 activation.json；
  - installed_at 不在 active.* 块里，只在 previous 里；判「刚装的」用 activated_at＋包目录 mtime。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

# 宿主普通 Windows 控制台默认码页是 cp1252：中文一 print 就 UnicodeEncodeError 整段崩
# （2026-10-15 实测）。我的沙箱 env 带 PYTHONUTF8=1／PYTHONIOENCODING=utf-8，自检撞不到这一族。
# 输出字节固定成 UTF-8：那种控制台顶多显示成乱码，不再崩；stderr 同理，报错才看得见。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

PROJECT_SRC = {                      # 检出里对应的位置
    "core": ("src",),
    "xiaoman": ("packages/personas/xiaoman",),
}


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def find_roots():
    """检出的 ROOT 与这个 profile 的 DATA：能用 asuna.config 就用它，否则退回环境变量。"""
    try:
        from asuna import config as asuna_config
        return str(asuna_config.ROOT), str(asuna_config.DATA)
    except Exception:                                  # noqa: BLE001 没装 asuna 也要能跑
        pass
    data = os.environ.get("ASUNA_DATA_ROOT")
    repo = os.environ.get("ASUNA_REPO")
    if data and repo:
        return repo, data
    return None, data


def git(repo, *args):
    try:
        done = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=120)
    except Exception as exc:                           # noqa: BLE001 git 不在也要能报清楚
        return 1, "", str(exc)
    return done.returncode, (done.stdout or "").strip(), (done.stderr or "").strip()


def section(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        return None
    except ValueError as exc:
        return {"_坏在哪": "%s: %s" % (type(exc).__name__, exc)}


def part_restart(data):
    section("1. 监工记下的那次重启（<data>/restart/last.json）")
    record = read_json(os.path.join(data, "restart", "last.json"))
    if record is None:
        print("没有这份记录：这台机器上还没有过被监工记下的重启。")
        print("这一格缺 ≠ 没装：「重启」（restart_from_program）只在有记录且起来不到 24 小时时才给我。")
        return False
    print("down_at:", record.get("down_at"), " back_at:", record.get("back_at"))
    print("result:", record.get("result"), " rung:", record.get("rung"), " asked:", record.get("asked"))
    print("checkout:", json.dumps(record.get("checkout"), ensure_ascii=False))
    print("  diverged = 本机比远端新（或分叉），不是没装；changed_files = 有未提交改动，跳过快进")
    loaded = record.get("loaded")
    if not loaded:
        print("loaded: 这一格是空的（那次没记上）")
        return False
    print("loaded.commit:", loaded.get("commit"))
    print("loaded.packages:")
    for name, digest in sorted((loaded.get("packages") or {}).items()):
        print("   %-42s %s" % (name, digest))
    print("loaded.selections:")
    for project, value in sorted((loaded.get("selections") or {}).items()):
        print("   %-12s %s" % (project, json.dumps(value, ensure_ascii=False)))
    return True


def part_activation(data, project):
    section("2. 发布选择（<adr008>/activation.json）")
    path = os.path.join(data, "adr008", "activation.json")
    activation = read_json(path)
    if activation is None:
        print("找不到", path)
        return None
    print("文件:", path)
    for project_id, value in sorted((activation.get("projects") or {}).items()):
        mark = "  <= 我关心的" if project_id == project else ""
        print("%s: state=%s candidate=%s published_at=%s changed_files=%d%s"
              % (project_id, value.get("state"), str(value.get("candidate"))[:12],
                 value.get("published_at"), len(value.get("changed_files") or []), mark))
    active = activation.get("active") or {}
    print("\nactive（上次真跑起来的那份）：")
    for project_id, value in sorted(active.items()):
        print("%s: state=%s sha256=%s activated_at=%s"
              % (project_id, value.get("state"), str(value.get("sha256"))[:12], value.get("activated_at")))
    return (activation.get("projects") or {}).get(project)


def part_content(repo, project, selection):
    section("3. 内容比对：检出的源码 vs 在跑那份（逐文件 sha256）")
    if not selection:
        print("activation.json 里没有这个 project，跳过。")
        return True
    where = selection.get("workerPath") or selection.get("packageRoot")
    if not where or not os.path.isdir(where):
        print("在跑那份的目录找不到：", where)
        return False
    src_dirs = [os.path.join(repo, *PROJECT_SRC.get(project, ())) ] if project in PROJECT_SRC else []
    src = os.path.join(src_dirs[0], "asuna") if project == "core" else src_dirs[0]
    run = os.path.join(where, "asuna") if project == "core" else where
    if not os.path.isdir(src) or not os.path.isdir(run):
        print("比不了：", src, os.path.isdir(src), run, os.path.isdir(run))
        return False
    def walk(base):
        found = {}
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".tmp", "node_modules")]
            for name in filenames:
                full = os.path.join(dirpath, name)
                found[os.path.relpath(full, base)] = sha256(full)
        return found
    left, right = walk(src), walk(run)
    common = sorted(set(left) & set(right))
    diff = [name for name in common if left[name] != right[name]]
    print("检出:", src)
    print("在跑:", run)
    print("可比文件 %d，内容不同 %d" % (len(common), len(diff)))
    for name in diff[:20]:
        print("   不同:", name)
    only_left = sorted(set(left) - set(right))
    only_right = sorted(set(right) - set(left))
    if only_left:
        print("只在检出里有（%d）：%s" % (len(only_left), "、".join(only_left[:12])))
    if only_right:
        print("只在跑的那份里有（%d）：%s" % (len(only_right), "、".join(only_right[:12])))
    return True


def part_git(repo):
    section("4. git 事实（只读命令；检出对我不可写）")
    if not repo or not os.path.isdir(os.path.join(repo, ".git")):
        print("找不到检出仓库：", repo)
        return False
    head = git(repo, "rev-parse", "--short", "HEAD")[1]
    local_origin = git(repo, "rev-parse", "--short", "refs/remotes/origin/main")[1]
    remote = git(repo, "ls-remote", "origin", "refs/heads/main")[1]
    remote_sha = remote.split()[0][:8] if remote else "?"
    behind = git(repo, "rev-list", "--count", "HEAD..refs/remotes/origin/main")[1]
    ahead = git(repo, "rev-list", "--count", "refs/remotes/origin/main..HEAD")[1]
    print("HEAD:", head, " 本机记的 origin/main:", local_origin, " GitHub 上的 main:", remote_sha)
    print("落后本机记的 origin/main:", behind, "笔；超前:", ahead, "笔")
    print("（远端真值看 ls-remote；本机记的 origin/* 只在宿主 fetch 时才动，可能是旧的）")
    dirty = git(repo, "status", "--porcelain", "--untracked-files=no")[1]
    print("未提交的改动：%d 个文件" % (len([line for line in dirty.split("\n") if line.strip()])))
    for line in [line for line in dirty.split("\n") if line.strip()][:10]:
        print("   ", line)
    print("脏工作区 → 启动器的 fastForwardCheckout 会跳过快进（changed_files），不覆盖不报错：本机长期落后一格不是故障。")
    return True


def clock_lines(now=None):
    """读的时刻：一条原始 UTC ＋ +13／+8 两种换算（偏移量写明，不借本机钟面）。"""
    utc = now or datetime.now(timezone.utc)
    raw = utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    return raw, {
        13: (utc + timedelta(hours=13)).strftime("%m-%d %H:%M:%S"),
        8: (utc + timedelta(hours=8)).strftime("%m-%d %H:%M:%S"),
    }


def package_file_forms(root, relfile):
    """--file 的两条写法，按顺序试（2026-10-27 修的双层目录）。返回 [(写法, 拼出来的路径)]。

    1) 照 --file 原样拼到 packageRoot 下；
    2) 原样以 packages/ 开头 → 剥掉 packages/<…>/ 前缀再拼，一层（packages/cognition-core/）和
       两层（packages/personas/xiaoman/）按这个顺序都试，先中先读：core 的 packageRoot 本身已以
       packages/cognition-core 结尾（冻结快照那份），宿主装的那份是 …/node_modules/@asuna/cognition-core，
       照仓库相对拼就是双层目录 → 「找不到」rc=1（2026-10-27 实测）。
       原样已在包内 → 反过来补上 packages/<packageRoot 末级目录>/（末级像包名才补：冻结快照那一级的
       末级是 cognition-core 这样的名字，而人格包快照那一级是 64 位候选 id，补出来不是仓库路径）。
    一条都读不到时，返回的这些正是该给我看的候选路径（全打出来，别只报第一条）。
    """
    rel = relfile.replace("\\", "/").lstrip("/")
    forms = [rel]
    if rel.startswith("packages/"):
        for depth in (1, 2):        # 一层 packages/cognition-core/ 与两层 packages/personas/xiaoman/ 都试
            alt = re.sub(r"^packages/(?:[^/]+/){%d}" % depth, "", rel, count=1)
            if alt and alt != rel and alt not in forms:
                forms.append(alt)
    else:
        tail = (root or "").replace("\\", "/").rstrip("/").split("/")[-1]
        if re.fullmatch(r"[a-z][a-z0-9-]{1,30}", tail):
            forms.append("packages/%s/%s" % (tail, rel))
    return [(form, os.path.join(root, *form.split("/"))) for form in forms]


def part_package(data, project, relfile, needles):
    """按内容判活包：三行读数＋读的时刻。返回退出码 0／1／3。

    判据来源（别读错）：
    - launch.json 的 installed（loaded.packages 读它）报的是「该装的那档」，不是在跑的那档；
    - 被退回的重启不进 audit_events，只落 activation.json（所以要看 active 块，不看审计）；
    - installed_at 不在 active.* 块里（只在 previous 里）；判「刚装的」用 activated_at＋包目录 mtime。
    """
    raw, shifted = clock_lines()
    section("5. 按内容判活包：%s" % project)
    print("读的时刻：UTC %s → UTC+13 %s ／ UTC+8 %s（同一个 UTC 读数的两种换算）" % (raw, shifted[13], shifted[8]))
    activation = read_json(os.path.join(data, "adr008", "activation.json"))
    if not activation or "_坏在哪" in activation:
        print("读不到 activation.json：", activation)
        return 1
    active = (activation.get("active") or {}).get(project)
    if not active:
        print("activation.json 的 active 里没有 %s（可选的：%s）" % (project, "、".join(sorted(activation.get("active") or {}))))
        return 1
    print("1) active.%s: sha256=%s state=%s activated_at=%s"
          % (project, active.get("sha256"), active.get("state"), active.get("activated_at")))
    root = active.get("packageRoot")
    forms = package_file_forms(root, relfile) if root and relfile else []
    hit = next((form for form in forms if os.path.isfile(form[1])), None)
    if not hit:
        print("2) 运行时那份文件找不到。试过的写法（packageRoot=%s）：" % root)
        for form, joined in forms:
            print("     %s → %s" % (form, joined))
        if len(forms) < 2:
            print("     只试了这一条：--file 已是包内相对，而 packageRoot 末级不像包名，拼不出仓库相对那一条。")
        return 1
    used, target = hit
    with open(target, "rb") as handle:
        blob = handle.read()
    print("2) 运行时 %s: sha256=%s 字节=%d" % (used, hashlib.sha256(blob).hexdigest(), len(blob)))
    if used != relfile.replace("\\", "/").lstrip("/"):
        print("   （--file 原样那条没读到，读到的是同一包的另一种写法）")
    missing = []
    if not needles:
        print("3) needle: 没传（--needle <字面>）")
    for needle in needles:
        count = blob.count(needle.encode("utf-8"))
        print("3) needle %r: %s（出现 %d 处）" % (needle, "在" if count else "不在", count))
        if not count:
            missing.append(needle)
    # 旁注：判「刚装的」要的两样（installed_at 不在 active 块里）
    try:
        mtime = datetime.fromtimestamp(os.path.getmtime(root), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except OSError:
        mtime = "读不到"
    print("旁注：包目录 mtime（UTC）%s；installed_at 只在 previous 里：%s" % (mtime, (active.get("previous") or {}).get("installed_at")))
    selected = ((activation.get("projects") or {}).get(project) or {})
    if selected.get("sha256") and selected.get("sha256") != active.get("sha256"):
        print("旁注：selection 与 active 的 sha256 不同——发布了但还没跑起来（selection state=%s）" % selected.get("state"))
    return 3 if missing else 0


def part_receipt(data, project, relfile, needles, expect_sha):
    """「判这次发布生效没」三样并一条：activation（candidate／previous）＋最近 self-publish 回执＋指定文件内容 sha／needle。"""
    raw, shifted = clock_lines()
    section("6. 判「这次发布生效没」三样并一条：%s" % project)
    print("读的时刻：UTC %s → UTC+13 %s ／ UTC+8 %s（同一个 UTC 读数的两种换算）" % (raw, shifted[13], shifted[8]))
    activation = read_json(os.path.join(data, "adr008", "activation.json"))
    if not activation or "_坏在哪" in activation:
        print("读不到 activation.json：", activation)
        return 1
    selected = (activation.get("projects") or {}).get(project)
    active = (activation.get("active") or {}).get(project)
    if not selected or not active:
        print("activation.json 里没有 %s（projects 可选：%s；active 可选：%s）"
              % (project, "、".join(sorted(activation.get("projects") or {})), "、".join(sorted(activation.get("active") or {}))))
        return 1
    previous = selected.get("previous") or {}
    same = bool(selected.get("candidate")) and selected.get("candidate") == active.get("candidate")
    print("\n【第一样】activation.json")
    print("  selection(projects.%s): state=%s candidate=%s" % (project, selected.get("state"), selected.get("candidate")))
    print("                         published_at=%s activated_at=%s" % (selected.get("published_at"), selected.get("activated_at")))
    print("  previous: candidate=%s published_at=%s" % (previous.get("candidate"), previous.get("published_at")))
    print("  active(真跑起来的): state=%s candidate=%s activated_at=%s" % (active.get("state"), active.get("candidate"), active.get("activated_at")))
    print("  selection.candidate %s active.candidate，selection.state=%s" % ("==" if same else "!=", selected.get("state")))
    first_ok = same and selected.get("state") == "ACTIVE"
    receipt = selected
    print("\n【第二样】最近一次 self-publish 回执（activation.json 里 selection 那格自带）")
    print("  receipt_id: %s" % receipt.get("receipt_id"))
    print("  published_at: %s  content_check: %s  content_scan: %s" % (receipt.get("published_at"), receipt.get("content_check"), receipt.get("content_scan")))
    origin = receipt.get("origin") or {}
    print("  origin: task_id=%s unattended=%s" % (origin.get("task_id"), origin.get("unattended")))
    changed = receipt.get("changed_files") or []
    print("  changed_files(%d): %s" % (len(changed), "、".join(changed)))
    print("  deleted_files: %s" % ("、".join(receipt.get("deleted_files") or []) or "无"))
    probe = receipt.get("boot_probe") or {}
    print("  boot_probe.exit_code: %s" % probe.get("exit_code"))
    print("  reason（前 300 字）: %s" % str(receipt.get("reason") or "")[:300])
    second_ok = bool(receipt.get("receipt_id"))
    third = "没给"
    code = 0
    print("\n【第三样】运行时那份文件内容")
    if not relfile:
        print("  没给 --file：这一样没读，不算判过。")
    else:
        root = active.get("packageRoot")
        forms = package_file_forms(root, relfile) if root else []
        hit = next((form for form in forms if os.path.isfile(form[1])), None)
        if not hit:
            print("  运行时那份文件找不到。试过的写法（packageRoot=%s）：" % root)
            for form, joined in forms:
                print("     %s → %s" % (form, joined))
            third, code = "不通过（文件找不到）", 1
        else:
            used, target = hit
            with open(target, "rb") as handle:
                blob = handle.read()
            digest = hashlib.sha256(blob).hexdigest()
            print("  运行时 %s: sha256=%s 字节=%d" % (used, digest, len(blob)))
            in_changed = any(used == c or used.endswith(c) or c.endswith(used) for c in changed)
            print("  这个文件在回执 changed_files 里：%s" % ("是" if in_changed else "否（上一次发布没动它，读到的是更早的那份）"))
            bad = []
            if expect_sha:
                ok_sha = digest.startswith(expect_sha.lower())
                print("  --expect-sha %s：%s" % (expect_sha, "对得上" if ok_sha else "对不上"))
                if not ok_sha:
                    bad.append("sha")
            else:
                print("  --expect-sha 没给：sha 只报读数，没对照。")
            for needle in needles:
                count = blob.count(needle.encode("utf-8"))
                print("  needle %r: %s（出现 %d 处）" % (needle, "在" if count else "不在", count))
                if not count:
                    bad.append("needle " + needle)
            if not needles:
                print("  needle 没传（--needle <字面>）")
            if bad:
                third, code = "不通过（%s）" % "、".join(bad), 3
            elif needles or expect_sha:
                third = "通过"
            else:
                third = "没对照（没给 --needle 也没给 --expect-sha，只有读数）"
    print("\n三样：1 activation —— %s；2 回执 —— %s；3 内容 —— %s"
          % ("通过" if first_ok else "不通过（selection 与 active 不一致或 state 不是 ACTIVE）",
             "通过" if second_ok else "不通过（没有 receipt_id）", third))
    print("缺一样不算判过；“没给”“没对照”不算通过。")
    if code:
        return code
    if not first_ok:
        return 3
    return 0 if second_ok else 1


def main():
    parser = argparse.ArgumentParser(description="现在跑的是哪版（只读探针）")
    parser.add_argument("--repo", help="检出的根目录（默认从 asuna.config.ROOT 或 ASUNA_REPO 找）")
    parser.add_argument("--data", help="这个 profile 的数据根（默认 asuna.config.DATA 或 ASUNA_DATA_ROOT）")
    parser.add_argument("--project", default="core", help="要比内容的 project（默认 core）")
    parser.add_argument("--package", help="按内容判活包：包名（project）。只跑第五步，不跑前四段")
    parser.add_argument("--file", help="配合 --package：运行时那份里要读的文件，两种写法都试：包内相对 packageRoot"
                                       "（skills/<技能>/SKILL.md），或仓库相对（packages/cognition-core/skills/<技能>/SKILL.md）")
    parser.add_argument("--needle", action="append", default=[], help="配合 --package：要找的字面，可重复")
    parser.add_argument("--receipt", action="store_true", help="配合 --package：把「判这次发布生效没」三样并成一条（activation＋最近 self-publish 回执＋文件 sha／needle）")
    parser.add_argument("--expect-sha", help="配合 --receipt：运行时那份 --file 的 sha256 要以这串开头")
    args = parser.parse_args()
    found_repo, found_data = find_roots()
    repo = args.repo or found_repo
    data = args.data or found_data
    print("repo =", repo or "（没找到）")
    print("data =", data or "（没找到）")
    if not data:
        print("没有数据根就什么都查不到：带 --data <数据根> 再跑。")
        return 1
    if args.receipt:
        if not args.package:
            print("--receipt 要配 --package <项目名>（--file 可选，不给就第三样写「没给」）")
            return 1
        return part_receipt(data, args.package, args.file, args.needle, args.expect_sha)
    if args.package:
        if not args.file:
            print("--package 要配 --file <相对 packageRoot 的路径>")
            return 1
        return part_package(data, args.package, args.file, args.needle)
    ok = []
    ok.append(part_restart(data))
    selection = part_activation(data, args.project)
    ok.append(part_content(repo or "", args.project, selection))
    ok.append(part_git(repo or ""))
    print("\n读法：state 只有 ACTIVE 是在跑；包 sha 会变，比内容要比文件；"
          "checkout 的 diverged／changed_files 都不是「没装」。")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
