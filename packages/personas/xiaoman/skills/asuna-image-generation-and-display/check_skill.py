#!/usr/bin/env python3
"""asuna-image-generation-and-display 的零依赖离线自检。

只查技能文件自己：frontmatter 能不能解析、name 与目录名是否一致、关键工具名 / 端点别名 /
服务路径 / 关键步骤 / 边界语句在不在、发图那条路（所有对话都是 speak 的 picture part，artifact_id 从「你能发的图」照抄）的清单字段与失败码在不在、
改图那条路（「改图与 generate_image」一节：source_image 入口、路线条数现读口径、三条 IMAGE_WORKFLOW_*
即时拒绝码、改图归属、本地 Pillow 修字、剥文字块判据、排队成本）在不在、
群聊生图上限那条（「群聊生图上限」一节标题、节内「最多 4 张」与「到顶默认不发」、
「唯一的例外」是不是 10:59 更正版、10:57 旧措辞有没有被抄回这一节）在不在、
「往群里发图之前的自检」一节在不在且四条要点（全年龄底线、看群笔记／最近聊天、只发自己做的图、
不为试功能发图）齐不齐、示例图路径是不是相对的、
2026-11-27 起加三组口径钉：pictures 那一步（两枚新拒词代号＋「进得去」那句＋清单里没 `needs` 键）、
inpaint 两条已知限制、「身体与特写的措辞」那一节；派图纸／直路速查／已有图进清单三组各加本趟新格的字面钉；
另加一枚 stale 钉——「永远进不去」「根本进不去」写回散文就红（那是 `pictures` 装上之前的旧说法）。
2026-11-28 D1 改名过渡（正本 intake.json version 1 把 `image_artifacts_from_program` 对我改叫「你能发的图」）：正文首提处并写两名；attach_context_offer 拆两枚（新名＋旧代码名，过渡期都要，过渡关再收）；「清单缺席」那格里 `attach_image` 工具也不出现的半句删（退役已在 active 包证实），钉改钉「清单块不出现＝这一轮不能发图」。
2026-11-29 过渡关收纯新名（D1 改名过渡收口：此刻我这份通知里所有块名都是新名，并写留着只会误导下次的我）：正文 322 与 364 括号里的旧代码名去掉（那两行只是在称呼这块），437 那格改写成「代码里叫 `session_class`」（那格要拿旧代码名去 `src/` 对东西，所以保留 X）；上面第 5 行的并写跟着去掉；`attach_context_offer` 换成 `attach_context_offer_first_mention_pure_new_name`（钉正文首提处那句纯新名整字面），旧代码名 `image_artifacts_from_program` 与 `session_class` 进 STALE_CLAIMS（不带反引号裸写回散文才红，反引号里的代码引用不算）；断言条数只增不减。

12-07 补两格（「本机已有那张图怎么进可发清单」那一节，REGISTER_SECTION 加六枚字面钉）：① 自检裁块（按盘上路径 `read_image`）每块各占一行登记，会把整张成品挤出「新的在前、一轮最多 6 张」那把尺；`read_image` 读已登记的 `blob-…` 不新增行、不动 `created_at`⇒ 补救＝拿同一个文件 `register_imported_image` 重登记一次、不是重画，且登记那一趟不许再跑裁块；② 同一份字节登记两次＝两枚 id，sha 可同可不同（剥不剥取决于登记走 `register_imported_image` 还是 `BlobStore.put`、以及那份字节里有没有文字块），交回成品把盘上 sha 与库行 sha 并排写、各标来源。
12-09 并一格＋收三处旧口（凭据＝12-07 21:36 本机私聊那一发，12-09 当拍从库 `artifacts`／`messages`／`episodes` 三本账现读）：「清单不是穷尽」写进「本机已有那张图…」那一节（发图直接拿登记回执里的 `artifact_id`，不为等清单刷新压图、不加派确认，被拒才回清单）；「清单缺席＝这一轮不能发图」那几处旧口收成只管「外面」与「外面托、家里办」两栏。REGISTER_SECTION 加五枚钉，另开 LIST_GATE_SCOPE 四枚（押 prose）。
同目录脚本能不能编译、SKILL.md 与同目录脚本的换行是不是 LF（读字节数 CR，文本模式那把尺看不见 CR）。

2026-10-05 起改口径：QQ 私聊发图是那一轮调用 `attach_image` 工具（DECIDE 阶段与它的 `attach`
字段已退役）。退役说法——`integration_dev`、`/skills` 挂载路径、把 DECIDE 的 `attach` 字段 /
`ATTACH_NOT_WHEN_SILENT` / `episode.rejections` / `maxItems: 1` 当当前流程——回到散文里就红。

2026-10-14 起再改口径（ADR-064 phase 2，REPLY_PARTS）：QQ（napcat）的 channel kind 声明了 reply parts，
那一轮她只通过 speak 说话，发图是 picture 那一项；没声明的对话（列着 attach_image 的那些）照旧。
判据押这两条路的说法在不在，不押裸字面量 attach_image 的在/不在——既不许硬要求它在，也不许硬要求它不在。

2026-11-13 起改成一条规则（这台机器 20:12 装的 loaded.commit 816e825ea84f 那一版）：所有对话只有 speak 能把话说出去，
正文不再发出去也不进消息库；发图在每一处都是 speak 的 picture part（artifact_id 照抄「你能发的图」）；
attach_image 与 stay_silent 这两个工具全线拿掉。跟着换的只有三条锚点的字面（断言条数不减、名单结构与节切片不动）：
description 那条改钉「发图都只有 speak 的 picture part」，正文路由那条改钉「speak 的 picture part」，静默那条改钉
「要么用 speak 发出去，要么这一回合到此为止」；attach_image、stay_silent 反进 STALE_CLAIMS——不带反引号写回散文
（当现行工具在用）才红，反引号里引用退役工具名照旧不算。

2026-10-16 起再补口径（改图通路现场验收）：「改图与 generate_image」一节必须在，且该节切片里
source_image 入口与三条 IMAGE_WORKFLOW_* 即时拒绝码必须齐（错误码在别处出现不算数——那一节才是教改图的地方）；
`九条路线全是 t2i` 是 2026-10-16 前的旧读数，反引号外裸写回散文（当现行事实）才红。

2026-10-16 v8 再补（群聊生图上限：主人提、小满定标准）：这一节进 SECTIONS（缺标题就红），节内切片必须含
「最多 4 张」与「到顶默认不发」（正文照主人原话抄，那一句写的是「到顶怎么办：默认不发。」，
两种写法任一命中即算在，都被删掉才红）。「唯一的例外」那段必须含「对外不报张数」（10:59 更正版），
10:57 旧版那句「超了要在交回时写一句」回到这一节就红——防止旧措辞把更正版覆盖掉。
标题被删时切片为空、这几条一起红：切片为空不等于查过，不会绿着放过。

同一轮补上泄露检查（这一族以前在本脚本里根本没有）：私密名单找得到就真扫，命中只报类别与名单行号；
找不到名单、或名单在却解析出 0 条有效词，都记一条红（leak_scan_ran），不像别的技能脚本那样 NOTE 一行就算过——
「检查项没跑」和「检查项过了」不能长得一样。名单定位依次试：ASUNA_PRIVATE_WORDS → ASUNA_DATA_ROOT →
asuna.config.DATA → 从脚本所在目录往上找 .runtime/private/personal-words.txt
（2026-10-16 实测更正：开发沙箱里两个环境变量都没设，但 `asuna` 能 import、第三条就够；
最后那条是给 `asuna` 不在 sys.path 上的环境兜底：裸检出、别的机器、装在 node_modules 里的冻结版）。

群发前自检的四条要点只在「往群里发图之前的自检」这一节里查：正文别处合法提到历史口径
（版本段引用「不发群」旧边界、试用记录里的旧句子）不算缺、也不误报红；把「不发群」这类
旧限制写回这一节才红。

归属与「过期说法」两类红只看散文：反引号里的字面量（错误码、历史段引用的旧句子、反证记录里
被改坏的副本内容）按引用处理，不算数——和占位标记同一套口径。

2026-10-20 起再补两条锚点判据（起因：ADR-083 重排 RUNTIME_API.md 后我指过去的节名失效过，
而这份自检里没有任何判据在守节名——节名改错它照绿）：`no_line_anchors`（反引号里的行号锚一律红，
判法照 asuna-usage-readout 那份搬、没有白名单）与 `section_anchors_resolve`（正文里 § 指节名的锚、
以及 RUNTIME_API.md 后面用箭头串起来的路径式节名，逐个去那份文档的标题表里找，找不到就红并报出
SKILL.md 的行号与那一行原文）。那份文档的找法不绑死环境：从脚本往上走认仓库根（.git 或
pyproject.toml）取根下那份，再退 core 候选根那份；两处都没有就报 UNCHECKED（没查），
不算过也不判红。这两条不进仓库共用测试：共用测试一红会卡住改文档节名的人（Claude 与主人 10-20 定的）。

2026-10-24 v11 再补一节判据（「本机已有那张图怎么进可发清单」）：第二条通路 register_imported_image 带
scope_key 那一格在不在（scope 字面值从 `scenes` 读、`source` 前缀决定这行算谁的、清单新的在前最多 6 张、
群那条从最新 200 行里筛、超 8 MiB 拒绝）、登记剥 PNG 文字块这条代价在不在（同一张图像素没动但 sha 与 size
都变：`d1aa3735…` 2,227,501 B → `748e7ce1…` 2,225,102 B，差 2,399 B ⇒ sha 不能当「与原件一模一样」的证据），
以及两条账面判据（`read_image` 按路径看过 ≠ 图在可发清单里；等不到 ack 那一支不进 `settle()` ⇒ 库里 UNKNOWN、
`sends.jsonl` 连那一行都不落，判到没到只有平台侧只读回读或对方本人；文本那格 DELIVERED 推不出图那格到了——
库里是两条独立消息行）。「只有 render_svg 这一条路」是 10-21 想法本里的待提案、本技能正文从没写过（本轮扫过
候选整棵、origin/main 那份文件与 `git log -S`，三处 0 命中）——它进 STALE_CLAIMS：不带反引号写回散文才红。

2026-10-27 起再补一节判据（「官方定妆」里的黑发配方）：正向双写 (jet black hair:1.4)＋(black hair:1.4)、
负面三项 white hair, silver hair, gray hair、以及两条限制（仅该路线验证、画完仍逐次 read_image）五条字面
押在该节切片里——配方与限制同等承重，只留配方不留限制，下次就会被当通用配方搬去别的路线。

2026-11-05 起再补两组判据（11-04 四张人像实测＋11-05 一趟真探测：新界面字段面与经验落正文）：
「人像实测」那一节（标题在 SECTIONS，节内保守字面「坐直＋拉链拉到下巴＋领口折起来」、反例构图「趴床／前倾／斜倚」、
英文写法 `zipper pulled up to chin`、自拍那条「手臂伸出画外」与「手机进画」当可选项、局部放大复核的三块裁图与 `resize`、
人物小平面那条 `no graphic` 与路线限制）押在该节切片里；11-05 现读字段面押在全篇
（回执 `warnings` 要看、`list_routes` 每条给哪些键那一小节；「参数面没有 `pose`／`pose_strength`」那枚钉 11-23 已反转，见下面 11-23 这段）、
「两把尺不是一把」——manifest `route_table` 与工具 `list_routes` 不是一个名单）。
切片为空不等于查过，标题被删那几条一起红。

2026-11-23 起工具面收 loras／pose／pose_strength 三键加 poses 查询（core 改动同趟发布），这本同步三块：
① 新节「直路速查：loras／pose／poses」（标题进 SECTIONS 末尾，老编号不动），节内 12 条字面压在该节切片里：先看当拍工具表再用、别默认写 character、
角色 LoRA 的完整调用形状与 0 是关掉、拒绝码 IMAGE_LORA_NOT_IN_WORKFLOW、poses 搜索形状与中文 0 命中换英文、view id 填 pose、改图不能同时传 pose、
回执核对的 people_detected 与 job= 续取没有 pose 这格。② 原来那枚 field_no_pose_param 钉（「没有 pose／pose_strength」）改钉「直接收 pose／pose_strength」；
③ STALE_CLAIMS 加三条旧说法（调弱 LoRA 工具面够不到、能不能传姿势：不能、工具面没这个键），散文里裸写回来才红；description 再加一枚「提到 loras 与 poses」。
一枚钉只钉得住那半句字面：同一格里其余字面被删不红，代价写在 CHANGELOG。

2026-11-06 起再补一节判据（「只画一次」——金主拍板「一张图只画一次，崩了就崩了，不要修」，
主人同日 15:26 补定交付端三条）：节标题进 SECTIONS，节内 20 条字面押在该节切片里——生产端四条
（一单一画、看过才算交、不许自行改提示词重画与它那条理由、崩了如实报、禁止暗修暗补、重画只在点单人
明确要之后且必须用原提示词）＋交付端三条（一次只出一版、不挑不攒、小瑕疵随图一句说明直接发、
大毛病只有「直接发」与「不发」两个出口）＋两条「不算重画」的边界与「本节优先于旧口径」。
切片为空不等于查过：标题被删那 20 条一起红。

2026-11-21 起「只画一次」再补两枚钉（来路：同一张横幅群像单子一夜跑三趟全没产物——两趟自报「画出来偏幼，
不落笔」＝拿审美判断拒单，第三趟把「按尺度改图」执行成「取源图＋压 JPEG」、交回里自己写「其余 6 位穿满，
根本没裸」＝没画却看起来像交件）：⑧ 取舍一律以派活纸为准、腿不许以审美／年龄感／观感拒单或不出图、
跑不出来只报具体失败原因不许报口味；⑨「改图」必须真跑生成步、只取源图＋压缩不算改图、生成步没跑交回
第一格明写「没画」。两枚押在该节切片里（once_paper_decides_by_brief／once_edit_runs_generation）；
一枚钉只钉得住那半句，删掉整块才红——同一块里另半句被删不红。

2026-11-19 起再补一族判据（黑边口径，与 asuna-image-upscale 第五节同一口径）：凡提到黑边的那一行
（扫描面＝SKILL.md ＋ 同目录 references/ 下的 .md，反引号里的引用剥掉；一格＝一条 bullet 连它的缩进续行——
旧那句「两枪都有」就在续行上，只按单行判会漏；按空行整块算又会把讲色温那条连坐进来，两条都是 11-19 反证实测）
只许写「部分构图会出现」这一档现象口径；
写成「两枪都有」「都会加」这一类全称句就红（black_border_no_universal_claim），把那句现象口径删掉也红
（black_border_phenomenon_wording）。限定在黑边族所在那一格——讲色温、指头数的那些「两枪」不在这一族，不许连坐。

2026-11-25 起「edit／改图通路读数」那一节进判据面（此前该节标题不在任何切片名单里，11-19 那条账自己写着）：
节标题进 SECTIONS，节内 13 条字面押在该节切片上——尺寸锁源取 32 倍（两枚实例并排：11-07 与 11-22）、
小特征下限 ≈8～10 px 与「预留本地像素贴那一手」、这类单默认按两趟排、「只改一处」是愿望不是保证与逐样回话、
软不软要按解码像素量、源件真实格式看解码不看文件名、投递面不许先答应发私聊、交回契约指向「只画一次」⑨。
一枚钉只钉得住那半句字面，同一格其余字面被删不红。

2026-12-01 起再加三组钉（正文新写一格：CFG 1 那一族第五层——正向里的否定句也不进采样，所有「不要」一律翻成正面事实句；
外加「步骤 1」末尾那行指向它的指针）：正文那一格 9 枚、节标题那句 1 枚、指针那行 1 枚，三组各钉各的，押散文不押切片（同 11-28 那批口径）。

不联网、不调生图服务、不生成图、不写 Mongo、不发 QQ。

用法：
    python3 check_skill.py [SKILL.md 路径]        # 默认取脚本旁边的 SKILL.md
    python3 skills/asuna-image-generation-and-display/check_skill.py   # 候选根目录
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

# 关键工具名与它们必须出现的语境（子串，按字面查）
TOOLS = [
    ("tool_import_artifact", "import_integration_artifact"),
    ("tool_import_endpoint_alias", 'endpoint="image"'),
    ("tool_read_image", "read_image"),
    ("tool_read_image_fence_error", "IMAGE_ATTACHMENT_NOT_IN_SCENE"),
    ("tool_read_image_route_error", "VISION_ROUTE_UNSUPPORTED"),
    ("import_artifact_path_arg", "artifact_path"),
    ("import_target_arg", "target_relative_path"),
    ("import_size_cap_arg", "max_bytes"),
    ("import_overwrite_arg", "overwrite"),
    ("receipt_sha256", "sha256"),
]

# 服务侧必须写清的路径 / 契约
SERVICE = [
    ("service_manifest", "/.well-known/agent-manifest.json"),
    ("service_resolve", "/project/resolve"),
    ("service_generate", "/project/generate"),
    ("service_job_poll", "/project/jobs/"),
    ("service_view_url", "/view?filename="),
    ("service_ready_only", "ready=true"),
    ("service_result_contract", "result_contract"),
    ("service_prompt_granularity", "prompt_granularity"),
    ("service_config_probe_host", "integration_test"),
    ("probe_script_in_channel_candidate", "napcat-qq"),
]

# 硬边界：这些句子必须在，否则下次容易越界
BOUNDARIES = [
    ("boundary_group_own_only", "群里只发这个群自己的图"),
    ("boundary_no_base64_transport", "base64"),
    ("boundary_keep_qq_adapter", "QQ 适配器"),
    ("boundary_no_visual_review_claim", "未做视觉复核"),
    ("boundary_honest_failure", "如实"),
    ("boundary_no_regen_for_test", "不为了"),
    ("size_cap_numbers", "4 MiB"),
    ("small_display_copy", "SaveAnimatedWEBP"),
]

# QQ 私聊 attach_image 发图：前提、来源、写法、失败码，一条都不能漏
ATTACH = [
    # 前提
    # 2026-11-13 一条规则：所有对话都只有 speak 的 picture part；attach_image 这个工具全线拿掉。
    # 押「同一条路」的说法，不押裸字面量 attach_image 的在/不在（退役工具名反进 STALE，反引号里的引用不算）。
    ("attach_qq_speak_picture", "speak 的 picture"),
    ("attach_non_qq_route", "speak 的 picture part"),
    # 11-29 过渡关收纯新名：旧代码名不再进正文。两枚钉各咬各的——
    # attach_context_offer_new_name 钉新名在正文；attach_context_offer_first_mention_pure_new_name 钉正文首提处那一句是纯新名整字面
    # （旧代码名写回那个括号＝字面断掉＝红；那一句被改写或删掉同样红）。旧代码名另在 STALE_CLAIMS 兜反引号外裸写。
    ("attach_context_offer_new_name", "你能发的图"),
    ("attach_context_offer_first_mention_pure_new_name", "上下文出现「你能发的图」，那一轮由她用 speak 的 picture part"),
    ("attach_owner_private", "owner_private"),
    ("attach_dm_route", "target.type=dm"),
    ("attach_offer_bounded", "最多 6 条"),
    ("attach_offer_absence", "清单缺席"),
    # 11-28：attach_image 退役已在 active 包证实（全 py 只剩 reasons.py:98 旧码映射），正文 1158 那半句改等号口径，钉跟着换。
    ("attach_list_absence_eq", "清单块不出现＝这一轮不能发图"),
    # 只对主人私聊
    ("attach_group_refused", "确定性拒绝"),
    # 图从哪来
    ("attach_source_blobstore", "BlobStore"),
    ("attach_source_registered_flag", "registered: false"),
    ("attach_from_linked_scene", "from_linked_scene"),
    ("attach_canonical_person", "canonical person"),
    ("attach_local_scope_example", "scene:local-dm"),
    ("attach_qq_scene_example", "（主人的 QQ 私聊场景，场景 id 以配置为准）"),
    # 怎么写（当前口径：所有对话都用 speak 的 picture part，artifact_id 从「你能发的图」照抄）
    ("attach_max_one_per_turn", "一回合最多一张"),
    ("attach_replace_on_second_call", "再调用就换成新的那张"),
    ("attach_id_required", "必填"),
    ("attach_id_not_a_path", "不是文件路径也不是文件名"),
    ("attach_speak_no_see_image", "见图"),
    ("attach_metadata_first_row", "第一行"),
    ("attach_adapter_capability", "supports=image"),
    ("attach_silent_no_send", "要么用 speak 发出去，要么这一回合到此为止"),
    # 工具侧失败码（工具错误，同回合可改）
    ("attach_reject_is_tool_error", "工具错误"),
    ("attach_fix_same_turn", "同一回合"),
    ("attach_err_target_not_allowed", "ATTACH_TARGET_NOT_ALLOWED"),
    ("attach_err_not_in_context", "ATTACH_ARTIFACT_NOT_IN_CONTEXT"),
    ("attach_err_artifact_unavailable", "ATTACHMENT_ARTIFACT_UNAVAILABLE"),
    ("attach_err_scope_denied", "ATTACHMENT_SCOPE_DENIED"),
    ("attach_err_not_an_image", "ATTACHMENT_NOT_AN_IMAGE"),
    ("attach_err_not_an_image_literal", "这不是一张能发的图片"),
    ("attach_err_over_limit", "ATTACHMENT_OVER_LIMIT"),
    ("attach_err_hash_mismatch", "ATTACHMENT_HASH_MISMATCH"),
    ("attach_outbound_size_cap", "8 MiB"),
    # 字节端点侧失败码
    ("attach_endpoint_attempt_mismatch", "PUBLICATION_ATTEMPT_MISMATCH"),
    ("attach_endpoint_not_declared", "ATTACHMENT_NOT_DECLARED"),
    ("attach_endpoint_artifact_denied", "ATTACHMENT_ARTIFACT_DENIED"),
    ("attach_endpoint_sha_mismatch", "ATTACHMENT_SHA_MISMATCH"),
    ("attach_endpoint_media_type_mismatch", "ATTACHMENT_MEDIA_TYPE_MISMATCH"),
    # 适配器侧读法与历史读法
    ("attach_group_not_her_own", "ACCESS_DENIED_SEND"),
    ("attach_adapter_unknown_target", "attachment_target_not_enabled"),
    ("attach_adapter_over_limit", "attachment_over_limit"),
    ("attach_adapter_fetch_unavailable", "attachment_fetch_unavailable"),
    ("attach_adapter_not_an_image", "attachment_not_an_image"),
    ("attach_adapter_sends_nothing", "整条不发"),
    ("attach_skipped_marker", "attachment_skipped"),
    ("attach_skipped_reason", "channel_does_not_declare_image"),
    ("attach_history_attested", "attested"),
    ("attach_history_evidence_mismatch", "attachment_evidence_mismatch"),
    # 还没实测的那一条，别被写成「已经能看到图了」
    ("attach_base64_uri_caveat", "base64://"),
    # 旧 DECIDE 流程只作历史保留：历史段必须在，且明说别照它教当前流程
    ("attach_history_section", "旧写法别照做"),
    ("attach_history_decide_retired", "DECIDE 阶段已退役"),
]

# 改图那条路（2026-10-16 现场验收）：入口、路线读数、即时拒绝码、归属、本地修字、剥文字块、排队成本。
# 押这些字面量在不在；「九条路线全是 t2i」反过来进 STALE_CLAIMS（旧读数写回散文才红）。
EDIT = [
    # 入口：source_image 收 ref / artifact_id，能喂的图 = read_image 这一回合能看的那些
    ("edit_source_image_entry", "source_image"),
    ("edit_route_count", "条数现读"),
    ("edit_route_required", "qwen-image-2.1-edit"),
    ("edit_route_optional_marked", "标 `optional`"),
    ("edit_service_picks_edit_route", "服务自己挑一条改图路线"),
    # 配错路线：瞬时返回，不排队、不白传图
    ("edit_err_takes_no_source", "IMAGE_WORKFLOW_TAKES_NO_SOURCE"),
    ("edit_err_needs_source", "IMAGE_WORKFLOW_NEEDS_SOURCE"),
    ("edit_err_needs_more_pictures", "IMAGE_WORKFLOW_NEEDS_MORE_PICTURES"),
    ("edit_pictures_without_workflow", "PICTURES_WITHOUT_WORKFLOW"),
    ("edit_picture_not_in_workflow", "IMAGE_PICTURE_NOT_IN_WORKFLOW"),
    # 归属：改自己的还是我的；改别人的 produced: false、只能发回原图所在对话
    ("edit_own_result_mine", "改我自己画的图，结果还是我的"),
    ("edit_others_result_produced_false", "produced: false"),
    ("edit_send_back_to_origin", "只能发回原图所在那个对话"),
    # 修图内错字：本地 Pillow 合成，家里才有 sandbox_run
    ("edit_local_fix_pillow", "Pillow"),
    ("edit_fonts_present", "中文字体不缺"),
    ("edit_group_no_sandbox_run", "群里交出去的任务没有"),
    # 发出去的图剥掉 PNG 文字块；任务目录原件照旧带 prompt 块
    ("edit_strip_text_chunk", "tEXt"),
    ("edit_strip_itxt_chunk", "iTXt"),
    ("edit_strip_ztxt_chunk", "zTXt"),
    ("edit_pixels_untouched", "一个字节不动"),
    ("edit_images_speak_criterion", "图也是会说话的东西"),
    # 排队成本：一次改图排队约 85 秒、生成约 60～88 秒，别连烧
    ("edit_queue_seconds", "85 秒"),
    ("edit_no_burn_backtoback", "别连烧"),
]

# 「edit／改图通路读数」这一族（2026-11-25 起）。这一节此前不在任何切片判据面里
# （CHANGELOG 11-19 那条自己写着「该节标题不在任何切片判据的名单里」），11-25 新写的几格先配钉：
# 一枚钉只钉得住那半句字面，同一格其余字面被删不红。
EDIT_READOUT_HEADING = "## edit／改图通路读数"
EDIT_READOUT = [
    ("pin_edit_readout_size_rule", "输出尺寸锁源尺寸、按 32 的倍数取整"),
    ("pin_edit_readout_size_two_instances", "同一条规矩，两枚实例"),
    ("pin_edit_readout_size_instance_1122", "822×1200 → 832×1216"),
    ("pin_edit_readout_small_feature_floor", "小特征的尺寸控不住"),
    ("pin_edit_readout_pixel_floor", "≈8～10 px"),
    ("pin_edit_readout_local_pixel_paste", "预留本地像素贴那一手"),
    ("pin_edit_readout_two_pass_default", "默认按两趟排"),
    ("pin_edit_readout_one_change_not_guaranteed", "「只改一处」是愿望不是保证"),
    ("pin_edit_readout_report_locked_items", "纸上点名保住的每一样还在不在"),
    ("pin_edit_readout_measure_softness_first", "按解码后的像素量过再说"),
    ("pin_edit_readout_format_by_decode", "源件真实格式看解码，不看文件名"),
    ("pin_edit_readout_no_dm_promise", "不许先答应「好了发你私聊」"),
    ("pin_edit_readout_points_to_once_contract", "指向「只画一次」⑨"),
]

# 往群里发图之前的自检：这一节必须在，四条要点必须都在这一节里（不是正文随便哪处）。
# 只在这一节的范围内查——正文别处合法提到历史口径（版本段引用「不发群」旧边界、
# 试用记录里的旧句子）不算缺，也不算多。
GROUP_PRECHECK_HEADING = "### 往群里发图之前的自检"
GROUP_PRECHECK = [
    # 1. 全年龄是底线
    ("group_pre_all_ages", "全年龄"),
    # 2. 先看群笔记，没有就看当场最近聊天；判断不了就不发
    ("group_pre_group_notes", "笔记"),
    ("group_pre_recent_chat", "最近聊天"),
    ("group_pre_cant_judge_no_send", "判断不了"),
    # 3. 只发自己做的图，别人发进来的不转
    ("group_pre_own_only", "这个群自己的图"),
    ("group_pre_no_forward_others", "别人发进来的图"),
    # 4. 不为试功能发图，不发不算损失
    ("group_pre_no_feature_test", "试功能"),
    ("group_pre_not_a_loss", "不算损失"),
]
# 已退役的「不发群」旧限制不许写回这一节；只查这一节，别处引用历史口径不误报
GROUP_PRECHECK_STALE = ["不发群", "群里不发图"]

# 群聊生图上限（2026-10-16 主人提、小满定标准）：这一节必须在，节内两处硬指标必须在，
# 「唯一的例外」那段必须是 10:59 更正版。10:57 旧版那句「超了要在交回时写一句」回到这一节就红——
# 防止有人拿旧措辞把更正后的版本覆盖掉。只在这一节的切片里查：版本段／试用记录／离线自检里
# 合法引用这句话不算数（与 GROUP_PRECHECK_STALE 同一口径）。
CAP_HEADING = "## 群聊生图上限"
# 每条给一组写法，任一命中即算在：正文照主人原话抄，写的是「到顶怎么办：默认不发。」，
# 「到顶默认不发」是 frontmatter／版本段用的简写。两种都被删掉才算这条红。
CAP_SECTION = [
    ("cap_max_four", ("最多 4 张",)),
    ("cap_default_no_send", ("到顶怎么办：默认不发", "到顶默认不发")),
]
CAP_OVERRIDE_MUST = "对外不报张数"           # 10:59 更正版的那句
CAP_OVERRIDE_STALE = ["超了要在交回时写一句"]  # 10:57 旧版措辞，抄回来就红

SECTIONS = [
    "## 用途",
    "## 前提与授权",
    "## 步骤 0",
    "## 步骤 1",
    "## 步骤 2",
    "## 步骤 3",
    "## 步骤 4",
    "## 步骤 5",
    "## 步骤 6",
    "## 步骤 7",
    "## 边界",
    "## 离线自检",
    "## 已知坑",
    "## 步骤 8",          # 追加在末尾：老检查名（section_0..section_14）不跟着移位
    "### 往群里发图之前的自检",   # 步骤 8 下的子节；同样追加在末尾，老编号不动
    "## 改图与 `generate_image`",
    "## 群聊生图上限",
    "## 本机已有那张图怎么进可发清单",
    "## 人像实测：构图决定拉链、自拍别指望手机、交图前放大复核",
    "## 只画一次（一单一画，崩了不修）",   # 2026-11-06 新增：一单一画、崩了不修
    "## 直路速查：loras／pose／poses",       # 2026-11-23 新增：追加在末尾，老编号不动（与下面 QUICK_HEADING 同字）
    "## edit／改图通路读数",   # 2026-11-25 新增：追加在末尾，老编号不动
]

# 已经过期的说法：出站图片能力上线后、DECIDE 退役后不能再这么写（只看散文，反引号里的引用不算）
STALE_CLAIMS = [
    "QQ 私聊现在收不到图",
    "宿主 outbox 只交",
    '私聊段白名单是 ("text",)',
    "integration_dev",
    "/skills/asuna",
    "DECIDE 给 attach",
    "ATTACH_NOT_WHEN_SILENT",
    "episode.rejections",
    "maxItems: 1",
    # 2026-10-14：QQ 那轮发图已是 speak 的 picture；反引号外裸写回这句（当现行流程）才红
    "那一轮调用 attach_image",
    # 2026-10-16：改图路线已上线（含 edit）；反引号外裸写回这句（当现行事实）才红
    "九条路线全是 t2i",
    # 2026-11-04 v8.2：路线条数与端口改成现读；写死的旧读数写回散文（反引号外）才红
    "共 11 条",
    "现量 11 条",
    "18191",
    # 2026-10-24：「只有 render_svg 这一条路」是 10-21 想法本里的待提案，本技能正文从没写过；
    # 反引号外裸写回散文（当现行事实）才红，反引号里的引用不算。
    "只有 render_svg 这一条路",
    "只有 render_svg 这条路",
    # 2026-10-24 v12：「图从哪来」已是三条（现画的／render_svg 渲的／已有字节带 scope_key 登记的），
    # 失败码表那格也改成按来源前缀写；这两种旧说法不带反引号写回散文（当现行事实）才红。
    "两条，都由程序登记",
    "群里只发她自己生成并导入的图",
    # 2026-11-13 一条规则：这两个工具全线拿掉，发图在所有对话都是 speak 的 picture part。
    # 不带反引号把名字写回散文（当现行工具在用）才红；反引号里的引用不算。
    "attach_image",
    "stay_silent",
    # 2026-11-23：工具面已经收 loras／pose／pose_strength／这三种旧说法不带反引号写回散文（当现行事实）才红。
    "调弱 LoRA 工具面够不到",
    "能不能传姿势：不能",
    "工具面没这个键",
    # 2026-11-29 过渡关收纯新名（D1 改名过渡收口）：这两枚是旧代码名，正文里现在只在反引号里引代码时才可能出现；
    # 不带反引号写回散文（当现行名字用）才红，反引号里的代码引用不算。
    "image_artifacts_from_program",
    "session_class",
]

# 人像实测（2026-11-05 落正文；11-04 四张人像实测 + 11-05 一趟便宜档复核）。
# 押在「人像实测」这一节的切片里：这些是下次画人像能直接照抄的字面，散到别处或删掉就等于经验又丢了。
PORTRAIT_HEADING = "## 人像实测：构图决定拉链、自拍别指望手机、交图前放大复核"
PORTRAIT = [
    ("portrait_leaning_opens_zipper", "趴床／前倾／斜倚"),
    ("portrait_conservative_literal", "坐直＋拉链拉到下巴＋领口折起来"),
    ("portrait_english_zipper", "zipper pulled up to chin"),
    ("portrait_english_collar", "folded collar"),
    ("portrait_cheap_draft_not_verdict", "判不了"),
    ("portrait_selfie_arm_out_frame", "手臂伸出画外"),
    ("portrait_selfie_phone_optional", "当**可选项**"),
    ("portrait_read_before_send", "登记进清单 ≠ 能发"),
    ("portrait_three_crops", "领口／拉链、手、脸"),
    ("portrait_zoom_upscale", "resize"),
    ("portrait_small_planes_no_graphic", "no graphic"),
    ("portrait_small_planes_route_limit", "别的路线没重测"),
]

# 11-05 现读字段面（押全篇：这几条住在「直路」与「姿势」两节，判的是「别把工具面当服务端面」）。
FIELD_SURFACE = [
    ("field_warnings_read", "出图 ≠ 参数被接受"),
    ("field_pose_param_on_tool", "直接收 `pose`／`pose_strength`"),   # 11-23 反转：原钉是「没有」
    ("field_list_routes_keys", "每条给哪些键"),
    ("field_two_rulers", "两把尺不是一把"),
    ("field_job_is_resume", "超时续取"),
]


# 直路速查（2026-11-23 工具面收 loras／pose／poses）：押在这一节的切片里，这些是下次能直接照抄的调用形状。
QUICK_HEADING = "## 直路速查：loras／pose／poses"
QUICK = [
    ("quick_check_tool_table_first", "先判这节能不能用"),
    ("quick_tool_table_is_the_gate", "当拍工具表"),
    ("quick_lora_id_not_hardcoded", "别默认写 `character`"),
    ("quick_lora_call_shape", '"loras": {"character": 0.4}'),
    ("quick_lora_zero_is_off", '{"character": 0}'),
    ("quick_lora_unknown_id_code", "IMAGE_LORA_NOT_IN_WORKFLOW"),
    ("quick_poses_search_shape", '"poses": "sit"'),
    ("quick_chinese_zero_hit_use_english", "中文 0 命中就换英文词"),
    ("quick_pose_call_shape", '"pose": "full_single_P012_front"'),
    ("quick_edit_cannot_take_pose", "pose_unsupported"),
    ("quick_receipt_people_detected", "people_detected"),
    ("quick_job_pickup_has_no_pose", "续取只取图"),
    ("quick_pose_search_english_first", "先英文，中文只当补充"),
    ("quick_pose_strength_no_hardcoded_default", "不传时的默认按族给"),
]


def quick_section_slice(body):
    """「## 直路速查…」标题下、下一个二级标题之前的正文。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 直路速查"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


