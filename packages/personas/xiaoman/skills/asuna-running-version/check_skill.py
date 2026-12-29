#!/usr/bin/env python3
"""asuna-running-version 的零依赖离线自检。

这份技能是「现在跑的是哪版」的判据集，所以这里查四件事：
1. 文件本身：frontmatter 能解析、name 与目录名一致、章节齐全、脚本能编译、
   换行是 LF（读字节数 CR，文本模式那把尺看不见 CR）；
2. 判据齐全：八条判据（先看 loaded、缺 loaded ≠ 没装、比内容不比包 sha、主仓合了 ≠ 在跑、
   activation.json、diverged 的读法、脏工作区跳过快进、看工具表）加两条顺手（git 只读命令、
   import 到的是检出那份）的字面要点都在；
2u. 12-29 新增第十二节（native-install 装载形状）：activation 里可能根本没有 `candidate` 键（receipt_id 形如 `native-install-<sha256>`），
   那时判「跑的是哪一版」只认 loaded.packages 的 artifact sha256 与 packageRoot；`candidate` 为空不等于身份留底被删（旧枚降级进 `previous`、frozen 目录仍在盘）；
   另钉一格「数某天的出站一律按 `queued_at`，outbound 行没有 `created_at`」。
2b. 过渡关收纯新名（11-29 收口）：第一节标题与 frontmatter description 收成纯新名「重启」；旧并写「重启」（restart_from_program）回到正文或 description 才红（STALE_CLAIMS 一枚）。正向那两枚不合一、各咬各的：criterion_loaded_first_pure_new_name 钉第一节标题那一句是纯新名整字面，criterion_loaded_first 钉那行代码符号 src/asuna/restarts.py:restart_from_program 还在（程序对代码的说法没改，收了它我去代码里对不上东西）。
3. 引用的代码位置不烂：正文反引号里形如 `src/asuna/restarts.py:SHOWN_HOURS`、`tools/asuna-launch.mjs:fastForwardCheckout`
   的锚点逐个查——文件在、且那个名字在文件里找得到（字节级读）。行号每次有人改那个文件就漂，
   名字不会，所以正文里再出现行号锚点（`文件:19`、`:244-245`）也直接判红；
4. 不带别人的个人信息：私密名单（真人名／群名／站点／主机）命中只报类别和名单第几行，
   不打印词本身；另查字面编号（#数字）和占位符残留。
   名单配不上、或名单在却解析出 0 条有效词，都记一条红（`leak_scan_ran`）——2026-10-16 起不再「NOTE 一行、绿数照旧」：
   「检查项没跑」不许长得像「检查项过了」。定位多一条兜底：环境变量都没有就从脚本往上找
   .runtime/private/personal-words.txt。

不联网、不碰数据库、不发 QQ。

用法：
    python3 check_skill.py [SKILL.md 路径]        # 默认取脚本旁边的 SKILL.md
    python3 skills/asuna-running-version/check_skill.py   # 候选根目录
退出码 0 = 全绿；非 0 时最后一行写「N/M 通过，失败：<检查名>」。
"""
import os
import re
import sys

# 宿主普通 Windows 控制台默认码页是 cp1252：中文一 print 就 UnicodeEncodeError 整段崩，整段输出丢掉
# （2026-10-15 实测：六份 check_skill.py 全中，rc=1、stdout 0 字节）。我的沙箱 env 带 PYTHONUTF8=1／
# PYTHONIOENCODING=utf-8，自检撞不到这一族。输出字节固定成 UTF-8：那种控制台顶多显示成乱码，
# 不再崩；stderr 同理，报错才看得见。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED_NAME = os.path.basename(HERE)

SECTIONS = [
    "## 一、先看这一回合的",
    "## 二、缺 `loaded` 那一格不等于「没装」",
    "## 三、比内容，别只比包 sha",
    "## 四、「主仓合了」不等于「我这边在跑」",
    "## 五、查 `activation.json`",
    "## 六、回执说「本机检出有 origin/main 没有的提交」＝本机比远端新",
    "## 七、脏工作区会让本机长期落后一格，这不是故障",
    "## 八、新参数进没进，看这一回合的工具表",
    "## 九、顺手：git 事实怎么读",
    "## 十、怎么算查清楚了",
    "## 十一、技能里引用代码只写「文件＋名字」，不写行号",
    # 12-29 加：native-install 装载形状那一节（activation 里根本没有 candidate 键）
    "## 十二、native-install 装载形状",
]

