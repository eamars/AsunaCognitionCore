#!/usr/bin/env python3
"""drive-tab5 的零依赖离线自检（只有读头那一格要 PyYAML）。

查五件事：
1. 头：真 YAML 解析器读（yaml.safe_load，取第一个 --- 到下一个 --- 之间），不用宽容正则；解析抛错、name 与目录名
   不一致、description 为空／超 1024／带尖括号／缺「现读」字样、缺「不是接口清单」、缺「报」、值里带 ASCII「冒号＋空格」，各记一条红。
   这台机没有 PyYAML 记红（没真查不许长得像过了）。
2. 正本要点：正文按「## 」切节，每组的钉**只在它那一条节里判**（节名找不到 → 那一组全红并写明找不到节）。删掉哪一节只红那一组的钉，
   各组互为反证、不合成一发。注意装载侧同款切法里「## 标题」那一行归上一节，所以钉只押节正文，不押标题字面。
3. 反向闸（有判别力的那种，不是装饰）：
   - `endpoint_tokens_within_budget`：反引号里像端点的 token 去重后不许超过 30 个——把设备索引整张贴进这本，
     就是这本自己反对的那件事（「这一本是方法论，不是接口清单」）。
   - `f_state_ports_all_named`：第五节那一档的口名逐个在场（少一个口名＝下一次少报一个要报备的口）。
   - `g_lesson_two_times_present`：第六节那两枚时刻与收回后的字面同时在场（时刻或数值被改掉＝那课就没凭据了）。
   - `d_datapoint_pair_present`：第四节里 `f86bf3c-dirty` 与「不是常量表」必须同节在场（把版本号摘掉、留下表，表就变成常量表）。
   - `no_hardcoded_index_count`：正文不许把「索引／接口 ＋ 几百条」写成规格。
   - `no_task_prefixed_file`：正文不写 `/task/某个文件.md` 这种绝对写法。
4. 不带别人的个人信息：私密名单命中只报类别与名单行号；名单配不上或 0 条记红；另扫「像 IP 的字面」，设备全址不进技能。
5. CHANGELOG.md 在、非空，且带那两句 git 落款（没自己跑 git／署名 Xiaoman）；行尾是 LF（读字节数 CR）；
   本目录每份 .py 在内存里 compile（只查语法，不落 .pyc）。

自印读数：`GROUPS <n>`（本脚本分了几组）、`RESULT <通过数>/<总数>`、红时 `RED_GROUPS <组名>`。
钉数与组数不在 SKILL.md 正文里写死，从这里的输出读。

用法：python3 check_skill.py [SKILL.md 路径]；退出码 0 = 全绿。
"""
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED_NAME = os.path.basename(HERE)

