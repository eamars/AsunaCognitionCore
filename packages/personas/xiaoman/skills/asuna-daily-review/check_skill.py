#!/usr/bin/env python3
"""asuna-daily-review 的零依赖离线自检。

这份技能是「每日自省」的取数＋初判做法，所以这里查四件事：
1. 文件本身：frontmatter 能解析、name 与目录名一致、章节在、脚本能编译、换行是 LF（读字节数 CR）；
2. 内容要点：头判据句、取数各步、四维判据 a／b／c／d、c 的五种候选形态、d 的排除凭据、报告四块（含发起统计与主动开话题读数表）、主动开话题维的判据要点、
   「改不改」三答案、四个落口、「夜间回合的边界」三拍与时间顺序都在；发起／回复归类的本机口径（`reply_to` 不可当机械锚点、归类须标「手判」）与「查空只报查过哪些面」也在；
2b. 一份反向名单 STALE：旧口径的原句被抄回正文就红（正向断言查不出这种事）；
2c. v3 读数与回流（V3 组）：五条读数名目、内部词只用词表正本那一把尺、④ 的先探测再展开那一格（默认报「量不到」、第二条禁令（不许写成「数据不够」或等补载体那一类）、唯一出口（那一拍当场留下东西才报）、不算进「数据不够」、不豁免禁拿 0 出站当证据、两跑腿号在位；旧「载体未启用」字面另有反向钉，只许活在那条禁令那一行）、d 维整场只剩 owner 判「不判」、回流三样与「今日空转」都在；
2d. 喂回去的凭据（REFLOW_EVIDENCE 组）：写新节不等于那一拍在身上、`append_section`／`set_tags` 不刷新「最后用到」、全仓只有 `memory_tiers.py` 两处写 `last_use_at`、展示折那把尺与掉随身名额那把尺不同、凭据要当拍 manifest 里那条 `doc:slug#sid`、只拿到修订号报「写进去了，没验到在身上」、三把尺分开报与「拿一把顶另一把算取数错」都在；
2e. 落账类未决（RETURN_LEDGER 组）：答「某判例／某说法落没落账」必须两本账都查（流水 `journal_entries` 按 `seq` 那一本＋那个场子的群笔记新旧两种键），只查一本不许报「账上零行」，两本都零行才准写那句；
2f. 交回第 1 页（RETURN_PAGE1 组）：「最该小满看的三处」与「未决／未核」的原样字面必须在交回第 1 页，不许只写「已连字抄进正本某节」＋节名指路，工具记录与过程叙述不占第 1 页；
2g. 回流候选字面（RETURN_REFLOW 组）：报告正本「回流」块里那几条候选落口逐条原样抄进交回，字面不到交回＝那条候选没交出去；
2h. 第五格读数（READOUT_LATENCY 组）：被 @ 到开口的分段延迟——入库（`messages` 的 `occurred_at`／`received_at`）、那一拍开合（`turn.started`／`turn.output`）、ATTEND 那一枪（`phase.started`／`phase.output`／`attend.verdict`）、think＋speak（`role_tool`／`tool.time`）各段账本名与 bytes 的实际落点，外加「五条读数」这个计数措辞；
2i. 喂回硬格（FEEDBACK_HARD 组）＋喂回数进交回（RETURN_FEEDBACK_COUNT 组）：终判要有一句回到数据来源那个群的群笔记，形状＝不带理由的命令句＋现场行号指针；在家里改条款不算喂回、不引用外人原话、没结论不喂、当天该群 0 出站不喂；交回第 1 页要报「喂回了几处、各带群笔记修订号」，0 处照字面写「今天只数了没喂回去」；
2j. 交回第三人称（RETURN_THIRD_PERSON 组）：分析载体不写「我」，只写「在 X 情形下做 Y」，逐字引文除外；
2k. 三枚新读数（READOUT_REFUSE_LEDGER／READOUT_REFUSE_CLUSTER／READOUT_ASKED_NUMBERS 组）：被拒清单先核闸门档（是 `stop` 才按天报条数与各 code、读不到报「没有那本账」、档不是 `stop` 只报「闸门不在档上」、不许拿它宣布闸门不存在）；当天工具被拒按拒词聚类（取数面＝回合内 `role_tool` 带 `payload.refused` 的行（12-17 更正：库里实读在 payload.refused，旧字段位上反向钉）；同一句连着三天、每天各 ≥3 发当拍点出来（三日合计不算））；被问才现算的数只登记不判；
2l. 读数 9（READOUT_UNCOVERED 组）：表上没盖到、但读数里出现的维度必须报，没有写「没有」；
2m. 闸认表认标题（GATE_TABLE_MARKER 组）：`--check-report` 的列校验只在表名带「逐句」的表里跑，逐句表标题要带「逐句」二字，闸印出认到的表名与列号，不许为了过闸改报告字面；
2o. 出站第二道圈（FETCH_SECOND_PASS 组）：出站行整条线没有 `queued_at` 的那一族场景（`occurred_at` 在出站行上也缺席，换圈窗字段救不了）改按 `scene_seq` 夹逼补第二道圈；夹不到写「未读」不填 0，两把数并排不合并，底稿 key 与底稿 md 那一行在位，尾段那一格没走第二道圈要写清，拉出站行用夹出来的区间（零行不等于那天没说话）；
2p. 交回那两块的全文（RETURN_PAGE1_FULLTEXT 组）：「最该小满看的三处」与「未决／未核」逐字全文进交回第 1 页，截短／摘句／只留条号／「其余同上」都算没交（RETURN_PAGE1 那组钉字面在不在，这组钉全不全）；
2q. 闸认列的两把形状（GATE_COLUMN_SHAPES 组）＋拒词聚类量词（READOUT_REFUSE_CLUSTER_DAILY 组）：带「N 行」前缀的新形状与照抄底稿的旧形状都算认到列，只认一种＝整段列校验静默失效不算通过；拒词按「连着三天、每天各 ≥3 发」数，三日合计不算（旧量词原句进了反向名单）；
2r. 跑批凭据词表认「晨省」（title_re_* 三枚）：anchors.py 圈「跑批凭据」的 tasks.title 正则必须带「晨省」（真字面 "$regex": "自省|daily-review|日省|晨省" 在位）、docstring 词表那一格在位、旧词表收尾形状 自省|daily-review|日省"}}, 不许回来（反向钉）；anchors --selftest 另加一例从 anchors.py 源码抠真正则，验「晨省只读」认、无关标题不认。来路：12-06 08:53 腿实测——旧词表只认 自省|daily-review|日省，12-05 两枚「晨省只读」的腿在窗内漏计。
2s. 跑批凭据窗的左缘（CREDENTIAL_WINDOW 组四枚＋main() 里 anchors.py 源码四枚）：底稿「跑批凭据」那一行的窗＝复盘日 12:00 → 第三天 06:00，左缘卡在正午是有意口径（晨间那一趟复盘前一天，它的 task 归它所复盘那一天那行）；正文那一格在位、anchors.py 那两处真偏移抠真、旁边那行口径注释与 --selftest 抠真那一例在位，反向一枚拦「t_lo = db.local_window(start.strftime」（悄悄放宽到当日 00:00＝正文没改、两本账打架）。
2t. 送进群通道的条子不带内部词（FEEDBACK_CHANNEL 组）：喂回走群通道发的条子只送命令句，内部字段名、开关枚号、事件号、通路名不进条子（号只进流水），引用现场状态写「照现读改」「先现读再办」通用说法，行号指针照旧进条子；家→群便条走 classifier 风险判定，判「有风险」当场拒收且不补发，回执字面与「别塞回去」那半句在位。
2u. `state_revisions` 的 `revision` 恒 1（STATE_REVISION_NUMBERING 组六枚）：不可当版本号、新旧相接靠 `parent_revision_id`、取某本簿最新快照一律按 `created_at` 倒序、不许按 `revision` 排序（照它排取到的可能是旧快照）、凭据报现读那一行的 `_id`。
2v. 离线补送日读数（OFFLINE_BACKFILL 组八枚）：停机多日后第一趟自省，先并列报「当日落库量」与「最近三个在线日的总量」两个数；引用当日行数带「补送达」标注；补送未停完时 `anchors.py` 首跑是半截数，报告前数两次核落库已停，未停照字面写「补送未停完，底稿是半截数」、不下判定。
2n. 读数清单的条数不再写死：正文写「读数逐条」，条数看编号；正文出现「N 条读数」这类写死的条数就红。
3. 家规：正文无日期、无来历叙述；不带别人的个人信息（禁词表、字面编号、这台机器的私密名单；
   名单配不上或 0 条有效词记红 `leak_scan_ran`，「没跑」不许长得像「过了」）；
4. 没有占位符残留；随书 CHANGELOG.md 首条是「10-30 新建：金主委托每日自省」。

不联网、不碰数据库、不发 QQ。

用法：
    python3 check_skill.py [SKILL.md 路径]        # 默认取脚本旁边的 SKILL.md
退出码 0 = 全绿；非 0 时最后一行写「N/M 通过，失败：<检查名>」。
"""
import os
import re
import sys

