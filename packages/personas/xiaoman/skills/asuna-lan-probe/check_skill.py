#!/usr/bin/env python3
"""asuna-lan-probe 的零依赖离线自检（只有读头那一格要 PyYAML）。

查五件事：
1. 头：真 YAML 解析器读（yaml.safe_load，取第一个 --- 到下一个 --- 之间），不用宽容正则；解析抛错、
   name 与目录名不一致、description 为空／超 1024／带尖括号／缺「只读」字样、值里带 ASCII「冒号＋空格」，各记一条红。
   这台机没有 PyYAML 记红（没真查不许长得像过了）。
2. 正本要点：正文按「## 」切节，每组的钉**只在它那一条节里判**（节名找不到 → 那一组全红并写明找不到节）。
   这样删掉哪一节只红那一组的钉，各组互为反证、不合成一发；节判据的形状与 asuna-daily-backup 那本一致。
   B／E 两组各有一枚「加判」，不只钉一句字面：E 组要求五个写方法名逐个出现在第五节；B 组要求「往设备字段写任何值之前」那一格
   里 `1–16`、`23 字符`、`400` 与「停下报回」四样同时在场——拆掉案例或把 12-10 那发的数改掉，红的就是 `b_case_bounds_mismatch_must_stop`。
3. 三条反向闸（有判别力的那种，不是装饰）：
   - `endpoint_table_not_inlined`：正文反引号里不许出现三段以上的示例端点路径——把某台设备的端点表整张搬进这本，
     就是这本自己反对的那件事（「某一台设备的具体端点表不进这一本」）。
   - `phrase_absolutism_only_where_banned`：「绝无副作用」只许出现在禁它的那一节（第二节）；别处再出现＝把话说满。
   - `no_task_prefixed_file`：正文不写 `/task/某个文件.md` 这种绝对写法（文件名给出来就够，路径各人那一拍自己知道）。
4. 不带别人的个人信息：私密名单命中只报类别与名单行号；名单配不上或 0 条记红；另扫「像 IP 的字面」，设备地址不进技能。
5. CHANGELOG.md 在、非空，且带这一趟要求的 git 落款两句（没自己跑 git／署名 Xiaoman）；换行是 LF（读字节数 CR）；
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
    ("A_INDEX", "一、端点清单", [
        ("a_index_is_the_source", "索引自报的 resources／guide／schema／说明书才是清单本体"),
        ("a_docs_compare_only", "**只作对照，不作依据**"),
        ("a_index_not_exhaustive", "**索引也不是全集。**"),
        ("a_404_points_back_to_index", "404 的自报正文里常写着「去哪列一份」"),
        ("a_count_by_method_not_verb", "**数档位按方法数，不按动词名数。**"),
        ("a_device_claim_needs_state_diff", "可以当「只读」的依据，但**要配前后状态对照验一遍**"),
        ("a_device_claim_not_verified", "不许写成我已核实"),
    ]),
    ("B_WRITE", "二、POST-only", [
        ("b_get_for_usage_card", "想知道 POST 收什么参数：拿 GET 打过去"),
        ("b_usage_card_not_execution", "**不是执行**"),
        ("b_no_guessing_fields", "用法卡没读到的口就写「没读到」，不许猜字段名填进表"),
        ("b_bad_json_for_400", "**想探 PATCH 能写哪些字段：发一发故意坏的 JSON**"),
        ("b_recheck_baseline_now", "**探完必须立刻复照基线**"),
        ("b_no_trace_not_no_side_effect", "只许报「没有痕迹」，不许报「绝无副作用」"),
        ("b_unreadable_is_not_absent", "**读不到 ≠ 没有**"),
        ("b_own_violation_self_named", "越界自己点名"),
        ("b_bounds_read_before_write", "**往设备字段写任何值之前，先现读该字段的边界"),
        ("b_mismatch_stops_no_hard_400", "不许照原话硬发吃 400"),
        ("b_bounds_from_precheck_get", "预检的 GET 里通常就有这些数"),
        ("b_dont_wait_for_post_receipt", "别等 POST 回执才知道"),
        ("b_case_name_bounds_1_to_16", "自报 `1–16 printable ASCII`"),
        ("b_case_23_chars_two_400", "23 字符文本两发全 400"),
        ("b_name_is_identity_not_typing", "**报身份不是打字**"),
        ("b_bubble_is_device_template", "屏上气泡是设备模板"),
        ("b_long_sentence_needs_message_port", "先找专门的 message 口"),
        ("b_case_single_device_only", "只一台设备、一个写口、一个字段，没在第二台上验过"),
        # 12-22 新格：这一招的「不是执行」只到 12-09 那一台；动作口上 GET 可能是物理动作。
        ("b_get_usage_card_scope_one_device", "**这一招的「不是执行」只在 12-09 那一台上验过。**"),
        ("b_action_port_get_may_be_physical", "GET 万一真执行就是**物理动作**"),
        ("b_action_port_treated_as_write", "是就当写看待并走复照基线"),
    ]),
    ("C_STREAM", "三、SSE", [
        ("c_streams_out_of_batch", "**在批量只读扫里排除**"),
        ("c_180s_zero_written", "**整批挂住 180 秒、零落盘**"),
        ("c_longpoll_limit_from_device", "挂读参数先读它自报的上限"),
        ("c_timeout_is_mine_not_device", "是我自己 8 秒的客户端超时"),
    ]),
    ("D_SCREEN", "四、带屏设备", [
        ("d_frame_is_raw_bitmap", "回**裸位图**"),
        ("d_size_self_consistency", "**拿尺寸自洽当旁证**"),
        ("d_byteorder_is_my_assumption", "**我定的假设**"),
        ("d_read_image_before_citing", "**解出来的图必须 `read_image` 亲眼看再引用。**"),
        ("d_charset_from_device_schema", "**字符口径以设备 schema 自报为准**"),
        ("d_text_route_first", "**有这种口就优先读它**"),
        ("d_read_not_blocked_by_write", "别把「不能写」写成「不能读」"),
        ("d_raw_frame_saved_each_round", "**每轮必须把裸帧字节连同时刻存盘**"),
        ("d_anchor_is_raw_frame_sha", "**跨轮对比的锚点一律引用裸帧 sha256；解出的 PNG 只当给人看的件，不当锚点**"),
        ("d_both_shas_named_comparable", "并标明**可比的是裸帧那一枚**"),
        ("d_polarity_check_before_decode", "**解帧之前先认极性：先 GET 设备自报的显示设置口**"),
        ("d_polarity_two_faces_plus_field", "极性口径写死成**两面对照＋设备自报字段**"),
        ("d_no_single_face_description", "**别只解一面就照着它描述屏。**"),
        ("d_frame_side_stated_or_unverified", "**交回必须明说帧口回的是反转前还是反转后**"),
        ("d_structural_conclusions_hold_both_polarities", "**结构结论两种极性都成立**"),
        ("d_only_light_dark_may_flip", "「黑底白字还是白底黑字」才可能整体反"),
        ("d_short_window_not_single_frame", "**短窗口屏显不能只拉一帧**"),
        ("d_short_window_write_and_pull_one_script", "写口与拉帧必须在**同一个脚本里串起来**"),
        ("d_short_window_burst_60_100ms", "每隔 60–100 ms 连拉到超时"),
        ("d_short_window_post_frame_confirms_return", "窗后再补帧确认退回"),
        ("d_flash_is_full_screen_byte_inversion", "整屏逐字节取反"),
        ("d_animation_frames_each_sha_changes", "窗口内每帧 sha 都在变"),
        ("d_animation_midframes_not_anchors", "**动画中间帧不进锚点账**"),
        ("d_self_report_only_frame_is_evidence", "帧才是凭据"),
        ("d_hello_evidence_return_frame_matches_anchor", "退回帧与 12-09 锚点逐字节相同"),
        ("d_hello_method_ledger", "GET 44／POST 1／写方法 0"),
        ("d_binary_write_for_comparable_snapshots", "**跨轮要比字节的快照／正本一律二进制模式落盘**"),
        ("d_comparable_only_raw_bin", "比对与 sha 只认 `.raw`／`.bin`"),
        ("d_no_text_mode_canonical", "**别用文本模式写「正本」**"),
        ("d_crlf_breaks_size_and_sha", r"文本模式会把 `\n` 变 `\r\n`，字节数与 sha 当场不是设备回传的那份"),
        ("d_case_7963_text_mode_saved_8077", "7,963 B 的账本用文本模式另存成 8,077 B"),
        ("d_case_prefix_misjudge_fixed_by_raw", "前缀比对误判 False，换裸字节重比才 True"),
        ('d_big_frame_offset_counts_from_fetch_done', '连拍的采样偏移一律按「上一帧取完」起算'),
        ('d_big_frame_fetch_03_to_07s', '单帧取帧实测 0.3–0.7 秒'),
        ('d_big_frame_case_drift_0719_1015', '0.3 与 0.8 那两拍实际挤到 0.719／1.015 秒'),
        ('d_big_frame_cadence_floor_is_fetch_time', '连拉节奏的下限＝单帧取帧耗时'),
        ('d_big_frame_single_device_only', '实测只这一台这一块屏（12-13 09:17 那趟），没在第二台上验过'),
        ('d_big_frame_paper_names_start_point', '**派活纸**：偏移口径写死一种并点名起算点'),
        ('d_big_frame_paper_no_implicit_default', '**两种都行，不许不写**'),
        ('d_big_frame_report_two_offset_columns', '每一拍报**纸面偏移与实际偏移两列**'),
        ('d_big_frame_report_marks_which_clock', '并标每个实际时刻**从哪一点起算**'),
        # 12-22 新格：有自报时间窗的写口，先按窗口宽度定密采节奏再开火（现场读数只在 CHANGELOG）。
        ('d_window_cadence_before_firing', '**发有自报时间窗的写口之前，先按窗口宽度定密采节奏，再开火**'),
        ('d_window_is_the_only_basis', '窗口宽度是节奏的唯一依据，**固定拍点表不算节奏**'),
        ('d_window_rtt_distribution_now', '**单帧 rtt 分布——常态值和偶发慢的那一把都要**'),
        ('d_window_example_rtt_02_03_gt_12', 'rtt 常态 0.2–0.3 s 且偶发 >1.2 s'),
        ('d_window_interval_60_150ms', '采样间隔取 **60–150 ms**'),
        ('d_window_fixed_five_points_miss', '**固定「0／0.3／0.8／2／5 s」五拍在 2 s 窗上必漏。**'),
        ('d_window_one_shot_cadence_first', '**写口只许发一发时，先定好节奏再开火**'),
        ('d_window_miss_not_recoverable', '**漏了补不回**'),
        ('d_window_report_cadence_source', '并写明这一趟的节奏是从「窗口宽度＋现读 rtt」算出来的'),
        ('d_window_report_copied_schedule_marked', '还是照抄上一趟的固定拍点——照抄的要标出来'),
    ]),
    ("E_PAPER", "五、派活纸", [
        ("e_zero_post_not_zero_write", "**写「零 POST」不等于零写。**"),
        ("e_five_methods_listed", "**POST／PUT／PATCH／DELETE／OPTIONS**"),
        ("e_missing_method_is_not_banned", "**漏写的方法＝没禁。**"),
        ("e_read_back_is_named_read", "**读回来的方法也要点名放行**"),
        ("e_method_account_required", "交回必须报**发出过哪些方法、各几发**的账"),
        ("e_relative_paths_on_paper", "**不带 `/task/` 前缀**"),
    ]),
    ("F_REPORT", "六、一趟只读勘察", [
        ("f_tiers_with_status_and_bytes", "每档逐条带**当拍状态码与字节数**"),
        ("f_baseline_two_columns", "**基线两列表**"),
        ("f_identity_only_device_self_report", "**身份证据只写设备自报那几样**"),
        ("f_inference_marked_as_such", "**推断标推断**"),
        ("f_anonymous_first", "**匿名先打一遍**"),
        ("f_unverified_own_section", "**没读到／没核实的单列一节**"),
        ("f_append_ledger_bytes_and_deadline", "**账本口持续追加的设备：「全量翻完」必须写成「翻到 X 字节、截止本地时刻 T」**"),
        ("f_busy_flag_still_appending", "响应头带 busy 标志、尾部长度自己涨＝这一口还在追加"),
        ("f_second_pass_prefix_verify", "**再跑一趟验前缀**"),
        ("f_prefix_equals_append_only", "前一趟整段是新正本的前缀＝只追加、没漏读"),
        ("f_prefix_mismatch_two_values_side_by_side", "两个 sha 与字节差并排报回"),
        ("f_oob_from_verified_on_spot", "**越界 `from` 的语义现场验**"),
        ("f_oob_clamp_or_empty_page_no_wraparound", "有的实现把越界夹回 0（不是指向末尾），有的到尾回空页——「回绕」不成立"),
    ]),
    ("G_SPLIT", "七、和另一本的分工", [
        ("g_two_books_not_swappable", "两本不对换"),
        ("g_turret_is_that_one_device", "是**那一台设备**的读法"),
        ("g_not_the_image_book", "这里解的是设备屏上的裸位图"),
    ]),
    ("H_UNVERIFIED", "八、", [
        # 12-22 在同族第二台的复验状态（第八节改写后钉这些字面；旧那枚「五条硬经验全部来自 12-09 那一台」作废删除）。
        # 到期会变红的三枚：h_two_tricks_still_single_device／h_two_tricks_names／h_action_ports_listed_in_resources——
        # 谁真在第二台上打了动作口的 GET 或坏 JSON，就得同时改正文这一节和这些钉，那是设计好的提醒，不是自检坏了。
        ("h_reverified_on_second_family_member", "**12-22 在同族第二台复验过其中几招。**"),
        ("h_second_board_is_esp32s3_pico", "board `esp32s3_pico`"),
        ("h_two_boards_not_same_board", "**不同板**"),
        ("h_two_boards_frames_match", "两台的裸帧**逐字节对上**"),
        ("h_reverify_404_literal", "① 404 自报正文逐字 `no such path: GET /api/v1 lists them` 指回索引"),
        ("h_reverify_index_84_rows", "**84 条、两台同表**"),
        ("h_reverify_frame_1024", "128×64÷8＝1024 B，帧口真回 1024 B"),
        ("h_reverify_polarity_before_decode", "④ 解帧前先 GET 设备自报的显示设置口读极性（`invert_display`）、按两面对照解"),
        ("h_reverify_400_min_max", "参数越界回 400 并带 `min`／`max`（自报 `wait is 1 to 30 s`）"),
        ("h_two_tricks_still_single_device", "**仍未在第二台复验的两招要写清，别当通用了。**"),
        ("h_two_tricks_names", "① 「GET 打写口拿用法卡」；② 「故意坏 JSON 换 400」"),
        ("h_action_ports_listed_in_resources", "也列在 resources 里，GET 万一真执行就是**物理动作**"),
        ("h_1222_deliberately_not_fired", "12-22 那趟故意没打"),
        ("h_scope_same_family_only", "复验只在**同族**两台之间做过"),
        ("h_options_single_datapoint", "OPTIONS 那一格仍只有一台的数据点"),
        ("h_byteorder_still_assumption", "只是同一套排布的**旁证**，不是设备自报"),
        ("h_method_never_run_on_second", "**没对炮台那一族跑过一遍方法**"),
        ("h_no_offsetting_between_books", "不互相抵掉"),
    ]),
    ("I_SHAPE", "引子", [
        ("i_method_not_endpoint_table", "**某一台设备的具体端点表不进这一本**"),
        ("i_one_shape_is_not_a_rule", "拿一台设备的形状当通用规则"),
        ("i_ledger_bytes_not_copied_into_prose", "字节数与 sha 见 CHANGELOG 那一笔，正文不抄"),
        # 12-22 引子与第八节一致：只复验了几招，另有两招仍是单台。
        ("i_partial_reverify_1222", "12-22 在同族第二台复验了其中几招，另有两招到今天仍只有单台数据点"),
    ]),
]

# 「绝无副作用」只许出现在禁它的那一节。
ABSOLUTISM_PHRASE = "绝无副作用"
ABSOLUTISM_SECTION = "二、POST-only"

IP_LIKE = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])")
BACKTICK = re.compile(r"`([^`\n]+)`")
TASK_FILE = re.compile(r"/task/[^\s`]*\.(?:md|py|json|jsonl|png|txt)")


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
    check("description_says_read_only", isinstance(desc, str) and "只读" in desc, "头里没写「只读」")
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

    # E 组那一格还要求五个写方法逐个出现（光有一句罗列不够）。
    sec_e = find_section("五、派活纸") or ""
    missing = [m for m in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS") if m not in sec_e]
    check("e_all_five_method_words_present", not missing, "第五节缺方法名：" + "、".join(missing))

    # B 组那一格也有一枚加判，不只钉一句字面：拆掉案例或把 12-10 那发的数改掉，红的就是这枚（数不许漂）。
    sec_b = find_section("二、POST-only") or ""
    block, keep = [], False
    for line in sec_b.splitlines():
        if line.startswith("- "):
            keep = "往设备字段写任何值之前" in line
        if keep:
            block.append(line)
    cell_b = "\n".join(block)
    want_b = ("1–16", "23 字符", "400", "停下报回")
    if not cell_b:
        check("b_case_bounds_mismatch_must_stop", False, "第二节找不到「往设备字段写任何值之前」那一格")
    else:
        lack_b = [w for w in want_b if w not in cell_b]
        check("b_case_bounds_mismatch_must_stop", not lack_b, "那一格里缺的字面：" + "、".join(lack_b))

    # 反向闸一：某台设备的端点表不许整张搬进来（反引号里三段以上的路径）。
    deep = [t for t in BACKTICK.findall(body) if t.count("/") >= 3]
    check("endpoint_table_not_inlined", not deep, "反引号里出现三段以上的路径：" + "、".join(deep[:5]))
    # 反向闸二：「绝无副作用」只许出现在禁它的那一节。
    banned_in = [t for t, c in sections if ABSOLUTISM_PHRASE in c and ABSOLUTISM_SECTION not in t]
    check("phrase_absolutism_only_where_banned", not banned_in, "别处也出现了那句：" + "、".join(banned_in))
    # 反向闸三：不写 /task/某文件 这种绝对写法。
    tf = TASK_FILE.findall(body)
    check("no_task_prefixed_file", not tf, "写了绝对路径：" + "、".join(tf[:5]))

    check("no_ip_like_literals", not IP_LIKE.search(text), "正文出现像 IP 的字面——设备地址不进技能")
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
        red_groups = sorted({g for g, _s, pins in GROUPS for p, _n in pins if p in failed} | ({"E_PAPER"} if "e_all_five_method_words_present" in failed else set()) | ({"B_WRITE"} if "b_case_bounds_mismatch_must_stop" in failed else set()))
        print("RED_GROUPS %s" % "、".join(red_groups))
        print("RESULT %d/%d 通过，失败：%s" % (total - len(failed), total, ", ".join(failed)))
        return 1
    print("RESULT %d/%d 通过：头用真 YAML 解析器读过，九组钉各在自己那一节里判到。" % (total, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