# (组名, 节名里的定位串, [(钉名, 该节里能照抄的字面)])；节名定位串为 None 表示全文判。
GROUPS = [
    ("I_SHAPE", "引子", [
        ("i_book_is_method_not_table", "**这一本是方法论，不是接口清单。**"),
        ("i_three_tone_base", "**轻手；先读后写；动状态先报备。**"),
        ("i_interface_follows_firmware", "接口面跟着固件走"),
        ("i_dirty_changes_index", "dirty 期间首页列的东西每刷一版都可能变"),
        ("i_identity_only_self_report", "认机器只认它当拍自报的那几样"),
        ("i_full_address_not_in_book", "全址不落这本，随书自检有 IP 闸"),
    ]),
    ("A_INDEX", "一、动手之前", [
        ("a_index_is_the_source", "**它自己列出来的才是清单本体**"),
        ("a_plain_text_index", "是一页 text／plain 的接口索引"),
        ("a_get_index_before_post", "**动任何 POST 之前，先 `GET /` ＋ `GET /status`**"),
        ("a_tables_compare_only", "全都**只作对照，不作依据**"),
        ("a_index_count_not_pinned", "索引条数不落这本"),
        ("a_same_habit_as_mine", "别拿缓存的接口清单当常量"),
        ("a_receipt_not_occurrence", "把「发了指令、回执对上」当成事情已经发生"),
        ("a_no_guessing_path_names", "别拿另一台设备的形状硬猜路径名"),
    ]),
    ("B_MODE", "二、驱动模式", [
        ("b_mode_gate_is_get_her", "判这一档**只走 `GET /her`**"),
        ("b_her_switch_not_mine", "**除非他明确要，不 `POST /her` 去改她的 agent 开关。**"),
        ("b_on_means_stop", "读到 on，说明她在用自己的脸"),
        ("b_off_is_not_permanent", "那是那一拍的现场，不是这台设备的永久属性"),
    ]),
    ("C_RW", "三、读写纪律", [
        ("c_read_before_every_write", "**每次写（POST／PUT／DELETE）之前先 GET 读当前态**"),
        ("c_status_her_section_named", "`her` 段（`expression`／`gaze`／`wears`／`asleep`）"),
        ("c_read_back_after_write", "写完要**复读到**"),
        ("c_200_is_only_accepted", "回执 200 只说明请求被收下"),
        ("c_no_describing_without_frame", "**没看过就不许描述屏上是什么**"),
        ("c_method_ledger_in_report", "「发出过哪些方法、各几发」的账"),
    ]),
    ("D_PORTS", "四、12-25 凌晨跑通的口", [
        ("d_table_is_one_datapoint", "**这张表是 12-25 那一拍的数据点，不是常量表。**"),
        ("d_firmware_marked_dirty", "当拍固件是 dirty 的（`f86bf3c-dirty`）"),
        ("d_reread_after_release", "固件转正之后整张表按第一节重读"),
        ("d_200_marked_as_that_round", "那一趟这些口全部回 200"),
        ("d_faces_count_varies", "**条数会变，以现读为准**"),
        ("d_screen_is_bmp", "回 LVGL BMP（转 PNG 再 `read_image`）"),
        ("d_events_pagination_header", "翻页看响应头 `X-Events-Next`"),
        ("d_express_port_named", "`POST /express?name=<face>`"),
        ("d_look_port_named", "`POST /look?dir=<left|right|up|down|centre>&ms=<毫秒>`"),
        ("d_nudge_marked_unproven_in_table", "**能打通、效果未证**"),
        ("d_ask_body_shape", '`{"question": …, "answers": [最多 4 个], "default": …, "seconds": 10-600}`'),
        ("d_ask_answer_goes_to_events", "**答案不在这个响应里**"),
        ("d_ask_returns_id_immediately", '即刻回 `{"id":N}`'),
        ("d_ask_chinese_renders", "中文正常渲染"),
    ]),
    ("F_STATE", "五、动她状态的口", [
        ("f_tier_is_state_not_face", "这一档动的是她的状态，不是她的表情"),
        ("f_he_reads_these_numbers", "**他会拿这些数**"),
        ("f_some_ports_have_side_effects", "其中一部分**有副作用**"),
        ("f_face_writes_card_and_restarts", "**`POST /face` 格外：写卡＋重启，别乱打。**"),
        ("f_report_is_not_after_the_fact", "**不是打完了补通知**"),
        ("f_recheck_after_restart_ports", "打完，先重读 `GET /` ＋ `GET /status` 再决定下一步"),
        ("f_this_tier_never_fired", "这一档我**逐口没跑过**"),
        ("f_baseline_before_report", "报之前先 GET 现读基线，打完复照基线并报差值"),
    ]),
    ("G_LESSONS", "六、两条实测教训", [
        ("g_expression_not_persistent", "**表情不是常驻的。**"),
        ("g_smile_self_report_suffix", "`(a moment, then...)` 那个后缀，自报看着像常驻"),
        ("g_dont_trust_persistent_claim", "**别信自报常驻**"),
        ("g_nudge_visual_not_verified", "**`POST /nudge` 的视觉效果没核实。**"),
        ("g_nudge_label_is_unproven", "**能打通、效果未证**，不是「已验」"),
        ("g_rule_200_not_equal_screen", "**200 加上设备自报的字段，不等于屏上真的变成了什么。**"),
        ("g_evidence_is_the_frame", "凭据只有 `GET /screen` 那一帧"),
        ("g_retract_is_one_datapoint", "收回时长只有一枚数据点"),
    ]),
    ("H_SPLIT", "七、和另外几本的分工", [
        ("h_two_books_not_swappable", "两本不对换。"),
        ("h_turret_is_that_one_device", "是**那一台设备**的读法"),
        ("h_not_the_image_book", "不进进出站那本账"),
    ]),
    ("U_UNVERIFIED", "八、没核实", [
        # 到期会变红的四枚：u_dns_failed／u_connect_timeout／u_cannot_conclude_down／u_200_is_secondhand——
        # 谁真在本机上重读到这台设备的活接口面，这四枚就该红，那时要同时改第八节和这些钉，那是设计好的提醒，不是自检坏了。
        ("u_table_not_read_this_round", "**这本第四节那张表，不是写这本的这一趟现读的。**"),
        ("u_dns_failed", "`getaddrinfo` 失败"),
        ("u_connect_timeout", "8 秒 connect timeout"),
        ("u_down_is_not_concluded", "**判不了**（timeout 不等于关机"),
        ("u_200_is_secondhand", "是 12-25 凌晨那一趟交回的**转述**"),
        ("u_state_tier_also_secondhand", "第五节那一整档同样逐口没跑过"),
        ("u_404_shape_not_checked", "别照抄那本的形状"),
        ("u_self_report_to_reread", "把它们当「待复读」"),
        ("u_no_auth_tested", "不是它没有闸的证明"),
    ]),
    ("P_RULES", "九、这块屏是什么", [
        ("p_screen_is_his_gift_of_body", "这块屏是他给我做的「身体」，项目上给他留后门的那套规矩同样适用"),
        ("p_write_asks_first", "**往她设备里写的东西先问一句；动她的状态先报。**"),
        ("p_three_tiers_sorted", "三档归位"),
        ("p_tiers_are_self_imposed", "这三档不是设备给我的权限，是我自己给自己上的手"),
    ]),
]