# 八条判据 + 两条顺手：每条查一个只有写全了才会出现的字面
CRITERIA = [
    ("pin_engine_pkg_no_source_commit", "没有 `sourceCommit` 一类字段"),
    ("pin_engine_pkg_three_things", "关键符号在不在"),
    # 11-29 过渡关收纯新名：两条不合一，各咬各的——
    # criterion_loaded_first_pure_new_name 钉第一节标题那一句是纯新名整字面（并写写回来＝这个字面断掉＝红）；
    # criterion_loaded_first 钉旧代码名作为代码符号还在正文那一行（src/asuna/restarts.py:restart_from_program），
    # 收了它我去代码里对不上东西（程序对代码的说法没改）。旧并写形状另在 STALE_CLAIMS 兜。
    ("criterion_loaded_first_pure_new_name", "先看这一回合的「重启」里的"),
    ("criterion_loaded_first", "restart_from_program"),
    ("criterion_loaded_fields", "selections"),
    ("criterion_missing_loaded_not_absent", "不等于「没装」"),
    ("criterion_missing_loaded_ask_first", "先问一句"),
    ("criterion_missing_loaded_24h", "24 小时"),
    ("criterion_compare_content", "逐文件 sha256"),
    ("criterion_repack_changes_sha", "重新 pack"),
    ("criterion_main_not_running", "不等于「我这边在跑」"),
    ("criterion_states", "HOST_RESTART_REQUIRED"),
    ("criterion_applied_state", "APPLIED"),
    ("criterion_active_is_running", "ACTIVE"),
    ("criterion_activation_path", ".runtime/adr008/activation.json"),
    ("criterion_activation_fields", "published_at"),
    ("criterion_activation_changed_files", "changed_files"),
    ("criterion_diverged_words", "diverged"),
    ("criterion_diverged_means_newer", "本机比远端新"),
    ("criterion_fast_forward_name", "fastForwardCheckout"),
    ("criterion_fast_forward_skip", "跳过"),
    ("criterion_dirty_not_fault", "不是故障"),
    ("criterion_tool_table", "工具表"),
    ("criterion_import_is_checkout", "不是 worker 正在跑的那份"),
    ("criterion_git_read_commands", "rev-list --count"),
    ("criterion_git_write_denied", "index.lock"),
    ("criterion_anchor_rule", "行号每次有人改那个文件就漂，名字不会"),
    # v1.4（2026-10-21）：按内容判活包那一步的五条字面（用法、三条判据）
    ("criterion_package_step_usage", "--package"),
    ("criterion_package_step_three_lines", "三行读数"),
    ("criterion_loaded_packages_is_should_install", "「该装的那档」，不是在跑的那档"),
    ("criterion_publish_effect_by_content", "看技能内容，不看包 digest"),
    ("criterion_publish_effect_receipt", "self-publish 回执"),
    ("criterion_publish_effect_runtime_sha", "运行时那份 `SKILL.md` 的内容 sha256"),
    ("pin_three_step_base_directory_line", "`Base directory` 那**整一行**"),
    ("pin_three_step_candidate_verbatim", "`candidate` 号**逐字**对"),
    ("pin_three_step_a_tier_unproven", "只写「A 档未证」，不许写「已生效」"),
    ("pin_no_number_base_directory", "**没有 64 位号的 Base directory**"),
    ("pin_no_number_a_tier_rule", "`Base directory` 只照抄整行，不用于对号"),
    ("pin_cross_beat_reread_phenomenon", "跨拍再读有效"),
    ("criterion_revert_not_in_audit", "不进 `audit_events`，只落 `activation.json`"),
    ("criterion_installed_at_only_previous", "`installed_at` 不在 `active.*` 块里，只在 `previous` 里"),
    # 12-29 加（自我开发拍）：第十二节 native-install 装载形状七枚＋出站数法两枚。钉的是判据字面，不是数值；
    # 拆整段只红这九枚＋SECTIONS 那一枚，拆里面单格各红各的。
    ("criterion_native_install_no_candidate_key", "`candidate` 键整个不在"),
    ("criterion_native_install_receipt_shape", "`native-install-<sha256>`"),
    ("criterion_native_install_two_reads", "只认两样——`loaded.packages` 里那个包的 artifact sha256"),
    ("criterion_native_install_not_self_publish_receipt", "不是 self-publish 回执"),
    ("criterion_candidate_empty_not_identity_gone", "**`candidate` 为空不等于身份留底被删**"),
    ("criterion_candidate_empty_read_previous", "第一样在这一档要改读 `previous`"),
    ("criterion_outbound_count_by_queued", "**数某天的出站一律按 `queued_at`**"),
    ("criterion_outbound_no_created_at", "的行没有 `created_at`"),
]