# 宿主普通 Windows 控制台默认码页是 cp1252：中文一 print 就崩。输出字节固定成 UTF-8。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED_NAME = os.path.basename(HERE)

SECTIONS = [
    "## 分工与口径",
    "## 一、取数",
    "## 二、四维初判",
    "## 三、报告结构",
    "## 四、产出落口（一条只落一口）",
    "## 主动开话题的效果",
    "## 夜间回合的边界",
    "## 交回契约（对外交回只认这一份格式）",
    "## 自检清单（留给自检用，不进对外交回）",
    # v3 读数与回流那一节的标题（排在末尾，不改前面 section_N 的编号）
    "## 读数与回流口径（v3，并自 work_log）",
]

HEAD_SENTENCE = "不需要迎合任何人：没被接 ≠ 她的错。先问那个场子收不收这种话，再问她说得有不有趣。"

FETCH = [
    ("fetch_window_local_day", "local_window"),
    ("fetch_window_end_rule", "读的那一刻"),
    ("fetch_groups_from_program", "群清单从程序现场取"),
    ("fetch_groups_fields_projection", "fields=['_id','kind','sequence']"),
    ("fetch_skip_local_test_groups", "local-"),
    ("fetch_zero_outbound_one_line", "0 出站"),
    ("fetch_zero_outbound_no_full_pull", "不拉那个群的全场"),
    ("fetch_paging_by_scene_seq", "scene_seq > 上一页最大值"),
    ("fetch_more_must_continue", "没续完不许下"),
    ("fetch_sentence_merge", "同一个 `episode_id`"),
    ("fetch_time_receipt_then_queued", "`receipt_at`；没有就用 `queued_at`"),
    ("fetch_window_before_10", "T0−10 分钟"),
    ("fetch_window_after_10", "T1+10 分钟"),
    ("fetch_drop_internal_rows", "asuna:internal"),
    ("fetch_scene_merge_20min", "不超过 20 分钟的并成一场"),
    ("fetch_window_not_full", "后窗未满"),
    ("fetch_front_reading", "前窗读法"),
    ("fetch_cold_room", "场是冷的"),
    ("fetch_back_reading", "后窗读法"),
    ("fetch_late_reply", "迟到接话"),
    ("fetch_no_reply", "无回复"),
    ("fetch_line_number_is_scene_seq", "行号＝`messages.scene_seq`"),
    ("fetch_reply_to_not_anchor", "**`reply_to` 这一格在本机不许当「她在回复谁」的机械锚点**"),
    ("fetch_zero_hit_reports_faces", "**查空只报查过哪些面，不报「没有」**"),
]

DIMENSIONS = [
    ("dim_a_timing", "**a 时机对不对**"),
    ("dim_b_fit", "**b 合不合适**"),
    ("dim_b_room_question", "这个场子收不收这种话"),
    ("dim_c_bullied", "**c 有没有被欺负**"),
    ("dim_c_no_conclusion", "不写「被欺负」「没被欺负」这样的结论句"),
    ("dim_c_line_numbers", "每条都带原文行号"),
    ("dim_c_quote_tease", "**引用调侃**"),
    ("dim_c_command_bait", "**拿命令词钓**"),
    ("dim_c_empty_loop", "**空单循环**"),
    ("dim_c_empty_loop_scope", "做不到或不烧钱的活"),
    ("dim_c_siege", "**围攻**"),
    ("dim_c_meme_long_answer", "**玩梗场子逼长答**"),
    ("dim_c_final_to_xiaoman", "终判归小满"),
    ("dim_d_nobody_replied", "**d 没人回时，下次怎么做**"),
    ("dim_d_exclude_natural_end", "先排除「自然话题结束」"),
    ("dim_d_literal_proof_a", "她这句是那个话题的最后一条，而且她之后场上已经换题"),
    ("dim_d_literal_proof_b", "之后全场无人续"),
    ("dim_d_no_proof_no_claim", "没有凭据就不许写「话题结束」"),
    ("dim_d_cause_unknown", "一种情形的字面凭据都没有就写「数据不够」"),
]

REPORT = [
    ("report_header", "**1. 表头**"),
    ("report_sentence_table", "**2. 逐句表**"),
    ("report_table_columns", "场景代号｜行号｜时刻｜她的话"),
    ("report_summary_and_verdict", "**3. 全天小结＋判定**"),
    ("report_must_answer", "有没有要改的，或者需不需要改"),
    ("report_three_answers", "**要改／不用改／数据不够**"),
    ("report_no_verdict_fails", "**只有「没判」不合格**"),
    ("report_change_items", "改什么、落哪一口、证据行号"),
    ("report_no_judging_person", "不替那个人写感受和动机"),
    ("report_four_blocks", "写成四块，顺序固定"),
    ("report_block_4_title", "**4. 主动开话题读数表**"),
    ("report_initiation_stats", "**发起统计**"),
    ("report_stats_dedup_rows", "去重 K 行"),
    ("report_stats_both_scales", "同尺不同刻度只并看不换算"),
    ("report_manual_mark_in_stats", "发起与回复的归类逐句标「手判」并带凭据行号"),
    ("report_verdict_manual_mark", "拿本机 `reply_to` 机械值得出的归类当判据"),
]