# 只画一次（2026-11-06 金主拍板「一张图只画一次，崩了就崩了，不要修」，主人 15:26 补定交付端三条）。
# 押在「只画一次」这一节的切片里：这一节管的是「崩了别自己偷偷修」，字面丢了规矩就等于丢了。
# 切片为空不等于查过——标题被删那 20 条一起红。
ONCE_HEADING = "## 只画一次（一单一画，崩了不修）"
ONCE = [
    # 两头都没有「修」这个出口（总纲）
    ("once_no_fix_exit_at_all", "两头都没有「修」这个出口"),
    # 生产端 ①–④
    ("once_one_call_per_order", "一次点单只调一次生成"),
    ("once_read_image_gates_handoff", "看过才算交"),
    ("once_n_orders_are_n_single_draws", "点单要 N 张＝ N 条单子各画一次"),
    ("once_no_self_redraw", "不自己重画"),
    ("once_reason_drift", "每修一次画面就离原单远一格"),
    ("once_owner_verdict", "崩了就崩了，不要修"),
    ("once_report_crash_plainly", "如实报崩了"),
    ("once_no_silent_fix", "禁止暗修暗补"),
    ("once_redraw_only_on_order", "重画只发生在点单人明确说「再画」之后"),
    ("once_redraw_uses_original_prompt", "用原提示词"),
    ("once_not_broken_base", "不拿崩掉那版当底"),
    # 交付端 ⑤–⑦（主人 11-06 15:26 补定）
    ("once_delivery_one_version", "交付端一次只出一版"),
    ("once_pick_one_no_stacking", "不挑不攒"),
    ("once_minor_flaw_send_with_note", "小瑕疵随图一句说明直接发"),
    ("once_major_flaw_two_exits", "要么直接发，要么不发——没有「修」"),
    ("once_no_bad_version_as_base", "不拿坏版本当底改提示词，不自作主张重画"),
    # 两条「不算重画」的边界与旧口径优先
    ("once_timeout_not_redraw", "超时不等于画失败"),
    ("once_cap_is_budget_only", "不是默认张数"),
    ("once_this_section_wins", "以本节为准"),
    # ⑧⑨（2026-11-21：一夜三趟没产物——两趟拿审美拒单、一趟拿「取到并压好」冒充改图）。各一枚钉：
    # 钉只钉那半句字面，同一块里另半句被删不红（代价写在 CHANGELOG）。
    ("once_paper_decides_by_brief", "一律以派活纸为准"),
    ("once_edit_runs_generation", "只取源图＋压缩"),
]