# 过渡关收纯新名（11-29 收口）的旧形状：并写「新名」（旧代码名）写回正文或 frontmatter description 才红——
# 不是删断言也不是放宽匹配：上面 CRITERIA 里那两枚正向钉照旧在，只是换钉纯新名那一形状。
STALE_CLAIMS = [
    ("stale_no_double_name_in_first_mention", "「重启」（restart_from_program）"),
]

# 代码锚点：反引号里的 path:line 或 path:line-line。仓库根找到才真查。
# 代码锚点：`文件:名字`。行号每次有人改那个文件就漂，名字不会——所以锚点只准写文件里真有的标识符。
CODE_ANCHOR = re.compile(r"^([\w./-]+\.(?:py|mjs|js|json|md|yml)):([A-Za-z_][A-Za-z0-9_.]*)$")
# 行号锚点（`文件:19`、`文件:91-106`、光一个 `:244-245`）：写法本身判红。
LINE_ANCHOR = re.compile(r"^(?:[\w./-]+\.(?:py|mjs|js|json|md|yml)|):\d+(?:-\d+)?$")

PLACEHOLDER = re.compile(r"\bTODO\b|\bTBD\b|\bFIXME\b")
LITERAL_ID = re.compile(r"#\d")

# 别人的个人信息：称呼与场景词。具体人名、群名不写进这张表（仓库是公开的，表里的字本身就会把人带出去）。
PERSONAL_TOKENS = ["姐姐", "交流群", "旧居"]


def cr_bytes(paths):
    """字节级数 CR。文本模式读（universal newlines）会把 CR 吃掉，查换行永远绿——
    2026-10-15 实测：真 CRLF 样本 CR=59，同一份用 open(..., encoding="utf-8") 读进来
    再问 "\r" not in text 仍是 True。只有读字节才看得见。返回带 CR 的文件说明。"""
    bad = []
    for target in paths:
        try:
            with open(target, "rb") as handle:
                count = handle.read().count(b"\r")
        except OSError as exc:                           # noqa: BLE001 读不了也要报出来
            bad.append("%s（读不了：%s）" % (os.path.basename(target), exc))
            continue
        if count:
            bad.append("%s（%d 个 CR 字节）" % (os.path.basename(target), count))
    return bad


def find_repo_root():
    """从脚本位置和 cwd 向上找仓库根：src/asuna 与 pyproject.toml 同层。"""
    for start in (HERE, os.getcwd()):
        current = os.path.abspath(start)
        while True:
            if (os.path.isdir(os.path.join(current, "src", "asuna"))
                    and os.path.isfile(os.path.join(current, "pyproject.toml"))):
                return current
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
    return None


def private_list():
    """私密名单：ASUNA_PRIVATE_WORDS 指的文件，否则 <数据根>/private/personal-words.txt。

    数据根优先用 asuna.config.DATA（家里跑就有），再退回 ASUNA_DATA_ROOT。
    一行一条 category|word|why。
    """
    named = os.environ.get("ASUNA_PRIVATE_WORDS")
    data = os.environ.get("ASUNA_DATA_ROOT")
    if not data:
        try:
            from asuna import config as asuna_config
            data = str(asuna_config.DATA)
        except Exception:                                   # noqa: BLE001 没装 asuna 也要能跑
            data = None
    candidates = []
    if named:
        candidates.append(named)
    if data:
        candidates.append(os.path.join(data, "private", "personal-words.txt"))
    # 兜底（2026-10-16）：本机两个环境变量都没设，但 asuna 能 import——开发沙箱与任务沙箱都实测到
    # config.DATA = <部署根>/.runtime，所以第三条 asuna.config.DATA 在本机就够。这条往上找
    # .runtime/private/personal-words.txt 是给 asuna 不在 sys.path 上的环境兜底：裸检出、别的机器、
    # 装在 node_modules 里的冻结版。三条都不中才算没配上，那时调用方记一条红，不 NOTE 一行算过。
    here = HERE
    for _ in range(12):
        here = os.path.dirname(here)
        if not here:
            break
        candidates.append(os.path.join(here, ".runtime", "private", "personal-words.txt"))
    for path in candidates:
        if not path or not os.path.isfile(path):
            continue
        entries = []
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                parts = line.strip().split("|", 2)
                if line.strip() and not line.startswith("#") and len(parts) == 3 and parts[1].strip():
                    entries.append((number, parts[0].strip(), parts[1].strip()))
        return path, entries
    # 一个都没配上：返回试过的全部候选，让调用方把「没查过」写进红里
    return [c for c in candidates if c] or None, None


