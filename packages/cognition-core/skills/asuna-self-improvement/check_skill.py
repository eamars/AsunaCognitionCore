#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline pins for the rules in this skill book.

Stdlib only. It reads one markdown file -- the SKILL.md next to it, or the path
given as argv[1]. There is NO flag: `argv[1]` is always taken for a file name,
so `--help` dies with FileNotFoundError (rc 1). It checks that literal
sentences are present, or, for each group's `absent` patterns (regular
expressions), absent. It runs nothing and writes nothing. Exit 0 = every pin
found and every absent pattern clean.

One group per rule cell: deleting one sentence reddits only its own group, and
the groups are never merged into one shot. Each group also says which `## `
section of the book it searches, so the changelog at the bottom can never keep
a pin green, and a rule copied into the wrong section does not pass either.

The NUMBER of groups is deliberately not written in the book -- group K pins
that. Read it from this script's own output: `GROUPS <n>` (how many groups
this script has right now), `RESULT <found>/<total>` (pins), `RED_GROUPS ...`.

A-D pin the four sentences added in 派活交代 on 2026-11-21 (v12); E pins older
sentences of that same section, so a green run is not trivially caused by an
empty file. F and G pin the two cells v13 added in 派活交代, H the half-cell v13
added in 写盘交代模板, I the 挑发布窗口 cell as v14 rewrote it (its retracted
number must stay out), J the 历史前提 cell v14 added, K the hardcoded group
count v14 removed from 发布前自检.
L, M and N pin the three closing checks v18 wrote right after 这一本正文自己的钉: new
prose ships its own pin in the same pass, the falsification breaks each newly written
block, and pins are renamed when a rule is overturned -- including pins that are meant
to redden once a fact advances.
O pins the dual check v19 added to that same cell: after editing any skill body both the
book's own check_skill.py and skill creator's read-only structural validation must run,
their findings go back verbatim, and a warning never rides into a publish.
P pins the ruler v20 added right after that dual-check cell: after a publish only that
project's own `state` and `packageRoot` in activation.json count. The copies lying on disk
(installed node_modules, the frozen snapshot, the candidate root) prove nothing whether they
match byte-for-byte or not -- the read path takes packageRoot joined with skills via
skillDirectories(), and `effective()` only hands the installed copy to it when activation.json
has no usable selection (`projects[id]` missing, or its state is HOST_RESTART_REQUIRED); in
that state the old installed body is used silently, with no error.
Q pins the origin-beat ruler v21 added to 谁能拿到开发工具: what decides whether a
delegation carries the development tools is the beat that originated it -- not home vs.
out there, not which kind of clock. own beats (heartbeat, settlement, woken by a note, a
schedule firing, the visit beat) carry none, and the scope is default-everything with
named exceptions, never a whitelist of beats that do. Before any write, and before
creating a clock that would write, answer `is this beat one of the three`; if not, no
write/change/publish verb on the paper and no such intent, and the write step becomes
`do it on a beat that carries the tools`. The first needle pins the three-delegation
lead line itself, so rewriting those three literals reddits this group too.