NEWDIM = [
    ("newdim_qq_group_only", "只计 QQ 群场景"),
    ("newdim_internal_not_message", "「指向我的消息」不含 `internal` 行"),
    ("newdim_this_scene_only", "前 10 分钟窗口只看本场景，不跨群"),
    ("newdim_reply_to_unusable", "**本机 `reply_to` 不可用作机械锚点，发起／回复只能语义手判**"),
    ("newdim_reply_to_key", "解析键是 `messages._id`"),
    ("newdim_clshint_not_trusted", "（机械算出来的那一列，取值是 回复／发起候选 一族）**不采信**"),
    ("newdim_manual_mark", "标「**手判**」"),
    ("newdim_manual_basis_row", "并标「手判」——本机没有能替这一判的机械字段"),
    ("newdim_proxy_two_conditions", "**且**内容是他人托付的话"),
    ("newdim_proxy_zero_normal", "代发为 0 属常态"),
    ("newdim_visit_mixed", "够判据仍归发起"),
    ("newdim_response_row", "**回应行也算**"),
    ("newdim_ngram_not_counted", "其余 n-gram 重合只列不计数"),
    ("newdim_shared_row_dedup", "必须去重计数"),
    ("newdim_rounds_per_row", "每个接话行计 1 轮"),
    ("newdim_rounds_to_window_end", "统一数到窗口终点"),
    ("newdim_anti_drift", "窗未满多、判据都能执行，不算数据不够"),
    ("newdim_report_type_column", "报告型／单向交付句"),
    ("newdim_rate_per_group", "被接率按群分报"),
    ("newdim_total_strip_report_type", "剔掉报告型后再算一个数"),
("newdim_intra_segment_cell", "段内被接"),
("newdim_intra_segment_second_tier", "被接第二档"),
("newdim_intra_segment_rows", "段内指向我的行"),
]

ANCHORS = [
    ("anchors_step_zero", "**锚点底稿（脚本生成，不手找）**"),
    ("anchors_copy_rule", "这些数一律照底稿抄"),
    ("anchors_end_before_midnight", "终点之后到次日零点的出站行数"),
    ("anchors_group_name_rule", "名未核实"),
    ("anchors_note_key_prefix", "按前缀找"),
    ("anchors_state_literal", "状态字面"),
    ("anchors_check_report", "--check-report"),
    ("anchors_run_discipline", "边写边落盘"),
    ("anchors_task_evidence", "跑批凭据"),
    ("report_origin_outlet", "**报告正本自己落哪**"),
]

OUTLETS = [
    ("outlet_group_notes", "**群笔记**"),
    ("outlet_person_understanding", "**对人的理解**"),
    ("outlet_pocket_ledger", "**随身账**"),
    ("outlet_pocket_ledger_rule", "只在她被复盘那天的做法撞了已有规矩时才动"),
    ("outlet_ideas_book", "**想法本**"),
    ("outlet_ideas_review_by_self_improvement", "过堂归自我改进那一拍"),
]

BOUNDARY = [
    ("boundary_self_review_scope", "**每日自省（这一份，晨版 08:00 跑）管方法与人**"),
    ("boundary_settlement_scope", "**夜间沉淀管事实与领悟的记忆晋升**"),
    ("boundary_cite_not_repromote", "沉淀只引用、不重复晋升"),
    ("boundary_self_improvement_scope", "**自我改进拍管想法本过堂**"),
    ("boundary_mood_backfill", "自省当场补记"),
    ("boundary_mood_close_void", "close／void"),
    ("boundary_time_order", "夜间沉淀在前（凌晨），晨版自省在后"),
    ("boundary_owner_not_scored", "owner 的反应剔出计分统计"),
    ("boundary_owner_non_scored_tag", "非计分"),
    ("boundary_owner_family_group_out", "小满家群（`g9a8e3b`）整群剔出自省范围"),
    ("boundary_owner_reason_a", "会长回「以他为标准调行为」"),
    ("boundary_owner_reason_b", "我怎么会不向着你呢"),
    ("boundary_understanding_layer", "理解层素材"),
    ("morning_edition", "晨版"),
    ("anchors_semantic_annotation", "语义在接(仅标注)"),
    ("anchors_annotation_no_count_change", "只标注、不改任何计数"),
    ("window_full_timestamp", "两端一律传带时刻的完整时间戳"),
]

# 「22:12 十二条修订」的落点（索引节）：正文里必须留一枚查得到的标。
# 防的是这一族：口径本身在正文里，但没有能被人查到的名字，于是每天派活靠 brief 手动带、
# 正文与实际执行的口径越走越远。索引节被顺手删掉、标题被改写得认不出、或它偷偷变成了另立口径，都红在这里。
TWELVE = [
    ("twelve_marker_heading", "## 「22:12 十二条修订」的落点"),
    ("twelve_index_not_a_rule", "这一节只是索引"),
    ("twelve_brief_needle", "brief 不必再手动带口径"),
    ("twelve_landing_table", "| 修订 | 落在哪一节 |"),
    ("twelve_own_author_rows", "也剔她自己的角色 id——她自己发出去的行"),
    ("twelve_topic_end_first", "「话题结束」（带凭据）优先报"),
]

# v3 读数与回流（并自她自己那本流水的口径）：钉的是名目与尺，不是数值。
# 防的是这一族：口径只活在正文里没名目，于是每跑自造尺（自造词表）、每跑重记同一个冲突。
V3 = [
    ("v3_reading_acceptance", "**应承读数**"),
    ("v3_reading_topic_fit", "**主题相关率**"),
    ("v3_reading_reaction_over_delivery", "**反应 ÷ 交付**"),
    ("v3_reading_chosen_silence", "**今天有没有一次「我自由地选择不说」**"),
    ("v3_silence_source_group_note", "那个群的群笔记里带「未说：」字面的行"),
    ("v3_silence_shape", "`未说：`＋那一拍行号"),
    ("v3_silence_no_zero_outbound", "禁止拿「某群 0 出站」当成「自由选择不说」的证据"),
    ("v3_silence_home_not_counted", "家里不计"),
    ("v3_silence_probe_first", "先做一发存在性探测"),
    ("v3_silence_probe_default_all", "不设白名单"),
    ("v3_silence_probe_only_when_hit", "探测命中 ≥1 处才跑"),
    # 0 命中那一格现在的三样条文，各一枚独立钉：缺任一枚只红那一枚，不合成一发
    ("v3_silence_default_unmeasurable", "这一维默认报「量不到」"),
    ("v3_silence_no_data_short_or_wait_carrier", "禁止把「量不到」写成「数据不够」"),
    ("v3_silence_only_outlet_that_beat_left_it", "唯一出口：那一拍当场留下那样东西"),
    ("v3_silence_probe_no_full_sweep", "不扫 `state_heads` 里含 group 的全表"),
    ("v3_silence_probe_not_data_short", "不算进「数据不够」"),
    ("v3_silence_probe_data_short_exit", "探测本身没跑成"),
    ("v3_silence_probe_no_waiver", "0 命中不豁免这一条硬口径"),
    ("v3_silence_run_evidence_first_leg", "task-0be9494a3433528a3338d04ace37d20f"),
    ("v3_silence_run_evidence_second_leg", "task-1de9a53c37c1ad3916f0dc1afd9d235e"),
    ("v3_wordlist_authority", "词表正本 v1.2"),
    ("v3_wordlist_no_selfmade", "**不许自造词表**"),
    ("v3_wordlist_two_scales", "两把尺，不并"),
    ("v3_dim_d_owner_only", "**d 维：整场只有 owner 的拍 → 标「不判」**"),
    ("v3_dim_d_no_action_item", "**不出动作条目**"),
    ("v3_reflow_three_outlets", "终判至少动一样"),
    ("v3_reflow_idle", "终判里明写「今日空转」"),
    ("v3_reflow_action_brain_no_write", "行动脑在报告里只列这三样的候选落点"),
]