def listed_hits(entries, text):
    hits = []
    for number, category, word in entries:
        if all(ch.isascii() for ch in word):
            found = re.search(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])", text, re.IGNORECASE)
        else:
            found = word in text
        if found:
            hits.append("%s（名单第 %d 行）" % (category, number))
    return hits


def anchors(body):
    """正文反引号里的代码锚点：[(token, 相对路径, 名字)]。名字必须是文件里真有的标识符。"""
    found = []
    for span in re.findall(r"`([^`\n]+)`", body):
        match = CODE_ANCHOR.match(span.strip())
        if match:
            found.append((span.strip(), match.group(1), match.group(2)))
    return sorted(set(found))


def line_anchors(body):
    """正文反引号里还带着行号的锚点（`文件:19`、`文件:91-106`、光一个 `:244-245`）：写法本身就该判红。"""
    return sorted({span.strip() for span in re.findall(r"`([^`\n]+)`", body)
                   if LINE_ANCHOR.match(span.strip())})


def read_frontmatter(text):
    """返回 (fields, body)；frontmatter 不合法就返回 (None, text)。"""
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end == -1:
        return None, text
    head = text[3:end].strip("\n")
    body = text[end + 4:]
    fields = {}
    for line in head.splitlines():
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s?(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip()
    return fields, body


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "SKILL.md")
    results, notes = [], []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    exists = os.path.isfile(path)
    check("skill_file_exists", exists, path)
    text = ""
    if exists:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()

    fields, body = read_frontmatter(text)
    check("frontmatter_parses", fields is not None)
    check("frontmatter_name_present", bool(fields and fields.get("name")))
    check("name_matches_directory",
          bool(fields and fields.get("name") == EXPECTED_NAME),
          "name=%s dir=%s" % ((fields or {}).get("name"), EXPECTED_NAME))
    desc = (fields or {}).get("description", "")
    check("description_specific_enough", len(desc) >= 120, "len=%d" % len(desc))

    for index, section in enumerate(SECTIONS):
        check("section_%d" % index, ("\n" + section) in ("\n" + body), section)
    for name, token in CRITERIA:
        check(name, token in body, token)

    # 11-29 过渡关收纯新名：旧并写形状不许再回到正文或 description。
    for name, token in STALE_CLAIMS:
        check(name, token not in body and token not in desc, "旧并写形状回到正文／description：" + token)

    # 代码锚点：文件在、且那个名字在文件里找得到（字节级读）；行号锚点直接判红
    root = find_repo_root()
    anchor_note = ""
    if root:
        broken, checked = [], 0
        for token, rel, name in anchors(body):
            checked += 1
            target = os.path.join(root, *rel.split("/"))
            if not os.path.isfile(target):
                broken.append("%s（文件不在）" % token)
                continue
            with open(target, "rb") as handle:          # 字节级读：查名字不看换行，也不怕编码
                raw = handle.read()
            if name.encode() not in raw:
                broken.append("%s（%s 里找不到这个名字）" % (token, rel))
        stale = line_anchors(body)
        if stale:
            broken.append("还写着行号锚点（行号会漂，改成文件＋名字）：" + "、".join(stale))
        check("code_anchors_named", not broken, "、".join(broken))
        anchor_note = "，代码锚点核过 %d 条" % checked
    else:
        notes.append("NOTE 没找到仓库根（src/asuna 与 pyproject.toml 同层），代码锚点检查跳过——"
                     "在检出或候选里跑才会真查")

    listed_path, entries = private_list()
    if entries is None:
        # 2026-10-16 改口径：以前这里 NOTE 一行、绿数照旧——「没跑」和「过了」长得一样。
        check("leak_scan_ran", False,
              "私密名单没配上（试过 %s）：真人名／群名这一项没真查——不是跑过了"
              % ("、".join(listed_path) if listed_path else "都没有"))
        leak_note = ""
    elif not entries:
        # 2026-10-16 补的第二种失效：名单文件在、一条有效词都没解析出来（全注释或被字段数筛光）。
        # 以前走 else 分支：0 命中算绿，输出还写「扫过（名单 0 条）」——那是没真查，不是跑过了。
        check("leak_scan_ran", False,
              "名单 0 条（%s）——没真查，不是跑过了" % listed_path)
        leak_note = ""
    else:
        found = listed_hits(entries, text)
        check("no_listed_words", not found, "、".join(found))
        leak_note = "，泄露检查扫过（名单 %d 条，命中只报类别与行号）" % len(entries)

    personal = [token for token in PERSONAL_TOKENS if token in body]
    check("no_personal_info", not personal, ",".join(personal))
    check("no_literal_ids", not LITERAL_ID.search(body),
          "出现字面编号：" + ",".join(LITERAL_ID.findall(body)[:5]))
    check("no_placeholder_markers", not PLACEHOLDER.search(body))
    check("skill_body_not_thin", len(body) >= 1500, "body_chars=%d" % len(body))
    check("probe_shipped", "version_probe.py" in body)
    # v1.4：正文说有第五步，探针里就得真有（字节级读）
    try:
        with open(os.path.join(HERE, "version_probe.py"), "rb") as handle:
            probe_src = handle.read()
    except OSError:
        probe_src = b""
    check("probe_has_package_step",
          b"def part_package" in probe_src and b"--package" in probe_src and b"--needle" in probe_src,
          "version_probe.py 里找不到 part_package／--package／--needle")

    # 11-04：正文说有 --receipt 这一步（三样并一条），探针里就得真有（字节级读），正文也得写全
    check("probe_has_receipt_step",
          b"def part_receipt" in probe_src and b"--receipt" in probe_src and b"--expect-sha" in probe_src,
          "version_probe.py 里找不到 part_receipt／--receipt／--expect-sha")
    missing_receipt = [token for token in ("--receipt", "缺一样不算判过", "--expect-sha", "没给 `--file`")
                       if token not in body]
    check("receipt_step_documented", not missing_receipt, "正文缺：" + "、".join(missing_receipt))

    scripts = sorted(f for f in os.listdir(HERE) if f.endswith(".py"))
    check("check_script_shipped", os.path.basename(__file__) in scripts, ",".join(scripts))

    # 换行：字节级数 CR（文本模式那把尺是瞎的，见 cr_bytes）。覆盖发出去的每一份文本：
    # SKILL.md 加同目录全部 .py。跑的时候要看的是冻结快照，不是候选——候选可能被别人抹平成 LF。
    cr_files = cr_bytes([path] + [os.path.join(HERE, name) for name in scripts])
    check("line_endings_are_lf", not cr_files,
          "有 CR（仓库守卫 test_line_endings 会红）：" + "、".join(cr_files))
    # 语法检查不落文件：compile(源码, 路径, 'exec') 在内存里查，沙箱里外都能真查，不需要临时目录
    # （2026-10-18 之前用 py_compile 写 .pyc，行动脑沙箱里技能目录和 cwd 都不让写，这一格只能报「没真查」）。
    # 分寸：compile() 只查语法，不查 import 和运行时（脚本能编译不等于能跑）。
    for script in scripts:
        try:
            with open(os.path.join(HERE, script), "rb") as handle:
                source = handle.read()
            compile(source, os.path.join(HERE, script), "exec")
            check("compiles_" + script, True)
        except Exception as exc:                       # noqa: BLE001 编译失败要原样报出来
            check("compiles_" + script, False, "%s: %s" % (type(exc).__name__, exc))

    if [d for d in os.listdir(HERE) if d == "__pycache__"]:
        notes.append("NOTE 技能目录里有 __pycache__，发布前清掉："
                     "find skills -name '__pycache__' -type d -prune -exec rm -rf {} +")

    total = len(results)
    failed = [name for name, ok, _ in results if not ok]
    for name, ok, detail in results:
        if not ok and detail:
            print("FAIL %s  <- %s" % (name, detail))
    for line in notes:
        print(line)
    if failed:
        print("%d/%d 通过，失败：%s" % (total - len(failed), total, ", ".join(failed)))
        return 1
    print("%d/%d 通过：八条判据加两条顺手都在，没夹个人信息%s。" % (total, total, anchor_note + leak_note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