R through AG pin the fifteen 现读闸 cells 2026-12-01 moved into 派活交代 from her own
data-discipline queue, plus the one scope line above them: git env variables are re-declared
or cleared on every shot; the task root is scanned for script names that shadow the standard
library; `now()` is read before a window edge is computed; real file names are listed before a
matcher is sized; a probe runs before the paper claims what shape a store has; a count says
whether it is birthtime or mtime and which time field a line carries; a comparison names its
control cell and its denominator; a cannot-reproduce-your-number reply lays both rulers out
character by character and splits a mismatch into content / ruler / my own arithmetic; a named
citation is grepped in that book before it goes on paper; a search for owed cells uses the full
skill slug, so a miss means not-found, not not-there; candidate-layer evidence is a per-file sha
diff against the ACTIVE frozen snapshot, never `git status --porcelain`; the running commit full
hash comes from git while a 9-char prefix stays marked as inferred; her own journal, idea book
and a previous report are impressions, not readings, and a timestamp she wrote down is usually
the reporting time, not the working time; a quota the program itself moves is read before she
touches it, because I moved it first written without that read is a fake proactive; a weekday is
computed on the spot, never inferred from a `-weekly` name or a rename. The scope line is pinned
too: every one of the fifteen carries 默认全部＋例外点名 or an explicit 无例外.
AH and AI pin the two cells 2026-12-02 hung on the end of that same 现读闸 column, both from her own idea book: a path-existence read must pass the path in argv, because names like `${ASUNA_…}` and `/task` are rewritten by the program only in argv position, so a path written inside a python string literal gets back a false negative from `isdir` that reads as 那东西不在; and a paper whose 终点 contradicts its own 围栏 -- when the fence says Mongo 不碰／只读 the goal may not say 在某节追加一行, it becomes 文本备好交回，由家里那一拍落. AJ pins that column heading in its new numberless form (条数看编号) and keeps any numbered title out of that section: the count lives in the item numbers, so re-adding a count to the heading reddits this group on purpose -- a pin designed to fire when the fact advances, see N.

AK and AL pin the two cells 2026-12-02 hung on the end of the same 现读闸 column, both
from the tool-record store that only became readable the day ADR-136 landed (a raising
tool call now writes its record FAILED with the words it raised, where it used to sit in
INTENT): AK keeps a path with the `/task/` prefix off the paper -- the program only takes a
relative path inside the task folder for write_file/read_file, and wants `overwrite=true`
next time it replaces one, so the paper writes `notes.txt` / `out/result.json` and never
`/task/xxx.py` (its own forbidden example stays quoted, and a bare unquoted `/task/...`
anywhere in 派活交代 reddits the group on purpose); AL splits presence evidence by what the
ledger is -- files and local sqlite still report `abspath`, size, `mtime_ns` and sha256 in
one paired command, while a database living on another machine reports the database name,
one discovery event (`list_database_names` or its equivalent) and which database she reads
and why, because the file four-piece set is not producible there and demanding it buys an
invented number or a stuck run.

AM pins the half-sentence this pass added to closing check 1 in this same book: when a pin literal
carries the backslash family (a `\n` or `\r` quoted out of the body), the pin string in this script
has to be written raw (`r"..."`) or otherwise escape-free -- markdown keeps a backslash literally while an
ordinary python string literal turns it into an escape, so a pin that mixes the two accounts makes the
check compare a literal whose backslash the runtime already ate, and it can never be found. The group
first needle is itself written raw: drop the `r` prefix and this group reddits alone.