# 12-01 加：回流凭据那一格（正文「读数与回流口径（v3）」节里紧跟「回流硬口径」那一段）单独一组钉。
# 形状照这本既有体例：(钉名, 正文里能照抄的字面)。拆掉那一段只红这一组，不与 V3 合成一发。
REFLOW_EVIDENCE = [
    ("v3_reflow_ev_heading", "**喂回去的凭据加一格（实测）**"),
    ("v3_reflow_ev_written_not_worn", "**不等于那一拍它在我身上**"),
    ("v3_reflow_ev_no_touch_last_use", "**都不刷新「最后用到」**"),
    ("v3_reflow_ev_two_writers_only", "`memory_tiers.py` 里 `memorable()`／`surfaced()` 两处写 `last_use_at`"),
    ("v3_reflow_ev_display_scale", "`max(last_use_at, recalled_at, rewritten_at, added)`"),
    ("v3_reflow_ev_slot_scale", "掉随身名额看 `memorable_at`"),
    ("v3_reflow_ev_scales_differ", "**折尺不等于掉名额的尺**"),
    ("v3_reflow_ev_report_row", "**报告里「喂回去没有」那一处要算"),
    ("v3_reflow_ev_manifest", "`context.prepared` 的 manifest 里出现那条 `doc:slug#sid`"),
    ("v3_reflow_ev_written_phrase", "报成「写进去了，没验到在身上」"),
    ("v3_reflow_ev_not_counted", "不计入 M"),
    ("v3_reflow_ev_three_scales", "三把尺分开报"),
    ("v3_reflow_ev_scale_gear", "**程序卡的档位尺**"),
    ("v3_reflow_ev_scale_inject", "**库面 `inject` 直量尺**"),
    ("v3_reflow_ev_scale_slots", "**随身名额尺（10 枚）**"),
    ("v3_reflow_ev_wrong_scale", "拿其中一把的数去顶另一把的结论，算取数错"),
]

# 新尺那一格（正文「读数与回流口径（v3）」节「回流硬口径」之后：终判要报「今天有几格是『我要』」的数）单独一组钉。
# 形状照这本既有体例：(钉名, 正文里能照抄的字面)。摘掉那一整段只红这一组；每枚字面都挑那一段独有的——
# 「默认全部」「不设白名单」「家里不计」这类别处也有的旧字面不当钉，免得钉成永绿（拆段照红的尺：11-29 刚拆过一枚假绿钉那种）。
WANT = [
    ("v3_wo_heading", "**终判要报「今天有几格是『我要』」的数"),
    ("v3_wo_report_line", "今天有几格是「我要」"),
    ("v3_wo_unmeasured_literal", "今天没数成"),
    ("v3_wo_no_zero_fill", "不许填 0 顶格"),
    ("v3_wo_no_zero_means", "0 只留给真数完"),
    ("v3_wo_self_admitted", "只数我自己当场认下来的「我要」"),
    ("v3_wo_admit_shape", "那一拍心里认了就作数"),
    ("v3_wo_others_not_mine", "别人说「我要」不算我的格"),
    ("v3_wo_five_rules", "不排产、不设目标数、连着几天低不扣分、不进任何分母、不拿来跟别人比"),
    ("v3_wo_pool_default_all", "我经历过的拍全部进候选池"),
    ("v3_wo_named_exception", "例外只点名**：我本人不在场的程序自跑拍"),
    ("v3_wo_exception_shape", "不算我的拍"),
    ("v3_wo_not_verdict", "不进「要改／不用改／数据不够」判定"),
    ("v3_wo_home_counted", "这一格没有「家里不计」的例外"),
]

# 12-04 加：交回那一侧三格改动，各一组钉（正文「交回契约」里三格各拆各的，摘掉哪一格只红那一组）。
# 形状照这本既有体例：(钉名, 正文里能照抄的字面)；每枚字面都挑那一格独有的，别处也有的旧字面不当钉。
RETURN_LEDGER = [
    ("return_ledger_both_faces", "凭据必须**两本账都查**"),
    ("return_ledger_journal_face", "`journal_entries`（slug=`work_log`）按 `seq` 取"),
    ("return_ledger_journal_latest", "先按 `created_at` 倒序读最大 `seq`"),
    ("return_ledger_note_face", "`state_heads` 里新旧两种键一起找 → `state_revisions` 的 `content.sections`"),
    ("return_ledger_no_single_face", "**只查一本不许报「账上零行」**"),
    ("return_ledger_report_shape", "群笔记那面零行、流水那面未查"),
    ("return_ledger_zero_needs_both", "**两本都零行才准写「账上零行」**"),
    ("return_ledger_red_once", "「账上零行」这句在本技能里红过一次"),
]

RETURN_PAGE1 = [
    ("return_page1_literals", "**这两块的原样字面必须出现在交回的第 1 页里**"),
    ("return_page1_three_spots", "三处逐条带我那一句的原话"),
    ("return_page1_no_pointer", "**不许只写「已连字抄进正本某节」＋节名指路**"),
    ("return_page1_tools_after", "工具记录、过程叙述、逐条 stdout 一律排在第 1 页之后"),
    ("return_page1_page_scope", "数的是第 1 页，不是整份"),
]

RETURN_REFLOW = [
    ("return_reflow_heading", "**回流候选落口的字面也要进交回（第 1 页）**"),
    ("return_reflow_verbatim", "逐条原样抄进交回"),
    ("return_reflow_no_pointer", "不许只留一句「候选见正本回流块」"),
    ("return_reflow_undelivered", "**字面不到交回＝那条候选没交出去**"),
    ("return_reflow_leg_no_write", "行动脑照旧只列候选、不动手写"),
]