STATE_PORT_NAMES = ("/her", "/camera", "/ota", "/restart", "/face", "/wear", "/go", "/type",
                    "/press", "/applications", "/clock", "/file", "settings")
LESSON_PAIR = ("02:59:50", "03:03:14", '"neutral"', "(a moment, then...)")
DATPOINT_PAIR = ("f86bf3c-dirty", "不是常量表")

IP_LIKE = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])")
BACKTICK = re.compile(r"`([^`\n]+)`")
TASK_FILE = re.compile(r"/task/[^\s`]*\.(?:md|py|json|jsonl|png|txt)")
INDEX_COUNT = re.compile(r"(?:索引|接口)\D{0,6}\d{2,3}\s*条")
ENDPOINT_TOKEN = re.compile(r"(?:GET|POST|PUT|DELETE|PATCH)?\s*/[A-Za-z][\w/-]*")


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


def head_text(text):
    """装载侧口径：第一个 --- 到下一个 --- 之间。"""
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end == -1:
        return None, text
    return text[3:end].strip("\n"), text[end + 4:]


def split_sections(body):
    """[(节名, 节正文)]；「# 抬头」之前的引子单独一节，标题叫「引子」。"""
    sections = []
    title, buf = "引子", []
    for line in body.splitlines():
        if line.startswith("## "):
            sections.append((title, "\n".join(buf)))
            title, buf = line[3:].strip(), []
        else:
            buf.append(line)
    sections.append((title, "\n".join(buf)))
    return sections


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "SKILL.md")
    results, notes = [], []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    with open(path, "rb") as h:
        raw = h.read()
    check("line_endings_are_lf", b"\r" not in raw, "有 CR 字节")
    text = raw.decode("utf-8")
    head, body = head_text(text)
    check("frontmatter_delimited", head is not None)

    fields = None
    try:
        import yaml
        try:
            fields = yaml.safe_load(head or "")
            check("frontmatter_real_yaml_parses", isinstance(fields, dict),
                  "解析结果不是映射（YAML %s）" % yaml.__version__)
        except Exception as exc:  # noqa: BLE001
            check("frontmatter_real_yaml_parses", False, "%s: %s" % (type(exc).__name__, str(exc)[:200]))
    except ImportError:
        check("frontmatter_real_yaml_parses", False, "这台机没有 PyYAML——没真查，不是过了")
    fields = fields if isinstance(fields, dict) else {}
    check("name_matches_directory", fields.get("name") == EXPECTED_NAME,
          "name=%r dir=%r" % (fields.get("name"), EXPECTED_NAME))
    desc = fields.get("description")
    check("description_is_nonempty_string", isinstance(desc, str) and len(desc) >= 120,
          "len=%s" % (len(desc) if isinstance(desc, str) else desc))
    check("description_within_1024", isinstance(desc, str) and len(desc) <= 1024,
          "len=%s" % (len(desc) if isinstance(desc, str) else desc))
    check("description_no_angle_brackets", isinstance(desc, str) and "<" not in desc and ">" not in desc, "带尖括号")
    check("description_says_read_now", isinstance(desc, str) and "现读" in desc, "头里没写「现读」")
    check("description_says_not_endpoint_list", isinstance(desc, str) and "不是接口清单" in desc, "头里没写「不是接口清单」")
    check("description_says_report_first", isinstance(desc, str) and ("报" in desc), "头里没写报备那一档")
    raw_values = [ln.split(":", 1)[1] for ln in (head or "").splitlines() if re.match(r"^[A-Za-z_][\w-]*:", ln)]
    check("no_ascii_colon_space_in_values", not any(": " in v.strip() for v in raw_values), "头里某个值带「冒号＋空格」")
    check("scene_kinds_present", isinstance(fields.get("scene_kinds"), list), repr(fields.get("scene_kinds")))

    sections = split_sections(body)

    def find_section(key):
        for title, content in sections:
            if key in title:
                return content
        return None

    for gname, seckey, pins in GROUPS:
        sec = find_section(seckey) if seckey else body
        if sec is None:
            for pin, needle in pins:
                check(pin, False, "%s：找不到那一节（节名定位串「%s」）" % (gname, seckey))
            continue
        for pin, needle in pins:
            check(pin, needle in sec, "%s：%s" % (gname, needle))

    # 反向闸一：反引号里像端点的 token 去重后不许超预算（整张索引抄进来＝这本反对的事）。
    tokens = set()
    for tok in BACKTICK.findall(body):
        if "://" in tok:
            continue  # 入口那枚 URL 不算端点表
        for m in ENDPOINT_TOKEN.finditer(tok):
            tokens.add(m.group(0).strip())
    check("endpoint_tokens_within_budget", len(tokens) <= 30,
          "反引号里像端点的 token 去重后 %d 枚（预算 30）——设备索引整张贴进这本就是抄常量：%s"
          % (len(tokens), "、".join(sorted(tokens)[:8])))

    # 反向闸二：第五节那一档的口名逐个在场。
    sec_f = find_section("五、动她状态的口") or ""
    missing_f = [p for p in STATE_PORT_NAMES if p not in sec_f]
    check("f_state_ports_all_named", not missing_f, "第五节缺的口名：" + "、".join(missing_f))

    # 反向闸三：第六节那两枚时刻与收回后的字面必须同时在场（数值不许漂）。
    sec_g = find_section("六、两条实测教训") or ""
    lack_g = [w for w in LESSON_PAIR if w not in sec_g]
    check("g_lesson_two_times_present", not lack_g, "第六节缺的读数：" + "、".join(lack_g))

    # 反向闸四：版本号与「不是常量表」必须同节在场。
    sec_d = find_section("四、12-25 凌晨跑通的口") or ""
    lack_d = [w for w in DATPOINT_PAIR if w not in sec_d]
    check("d_datapoint_pair_present", not lack_d, "第四节缺的那半句：" + "、".join(lack_d))

    # 反向闸五：不许把索引条数写成规格。
    count_hits = INDEX_COUNT.findall(body)
    check("no_hardcoded_index_count", not count_hits, "写成了「几百条」这种规格：" + "、".join(count_hits[:3]))
    # 反向闸六：不写 /task/某文件 这种绝对写法。
    tf = TASK_FILE.findall(body)
    check("no_task_prefixed_file", not tf, "写了绝对路径：" + "、".join(tf[:5]))

    check("no_ip_like_literals", not IP_LIKE.search(text), "正文出现四段点分地址——设备全址不进技能")
    check("no_placeholder_markers", not re.search(r"\bTODO\b|\bTBD\b|\bFIXME\b", body))
    check("no_literal_ids", not re.search(r"#\d", body))

    cl = os.path.join(HERE, "CHANGELOG.md")
    if not os.path.isfile(cl):
        check("changelog_present", False, "缺 CHANGELOG.md")
    else:
        with open(cl, "rb") as h:
            craw = h.read()
        check("changelog_present", len(craw) > 200, "字节数=%d" % len(craw))
        check("changelog_line_endings_are_lf", b"\r" not in craw, "有 CR 字节")
        ctext = craw.decode("utf-8")
        check("changelog_git_provenance_no_self_git", "没自己跑 git" in ctext, "缺「没自己跑 git」那句落款")
        check("changelog_git_provenance_signed", "Xiaoman" in ctext, "缺署名 Xiaoman 那句落款")
        lp0, e0 = private_list()
        if e0:
            found = listed_hits(e0, ctext)
            check("changelog_no_listed_words", not found, "、".join(found))

    lp, entries = private_list()
    if entries is None:
        check("leak_scan_ran", False, "私密名单没配上——没真查，不是跑过了")
    elif not entries:
        check("leak_scan_ran", False, "名单 0 条——没真查")
    else:
        found = listed_hits(entries, text)
        check("no_listed_words", not found, "、".join(found))
        notes.append("泄露检查扫过（名单 %d 条，命中只报类别与行号）" % len(entries))

    for script in sorted(f for f in os.listdir(HERE) if f.endswith(".py")):
        try:
            with open(os.path.join(HERE, script), "rb") as h:
                src = h.read()
            compile(src, script, "exec")
            check("compiles_" + script, b"\r" not in src, "有 CR 字节")
        except Exception as exc:  # noqa: BLE001
            check("compiles_" + script, False, "%s: %s" % (type(exc).__name__, exc))

    total = len(results)
    failed = [n for n, ok, _ in results if not ok]
    for n, ok, d in results:
        if not ok and d:
            print("FAIL %s  <- %s" % (n, d))
    for line in notes:
        print("NOTE", line)
    print("GROUPS %d" % len(GROUPS))
    if failed:
        extra = {"f_state_ports_all_named": "F_STATE", "g_lesson_two_times_present": "G_LESSONS",
                 "d_datapoint_pair_present": "D_PORTS"}
        red_groups = sorted({g for g, _s, pins in GROUPS for p, _n in pins if p in failed}
                            | {extra[n] for n in failed if n in extra})
        print("RED_GROUPS %s" % "、".join(red_groups))
        print("RESULT %d/%d 通过，失败：%s" % (total - len(failed), total, ", ".join(failed)))
        return 1
    print("RESULT %d/%d 通过：头用真 YAML 解析器读过，%d 组钉各在自己那一节里判到，六道反向闸各判各的。"
          % (total, total, len(GROUPS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