def once_section_slice(body):
    """「## 只画一次…」标题下、下一个二级标题之前的正文（含 ### 子节）。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 只画一次"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


def portrait_section_slice(body):
    """「## 人像实测…」标题下、下一个二级标题之前的正文。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 人像实测"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


# 反引号里的字面量是引用（示例、错误码、历史段与被改坏副本里引用的旧句子），只在散文里判红。
# 11-27 这一趟新写的口径（`pictures` 那一步、inpaint 两条已知限制、「身体与特写的措辞」那一节）。
# 各组钉各自那一段：拆掉哪一段红哪一组。钉数与组数从当拍脚本输出读，正文不写死。
PICTURES_STEP = [
    ("pictures_step_key", "`pictures` 是「这条路线还要别的图」那个口"),
    ("pictures_step_with_workflow", "必须和 `workflow` 同写"),
    ("pictures_step_inpaint_reachable", "inpaint 路线现在从 `generate_image` 进得去"),
    ("pictures_step_face_no_source", "**这两条没有 `source_image` 键**"),
    ("pictures_step_no_needs_key", "**清单里没有 `needs` 键"),
]

# 作废说法（反引号外裸写回散文才红，与 STALE_CLAIMS 同一口径，只是本趟新加的两串）
PICTURES_STEP_STALE = ["永远进不去", "根本进不去"]