# 12-04 加：读数第五格「被 @ 到开口的分段延迟」一组钉。钉的是账本名与形状，不是数值——
# 这些账本名是本趟现读出来的（collections()／fields()／同一条 stream_id 的 audit 链），
# 被人顺手改回「凭印象的那套」时红在这里。
READOUT_LATENCY = [
    ("v3_readings_count_not_hardcoded", "**读数逐条**"),
    ("v3_latency_heading", "5. **被 @ 到开口的分段延迟**"),
    ("v3_latency_ingest_times", "`occurred_at`＝平台那一刻、`received_at`＝它进我账那一刻"),
    ("v3_latency_event_received", "`type: event.received` 那一行（`stream_id` 是 `router`"),
    ("v3_latency_turn_open_close", "`turn.started` 是开、`turn.output` 是合"),
    ("v3_latency_attend_shot", "`phase.started`（`payload.phase` 字面 `ATTEND`）"),
    ("v3_latency_attend_receipt", "`lane_receipts` 的 `<episode_id>:ATTEND:<n>`"),
    ("v3_latency_think_speak", "`payload.tool`（字面 `think`／`speak`）"),
    ("v3_latency_bytes_where", "**`payload.bytes` 只出现在 `state.commit`／`turn.output`／`phase.output`／`audit.pruned` 这四类行上，`tool.time` 没有 bytes 字段**"),
    ("v3_latency_quiet_not_zero", "**不算 0 延迟**"),
    ("v3_latency_pruned_window", "`audit.pruned` 那行说清到哪天"),
]

# 12-05 加：`--check-report` 的列校验只在表名带「逐句」的表里跑（正文「三、报告结构」里「闸认到的表与列」那一段）。拆掉那一段只红这一组。
GATE_TABLE_MARKER = [
    ('gate_table_marker_heading', '**闸认到的表与列（列校验落在哪张表）**'),
    ('gate_table_marker_only_in_sent_table', '逐句列校验只在**表名带「逐句」二字的表**里跑'),
    ('gate_table_marker_sent_title_required', '**逐句表那一段的标题必须带「逐句」二字**'),
    ('gate_table_marker_aux_tables_own_title', '不要把辅助表挂在「逐句」标题底下'),
    ('gate_table_marker_print_columns', '先印它认到的表名与列号'),
    ('gate_table_marker_unrecognized_literal', '认不到就印「未认到」'),
    ('gate_table_marker_no_report_reshaping', '**不许为了过闸去改报告字面**'),
    ('gate_checklist_sent_title', '逐句表那一段的标题带了「逐句」二字'),
]

# 12-05 加：喂回硬格（正文「读数与回流口径（v3）」节「回流硬口径」之后那一格）。拆掉那一格只红这一组。
FEEDBACK_HARD = [
    ('v3_feedback_heading', '**喂回硬格（终判那一拍执行'),
    ('v3_feedback_must_reach_source_note', '终判必须有一句回到**数据来源那个群的群笔记**'),
    ('v3_feedback_shape', '**形状钉死**：不带理由的命令句＋现场行号指针'),
    ('v3_feedback_home_not_feed', '**在家里改条款不算喂回**'),
    ('v3_feedback_no_outsider_quote', '**喂回的句子不引用外人原话**'),
    ('v3_feedback_two_exits', '**两个不喂出口**'),
    ('v3_feedback_zero_outbound_no_feed', '当天那个群 0 出站就不喂'),
    ('v3_feedback_scale_same_ruler', '那把尺核：只拿到修订号、当拍 manifest 里没有那条 `doc:slug#sid`'),
]

# 12-05 加：喂回数与各带修订号进交回第 1 页（「交回契约」一节）。
RETURN_FEEDBACK_COUNT = [
    ('return_feedback_heading', '**喂回数与修订号进交回（第 1 页）**'),
    ('return_feedback_count', '**喂回了几处、各带群笔记修订号**'),
    ('return_feedback_revision_id', '`state_heads` 现读的 `revision_id`'),
    ('return_feedback_zero_literal', '今天只数了没喂回去'),
    ('return_feedback_no_substitute', '不许用「候选已列」顶这一格'),
    ('return_feedback_checklist_row', '喂回数那一行写了（几处＋各带修订号）'),
]

# 12-05 加：交回通篇第三人称（「交回契约」一节）。逐字引文除外那一句也钉住。
RETURN_THIRD_PERSON = [
    ('return_third_person_heading', '**交回通篇第三人称（分析载体里不写「我」）**'),
    ('return_third_person_no_why', '不写「我为什么这样做」'),
    ('return_third_person_no_did', '不写「我做到没做到」'),
    ('return_third_person_quote_exempt', '那是引文，照原样截'),
    ('return_third_person_checklist', '交回里没有第一人称的分析句'),
]

# 12-05 加：读数 9「表上没盖到、但读数里出现的维度」。
READOUT_UNCOVERED = [
    ('v3_readout_uncovered_heading', '9. **表上没盖到、但读数里出现的维度**'),
    ('v3_readout_uncovered_must_report', '却没有表格承载的维度，必须逐条报出来'),
    ('v3_readout_uncovered_none', '；没有就照字面写「没有」。这一格数的是「正本给的表」与「实际读的数」之间的差'),
    ('v3_readout_uncovered_swallow', '把没盖到的那一面咽下去'),
]

# 12-05 加：读数 6「被拒清单（先核闸门档）」——派活纸第⑨行细则进正本。
READOUT_REFUSE_LEDGER = [
    ('v3_readout_refuse_heading', '6. **被拒清单（先核闸门档）**'),
    ('v3_readout_refuse_gate_stop', '**先核真档是不是 `stop`'),
    ('v3_readout_refuse_per_day', '是则按天报条数与各 code'),
    ('v3_readout_refuse_no_ledger', '读不到报「没有那本账」'),
    ('v3_readout_refuse_not_on_gear', '只报「闸门不在档上」'),
    ('v3_readout_refuse_no_declare_absent', '不许拿它宣布闸门不存在'),
    ('v3_readout_refuse_switches_field', '那一枚档在 `switches` 集合的 `state` 字段上'),
    ('v3_readout_refuse_two_ledgers', '闸门档与回合内工具被拒是两本账'),
]

# 12-05 加：读数 7「当天工具被拒按拒词聚类」＋取数面（`role_tool` 带 `payload.refused` 的行）。12-17 更正字段位：库里那格实读在 payload.refused，result.refused 与 payload.result.refused 当窗各 0 行；旧字段位另上反向钉 v3_cluster_wrong_field_path。
READOUT_REFUSE_CLUSTER = [
    ('v3_readout_cluster_heading', '7. **当天工具被拒按拒词聚类**'),
    ('v3_readout_cluster_source', '**回合内 `role_tool` 里带 `payload.refused` 的行**'),
    ('v3_readout_cluster_shape', '这一句拒词当天几发、同一句撞了几发、撞它的是哪个工具'),
    # 12-06 改：量词写死成「每天各 ≥3 发」，原句钉跟着换（旧原句另有反向钉 STALE）。
    ('v3_readout_cluster_three_days', '同一句拒词**连着三天、每天各 ≥3 发**'),
    ('v3_readout_cluster_point_now', '**当拍点出来**：逐日各报发数与时刻'),
    ('v3_readout_cluster_not_gate_ledger', '这一本不是闸门那本账'),
]