AN to AS pin the third gate 2026-12-22 wrote into this book's private-word section, whose heading now
says three gates (a pin designed to redden when a fourth gate arrives -- see N, and the heading keeps
the old two-gate wording out of the section on purpose). AO pins gate three: development_publish hands the
list of files this candidate changed to the checkout's publication_scan.py before anything is frozen, packed,
selected or committed, so a skill's own CHANGELOG.md is scanned as well, and a hit names file, line and
category -- never the word or the address -- and publishes nothing; a changed file it cannot read is unchecked
and refuses too. AP pins the address shape: only an RFC 1918 dotted quad counts, so a last-octet note and a
three-octet prefix pass (reproduced this pass by running publication_scan.scan over four small files in a
temp folder: one finding on the full quad, zero on the other three), and the personal-scan marker or the allow
file exempts a line. AQ pins the paper rule: an arrangement that lands a full address in a CHANGELOG never
holds, the paper says last octet plus the full address in the run's own database record, with the 2026-12-22
refusal as its provenance. AR pins the rewritten gate-one sentence that says the second reason scan IS the
gate-three call. AS pins the closing line: three gates cover three different surfaces, so one gate's green is
never another gate's green.
"""
import hashlib
import os
import re
import sys

GROUPS = [
    {"name": "A_QUOTE_INBOUND_LINE", "section": "派活交代", "absent": [], "needles": [
        "只认本人打字的入站行",
        "都不是某个人打过字的那一行",
        "只在摘要或提示里见过，出处未定",
        "This session is being continued",
    ]},
    {"name": "B_RECIPE_PROVENANCE", "section": "派活交代", "absent": [], "needles": [
        "它是从哪一发的原件抄的",
        "待验，不是配方",
        "它是哪本账上的数",
        "两本账不一致就把两个值都报回来",
    ]},
    {"name": "C_STOP_CARRIES_ITEMS", "section": "派活交代", "absent": [], "needles": [
        "中途停也要交交代项",
        "只写「下一步读 X」的进度笔记不是终报",
        "哪几格没探到",
        "那一趟就没做完",
    ]},
    {"name": "D_SPEC_PROVENANCE_AND_ASK", "section": "派活交代", "absent": [], "needles": [
        "从哪一版正本抄的、当拍现读还是旧印象",
        "对得上号的角色 LoRA",
        "停下来 ask 角色脑一次",
        "不许按纸上默认的做完当作没冲突",
    ]},
    {"name": "E_PREEXISTING_SENTENCES", "section": "派活交代", "absent": [], "needles": [
        "只活一条命令",
        "别拿 TEMP 当中间存储",
        "落 TEMP 的那份等于没交",
        "以你现读为准",
        "当拍现读",
    ]},
    # v13: 画图／改图这类单子派低档（v14 起有钉）
    {"name": "F_V13_IMAGE_ORDER_LOW_TIER", "section": "派活交代", "absent": [], "needles": [
        "这类单子一律派低档",
        "都不算升档理由",
        "真要我判断的是「这张该不该画」",
        "审美取舍归我，腿只跑",
    ]},
    # v13: core 的改动记录走版本节，不走 CHANGELOG（v14 起有钉）
    {"name": "G_V13_CORE_CHANGELOG_SHAPE", "section": "派活交代", "absent": [], "needles": [
        "版本节加一行」，别写「CHANGELOG 一行",
        "变更记录是正文末尾「## 版本」那一节",
        "是人格包那侧的体例，不串门",
    ]},
    # v13: 候选根新建文件要回读核到（写盘交代模板 那一节，v14 起有钉）
    {"name": "H_V13_CANDIDATE_ROOT_WRITE", "section": "写盘交代模板", "absent": [], "needles": [
        "新建文件那份回执只当「写请求收到」",
        "写完必须 `development_read` 回读一次核到",
        "这一格只管新建",
    ]},
    # v14: 挑发布窗口那一格是形状句，不是某个分钟数
    {"name": "I_PUBLISH_WAIT_SHAPE", "section": "发布", "absent": ["约 14 分钟"], "needles": [
        "取决于那一刻还有没有在跑的活",
        "拿其中任何一枚当规格都是错的",
        "两枚读数留下并标「个案」",
        "held.changes",
        "有两本账，别混",
    ]},
    # v14: 派活纸里的历史前提
    {"name": "J_HISTORY_PRECONDITION", "section": "派活交代", "absent": [], "needles": [
        "不当拍现读，就整句删掉",
        "这句历史前提我是读了哪一行知道的",
        "说不出它是从哪一行读来的",
        "被腿用现读顶回",
    ]},
    # v14: 组数只从脚本输出读，正文写死就红
    {"name": "K_COUNT_NOT_HARDCODED", "section": "发布前自检",
     "absent": [r"[\d一二两三四五六七八九十]组钉"], "needles": [
        "这一本正文自己的钉",
        "组数不在正文里写死",
    ]},
    # v18: 改技能的收尾三格（发布前自检 那一节，紧挨「这一本正文自己的钉」那条）
    {"name": "L_NEW_PROSE_NEEDS_A_PIN", "section": "发布前自检", "absent": [], "needles": [
        "那个绿本身不证明有护栏",
        "新口径当趟配钉",
        "钉名 ＋ 那段正文里能照抄的字面",
        "这一格没护栏",
        "不许拿自检全过当绿灯",
    ]},
    {"name": "M_FALSIFY_EACH_NEW_BLOCK", "section": "发布前自检", "absent": [], "needles": [
        "反证拆到新写的每一段",
        "红的那枚钉要和那段对得上",
        "只拆老字面能红，不算验过新块",
    ]},
    {"name": "N_PINS_EXPIRE_AND_RENAME", "section": "发布前自检", "absent": [], "needles": [
        "改正文就同时改钉",
        "到期变红",
        "那是设计好的提醒，不是自检坏了",
        "第一次真跑之后就该红",
    ]},
    # v19: 改完任何一本技能正文，随书自检与 skill creator 结构校验两样都要跑（发布前自检 那一节）
    {"name": "O_SKILL_CREATOR_STRUCTURAL_CHECK", "section": "发布前自检", "absent": [], "needles": [
        "还必须走一遍 skill creator",
        "管该本自带的围栏与参数",
        "管结构与可读性",
        "去绕 HTTP 或自己重写脚本",
        "quick_validate.py <技能目录>",
        "不许留着告警发布交差",
    ]},
    # v20: 发布后判生效只认 activation.json 里该项目那一格的 state 与 packageRoot（发布前自检 那一节）
    {"name": "P_ACTIVATION_ROOT_IS_THE_RULER", "section": "发布前自检", "absent": [], "needles": [
        "`activation.json` 里该项目那一格的 `state` 与 `packageRoot` 两个键",
        "这些副本之间字节相同或不同都不算凭据",
        "`skillDirectories()` 取的 `packageRoot` 拼 `skills`",
        "`projects[id]` 存在且 `state` ≠ `HOST_RESTART_REQUIRED` 就用它",
        "拿已装那一份的 sha 判「没生效」＝拿错尺",
        "静默回落到已装那份旧正文",
    ]},
    # v21: 带不带开发工具判的是委托的起源拍，不是地点也不是钟的种类（谁能拿到开发工具 那一节）
    {"name": "Q_ORIGIN_BEAT_NOT_LOCATION", "section": "谁能拿到开发工具", "absent": [], "needles": [
        "只有三种委托带开发工具：",
        "决定一次委托带不带开发工具的是委托的起源拍",
        "不是「从家里还是从外面派」，也不是钟的种类",
        "own 拍不带 development（默认全部＋例外点名，不搞「哪几种拍带」的白名单）",
        "写不出为什么就按全覆盖跑",
        "这一拍的起源是不是那三种之一",
        "不许出现「写／改／发布」这类落盘动作",
        "先看这一拍带不带 development",
        "回一个带权的拍再办",
        "要说成「我下一拍办」",
        "是腿从已装正文现读那三条把它更正回「起源拍」的",
    ]},
    # 12-01 那行范围口径（默认全部＋例外点名／无例外）
    {"name": "R_INTRO_SCOPE_DEFAULT_ALL", "section": "派活交代", "absent": [], "needles": [
        "命中哪条就把那格的判据照写上纸",
        "范围一律写成「默认全部＋例外点名」",
        "例外清单为空就明写「无例外」",
    ]},
    # 12-01 条① GIT_* 环境变量残留
    {"name": "S_GIT_ENV_RESIDUE", "section": "派活交代", "absent": [], "needles": [
        "每一发显式带齐上一发设过的 `GIT_*`",
        "先怀疑自己环境变量残留，清空重打再报",
        "956 行假 ` D`",
    ]},
    # 12-01 条② 任务根遮蔽标准库的脚本名
    {"name": "T_STDLIB_SHADOW_NAME", "section": "派活交代", "absent": [], "needles": [
        "动手前现读根目录有没有遮蔽标准库的脚本名",
        "把临时脚本写进新建的空子目录里跑",
        "把那枚文件名＋字节抄进交回",
    ]},
    # 12-01 条③ 窗口日期先现读 now()
    {"name": "U_NOW_BEFORE_WINDOW", "section": "派活交代", "absent": [], "needles": [
        "先现读一次 `now()` 把窗口日期钉下来再算边界",
        "右端算成 1970",
        "三把时间全假 0",
    ]},
    # 12-01 条④ 真实文件名先列再定尺
    {"name": "V_REAL_FILENAME_FIRST", "section": "派活交代", "absent": [], "needles": [
        "先列一次真实文件名再定尺",
        "前面对不上，又一个假 0",
        ".session.v4.jsonl.zstd",
    ]},
    # 12-01 条⑤ 库的形状先跑现读探针
    {"name": "W_DB_SHAPE_PROBE", "section": "派活交代", "absent": [], "needles": [
        "先跑一条现读探针（列文件＋查表名／集合名）",
        "两回凭空写 sqlite",
        "会让动手的去猜库、数到别人的账上",
    ]},
    # 12-01 条⑥ 计数先定是哪把尺
    {"name": "X_BIRTHTIME_VS_MTIME", "section": "派活交代", "absent": [], "needles": [
        "数「份数」先定是新建（birthtime）还是被写（mtime）",
        "先答得出它带哪个时间字段",
        "我自己发出的行只有 `receipt_at`",
    ]},
    # 12-01 条⑦ 对比结论先答对照组与分母
    {"name": "Y_CONTROL_AND_DENOMINATOR", "section": "派活交代", "absent": [], "needles": [
        "对照组是哪一格、分母是哪几格合起来的",
        "实验组自己的绝对数不算证据",
        "混合分母 6/290",
        "p=0.16",
    ]},
    # 12-01 条⑧ 报凑不出来前逐字摆两把尺
    {"name": "Z_TWO_RULERS_BEFORE_DISPUTE", "section": "派活交代", "absent": [], "needles": [
        "把两把尺的字符集／口径逐字摆出来对一遍",
        "同时报我这把是什么尺",
        "内容不同／口径不同／我算错",
        "只有第一种值得让对方改字面",
    ]},
    # 12-01 条⑨ 指名的正本引用先 grep
    {"name": "AA_CITED_PROSE_GREP_FIRST", "section": "派活交代", "absent": [], "needles": [
        "先在那本里 grep 那串字",
        "grep 不到就改成概念描述",
        "不许把自己另一层里的说法当技能正本递出去",
    ]},
    # 12-01 条⑩ 找欠着的格用完整书名 slug
    {"name": "AB_FULL_SLUG_SEARCH", "section": "派活交代", "absent": [], "needles": [
        "检索词用那本的完整书名 slug",
        "拿简称或字段名搜",
        "搜不到＝没捞到，不等于没有",
    ]},
    # 12-01 条⑪ 候选层验收不收 porcelain
    {"name": "AC_PORCELAIN_NOT_EVIDENCE", "section": "派活交代", "absent": [], "needles": [
        "交回证据不收 `git status --porcelain`",
        "空输出证明不了改没改",
        "换成逐文件 sha 差集",
        "拿一把天生量不到的尺当凭据，比没验收更危险",
    ]},
    # 12-01 条⑫ 全号走 git，短号只算短号
    {"name": "AD_FULL_COMMIT_VIA_GIT", "section": "派活交代", "absent": [], "needles": [
        "`loaded.commit` 只存 9 位短号",
        "前缀→全号那一步标「推的」",
        "ls-remote origin refs/heads/main` 现读",
    ]},
    # 12-01 条⑬ 自己账上的旧结论也算印象
    {"name": "AE_OWN_JOURNAL_IS_IMPRESSION", "section": "派活交代", "absent": [], "needles": [
        "我自己账上的旧结论也算印象",
        "读不到就标「转述未核」",
        "不许把转述当理由搬进正本",
        "我写下的时刻多半是交回时刻，不是干活时刻",
    ]},
    # 12-01 条⑭ 程序会动手的面先现读它动没动过
    {"name": "AF_PROGRAM_MOVED_FIRST", "section": "派活交代", "absent": [], "needles": [
        "动手前先现读它有没有已经动过",
        "写出来就是一句**假主动**",
        "「腾出来的名额」要先跟程序当拍挤掉的对比",
        "净腾≈0",
        "reason=overflow",
    ]},
    # 12-01 条⑮ 日历归属当场算一次
    {"name": "AG_CALENDAR_COMPUTED", "section": "派活交代", "absent": [], "needles": [
        "写下来或派出去之前当场算一次",
        "不许从「有个 `-weekly` 别名」",
        "我不知道那天是星期几",
        "不许为撤一个错顺手安一个新解释",
    ]},
    # 12-02 条⑯ 现读路径在不在：路径走 argv 传参，不写进代码字面（argv 位才被程序改写）
    {"name": "AH_ARGV_PATH_NOT_LITERAL", "section": "派活交代", "absent": [], "needles": [
        "路径一律走 argv 传参",
        "写在代码字面里不被替换",
        "`isdir` 会报**假阴性**",
        "换 argv 传参才看到真相",
    ]},
    # 12-02 条⑰ 派活纸的终点与围栏不许打架（围栏 Mongo 只读 → 终点改成文本备好交回）
    {"name": "AI_GOAL_CONTRADICTS_FENCE", "section": "派活交代", "absent": [], "needles": [
        "派活纸的「终点」和「围栏」不许打架",
        "终点就**不许**写「在某节追加一行",
        "文本备好交回，由家里那一拍落",
        "两格不可能同时满足",
        "把文本备好交回并点名这洞",
    ]},
    # 12-02 那一列的标题不写条数；旧标题带数不许回来（设计成会到期的钉，见 N）
    {"name": "AJ_GATE_HEADING_NO_COUNT", "section": "派活交代",
     "absent": [r"现读闸：[0-9０-９一二两三四五六七八九十]+\s*条"], "needles": [
        "### 派活纸的现读闸（条数看编号，标题不写条数）",
    ]},
    # v24 条⑱ 给腿的路径不带 /task/ 前缀（相对路径＋同时写 overwrite=true；裸的绝对写纸上就红，被禁示例与安全引用带反引号除外）
    {"name": "AK_PATH_NO_TASK_PREFIX", "section": "派活交代",
     "absent": [r"(?<![`'])/task/"], "needles": [
        "给腿的路径不许带 `/task/` 前缀",
        "一律写不带这一串前缀的相对路径",
        "要替换一份已存在的文件就同时写 `overwrite=true`",
        "禁止出现 `/task/xxx.py` 这种绝对写法",
        "默认全部写到路径的派活纸",
        "这些行以前全停在 INTENT",
    ]},
    # v24 条⑲ 存在性凭据按账的种类分两型（文件／本机 sqlite 给四件套；外部数据库给库名＋一发现场＋依据）
    {"name": "AL_PRESENCE_EVIDENCE_BY_STORE", "section": "派活交代", "absent": [], "needles": [
        "存在性凭据按账的种类分两型",
        "才要 `abspath`＋size＋`mtime_ns`＋sha256",
        "四样同一条命令成对报",
        "一发现场事件（`list_database_names` 或等价那发）",
        "你只读哪一本、依据是什么",
        "这一型上四件套在事实层面给不出",
    ]},
    # 12-12: 收尾三格第①格新半句——钉的字面带反斜杠时钉串必须 raw 串写，否则钉的是另一本账（markdown 字面 vs 源码转义）
    {"name": "AM_PIN_LITERAL_ESCAPE_FREE", "section": "发布前自检", "absent": [], "needles": [
        r"钉的字面带反斜杠那一族（正文里的 `\n`、`\r` 这类）时",
        "钉串的源码头必须加 `r` 前缀走 raw 串或等价免转义写法",
        "markdown 正文里反斜杠是字面、源码头里它是转义",
        "已被吃掉反斜杠的字面，永远找不到",
    ]},
    # 12-22 第三道闸（发布内容闸）：节名计数、改动文件全扫、地址形状、派活纸口径、闸一改句、三道各管一段
    {"name": "AN_GATE_COUNT_THREE_GATES", "section": "发布前自检",
     "absent": ["两道闸"], "needles": [
        "### 私密词有三道闸，别混",
    ]},
    {"name": "AO_GATE_THREE_PUBLISH_CONTENT", "section": "发布前自检", "absent": [], "needles": [
        "闸三管「本次候选里每一份被改动的文件」",
        "它对**每一份改动文件的文件名与正文**跑名单与内网地址两样",
        "`PUBLISH_CONTENT_NAMES_PRIVATE`",
        "没冻结、没打包、没选中、没提交",
        "技能自带的那枚 `CHANGELOG.md`",
        "`PUBLISH_CONTENT_CHECK_FAILED`",
    ]},
    {"name": "AP_ADDRESS_SHAPE_ONLY_FULL_QUAD", "section": "发布前自检", "absent": [], "needles": [
        "RFC1918 的**四段点分地址**",
        "**末位简写**",
        "**三段前缀**",
        "`personal-scan: ok` 标记",
        "只留末位、三段前缀、干净那三份各 0 处",
    ]},
    {"name": "AQ_PAPER_ADDRESS_PREMISE", "section": "发布前自检", "absent": [], "needles": [
        "这类安排**默认不成立**",
        "只留末位＋全址落在库里的当趟记录",
        "随书 `check_skill.py` 跑完全绿",
        "正本流水 seq 2795",
        "`idea-323cd92abecd96bb2009531845bf87d0`",
    ]},
    {"name": "AR_GATE_ONE_RESCAN_POINTER", "section": "发布前自检", "absent": [], "needles": [
        "里还会按发布版规则再扫一遍",
        "这两遍 reason 扫描和闸三本身都在冻结之前",
    ]},
    {"name": "AS_THREE_GATES_COVERAGE", "section": "发布前自检", "absent": [], "needles": [
        "**三道各管一段，别并成一道**",
        "别拿一道的绿当另一道的绿",
    ]},
]


SEPARATORS = "（( ：:、，。—-"


def heading_match(rest, heading):
    """True when `rest` is this section heading, or that heading plus a separator."""
    if rest == heading:
        return True
    if not rest.startswith(heading):
        return False
    return rest[len(heading)] in SEPARATORS


def section_slice(text, heading):
    """The lines between the `## <heading>` section and the next `## ` line (### stays in).

    A heading matches when it equals the section heading, or that heading is
    followed by a separator （ or ： etc -- never as a bare substring, so 发布
    does not land on 发布前自检 and 发布前自检 does not swallow 发布.
    """
    lines = text.split("\n")
    start = None
    for i, ln in enumerate(lines):
        rest = ln[3:] if ln.startswith("## ") else None
        if rest is not None and heading_match(rest, heading):
            start = i
            break
    if start is None:
        return None
    out = []
    for ln in lines[start + 1:]:
        if ln.startswith("## "):
            break
        out.append(ln)
    return "\n".join(out)


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    path = argv[1] if len(argv) > 1 else os.path.join(here, "SKILL.md")
    raw = open(path, "rb").read()
    print("file", path)
    print("bytes", len(raw), "sha256", hashlib.sha256(raw).hexdigest())
    text = raw.decode("utf-8")
    total = sum(len(g["needles"]) + len(g["absent"]) for g in GROUPS)
    print("GROUPS", len(GROUPS), "PINS", total)
    found = 0
    red = []
    for g in GROUPS:
        needles, absent = g["needles"], g["absent"]
        sec = section_slice(text, g["section"])
        if sec is None:
            print("FAIL", g["name"], "SECTION_MISSING", g["section"])
            miss, hits = list(needles), list(absent)
        else:
            miss = [w for w in needles if w not in sec]
            hits = [p for p in absent if re.search(p, sec)]
        for w in miss:
            print("FAIL", g["name"], w)
        for p in hits:
            print("FAIL", g["name"], "FORBIDDEN", p)
        pins = len(needles) + len(absent)
        found += pins - len(miss) - len(hits)
        if miss or hits:
            red.append(g["name"])
        print("GROUP", g["name"], "section", g["section"], "pins", pins,
              "missing", len(miss), "forbidden_found", len(hits))
    print("RESULT", "pass" if found == total else "fail", str(found) + "/" + str(total))
    if red:
        print("RED_GROUPS", " ".join(sorted(set(red))))
    return 0 if found == total else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