PAINT_LIMITS = [
    ("inpaint_mask_narrow_rule", "遮罩边界贴着目标结构画，宁窄不宽"),
    ("inpaint_mask_extra_grows", "多圈一寸，模型就在多出来的那一寸里长东西"),
    ("inpaint_tone_grade_limit", "改结构可行、改色调档位不可行"),
    ("inpaint_stop_after_fourth", "连抽到第四发仍不合格就停手"),
    ("inpaint_mask_png_how", "`blob-…` id 就能喂 `pictures`"),
]

BODY_WORDING_HEADING = "## 身体与特写的措辞：写覆盖区域、写肢体数量上限（11-27）"
BODY_WORDING = [
    ("body_wording_region_not_density", "写覆盖区域，不只写密度"),
    ("body_wording_unverified", "还没有一发做成"),
    ("body_wording_limb_cap", "要写肢体数量上限"),
    ("body_wording_n1_sample", "样本不足"),
]


# 11-27 补缺那一趟：底模默认＋例外点名、图槽数、造遮罩的 PNG、姿势库视角值与族名（都押整份正文）。
GAP_FILL = [
    ("gap_default_base_all_plus_exceptions", "默认全部、例外点名，不是白名单"),
    ("gap_role_lora_means_switch_route", "要角色 LoRA 是换路线名，不是加参数"),
    ("gap_parameter_schema_unread", "服务端 `parameter_schema` 没读"),
    ("gap_required_slots_five", "有必填图槽的路线 5 条"),
    ("gap_mask_png_how", "遮罩 PNG 怎么造"),
    ("gap_grow_mask_reading_no_receipt", "回执没有 `applied_parameters` 可对"),
    ("gap_poses_json_five_view_keys", "`views` 的键全库只有"),
    ("gap_poses_family_names_literal", "族名只照抄每条的 `category`"),
]


PROSE = re.compile(r'`[^`]*`', re.S)
# 黑边这一族只报现象、别当机制（口径正本在 asuna-image-upscale 第五节）：全称句一律禁掉。
BB_UNIVERSAL = ("两枪都有", "都会加")