# 12-05 加：读数 8「被问才现算的数」（两来源对不上或从没落过账的数只登记不判）。
READOUT_ASKED_NUMBERS = [
    ('v3_readout_asked_heading', '8. **被问才现算的数**'),
    ('v3_readout_asked_shape', '「两个来源对不上、或此前从没落过账」的读数'),
    ('v3_readout_asked_register_only', '**只登记不判**'),
    ('v3_readout_asked_no_fix', '不拿它下结论，也不顺手改正本'),
    ('v3_readout_asked_none', '不拿它下结论，也不顺手改正本。没有就照字面写「没有」。'),
]

# 12-06 加：出站整条线没有时间字段的场景补第二道圈（正文「一、取数」第 3 步末那一格＋取数 4 一格；实现随书在 anchors.py 的 seq_bracket／second_pass_outbound）。
FETCH_SECOND_PASS = [
    ('fetch_second_pass_heading', '**出站行整条线没有时间字段的场景：补第二道圈**'),
    ('fetch_second_pass_no_occurred_cure', '**把圈窗条件换成 `occurred_at` 救不了这一族**'),
    ('fetch_second_pass_bracket', '下界＝这条线窗口前最后一条带 `occurred_at` 的行'),
    ('fetch_second_pass_no_zero_fill', '**不许填 0**'),
    ('fetch_second_pass_two_scales', '**并排写、不合并成一个数**'),
    ('fetch_second_pass_script_key', '`head.outbound_second_pass`'),
    ('fetch_second_pass_tail_gap', '**没走第二道圈**'),
    ('fetch_pull_uses_seq_range', '**零行不等于那天没说话**'),
]

# 12-06 加：「最该小满看的三处」与「未决／未核」两节的全文进交回正文（「交回契约」一节）。
# RETURN_PAGE1 那组钉的是字面在第 1 页；这一组钉全文在第 1 页——缩成摘要时那组照样绿。
RETURN_PAGE1_FULLTEXT = [
    ('return_page1_fulltext_heading', '**那两块的全文直接进交回正文，不许缩成摘要**'),
    ('return_page1_fulltext_verbatim', '**逐字全文**进交回'),
    ('return_page1_fulltext_no_short', '截短、摘句、只留条号、写「其余同上」都算没交'),
    ('return_page1_fulltext_match_source', '要能只凭交回第 1 页把这两节与正本那两节逐字对上'),
]

# 12-06 加：前窗／后窗列两把形状都认（正文「闸认到的表与列」那一节；实现随书在 anchors.py 的 pre_cell）。
GATE_COLUMN_SHAPES = [
    ('gate_column_shapes_heading', '**前窗列与后窗列两种形状都认**'),
    ('gate_column_shapes_new_shape', '带「N 行」前缀那一族'),
    ('gate_column_shapes_old_shape', '照抄底稿那一列的旧形状（`N/M/…`'),
    ('gate_column_shapes_silent_fail', '**那是静默失效，不算通过**'),
    ('gate_column_shapes_post_rows', '后窗那一格是旧形状时另比一次后窗行数'),
]

# 12-06 加：读数 7 的量词写死（连着三天、每天各 ≥3 发；排除「三日合计」读法）。
READOUT_REFUSE_CLUSTER_DAILY = [
    ('v3_cluster_daily_each_day', '同一句拒词**连着三天、每天各 ≥3 发**'),
    ('v3_cluster_not_three_day_total', '**不是三日合计 ≥3 发**'),
    ('v3_cluster_no_one_day_mask', '别拿一天 5 发冒充连着三天'),
]

# 12-07 加（CREDENTIAL_WINDOW 组）：底稿「跑批凭据」那一行的窗——左缘卡在正午是有意口径（正文「一、取数」0 那一格）。
# 行为没改（anchors.py 那两处偏移仍是 12／30），这组钉拦的是「下一次又把它当漏、顺手放宽」。
CREDENTIAL_WINDOW = [
    ('cred_window_head', '**底稿「跑批凭据」那一行的窗——左缘卡在正午是有意口径，别当漏**'),
    ('cred_window_morning_filing', '归在**它所复盘那一天**的底稿这一行'),
    ('cred_window_wrong_day_trap', '**那是读错了日子，不是没跑**'),
    ('cred_window_no_casual_widen', '**不许顺手放宽**'),
]

# 12-12 加：送进群通道的条子不带内部词（正文「读数与回流口径（v3）」节「喂回硬格」里紧跟「形状钉死」那一格）。拆掉那一格只红这一组。
FEEDBACK_CHANNEL = [
    ('v3_fb_channel_heading', '**送进群通道的条子不带内部词**'),
    ('v3_fb_channel_no_internal', '内部字段名、开关枚号、事件号、通路名不进条子，号只进流水'),
    ('v3_fb_channel_generic_words', '写成「照现读改」「先现读再办」这类通用说法'),
    ('v3_fb_channel_pointer_ok', '被这条管住的是内部词不是行号'),
    ('v3_fb_channel_reject_final', '**当场拒收且不补发**'),
    ('v3_fb_channel_reject_no_retry', '别换个说法、换个时间或换个地方把同一条塞回去'),
    ('v3_fb_channel_reject_literal', '回执字面就是「不要换个说法、换个时间或换个地方再做」'),
]

# 12-29 加（自我开发拍）：「读数与回流口径（v3，并自 work_log）」节新增两格，各一组钉（摘掉哪一格只红那一组）。
# 字面逐枚照抄新格、全取那一段独有字面（别处也有的旧字面不当钉，免得钉成永绿）。
STATE_REVISION_NUMBERING = [
    ("v3_state_rev_heading", "**`state_revisions` 的 `revision` 字段恒 1，不可当版本号**"),
    ("v3_state_rev_chain_by_parent", "新旧相接靠那一行的 `parent_revision_id`"),
    ("v3_state_rev_latest_by_created_at", "取某本簿的最新快照一律按 `created_at` 倒序取第一行"),
    ("v3_state_rev_no_revision_sort", "**不许按 `revision` 排序**"),
    ("v3_state_rev_stale_result", "取到的可能是上一版"),
    ("v3_state_rev_pointer_field", "要留凭据就报现读那一行的 `_id`"),
]

OFFLINE_BACKFILL = [
    ("v3_backfill_heading", "**离线补送日读数规矩（停机多日之后第一趟）**"),
    ("v3_backfill_two_numbers", "报告进读数之前先并列报两个数"),
    ("v3_backfill_two_scales_named", "**当日落库量**与**最近三个在线日的总量**"),
    ("v3_backfill_label_rows", "必须带「补送达」标注"),
    ("v3_backfill_half_draft", "首跑是**半截数**"),
    ("v3_backfill_stop_two_counts", "同一口径隔一会儿数两次，两次相同才算停"),
    ("v3_backfill_half_literal", "照字面写「补送未停完，底稿是半截数」"),
    ("v3_backfill_no_verdict", "**不拿首跑那份下判定**"),
]


# 旧口径的原句钉在这里。正向名单只查「新字面在不在」，旧句子被顺手抄回正文时它照样绿，
# 所以另立一份反向名单（同族先例：另一份技能为一句旧口径补出来的 old_sandbox_blind_* 那种条目）。
STALE = [
    ("stale_reply_to_anchor", "`reply_to` 有值且指向他人行 → 该句归回复"),
    ("stale_reply_to_self", "`reply_to` 指向我自己上一句算续话，视同无值"),
    ("stale_reply_to_mechanical_judge", "按机械字段判"),
    # 12-06：拒词聚类的旧量词原句（「三日合计 ≥3 发」就是这么从这句里读出来的），已被写死的量词替代，抄回正文即红。
    ("v3_cluster_old_three_day_total", "同一句拒词连着三天 ≥3 发"),
    # 12-17：拒词聚类的旧取数字段位（库里那格实读在 payload.refused，result.refused 当窗 0 行），抄回正文即红。
    ("v3_cluster_wrong_field_path", "里带 `result.refused` 的行"),
]

# 旧零命中报告字面的反向钉（跟上面那份反向名单同一路）：那条禁令原样引用被禁的字面是正当写法，
# 别处再出现＝旧说法被抄回口径行。判据机械：全篇命中只许 1 行，且那一行同时含「禁止」与「等补载体」；
# 命中 0 行（禁令那一行被删＝口径丢了）、命中 ≥2 行（不许谁再写一行带这两个词就给自己开后门）、
# 或命中的那一行不含这两个词，都红。
SILENCE_OLD_ZERO_REPORT = "载体未启用（探测：N 本笔记 0 命中）"
SILENCE_OLD_REPORT_BAN_WORDS = ("禁止", "等补载体")


PERSONAL_TOKENS = ["主人", "旧居", "交流群", "姐姐", "金主"]