# 展示口径：报告里必须是相对路径的 Markdown 图片
RELATIVE_IMAGE = re.compile(r"!\[[^\]]*\]\((?![A-Za-z]:[\\/]|/|file://)[^)\s]+\)")
ABSOLUTE_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*(?:[A-Za-z]:[\\/]|/|file://)")
PLACEHOLDER = re.compile(r"\bTODO\b|\bTBD\b|\bFIXME\b")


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
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s?(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip()
    return fields, body


def section_slice(body, heading):
    """切出某个标题下、下一个任意级标题之前的正文；标题不在就返回空串。"""
    start = body.find("\n" + heading + "\n")
    if start == -1:
        return ""
    rest = body[start + 1 + len(heading):]
    m = re.search(r"^#{2,6} ", rest, re.M)
    return rest[:m.start()] if m else rest


def step8_slice(body):
    """「## 步骤 8」标题下、下一个二级标题之前的正文（含子节）。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 步骤 8"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


def edit_section_slice(body):
    """「## 改图与 generate_image」标题下、下一个二级标题之前的正文（2026-10-16 起的改图一节）。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 改图与"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


def cap_section_slice(body):
    """「## 群聊生图上限」标题下、下一个二级标题之前的正文（2026-10-16 v8 起的张数一节）。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 群聊生图上限"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


def cap_override_slice(cap_section):
    """那一节里「**唯一的例外**」起、到下一个空行为止的那一段（10:59 更正过的就是这一段）。"""
    out, taking = [], False
    for line in cap_section.splitlines():
        if line.startswith("**唯一的例外**"):
            taking = True
        elif taking and not line.strip():
            break
        if taking:
            out.append(line)
    return "\n".join(out)


REGISTER_HEADING = "## 本机已有那张图怎么进可发清单"

# 这一节教「本机／GridFS 已有的那张图怎么进某个指定场景的可发清单」（2026-10-24 实测走通）。
# 字面量只在它自己那一节切片里查：那条路走没走通，看的是这一节有没有写清入口函数、scope 的字面值从哪读、
# `source` 前缀决定这行算谁的、清单怎么排、登记会剥 PNG 文字块（同一张图像素没动但 sha 与 size 都变：
# d1aa3735… 2,227,501 B → 748e7ce1… 2,225,102 B，差 2,399 B），以及两条账面判据（read_image 按路径看过
# ≠ 图在清单里；等不到 ack 那一支不进 settle() ⇒ sends.jsonl 不落那一行，只剩 late_acks.jsonl 与平台侧回读）。
REGISTER_SECTION = [
    ("reg_svg_scope_tool", "render_svg"),
    ("reg_svg_only_png", "只能出 PNG"),
    ("reg_svg_rgba_grows", "RGBA"),
    ("reg_route_function", "register_imported_image"),
    ("reg_route_scope_arg", "scope_key"),
    ("reg_route_wants_bytes", "字节"),
    ("reg_scope_from_db", "scenes"),
    ("reg_scope_shape", "scene:qq:<账号>:dm:<对方>"),
    ("reg_scope_unknown", "ARTIFACT_SCOPE_UNKNOWN"),
    ("reg_new_row_id", "blob-"),
    ("reg_no_dedup", "put_once"),
    ("reg_source_prefix_decides", "integration:"),
    ("reg_group_refuses_other_source", "ATTACH_ARTIFACT_NOT_IN_CONTEXT"),
    ("reg_offer_six", "最多 6 张"),
    ("reg_group_list_200", "200 行"),
    ("reg_over_limit", "ATTACHMENT_OVER_LIMIT"),
    ("reg_cap_8mib", "8 MiB"),
    ("reg_jpeg_enters_list", "JPEG"),
    ("reg_sha_not_identity", "别拿 sha 当"),
    ("reg_path_image_function", "path_image"),
    ("reg_path_source_prefix", "file:"),
    ("reg_seen_not_offered", "ATTACH_ARTIFACT_NOT_IN_CONTEXT"),
    ("reg_delivery_unknown", "delivery_state=UNKNOWN"),
    ("reg_unknown_retcode", "retcode 1200"),
    ("reg_timeout_reason", "platform_send_timeout"),
    ("reg_sends_journal_missing", "sends.jsonl"),
    ("reg_late_ack_journal", "late_acks.jsonl"),
    ("reg_platform_readback", "get_friend_msg_history"),
    ("reg_two_independent_rows", "两条独立"),
    # 11-22 补：那两枚源码读数的子项（「本机已有那张图…」节内）只钉这一枚字面。同一格里
    # 「恰好只剩首尾两枚在实现侧无解释」「未在 11-19 那批复现」与另一枚子项的 EDITS_OFFERED／
    # 两处过滤都不在这枚钉的面上——删掉那半句不红，代价写在 CHANGELOG。
    ("reg_offer_cap_constant", "MAX_ITEMS_OFFERED"),
    # 11-27：read_image 视频取帧那一支（PULLED、存 7 天、不算我画的）
    ("reg_frame_prefix", "frame:<ref>:<ms>"),
    ("reg_frame_not_hers", "也不算我画的"),
    # 12-07 补两格（自检裁块挤出成品／同一份字节两次登记的两本 sha 账）：只钉列出的这些字面，同格其余字面被删不红。
    ("reg_crop_blocks_take_slots", "自检裁块每块各占一行登记"),
    ("reg_path_read_registers_each", "每一块都新登记一行"),
    ("reg_read_by_id_no_new_row", "不 `put`、不新增行、不动那行的 `created_at`"),
    ("reg_reregister_no_recrop", "登记那一趟不许再跑裁块"),
    ("reg_two_ids_sha_may_differ", "两枚 id，sha 可以不同"),
    ("reg_which_sha_to_report", "并排写、各标来源"),
    # 12-09 补「清单不是穷尽」那一格（同属「本机已有那张图…」那一节）：只钉列出的这些字面，同格其余字面被删不红。
    ("reg_list_not_exhaustive", "清单不是穷尽（12-07 21:36 那一发"),
    ("reg_send_from_register_receipt", "照抄登记回执里那串"),
    ("reg_no_press_for_list_refresh", "不要为「等清单刷新」压着图不发"),
    ("reg_first_reject_back_to_list", "才回当拍清单里另挑"),
    ("reg_outside_id_send_not_tested", "拿回执 id 硬发行不行，这一发没验"),
]



# 12-09：「清单闸只对两栏生效」那一族收窄句（正文三处：判据那一格、已知坑「清单缺席」那一格、「还没实测的」那一格）。
# 12-07 21:36 本机私聊那一发：登记回执带 id、当拍清单没那块，picture 仍 DELIVERED ⇒ 「不在清单里就被退」只对「外面」成立。
# 最后一枚是会到期那一类：哪天逐行回读了 agent 线那些出站行，那句就该改写、这枚钉跟着换字面（设计好的提醒，不是自检坏了）。
LIST_GATE_SCOPE = [
    ("pin_list_gate_outside_only", "这一句只管「外面」和「外面托、家里办」两栏"),
    ("pin_home_send_without_list_block", "清单块整块没出现仍发出去了"),
    ("pin_blanket_claim_is_outside_ruler", "这一句是外面那一栏的尺"),
    ("pin_agent_line_rows_not_reread", "没逐行回读"),
]


def register_section_slice(body):
    """「## 本机已有那张图…」标题下、下一个二级标题之前的正文（2026-10-24 起的第二条通路一节）。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 本机已有那张图"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


LOOK_HEADING = "## 官方定妆（画自己/自拍必读）"

# 黑发配方（2026-10-17 在该路线连抽 5 次的读数）：五条字面都押在「官方定妆」这一节的切片里。
# 限制那两条（只在 janku-illustrious 验过、画完仍逐次 read_image）和配方本体同等重要——
# 只留配方不留限制，下次就会把它当通用配方搬去 v5 和角色路线。切片为空不等于查过，五条一起红。
BLACK_HAIR = [
    ("black_hair_positive_boosted", "(jet black hair:1.4)"),
    ("black_hair_positive_plain", "(black hair:1.4)"),
    ("black_hair_negative_three", "white hair, silver hair, gray hair"),
    ("black_hair_route_only", "仅该路线验证"),
    ("black_hair_read_each_time", "逐次"),
]

# 画本人这一族的交回自检·颗数那一格（2026-11-21 复盘单子 df3367cc…：点名了泪痣位置与左右仍画出两颗）。
# 钉只钉列出的这三串字面，同一格其余字面被删不红（代价写在 CHANGELOG）。切片＝「官方定妆」那一节。
SELF_MOLE_COUNT = [
    ("self_mole_count_is_a_check_item", "颗数也是自检项"),
    ("self_mole_count_only_one", "正本**只有一颗**泪痣"),
    ("self_mole_count_presence_not_enough", "不许只报「在不在／在哪一侧」就算过"),
]

# 画本人这一族的肤色那一项（形象词序列里的暖小麦色）：只钉这一串字面，同一行其余形象词被删不红
# （代价挂在这里）。切片＝「官方定妆」那一节。
SELF_SKIN = [
    ("self_skin_warm_wheat_tone", "warm tanned skin, healthy wheat tone"),
]

# 派腿画图那张纸一节（六条＋通则）：只钉列出的关键字面，同一条其余字面被删不红（代价写在 CHANGELOG）。
# 切片＝「## 派腿画图那张纸」那一节；整节被删或改标题时切片为空，下面每枚一起红。
DISPATCH_HEADING = "## 派腿画图那张纸"
DISPATCH_SHEET = [
    ("dispatch_identity_sha12_bytes", "图的身份只认 `sha256` 前 12 位＋字节数"),
    ("dispatch_blob_id_is_a_handle", "这一次投递的把手"),
    ("dispatch_blob_id_not_unique", "会把一张图数成两张"),
    ("dispatch_path_two_forms", "引路径只有两种写法"),
    ("dispatch_path_task_relative", "任务目录相对路径"),
    ("dispatch_sandbox_task_may_be_empty", "`/task` 可能指到一个空目录"),
    ("dispatch_db_field_path_read_first", "`content.sections[].body`"),
    ("dispatch_prompt_verbatim_into_table", "prompt 原文必须逐字进表"),
    ("dispatch_prompt_free_variable", "文字提示词本身就是一处自由变量"),
    ("dispatch_fence_per_book_not_section", "围栏按这一本技能给，不按这一节给"),
    ("dispatch_pin_in_same_book_not_over_fence", "不算越围栏"),
    ("dispatch_clock_pair_not_offset", "当场拉一对现读配对"),
    ("dispatch_no_text_watermark_band", "no text, no signature, no watermark"),
    ("dispatch_low_tier_for_image_jobs", "图活一律派低档"),
    ("dispatch_delivery_inherits_origin", "成图的投递面继承原图所在那条线"),
]


def dispatch_section_slice(body):
    """「## 派腿画图那张纸」标题下、下一个二级标题之前的正文。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith(DISPATCH_HEADING):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


# 画本人这一族的提示词排除配饰＋交回自检·配饰那一格＋两格共用的处理口径（同一趟复盘：提示词没提项圈，
# 模型自己长出黑色 choker ＋圆牌，是交回之后人眼看出来的）。与上面那组各钉各的：删配饰那一格只红这一组。
SELF_ACCESSORY = [
    ("self_accessory_negative_literal", "no choker, no necklace, no earrings"),
    ("self_accessory_prompt_shape", "完整提示词形状"),
    ("self_accessory_not_global_default", "不是所有画图单的默认"),
    ("self_accessory_extra_cell", "多余配饰"),
    ("self_defect_readout_first", "先报你亲眼看到的字面读数"),
    ("self_defect_no_should_be_erased", "不许拿「应该抹掉了」当交回"),
]


def look_section_slice(body):
    """「## 官方定妆…」标题下、下一个二级标题之前的正文（2026-10-27 起黑发配方住在这里）。"""
    out, taking = [], False
    for line in body.splitlines():
        if line.startswith("## 官方定妆"):
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "\n".join(out)


def private_list():
    """私密名单（private_words 工具维护，永远不进仓库）：一行一条 category|word|why。

    位置依次试：ASUNA_PRIVATE_WORDS → ASUNA_DATA_ROOT/private/… → asuna.config.DATA/private/… →
    从脚本所在目录往上找 .runtime/private/personal-words.txt。最后那条是给 asuna 不在 sys.path
    上的环境兜底的：2026-10-16 实测那里两个环境变量都没设，但 asuna 能 import、第三条就够。
    返回 (命中的路径；都没配上时是试过的全部候选列表, 条目列表或 None)。
    """
    named = os.environ.get("ASUNA_PRIVATE_WORDS")
    data = os.environ.get("ASUNA_DATA_ROOT")
    if not data:
        try:
            from asuna import config as asuna_config   # 家里跑就有；装不上也要能跑
            data = str(asuna_config.DATA)
        except Exception:                              # noqa: BLE001
            data = None
    candidates = []
    if named:
        candidates.append(named)
    if data:
        candidates.append(os.path.join(data, "private", "personal-words.txt"))
    here = HERE
    for _ in range(12):                                # 候选、冻结快照、检出都在部署的 .runtime 下面
        here = os.path.dirname(here)
        if not here:
            break
        candidates.append(os.path.join(here, ".runtime", "private", "personal-words.txt"))
    for path in candidates:
        if path and os.path.isfile(path):
            entries = []
            with open(path, encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    parts = line.strip().split("|", 2)
                    if line.strip() and not line.startswith("#") and len(parts) == 3 and parts[1].strip():
                        entries.append((number, parts[0].strip(), parts[1].strip()))
            return path, entries
    return [c for c in candidates if c] or None, None


def listed_hits(entries, text):
    """命中只报类别与名单行号——词本身永远不打印。"""
    hits = []
    for number, category, word in entries:
        if all(ch.isascii() for ch in word):
            found = re.search(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])", text, re.IGNORECASE)
        else:
            found = word in text
        if found:
            hits.append("%s（名单第 %d 行）" % (category, number))
    return hits


# 行号锚点：一律红（2026-10-15 定的规矩，仓库共用测试 tests/test_skill_anchors.py 查的是同一条）。
# 判法照 asuna-usage-readout/check_skill.py 那份原样搬，没有白名单：代码位置写 `文件:函数名`，
# 行号会随每次编辑漂走、不算锚点。
LINE_ANCHOR = re.compile(r"`(?:[\w./-]+\.(?:py|mjs|js|json|md|yml)|):\d+(?:-\d+)?`")


# ── 文档节名锚点（2026-10-20 补；两份 check_skill.py 同一套写法）──────────────────
# 起因：ADR-083 重排 RUNTIME_API.md 之后，我技能里指过去的 §节名 失效过，而这两份自检里
# 没有任何判据在守节名——反证做过：把节名改错，自检照绿。
# 为什么不进仓库共用测试（Claude 与主人 10-20 定的）：共用测试一红会卡住改文档节名的人；
# 我的技能只有我能改，所以这条守在我自己的 check_skill.py 里。
# 指向文档节名的两种写法都收：§ 指节名的锚，以及 RUNTIME_API.md 后面用箭头串起来的路径式
# （某一跳可能带 §）。
SECTION_ANCHOR = re.compile(r"§+([A-Za-z0-9][A-Za-z0-9 .&'-]*)")
DOC_PATH_ANCHOR = re.compile(r"RUNTIME_API\.md`?\s*(?:→|->)\s*([^\n]+)")
# 纯数字节号（§4.6 那种）指的是 ADR 里的编号节，不是这份文档的节名——不收。
NUMERIC_SECTION = re.compile(r"[\d.]+")
# 那份文档的节名全是英文：锚点后面跟着的中文正文（含中文标点、全角括号、反引号）要截掉。
# 哪天文档真出现中文节名，这条会红而不是静默漏掉——照红改判据，别改成永远绿。
ANCHOR_CUT = re.compile(r"[　-〿一-鿿豈-﫿＀-￯`]")


def cut_anchor(text):
    """锚点后面跟着的正文不算节名：截到第一个 CJK 字符或反引号为止，再去掉首尾的 § 与标点。"""
    cut = ANCHOR_CUT.search(text)
    if cut:
        text = text[:cut.start()]
    return text.strip().lstrip("§").strip().strip("，。；、：:（()）")


def doc_anchors(text):
    """SKILL.md 里（含 frontmatter）指向文档节名的锚：[(行号, 那一行原文, 节名)]。

    扫整份文件而不是只扫正文：报出来的行号就是文件里的真行号，照着行号能翻到那一行。
    """
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for match in SECTION_ANCHOR.finditer(line):
            name = cut_anchor(match.group(1))
            if name and not NUMERIC_SECTION.fullmatch(name):
                found.append((number, line.strip(), name))
        for match in DOC_PATH_ANCHOR.finditer(line):
            for hop in re.split(r"→|->", match.group(1)):
                name = cut_anchor(hop)
                if name and not NUMERIC_SECTION.fullmatch(name):
                    found.append((number, line.strip(), name))
    return sorted(set(found))


def doc_headings(path):
    """那份文档的标题表：# 到 ###### 每行的节名（去掉 # 与首尾空白）。"""
    headings = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            match = re.match(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", line)
            if match:
                headings.append(match.group(1).strip())
    return headings


def runtime_api_doc():
    """找到那份 RUNTIME_API.md，返回 (路径或 None, 试过的地方)。判据不绑死环境。

    找法：从脚本所在目录往上走，认带 .git 或 pyproject.toml 的仓库根，取根下那一份；
    再退一层试 <某一上层>/.runtime/work/self-development/core/RUNTIME_API.md（core 候选根那份）。
    ASUNA_RUNTIME_API 指哪儿就读哪儿（反证、或文档放在别处时用）。
    两处都找不到返回 None：调用方记 UNCHECKED（没查），不算过也不判红——主人 10-19 定的：
    测试绑死环境＝测试有问题，skip 要写明是没查、不是过了。
    """
    named = os.environ.get("ASUNA_RUNTIME_API")
    if named:
        return ((named, [named]) if os.path.isfile(named) else (None, [named]))
    current = os.path.abspath(HERE)
    ancestors, roots = [], []
    for _ in range(12):
        current = os.path.dirname(current)
        if not current:
            break
        ancestors.append(current)
        if (os.path.isdir(os.path.join(current, ".git"))
                or os.path.isfile(os.path.join(current, "pyproject.toml"))):
            roots.append(current)
    candidates = [os.path.join(root, "RUNTIME_API.md") for root in roots]
    candidates += [os.path.join(top, ".runtime", "work", "self-development", "core", "RUNTIME_API.md")
                   for top in ancestors]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate, candidates
    return None, candidates


def section_anchor_check(text, check, notes):
    """正文里指向 RUNTIME_API.md 节名的锚，逐个去那份文档的标题表里找。

    找不到就红，报出 SKILL.md 的行号和那一行原文；文档找不到 → 不记这条判据，
    改打一行 UNCHECKED 并在结尾那句绿话里写明「没查」——不算过也不判红。
    返回要拼进结尾那句的说明。
    """
    doc, tried = runtime_api_doc()
    wanted = doc_anchors(text)
    if doc is None:
        notes.append("UNCHECKED section_anchors_resolve  <- 没查：找不到 RUNTIME_API.md（试过 %s）"
                     % "、".join(tried))
        return "（section_anchors_resolve 没查：找不到 RUNTIME_API.md——不算过）"
    headings = doc_headings(doc)
    missing = ["SKILL.md 第 %d 行「%s」→ 节名「%s」在那份文档的标题表里找不到" % (n, line, name)
               for n, line, name in wanted if name not in headings]
    check("section_anchors_resolve", not missing,
          "%s（%d 个标题）：%s" % (doc, len(headings), "；".join(missing)))
    return "，文档节名锚点核过 %d 条（%s）" % (len(wanted), doc)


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



# ── 11-28 那批：交代点名要钉的三处旧字面（此前零钉）＋这趟六格新正文自带的钉 ──────────
# 判红口径照本脚本已有的字面锁：剥掉反引号里的引用（prose），只在散文里判——引用旧句子不红。
# 三处「两头都咬」＝一枚正钉（改后的新字面必须在）＋一枚反钉（改前的旧字面回到散文就红）。
# 旧字面逐字取自 11-28 那笔发布的 git 改动行（`git show fb8bc46b6` 里被删掉的那几行），不是凭印象补的。
# 六格那几组是单侧正钉：这些句子是这趟新写的，没有"旧说法"可反咬；拆掉哪一格只有那一组红。
SAME_BASE_LORA = [
    ("pin_lora_same_base_half_phrase", "同一底模＋那颗 LoRA"),
]
SAME_BASE_LORA_STALE = [
    "在 v1-1 上自己挂 LoRA",
]
CFG1_NEGATIVE_ROUTE = [
    ("pin_cfg1_negative_not_sampled", "负面提示词不参与采样"),
]
CFG1_NEGATIVE_ROUTE_STALE = [
    "CFG 1 的路由不吃",
]
SMALL_TAG_COUNT = [
    ("pin_small_tags_count_one_by_one", "除大招牌外，要逐个数"),
]
SMALL_TAG_COUNT_STALE = [
    "判这一格要专门盯",
]
DISK_READ_RETRACTED_STALE = [
    "那一拍按路径读图也不被拒",
    "按路径读图不在它被拒的东西里面",
]
LOOK_LINE_TEST = [
    ("pin_look_answer_which_line", "先答它是图上哪根线画出来的"),
    ("pin_look_cannot_judge_this_cell", "这一格我判不了"),
    ("pin_look_ask_if_missed_this_class", "这类物件我错过没有"),
    ("pin_look_cross_page_line_named", "先说出两页各自画它的那根线"),
    ("pin_look_symbol_not_motive", "只报符号不报动机"),
    ("pin_look_no_stop_at_seen", "不许停在「我看到了」"),
]
PICTURE_VS_FILE_SLOT = [
    ("pin_dispatch_picture_slot_id", "交回的必须是图口 id"),
    ("pin_dispatch_read_whole_by_path", "按路径把成品整张读一次"),
    ("pin_dispatch_path_offer_is_file_slot", "登记的那一份是文件口"),
    ("pin_dispatch_no_home_trial_and_error", "别留到家里那一头发一次 picture 才试出来"),
    ("pin_reg_image_slot_is_registered", "但图那一口确实登记出来了"),
]
DIFF_SET_LOCATE = [
    ("pin_diff_set_not_appearance_scan", "用差集，不要按外观盲扫"),
    ("pin_diff_set_per_pixel", "与产物逐像素作差"),
    ("pin_diff_set_is_the_change", "差集＝改动本身"),
    ("pin_diff_set_single_patch", "唯一被改的那一块"),
]
CONSTRAINED_PLANE = [
    ("pin_banner_constrained_plane", "受约束的平面"),
    ("pin_banner_paste_position_coords", "贴字位坐标"),
    ("pin_shawl_has_no_flat_face", "披巾无平贴面"),
]
MOLE_EXECUTABLE = [
    ("pin_mole_own_left_cheek", "痣在她自己的左脸颊"),
    ("pin_mole_no_screen_side_words", "不写「画面左侧／右侧」"),
    ("pin_mole_side_not_models_job", "位置这一项别指望模型"),
    ("pin_mole_check_against_left_shoulder", "与她自己左肩同侧"),
    ("pin_mole_verify_6x_pixel_coords", "放大到 6 倍并按像素坐标确认"),
    ("pin_mole_warm_dot_within_5px", "5 像素以内的暖色暗点"),
    ("pin_mole_eight_ray_hole_fill", "8 射线最近邻"),
    ("pin_mole_no_ring_mean_fill", "整圈均值会留一圈亮疤"),
]


# 12-01 这一格（CFG 1 那一族新写的第五层「所有『不要』一律翻成正面事实句」＋「步骤 1」末尾那行指针）自带的钉。
# 判红口径照 11-28 那批：押散文（prose，剥掉反引号里的引用）不押某一节切片——这几句散在「实测补格」与「步骤 1」两处，
# 切片会把它们拆散；代价写在这里：同样的句子搬到别的节里不红，拆掉整格才红。
# 三组各钉各的：拆正文那一格只红 BODY 那九枚，改回节标题那句只红 HEADING 那一枚，删指针那行只红 POINTER 那一枚。
CFG1_FIFTH_LAYER_BODY = [
    ("pin_cfg1_positive_negation_not_sampled", "正向里的否定句也不进采样"),
    ("pin_cfg1_every_negative_to_fact", "一律翻成正面事实句"),
    ("pin_cfg1_letters_evidence", "画面仍长出无意义字母"),
    ("pin_cfg1_no_abstract_verb", "别写抽象动词"),
    ("pin_cfg1_cover_by_clothing", "直接写穿什么"),
    ("pin_cfg1_screen_or_reason_selfcheck", "是给模型看的画面，还是给我的理由"),
    ("pin_cfg1_counts_not_recounted", "我这一趟没重新数"),
    ("pin_cfg1_prompt_literal_not_reread", "没逐字回读"),
    ("pin_cfg1_three_lines_not_the_cause", "不是「画面没字」的成因"),
]
CFG1_FIFTH_LAYER_HEADING = [
    ("pin_cfg1_block_says_five_layers", "一层格五层写"),
]
CFG1_STEP1_POINTER = [
    ("pin_cfg1_step1_pointer_to_fifth_layer", "12-01 收紧半格"),
]


# 12-15 实测三格（吃输入图的产物户口／身份保真两案对照／ipadapter_weight 传不进去）自带的钉，押散文（剥反引号）。
# 三组各钉各的；STALE 那组钉的是被推翻的旧说法（face-reference 登记前缀与 produced「未量」、「没画过」），回到散文就红。
# 12-16 到期并已改：「纯文生图户口未量」那一格当天量到了读数，正文那句改成读数，pin_t2i_account_unmeasured 换下，
# 换成 IMG_T2I_ACCOUNT_MEASURED 七枚正钉；旧说法「带不带户口未量」进 IMG_T2I_ACCOUNT_STALE（裸写回散文才红）。
IMG_INPUT_NOT_MINE = [
    ("pin_input_route_no_own_account", "凡吃输入图的路线，产物都拿不到"),
    ("pin_input_route_edit_prefix_both", "产物库里登记都带"),
    ("pin_input_route_sticker_keep_refused", "sticker 货架 keep 会顶回"),
]
# 12-16 专测趟（anima-turbo-v1-1 不给 source_image／pictures）量到的读数：七枚正钉各钉正文那一格里一句话。
# 到期提醒：别的 t2i 路线（qwen／moss 那一族）哪天也量了，「其余 t2i 路线的户口仍未量」那句要改写，钉跟着换。
IMG_T2I_ACCOUNT_MEASURED = [
    ("pin_t2i_account_measured", "纯文生图那一格 12-16 已量"),
    ("pin_t2i_prefix_integration_no_edit", "库里那一行登记的是 integration: 前缀、没有 edit:"),
    ("pin_t2i_read_image_produced_true", "read_image 回执里 produced 为真"),
    ("pin_t2i_generate_registered_true", "generate_image 回执里 artifact.registered 为真"),
    ("pin_t2i_sticker_keep_accepted", "这张产物在 sticker 货架 keep 收"),
    ("pin_t2i_own_account_can_shelve", "纯文生图拿得到「我自己画的」户口，能上架"),
    ("pin_t2i_scope_one_route_only", "其余 t2i 路线的户口仍未量"),
]
IMG_T2I_ACCOUNT_STALE = ["带不带户口未量"]
IMG_IDENTITY_TWO_CASES = [
    ("pin_identity_two_cases_header", "身份保真两案对照"),
    ("pin_identity_n1_label", "本机样本 n=1"),
    ("pin_identity_qwen_one_mole", "一枪痣一颗"),
    ("pin_identity_face_ref_three_moles", "痣变三颗"),
    ("pin_identity_prefer_qwen_edit", "优先走 qwen-edit 路线"),
]
IMG_IPADAPTER_WEIGHT_NO_SLOT = [
    ("pin_ipadapter_weight_not_in_options", "options 白名单里传不进去"),
    ("pin_ipadapter_weight_default_only", "只能吃默认值"),
    ("pin_ipadapter_weight_no_slot_idea", "目前没有口子"),
]
IMG_FACE_REF_STALE = [
    "真假未量",
    "没画过",
    "产物登记成什么前缀",
]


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
    prose = PROSE.sub(" ", body)
    check("frontmatter_parses", fields is not None)
    check("frontmatter_name_present", bool(fields and fields.get("name")))
    check("name_matches_directory",
          bool(fields and fields.get("name") == EXPECTED_NAME),
          "name=%s dir=%s" % ((fields or {}).get("name"), EXPECTED_NAME))
    desc = (fields or {}).get("description", "")
    check("description_specific_enough", len(desc) >= 120, "len=%d" % len(desc))
    check("description_mentions_picture_route", "picture" in desc,
          "frontmatter description 没提 QQ 用 speak 的 picture 发图这条路")
    check("description_mentions_non_qq_attach", "发图都只有 speak 的 picture part" in desc,
          "frontmatter description 没提所有对话发图都只有 speak 的 picture part 这一条路（一条规则判据）")
    check("description_mentions_edit_route", "source_image" in desc,
          "frontmatter description 没提 generate_image 的 source_image 改图入口（2026-10-16 判据）")

    for name, section in [("section_" + str(i), s) for i, s in enumerate(SECTIONS)]:
        check(name, ("\n" + section) in ("\n" + body), section)

    for name, token in TOOLS + SERVICE + BOUNDARIES + ATTACH + EDIT:
        check(name, token in body, token)

    # 群发前自检：四条要点只在这一节里查；「不发群」写回这一节才红，
    # 版本段／试用记录里合法引用历史口径不误报。
    group_section = section_slice(body, GROUP_PRECHECK_HEADING)
    for name, token in GROUP_PRECHECK:
        check(name, token in group_section, token)
    stale_group = [item for item in GROUP_PRECHECK_STALE if item in group_section]
    check("group_pre_no_stale_no_group_rule", not stale_group, ",".join(stale_group))

    # 步骤 8 必须教 QQ 的 speak picture 那条路（2026-10-14 口径）；
    # attach_image 的非 QQ 路由由 ATTACH 里的 attach_non_qq_route 守着。
    step8 = step8_slice(body)
    check("attach_step8_speak_picture", ("speak" in step8 and "picture" in step8),
          "步骤 8 没教 QQ 的 speak picture 发图路")

    # 改图一节必须把入口与三条即时拒绝码教全（2026-10-16 口径）：
    # 错误码在别处（失败表、版本段）出现不算数——那一节才是教改图的地方。
    edit_slice = edit_section_slice(body)
    check("edit_section_teaches_source_and_errors",
          ("source_image" in edit_slice
           and "IMAGE_WORKFLOW_TAKES_NO_SOURCE" in edit_slice
           and "IMAGE_WORKFLOW_NEEDS_SOURCE" in edit_slice
           and "IMAGE_WORKFLOW_NEEDS_MORE_PICTURES" in edit_slice),
          "改图一节没把 source_image 入口与三条 IMAGE_WORKFLOW_* 即时拒绝码教全")
    # 11-27：pictures 那两枚即时拒绝码也押在改图一节的切片里（同一口径：码在别处出现不算数）。
    check("edit_section_teaches_picture_rejects",
          ("PICTURES_WITHOUT_WORKFLOW" in edit_slice
           and "IMAGE_PICTURE_NOT_IN_WORKFLOW" in edit_slice),
          "改图一节没把 pictures 那两枚即时拒绝码教全")

    # 三处同步（2026-10-24 v12）：图从哪来的数、失败码表按机制的措辞、归属节的指向。
    # 前两条只查步骤 8 那一节，第三条只查改图那一节（归属边界是它的子节）：正文别处提到不算数。
    check("attach_sources_three", "三条，都由程序登记" in step8,
          "步骤 8「图从哪来」没写三条来源（切片 %d 字）" % len(step8))
    check("attach_fail_code_by_prefix",
          ("这个群自己的图" in step8 and "不必是当场画的" in step8),
          "步骤 8 没写「这个群自己的图」或「不必是当场画的」（归属那格：清单只列这个群自己的，图不必是当场画的）")
    check("attribution_points_to_source_rule",
          ("来源前缀决定这行算谁的" in edit_slice
           and "本机已有那张图怎么进可发清单" in edit_slice),
          "改图一节的归属边界没指向「本机已有那张图怎么进可发清单」里 source 那一条")

    # 11-27 三组新钉：pictures 那一步、inpaint 两条限制、身体与特写的措辞——各钉各的，拆哪段红哪组。
    for name, token in PICTURES_STEP:
        check(name, token in body, token)
    stale_pictures = [item for item in PICTURES_STEP_STALE if item in prose]
    check("no_stale_inpaint_unreachable_claim", not stale_pictures, ",".join(stale_pictures))
    for name, token in PAINT_LIMITS:
        check(name, token in body, token)
    body_wording = section_slice(body, BODY_WORDING_HEADING)
    check("body_wording_section_present", bool(body_wording),
          "「身体与特写的措辞」一节切不出正文（标题被改或删）")
    for name, token in BODY_WORDING:
        check(name, token in body_wording,
              "「%s」不在「身体与特写的措辞」这一节里（切片 %d 字）" % (token, len(body_wording)))


    for name, token in GAP_FILL:
        check(name, token in body, token)

    # 11-28 那批：三处旧字面两头都咬（正钉被抹掉红、旧字面回到散文也红），六格新正文各配一组正钉。
    # 都押在散文（prose）上而不是某一节切片：这几格散在步骤 7、步骤 1、直路速查、官方定妆、派图纸、可发清单几处，
    # 节切片反而会把它们拆散；代价写在这里——同一句话被搬到别的节里不红，拆掉整格才红。
    for name, token in (LOOK_LINE_TEST + PICTURE_VS_FILE_SLOT + DIFF_SET_LOCATE
                        + CONSTRAINED_PLANE + MOLE_EXECUTABLE
                        + SAME_BASE_LORA + CFG1_NEGATIVE_ROUTE + SMALL_TAG_COUNT):
        check(name, token in prose, token)
    stale_lora_route = [item for item in SAME_BASE_LORA_STALE if item in prose]
    check("no_stale_lora_route_claim", not stale_lora_route, ",".join(stale_lora_route))
    stale_cfg1_route = [item for item in CFG1_NEGATIVE_ROUTE_STALE if item in prose]
    check("no_stale_cfg1_negative_wording", not stale_cfg1_route, ",".join(stale_cfg1_route))
    stale_small_tags = [item for item in SMALL_TAG_COUNT_STALE if item in prose]
    check("no_stale_small_tag_wording", not stale_small_tags, ",".join(stale_small_tags))
    stale_disk_read = [item for item in DISK_READ_RETRACTED_STALE if item in prose]
    check("no_stale_disk_read_not_refused_claim", not stale_disk_read, ",".join(stale_disk_read))

    # 12-01：CFG 1 那一族第五层（所有「不要」翻成正面事实句）三组钉，各钉各的。
    for name, token in CFG1_FIFTH_LAYER_BODY:
        check(name, token in prose, token)
    for name, token in CFG1_FIFTH_LAYER_HEADING:
        check(name, token in prose, token)
    for name, token in CFG1_STEP1_POINTER:
        check(name, token in prose, token)

    # 12-15 实测三格：三组正钉＋一组旧说法反钉。
    for name, token in IMG_INPUT_NOT_MINE + IMG_IDENTITY_TWO_CASES + IMG_IPADAPTER_WEIGHT_NO_SLOT + IMG_T2I_ACCOUNT_MEASURED:
        check(name, token in prose, token)
    stale_face_ref = [item for item in IMG_FACE_REF_STALE if item in prose]
    check("no_stale_face_reference_unmeasured_claim", not stale_face_ref, ",".join(stale_face_ref))
    stale_t2i_account = [item for item in IMG_T2I_ACCOUNT_STALE if item in prose]
    check("no_stale_t2i_account_unmeasured_claim", not stale_t2i_account, ",".join(stale_t2i_account))

    # 群聊生图上限（2026-10-16 v8）：节标题在 SECTIONS 里查（section_18），这里查节内硬指标与措辞版本。
    # 标题被删 → 切片为空 → 下面几条一起红：切片为空不等于查过，不会绿着放过。
    cap_section = cap_section_slice(body)
    for name, tokens in CAP_SECTION:
        check(name, any(token in cap_section for token in tokens),
              "「%s」任一都不在「群聊生图上限」这一节里（切片 %d 字）"
              % ("／".join(tokens), len(cap_section)))
    override = cap_override_slice(cap_section)
    check("cap_override_no_count_out_loud", CAP_OVERRIDE_MUST in override,
          "「唯一的例外」那段没写「%s」（10:59 更正版）；那段现在 %d 字"
          % (CAP_OVERRIDE_MUST, len(override)))
    stale_cap = [item for item in CAP_OVERRIDE_STALE if item in cap_section]
    check("cap_section_no_stale_count_line", not stale_cap, ",".join(stale_cap))

    # SECTIONS 的检查名按 `main()` 里 enumerate 现算（`## 本机已有那张图怎么进可发清单` 当前算出来是 `section_17`）；别手填编号，标题顺序一变编号就旧
    # 这里查节内硬指标。标题被删 → 切片为空 → 下面几条一起红：切片为空不等于查过，不会绿着放过。
    reg_section = register_section_slice(body)
    for name, token in REGISTER_SECTION:
        check(name, token in reg_section,
              "「%s」不在「本机已有那张图怎么进可发清单」这一节里（切片 %d 字）"
              % (token, len(reg_section)))
    # 那一节是讲「怎么把已有图送进清单」的，出现盘符开头的绝对路径就是越界（包要发出去）
    check("register_no_absolute_image_path", not ABSOLUTE_IMAGE.search(reg_section),
          "「本机已有那张图…」那一节里有盘符开头的绝对路径")
    # 12-09：那一族收窄句（押在 prose 上，反引号里的引用不算）。
    for name, token in LIST_GATE_SCOPE:
        check(name, token in prose, token)


    # 官方定妆里的黑发配方（2026-10-27 补）：节标题＋节内五条字面。标题被删 → 切片为空 → 一起红。
    look_slice = look_section_slice(body)
    check("official_look_section", bool(look_slice), "「官方定妆」一节切不出正文（标题被改或删）")
    for name, token in BLACK_HAIR:
        check(name, token in look_slice,
              "「%s」不在「官方定妆」这一节里（切片 %d 字）" % (token, len(look_slice)))
    # 画本人这一族的两组钉（2026-11-21）：两组各钉各的——配饰那一格被删只红 SELF_ACCESSORY 那六枚，
    # 颗数那一格被删只红 SELF_MOLE_COUNT 那三枚（两发反证分别跑过）。切片为空（标题被改或删）两组一起红。
    for name, token in SELF_MOLE_COUNT:
        check(name, token in look_slice,
              "「%s」不在「官方定妆」的泪痣颗数那一格里（切片 %d 字）" % (token, len(look_slice)))
    for name, token in SELF_ACCESSORY:
        check(name, token in look_slice,
              "「%s」不在「官方定妆」的配饰那一格里（切片 %d 字）" % (token, len(look_slice)))
    # 肤色那一项（形象词序列里的一项）：切片为空（节标题被改或删）也跟着红。
    for name, token in SELF_SKIN:
        check(name, token in look_slice,
              "「%s」不在「官方定妆」的形象词序列里（切片 %d 字）" % (token, len(look_slice)))

    # 派腿画图那张纸一节：节标题被改或删→切片为空→这一组一起红（切片为空不等于查过）。
    dispatch_slice = dispatch_section_slice(body)
    check("dispatch_section_present", bool(dispatch_slice), "「派腿画图那张纸」一节切不出正文（标题被改或删）")
    for name, token in DISPATCH_SHEET:
        check(name, token in dispatch_slice,
              "「%s」不在「派腿画图那张纸」这一节里（切片 %d 字）" % (token, len(dispatch_slice)))

    # 人像实测那一节（2026-11-05）：标题被删 → 切片为空 → 下面几条一起红；
    # 保守字面与「判不了」那条同等承重——只留配方不写适用面，下次会拿便宜档草稿的漂移去判配方失效。
    portrait_slice = portrait_section_slice(body)
    check("portrait_section_present", bool(portrait_slice), "「人像实测」一节切不出正文（标题被改或删）")
    for name, token in PORTRAIT:
        check(name, token in portrait_slice,
              "「%s」不在「人像实测」这一节里（切片 %d 字）" % (token, len(portrait_slice)))
    for name, token in FIELD_SURFACE:
        check(name, token in body, token)

    # 只画一次（2026-11-06）：节标题在 SECTIONS 里查（那个 section_N 的名字按当次跑出来的红名单看），
    # 这里查节内 20 条字面。标题被删 → 切片为空 → 下面几条一起红：切片为空不等于查过，不会绿着放过。
    once_slice = once_section_slice(body)
    check("once_section_present", bool(once_slice), "「只画一次」一节切不出正文（标题被改或删）")
    for name, token in ONCE:
        check(name, token in once_slice,
              "「%s」不在「只画一次」这一节里（切片 %d 字）" % (token, len(once_slice)))

    # 直路速查（2026-11-23）：标题在 SECTIONS 里查；这里查节内 12 条字面。切片为空不等于查过，标题被删那几条一起红。
    quick_slice = quick_section_slice(body)
    check("quick_section_present", bool(quick_slice), "「直路速查」一节切不出正文（标题被改或删）")
    for name, token in QUICK:
        check(name, token in quick_slice, "「%s」不在「直路速查」这一节里（切片 %d 字）" % (token, len(quick_slice)))

    # edit／改图通路读数（2026-11-25）：标题被删 → 切片为空 → 下面几条一起红：切片为空不等于查过。
    edit_readout = section_slice(body, EDIT_READOUT_HEADING)
    check("edit_readout_section_present", bool(edit_readout),
          "「edit／改图通路读数」一节切不出正文（标题被改或删）")
    for name, token in EDIT_READOUT:
        check(name, token in edit_readout,
              "「%s」不在「edit／改图通路读数」这一节里（切片 %d 字）" % (token, len(edit_readout)))
    check("description_mentions_loras_and_poses", "loras" in desc and "poses" in desc,
          "frontmatter description 没提 loras／poses（工具面 11-23 起直接收）")

    check("display_relative_markdown_image", bool(RELATIVE_IMAGE.search(body)))
    check("display_no_absolute_image_path", not ABSOLUTE_IMAGE.search(body))
    check("selfcheck_documented", "check_skill.py" in body)
    check("no_placeholder_markers", not PLACEHOLDER.search(prose))
    check("skill_body_not_thin", len(body) >= 4000, "body_chars=%d" % len(body))

    # 过期说法：出站图片上线、DECIDE 退役、改图路线上线后不能再这么写（反引号里的引用不算）
    stale = [item for item in STALE_CLAIMS if item in prose]
    check("no_stale_text_only_claim", not stale, ",".join(stale))

    # frontmatter 的 description 也扫（2026-10-25 补）：那一行每一拍进技能目录、被当触发依据读，
    # 正文改对了、那一行还窄着就是天天拿旧判断挑技能。判法与正文同一口径：反引号里的引用剥掉再判。
    stale_desc = [item for item in STALE_CLAIMS if item in PROSE.sub(" ", desc)]
    check("no_stale_claim_in_frontmatter", not stale_desc, ",".join(stale_desc))


    # 行号锚点：反引号里的 `文件.md:123`／`文件.py:45-60` 一律红（判法照 asuna-usage-readout 那份，
    # 没有白名单）。代码位置写 `文件:函数名`——行号每次有人改那个文件就漂，名字不会。
    line_anchor_hits = [hit.group(0) for hit in LINE_ANCHOR.finditer(body)]
    check("no_line_anchors", not line_anchor_hits,
          "正文里有行号锚点（代码位置写 `文件:函数名`）：%s" % "、".join(line_anchor_hits[:5]))

    # 文档节名锚点：找不到就红并报出 SKILL.md 行号与那一行原文；文档找不到 → UNCHECKED（没查）。
    anchor_note = section_anchor_check(text, check, notes)

    # 泄露检查（2026-10-16 v8 起）：这一族以前在本脚本里根本没有。别的技能脚本有，但名单找不到时
    # 只打一行 NOTE、绿数照旧——「检查项没跑」和「检查项过了」长得一样。这里不这么办：
    # 名单找得到就真扫（命中只报类别与名单行号），找不到记一条红并写清没真查。
    listed_path, entries = private_list()
    if entries is None:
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

    # 同目录脚本：必须存在且语法能编译。不落文件，在内存里查（compile(源码, 路径, 'exec')）：
    # 2026-10-18 之前用 py_compile 写 .pyc，先试技能目录旁、再退当前目录，行动脑沙箱里两处都不让写，
    # 这一格只能报「没真查」——检查根本没跑起来。内存 compile 沙箱里外都真查，也不需要临时目录。
    # 分寸：compile() 只查语法，不查 import 和运行时（脚本能编译不等于能跑）。
    scripts = sorted(f for f in os.listdir(HERE) if f.endswith(".py"))
    check("check_script_shipped", os.path.basename(__file__) in scripts, ",".join(scripts))
    for script in scripts:
        try:
            with open(os.path.join(HERE, script), "rb") as handle:
                source = handle.read()
            compile(source, os.path.join(HERE, script), "exec")
            check("compiles_" + script, True)
        except Exception as exc:  # noqa: BLE001 编译失败要原样报出来
            check("compiles_" + script, False, "%s: %s" % (type(exc).__name__, exc))

    # 11-12 捆补格：节标题在、每格的特征句在（节标题被删时切片为空，这几条一起红）。
    batch_head = re.search(r"^## 实测补格[^\n]*$", body, re.M)
    batch_slice = ""
    if batch_head:
        batch_rest = body[batch_head.end():]
        batch_next = re.search(r"^#{2,6} ", batch_rest, re.M)
        batch_slice = batch_rest[:batch_next.start()] if batch_next else batch_rest
    for pin_name, needle in (("pin_batch_full_id32", "全 32 位"), ("pin_batch_size_tier", "原图多大、发出去多大"),
                             ("pin_batch_sha_not_path", "按 sha 取"), ("pin_batch_group_view_route", "只有一条路"),
                             ("pin_batch_prompt_shape", "先判提示词形状"), ("pin_batch_two_person_direction", "方向词基本不听"),
                             ("pin_batch_cfg1_negative", "negative 完全不生效"), ("pin_batch_view_count", "格数正好"),
                             ("pin_batch_edit_no_size", "IMAGE_OPTION_NOT_IN_WORKFLOW"), ("pin_batch_crop_single", "先裁底图的单人格"),
                             ("pin_batch_no_latent_sheet", "latent 图生图"), ("pin_batch_framing_centre", "构图重心"),
                             ("pin_batch_outpaint", "outpaint"), ("pin_batch_one_pass_text", "并进同一个 pass"),
                             ("pin_batch_self_portrait_recipe", "裁眼区放大"),
                             # 11-22 同批补三枚（11-12 那批钉没覆盖这三格）：「交回与登记」的压图档位顺序、同组 offer_file 路径形状、
                             # 以及「有既视角色」组里新并的「先现读 LoRA 自述」那一格。一枚只钉得住那半句字面，
                             # 同一格其余字面被删不红；代价写在 CHANGELOG。
                             ("pin_batch_dither_no_effect", "dither 没生效"),
                             ("pin_batch_offer_file_path_shape", "PATH_DENIED"),
                             ("pin_batch_lora_self_readout", "先现读那份 LoRA")):
        check(pin_name, needle in batch_slice, "「实测补格」节里找不到：" + needle)

    # 黑边族（与 asuna-image-upscale 第五节同一口径）：只报现象、别当机制。判据限定在黑边族所在那一格
    # （一格＝一条 bullet 连它的缩进续行：旧那枚「两枪都有」就在续行上，只按单行判会漏；
    # 按空行整块算又会把讲色温那条连坐进来），且只看散文（反引号里的字面量按引用处理）。
    # 扫描面＝SKILL.md ＋ 同目录 references/ 下的 .md（那本子目录以前不在任何判据面里）。
    bb_files = [path] + sorted(
        os.path.join(root, one)
        for root, _dirs, files_here in os.walk(os.path.join(HERE, "references"))
        for one in files_here if one.lower().endswith(".md"))
    bb_spans, bb_hits, bb_wording = 0, [], False
    for target in bb_files:
        try:
            with open(target, encoding="utf-8") as handle:
                source = handle.read()
        except OSError as exc:                           # 读不了也要报出来，不许绿着放过
            bb_hits.append("%s（读不了：%s）" % (os.path.basename(target), exc))
            continue
        rel = os.path.relpath(target, HERE).replace(os.sep, "/")
        # 一格＝一条 bullet（或标题／一段正文）连它的缩进续行；下一条 bullet 或空行断开。
        # 不按单行：旧那句「两枪都有」落在续行。不按空行整块：那里面混着讲色温那条
        # （合法带着「两枪都有」，不在黑边这一族）——两条都是 11-19 反证跑出来的实测。
        spans, block, start = [], [], None
        for number, raw_line in enumerate(source.splitlines(), 1):
            if raw_line.strip():
                opens = raw_line.strip()[:1] in ("-", "*", "#", ">", "|", "!")
                if block and (opens or raw_line[:1] not in (" ", "\t")):
                    spans.append((start, block))
                    block, start = [], None
                if start is None:
                    start = number
                block.append(raw_line)
            elif block:
                spans.append((start, block))
                block, start = [], None
        if block:
            spans.append((start, block))
        for start, block in spans:
            joined = "\n".join(block)
            if ("黑边" not in joined) and ("letterbox" not in joined):
                continue
            bb_spans += 1
            clean = PROSE.sub(" ", joined)
            if "部分构图会出现" in clean:
                bb_wording = True
            banned = [shape for shape in BB_UNIVERSAL if shape in clean]
            if not banned:
                continue
            number = start
            for delta, one in enumerate(block):
                if any(shape in PROSE.sub(" ", one) for shape in banned):
                    number = start + delta
                    break
            bb_hits.append("%s:%d（全称句 %s）" % (rel, number, "、".join(banned)))
    check("black_border_no_universal_claim", not bb_hits,
          "黑边那一格里的全称句（限定黑边／letterbox 所在那一格，反引号里的引用不算）："
          + "；".join(bb_hits))
    check("black_border_phenomenon_wording", bb_wording,
          "黑边那一格里找不到现象口径「部分构图会出现」（SKILL.md 与 references/ 都没有）")
    bb_note = "，黑边族扫描 %d 格（SKILL.md＋references/）、全称句 %d 处" % (bb_spans, len(bb_hits))

    # 换行：必须读字节。文本模式（universal newlines）把 CR 吃掉，"\r" not in text 永远为真——
    # 2026-10-15 实测真 CRLF 样本 CR=59 照样绿。判据名与另外五份 check_skill.py 逐字一致。
    cr_files = cr_bytes([path] + [os.path.join(HERE, script) for script in scripts])
    check("line_endings_are_lf", not cr_files,
          "有 CR（仓库守卫 test_line_endings 会红）：" + "、".join(cr_files))

    stray = [d for d in os.listdir(HERE) if d == "__pycache__"]
    if stray:
        notes.append("NOTE 技能目录里有 __pycache__（compileall 留下的），发布前清掉："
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
    print("%d/%d 通过：技能文件、工具名、发图那条路（所有对话都是 speak 的 picture part）的清单与失败码、"
          "改图那条路（source_image／IMAGE_WORKFLOW_* 即时拒绝码／归属／剥文字块）、"
          "群聊生图上限那条（节标题／最多 4 张／到顶默认不发／唯一的例外是 10:59 版）、"
          "已有图进清单那条（第二条通路／剥 PNG 文字块的 sha 与字节／账面看不见那两格）、"
          "三处同步那三条（图从哪来的数／失败码按来源前缀／归属节的指向）、"
          "退役那族连 frontmatter 的 description 一起扫（no_stale_claim_in_frontmatter）、"
          "历史段、群发前自检四条要点、归属都在%s。" % (total, total, leak_note + anchor_note + bb_note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