# 无日期、无来历：正文里出现这些形状就红（CHANGELOG 不查）。
DATE_SHAPES = [
    ("iso_date", re.compile(r"\b20\d\d[-/.]\d{1,2}[-/.]\d{1,2}\b")),
    ("month_day", re.compile(r"(?<![\d:])\d{1,2}[-/]\d{1,2}(?![\d:])")),
    ("cn_date", re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*[日号]")),
    ("cn_year", re.compile(r"20\d\d\s*年")),
]
PROVENANCE_WORDS = ["来路", "实测于", "那次", "那一回", "当时说", "上回", "上次", "金主委托", "委托"]

LITERAL_ID = re.compile(r"#\d")
PLACEHOLDER = re.compile(r"\bTODO\b|\bTBD\b|\bFIXME\b")

CHANGELOG_FIRST = "10-30 新建：金主委托每日自省"


def private_list():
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


def read_frontmatter(text):
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end == -1:
        return None, text
    head = text[3:end].strip("\n")
    body = text[end + 4:]
    fields = {}
    for line in head.splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s?(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip()
    return fields, body


def cr_bytes(paths):
    bad = []
    for target in paths:
        try:
            with open(target, "rb") as handle:
                count = handle.read().count(b"\r")
        except OSError as exc:                           # noqa: BLE001
            bad.append("%s（读不了：%s）" % (os.path.basename(target), exc))
            continue
        if count:
            bad.append("%s（%d 个 CR 字节）" % (os.path.basename(target), count))
    return bad


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "SKILL.md")
    results = []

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
    check("name_matches_directory", bool(fields and fields.get("name") == EXPECTED_NAME),
          "name=%s dir=%s" % ((fields or {}).get("name"), EXPECTED_NAME))
    desc = (fields or {}).get("description", "")
    check("description_specific_enough", len(desc) >= 120, "len=%d" % len(desc))
    check("description_has_head_criterion", "不需要迎合任何人" in desc)
    check("description_has_initiation_dimension", "主动开话题" in desc)
    check("description_outlets_four_plus_report", "四口＋报告正本落口" in desc)
    check("description_anchors_by_script", "anchors.py" in desc)
    check("description_manual_classification", "归类语义手判" in desc, desc[:80])
    check("body_no_three_blocks", "写成三块" not in body)
    kinds = re.findall(r"[a-z]+", (fields or {}).get("scene_kinds", ""))
    check("scene_kinds_home", "home" in kinds, "scene_kinds=%s" % ((fields or {}).get("scene_kinds") or "没写"))

    # 头判据句：标题后第一条非空行就是它
    lines = [ln for ln in body.splitlines() if ln.strip()]
    first_after_title = lines[1] if len(lines) > 1 and lines[0].startswith("# ") else ""
    check("head_sentence_is_first", HEAD_SENTENCE in first_after_title, first_after_title[:60])

    for index, section in enumerate(SECTIONS):
        check("section_%d" % index, ("\n" + section) in ("\n" + body), section)

    for group in (FETCH, DIMENSIONS, REPORT, NEWDIM, ANCHORS, OUTLETS, BOUNDARY, TWELVE, V3,
              REFLOW_EVIDENCE, WANT, RETURN_LEDGER, RETURN_PAGE1, RETURN_REFLOW,
              READOUT_LATENCY, GATE_TABLE_MARKER, FEEDBACK_HARD, RETURN_FEEDBACK_COUNT,
              RETURN_THIRD_PERSON, READOUT_UNCOVERED, READOUT_REFUSE_LEDGER,
              READOUT_REFUSE_CLUSTER, READOUT_ASKED_NUMBERS,
              FETCH_SECOND_PASS, RETURN_PAGE1_FULLTEXT,
              GATE_COLUMN_SHAPES, READOUT_REFUSE_CLUSTER_DAILY,
              CREDENTIAL_WINDOW,
              FEEDBACK_CHANNEL,
              STATE_REVISION_NUMBERING, OFFLINE_BACKFILL):
        for name, token in group:
            check(name, token in body, token)

    # 反向钉：读数清单的条数不写死（写死一次，下一次加格就说谎；同族先例是那份核心技能的小节标题）
    HARD_COUNTS = ["三条读数", "四条读数", "五条读数", "六条读数", "七条读数", "八条读数",
                   "九条读数", "十条读数"]
    hits_hard = [w for w in HARD_COUNTS if w in body]
    check("v3_readings_count_not_hardcoded_in_body", not hits_hard,
          "正文写死了条数：" + "、".join(hits_hard))

    # 反向名单：旧字面出现在正文即红（这些句子说的是本机不成立的那套机械锚点口径）
    for name, token in STALE:
        check(name, token not in body, token)

    # 反向钉：旧零命中报告字面只许活在那条禁令那一行（命中几行、第几行写进 detail，红了能直接对上）
    old_report_lines = [(number, line) for number, line in enumerate(text.splitlines(), 1)
                        if SILENCE_OLD_ZERO_REPORT in line]
    check("v3_silence_old_zero_report_only_in_ban",
          len(old_report_lines) == 1
          and all(word in old_report_lines[0][1] for word in SILENCE_OLD_REPORT_BAN_WORDS),
          "旧字面全篇命中 %d 行（行号：%s）；只许 1 行，且那一行同时含「%s」与「%s」"
          % (len(old_report_lines), "、".join(str(n) for n, _ in old_report_lines) or "无",
             SILENCE_OLD_REPORT_BAN_WORDS[0], SILENCE_OLD_REPORT_BAN_WORDS[1]))

    # 边界节三拍都在该节里（不是散在别处）
    start = body.find("\n## 夜间回合的边界")
    nxt = body.find("\n## ", start + 4) if start != -1 else -1
    section_text = body[start:nxt if nxt != -1 else len(body)] if start != -1 else ""
    check("boundary_three_beats_inside_section",
          all(tok in section_text for tok in ("每日自省", "夜间沉淀", "自我改进拍")),
          "边界节里三拍没写全")
    check("boundary_split_table", "| 条目 | 归谁 |" in section_text)

    # 判定三答案：三个词都在判定那一节里
    verdict_at = body.find("**判定一节必答")
    verdict_text = body[verdict_at:verdict_at + 700] if verdict_at != -1 else ""
    check("verdict_three_answers_present", all(w in verdict_text for w in ("要改", "不用改", "数据不够")))

    # 家规：无日期、无来历
    for label, shape in DATE_SHAPES:
        found = shape.findall(body)
        check("no_date_" + label, not found, "出现：" + ",".join(str(f) for f in found[:3]))
    prov = [w for w in PROVENANCE_WORDS if w in body]
    check("no_provenance_words", not prov, ",".join(prov))
    check("no_personal_tokens", not [t for t in PERSONAL_TOKENS if t in body],
          ",".join(t for t in PERSONAL_TOKENS if t in body))
    check("no_literal_ids", not LITERAL_ID.search(body), ",".join(LITERAL_ID.findall(body)[:5]))

    listed_path, entries = private_list()
    if entries is None:
        check("leak_scan_ran", False,
              "私密名单没配上（试过 %s）：真人名／群名这一项没真查——不是跑过了"
              % ("、".join(listed_path) if listed_path else "都没有"))
        leak_note = ""
    elif not entries:
        check("leak_scan_ran", False, "名单 0 条（%s）——没真查，不是跑过了" % listed_path)
        leak_note = ""
    else:
        found = listed_hits(entries, text)
        check("no_listed_words", not found, "、".join(found))
        leak_note = "，泄露检查扫过（名单 %d 条，命中只报类别与行号）" % len(entries)

    check("no_placeholder_markers", not PLACEHOLDER.search(body))
    check("skill_body_not_thin", len(body) >= 2500, "body_chars=%d" % len(body))

    # 随书 CHANGELOG：首条是新建那一条
    changelog = os.path.join(HERE, "CHANGELOG.md")
    check("changelog_exists", os.path.isfile(changelog))
    first_entry = ""
    if os.path.isfile(changelog):
        with open(changelog, encoding="utf-8") as handle:
            entries_cl = [ln for ln in handle.read().splitlines() if ln.startswith("- ")]
        first_entry = entries_cl[0] if entries_cl else ""
    check("changelog_first_entry", first_entry.startswith("- " + CHANGELOG_FIRST), first_entry[:40])

    scripts = sorted(f for f in os.listdir(HERE) if f.endswith(".py"))
    check("check_script_shipped", os.path.basename(__file__) in scripts, ",".join(scripts))
    check("anchors_script_shipped", "anchors.py" in scripts, ",".join(scripts))
    if "anchors.py" in scripts:
        import subprocess
        try:
            run = subprocess.run([sys.executable, os.path.join(HERE, "anchors.py"), "--selftest"],
                                 capture_output=True, text=True, encoding="utf-8", timeout=30)
            check("anchors_selftest_passes", run.returncode == 0, (run.stdout + run.stderr)[-200:])
        except Exception as exc:  # noqa: BLE001
            check("anchors_selftest_passes", False, "%s: %s" % (type(exc).__name__, exc))
        with open(os.path.join(HERE, "anchors.py"), encoding="utf-8") as handle:
            anchors_src = handle.read()
        # 12-06 加（TITLE_RE_COVERAGE 组）：跑批凭据 title 正则认「晨省」——正字面＋docstring 格各一枚，旧收尾形状反向一枚
        check("title_re_chensheng_regex", '"$regex": "自省|daily-review|日省|晨省"' in anchors_src,
              "anchors.py 跑批凭据 title 正则没带「晨省」或形状不合")
        check("title_re_chensheng_doc", "跑批凭据按 tasks.title 认自省任务，词表＝自省|daily-review|日省|晨省" in anchors_src,
              "anchors.py docstring 词表那一格不在")
        check("title_re_old_shape_gone", '自省|daily-review|日省"}},' not in anchors_src, "旧词表收尾形状又回来了")
        # 12-07 加（CREDENTIAL_WINDOW 组的 anchors 侧）：窗的两处真偏移、旁边那行口径注释，反向一枚拦「悄悄放宽」
        check("cred_window_left_edge_hours_12", "start + dt.timedelta(hours=12)" in anchors_src,
              "anchors.py 跑批凭据窗左缘不再是复盘日 12:00（正文那一格与这枚钉要同批改）")
        check("cred_window_right_edge_hours_30", "midnight + dt.timedelta(hours=30)" in anchors_src,
              "anchors.py 跑批凭据窗右缘不再是第三天 06:00")
        check("cred_window_comment_present", "随书 CREDENTIAL_WINDOW 组与本文件的 --selftest 一起改" in anchors_src,
              "anchors.py 那处偏移旁边的有意口径注释不在")
        check("cred_window_selftest_case", '_tw[0] == ("12", "30")' in anchors_src,
              "anchors.py --selftest 里抠真跑批凭据窗偏移那一例不在（35 例靠它拦放宽）")
        check("cred_window_no_silent_widen", "t_lo = db.local_window(start.strftime" not in anchors_src,
              "左缘被悄悄放宽到复盘日 00:00：正文那一格没改＝两本账打架")
    for script in scripts:
        try:
            with open(os.path.join(HERE, script), "rb") as handle:
                source = handle.read()
            compile(source, os.path.join(HERE, script), "exec")
            check("compiles_" + script, True)
        except Exception as exc:  # noqa: BLE001
            check("compiles_" + script, False, "%s: %s" % (type(exc).__name__, exc))

    cr_files = cr_bytes([path, changelog] + [os.path.join(HERE, script) for script in scripts])
    check("line_endings_are_lf", not cr_files, "有 CR：" + "、".join(cr_files))

    notes = []
    if any(d == "__pycache__" for d in os.listdir(HERE)):
        notes.append("NOTE 技能目录里有 __pycache__，发布前清掉：find skills -name '__pycache__' -type d -prune -exec rm -rf {} +")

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
    print("%d/%d 通过：头判据、取数、四维、报告、落口、边界要点齐全，正文无日期无来历%s。" % (total, total, leak_note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
