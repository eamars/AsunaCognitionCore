---
name: asuna-daily-backup
description: 我每天一趟的库备份四步固定脚本（导出、恢复演练、推 NAS、保留），脚本随这本技能发布放在同一目录，不再每天在任务工作区现写。四步参数化：保留份数走参数（本机 2、NAS 7），恢复演练的靶子节号每次现读一个当天之前没被改过的节，不写死。围栏写在脚本注释里，Mongo 只读、NAS 只在自己的子目录里动、删本机旧份之前先核 NAS 有同日同 sha 的那份、NAS 只认局域网那台、用户态 SMB 走凭据名 nas-smb，措辞只到 SMB 读回一致。要跑日更备份、或判一份备份算不算做完时读这一份。附零依赖自检 check_skill.py。
scene_kinds: [home]
---

# asuna-daily-backup

日更备份四步的固定脚本。以前每天在任务工作区现写，11-17 那趟的导出脚本事后找不到了，11-18 那五份同样随时会没；现在脚本跟着技能走，派活只交参数。

## 一、脚本在哪、下一趟从哪读

- 脚本在这份技能的目录里：`_bk_common.py`（共用）、`backup_export.py`、`backup_drill.py`、`backup_push.py`、`backup_retain.py`。
- **路径以 `skill` 工具回执里的 `Base directory` 为准，现读，不抄旧号。** 脚本路径照抄那一段（实测这个目录在沙箱里只读可读），输出一律落在 `/task` 的一个工作目录里，别落临时目录。
- **解释器只认 `sys.executable`／`ASUNA_PYTHON` 指的那一枚，别拿 PATH 上裸 `python3` 这个名字赌。** 这两枚在沙箱里不是一回事（11-23 现场复现）：宿主直接起的 `python3` 是 `.venv` 那枚（3.12，`import asuna`／`bson`／`pymongo` 全 True）；而脚本内部再来一发 `subprocess.run(["python3", ...])`，这个名字按 PATH 命中的是 `WindowsApps` 那枚 stub，实跑落到另一枚 3.14 的托管安装，`backup_drill.py` 第 29 行 `from asuna import dbread` 当场 `ModuleNotFoundError: No module named 'asuna'`。11-21、11-23 两跑各栽过一次，都是现场另写一支驱动（`bk1121_run.py`／`_bk1123_run.py`：argv[0] 写的是 `python3` 就换成 `sys.executable`）才过去。
- 一行能照抄的命令形状——外面那枚只当跳板，干活的是里面那枚（11-23 实测：这一发跑 `--help` exit 0；把里面那枚换成裸 `python3`，同一发 exit 1 加上面那条 ModuleNotFoundError）：

  ```sh
  python3 -c "import os,subprocess,sys;sys.exit(subprocess.call([os.environ['ASUNA_PYTHON'], r'<Base directory>\backup_drill.py', '--snapshot', r'<工作目录>\<快照名>.jsonl']]))"
  ```

  自己写驱动也一样：驱动内部一律 `[sys.executable] + argv[1:]`，别再出现字面 `python3`。`ASUNA_PYTHON` 现读得到就用它，读不到用 `sys.executable`；它指向的是 `.venv` 那枚的绝对路径，绝对路径别抄进报告和派活纸。
- **NAS 主机地址从哪读**：技能里不写（内网地址不进包），派活纸也可能没交代。**首选上一趟留下的交接文件 `_bkMMDD_nas_host.txt`**（工作目录里，内容＝裸一枚私网 IPv4，一个多余字符都没有；落它那一格见第三节「每日驱动定式」第 2 格）。读到之后**不许直接就用**：拿它的 sha 前缀（如 sha8）与盘上 40+ 枚旧 `_bk*_push_log.txt` 里出现过的 IPv4 逐一对照确认同一枚才用；对不上一枚就停下报现状，别拿一枚没对上的地址去推。
  - **push log 降为第二来源**（交接文件不在、或 sha 对不上时才回它）：工作目录里前一趟**写入那一趟**的 `_bk<月日>_push_log.txt`（例：11-24 那趟的 `_bk1124_push_log.txt`；`--verify-only` 另落的 `_bk<月日>_push_verify_log.txt` 里没有地址）。降级的原因是盘上实测：12-24、12-28 两趟盘上的日志与脚本落的是自写占位符 `<NAS-HOST>`，字面 IPv4 一个不剩——照旧读法在那一趟就断链（旧读法不是错，是不再保证有货）。日志里不出现 `--nas-host` 字面（日志由驱动落盘，只写「STDOUT／STDERR／EXIT n」，不回显命令行）；地址只出现在 UNC 路径里，形状 `\\<私网IP>\<share>\<子目录>\<文件名>`，一趟两处：第 3 步探针行（**行首 `路径: \\`**，上一行是 `=== 第 3 步：探针（我自己的子目录）===`）与第 6 步 sidecar 行（**行首 `sidecar 路径: \\`**，上一行是 `=== 第 6 步：sidecar（哈希存第二处）===`），地址在 `\\` 与下一个 `\` 之间。**别在同一趟的 `_bk<月日>_export_log.txt` 里找 IPv4**：那里的 `uri(掩码)`／`address` 两行是 Mongo 主机，跟 NAS 不是同一枚。
  - 两条来源都不在（没交接文件、push log 里只剩占位符）就停下要地址，**不许自己造**（拿三段前缀拼一枚出来不算货），也不许把读到的值抄进技能或报告——它只当本趟 `--nas-host` 参数用、照样过私网 IPv4 守卫。
- 为什么放技能目录不放工作区：技能随包发布、有 ACTIVE 那一版可读；工作区的东西随任务清掉就没了。代价是改脚本要走发布关口，所以每趟派活要写清读的是哪一版（`Base directory` 里那段 64 位号）。
- 凭据只用名字：`nas-smb`（环境变量 `NAS_SMB_USER`／`NAS_SMB_PASS`，值不落文件、不打印）。Mongo 的库地址与库名由程序给那条命令（`ASUNA_MONGO_URI`／`ASUNA_DATABASE`），脚本里不写。

**腿的禁写区（12-06 补；凭据＝12-05 备份腿 `task-68d1a7c908563821082883a63743dd88` 自报往候选根落过 `notes-placeholder-1205.md` 并同拍删掉）**

- 备份运行期间**不许往 xiaoman 候选根写任何东西**（`development_files` project xiaoman 那个根）——那是发布基线，临时文件落进去会污染 `changed`／`deleted` 账，当天 11:46 这趟刚把它清到 92 枚、changed 全 false。
- 临时脚本、占位验证、草稿一律落**任务工作区**；要验某路径存在性用只读判断（`os.path.isfile`），**不要先造文件再删**。

## 二、围栏（脚本注释里也有，改一处四处对齐）

1. Mongo 只读：只调 `count_documents`／`find`／`buildInfo`／`serverStatus`，没有写、drop、建索引。导出前后各报一次写计数器，读不到就写读不到。
2. NAS 只在 `xiaoman-backups` 这个子目录里动，别人的条目一律不碰，删也只认 `xiaoman-asuna-backup-` 前缀。
3. 删本机旧份之前，先核 NAS 上有同一天、同字节数、同 sha 的那份；核不过，本机一份都不删。
4. NAS 只认局域网那台：`--nas-host` 必须是私网 IPv4 字面，不是就拒，不解析域名。地址不写进技能，由派活交代给。
5. 用户态 SMB，`pyspnego` 强制内置 NTLM。不走盘符、不走系统 UNC：`Z:` 和 UNC 经操作系统一律 `WinError 5`。
6. 措辞只到「SMB 读回一致」：sha 是我这头对 NAS 返回的字节算的，不许写「NAS 自己校验过」，也不写「验证了正确性」。

## 三、四步

`<PY>` ＝ 第一节写死的那一枚：宿主直接起的第一发可以就是 `python3`；一旦被包进驱动脚本或 subprocess，换 `os.environ['ASUNA_PYTHON']`（现读不到就 `sys.executable`），别留裸 `python3`。

```sh
# 1 导出（默认三张表 journal_entries state_heads state_revisions）
<PY> <Base directory>\backup_export.py --out <工作目录> [--colls 表1 表2 ...]

# 2 恢复演练（靶子现读；要指定就带 --seq，报告里会标「手指定」）
<PY> <Base directory>\backup_drill.py --snapshot <工作目录>\<快照名>.jsonl [--slug work_log] [--seq N]

# 3 推 NAS，再在新进程里复核一遍
<PY> <Base directory>\backup_push.py --snapshot <快照> --nas-host <私网IP> [--pylibs <依赖目录>]
<PY> <Base directory>\backup_push.py --snapshot <快照> --nas-host <私网IP> --verify-only [--extra <NAS文件名> ...]

# 4 保留（本机 2、NAS 7 是默认值；先不带 --do 看拟删清单）
<PY> <Base directory>\backup_retain.py --workdir <工作目录> --nas-host <私网IP> --keep-local 2 --keep-nas 7 [--do]
```

- 第 3 步的 `--pylibs` 默认是当前目录下的 `pylibs`（装着 `smbprotocol`、`pyspnego`）；包数和版本现读，不抄旧值。
- **沙箱 Python 字符串里 `/task/…` 字面不重写（12-06 定；由上面 `--pylibs` 那一格扩出来的通则）**：`/task` 只有站在 argv 位才被程序换成任务工作区，写进 Python 字符串它就不换——派活纸与脚本里凡出现 `/task/…` 字面，在沙箱 Python 字符串里都不作数。推论两条：判存在性一律 argv 传绝对根路径再判（当拍再验 12-06：沙箱一发里 `os.path.isdir('/task')` 印 False，同一发 `os.getcwd()` 印的正是任务工作区本身；「`/task/pylibs` 判 False 不等于目录没了」是这条通则的 pylibs 实例，判依赖目录在不在按这两条来）；列目录用相对 glob，别拿 `glob.glob(r'/task/_bk*')` 这种绝对字面（12-03 那趟它三发全空，改相对 glob 才找到当时那几枚 `_bk*`）。同一族（12-26 实测）：**占位符（`{CWD}`／`{NAS}` 这一族）只在整参数等于它时才被替换**，拼进路径中段就原样传下去——同一趟 `--snapshot "{CWD}\xxx.jsonl"` 得 FileNotFoundError，而同一趟 `--out "{CWD}"` 正常。派活纸与驱动统一写成「要么整参数、要么直接给相对文件名」两选一，别写中段拼接。驱动里再加一道闸：**参数里残留占位符字面就拒跑（非零退出）**，别让脚本先打 Mongo／SMB 再撞墙——撞在导出之后等于先烧掉一趟只读。
- **NAS/SMB 读文件别用 `iter(lambda: smb_file.read(n), b"")` 这类每轮重开句柄的迭代器——SMB 上它永不为空、会跑到超时（12-21 实测：备份腿自写的删前取证探针 `_bk1221_pre_delete.py` 第一版这么写，挂满 600 s 被停、rc 缺失也没落日志——驱动只在结束时写日志；纯只读期间零写入零删除，事后现读本机 12-18 与 NAS 12-12 都在）。改法：一次 read 到底，或按已知 size 循环带字节数上限退出。**凭据：12-21 备份腿 `task-640e8046f093b93c0f6e0b6a86136635` 自报段（`_bk1221_report.md` 第十节第 7 条，本趟现读）与流水 seq 2783。
- **`smbclient` 读远端文件的入口是 `smbclient.open_file`，没有 `smbclient.open`**（12-30 实测：拿 `smbclient.open` 当 opener 报 `AttributeError: module 'smbclient' has no attribute 'open'`，只读探针当场栽过一发）。本趟复算（在 12-30 那批 `pylibs` 里 import 后逐项 `hasattr`）：`open` False、`open_file` True，`read`／`write` 同样不存在；真有的名字是 `open_file`／`stat`／`lstat`／`listdir`／`scandir`／`remove`／`rename`／`mkdir`／`register_session`——随书的 `backup_push.py` 与 `backup_retain.py` 用的正是这一族，别顺手写 `smbclient.open` 或 `smbclient.read`。

**NAS stat 字段口径（12-28 实测 AttributeError）**

- 列目录取 mtime 只认 `smbclient.stat(...)` 返回的 `st_size`／`st_mtime_ns`；**SMBStatResult 没有 `st_last_write_time`**，写它当场 AttributeError（12-28 实测）。本机侧同一把尺是 `os.stat` 的 `st_mtime_ns`，换本地钟面用 `time.localtime(ns/1e9)`。
- 开工侦察形状：**派活纸给的星期几，要与盘上日历现读核对一行再用**——12-28 那张派活纸写「周六」、盘上日历读出来是 Monday。核对就一发 `datetime.now()`／`weekday()`，别背别推：周日那一份要不要改名 `-weekly` 全靠这把尺（第七节）。
- 第 4 步不带 `--do` 只报不删。带了 `--do` 也是先核再删：本机侧每一份要删的都先和 NAS 同名文件逐字节比 sha，一份没过就一份不删，NAS 侧也不动。
- 星期日那一份要在第 3 步之前先改名，本机与 NAS 才同名；改名不只动文件名，同拍还要重写 sidecar 里 `"file"`／`"path"` 两栏（死规定在第七节第 2 条，那七条一起照做）。

**每日驱动定式（12-25 实测两对日志撞名覆盖）**

1. **每步日志一枚一名**：push／push 复核／retain 只读清单／retain 带 `--do` 各用自己的文件名，别按脚本名同名复用——同一趟两个进程写同名文件，就是后跑的覆盖先跑的。现成名字：push 落 `_bkMMDD_push_log.txt`，复核落 `_bkMMDD_push_verify_log.txt`，retain 不带 `--do` 落 `_retain_dry_log` 家族、带 `--do` 那趟另落一枚。凭据：12-25 那趟两对撞名覆盖过。12-30 起这一家再收一类：**只读取证枚（占位符闸这一类——跑一遍闸、把判定与 stdout 落盘）并入统一命名 `_bkMMDD_gate_log.txt`，旧样不追溯改名**（盘上 12-30 那枚 `_bk1230_gate_proof.txt`＝401 B／6 行的占位符闸存证，是定名之前的旧样，留着不动；新的取证枚一律走 `gate_log` 这个名字，别再自造 `_gate_proof` 这一族后缀）。
2. **NAS 地址单独裸落一枚 `_bkMMDD_nas_host.txt`**：第 3 步之前把当次 `--nas-host` 的值单独落一份（内容＝裸那一枚私网 IPv4，不带 UNC、不带标签），供本趟各进程与下一趟现取（第一节「NAS 主机地址从哪读」首选就是它）。别只靠日志里的 UNC 行——那一行在 `--verify-only` 与 retain 的日志里都没有，而 12-28 那趟连写入日志都只剩占位符。

**删除段的报法（11-23 定，替掉派活纸上「被删 sidecar 的 sha 当场抓」那种前提不成立的说法）**

- 本机侧报**两把 sha**：那份快照的 sha（`--do` 那趟脚本自己就印「已删本机 <名字> | size=… | sha=…」），加它旁边 `<快照名>.jsonl.export-summary.json` **文件自身**的 sha。后一把脚本不报（它只印「并删本机 <文件名>」），要在带 `--do` 之前自己现算，删完补不回来。
- 本机**根本没有** `.sha256` 这一枚：`backup_export.py` 只落 `<快照名>.jsonl.export-summary.json`，`.sha256` 是第 3 步 `backup_push.py` 写在 NAS 那枚快照旁边的。11-23 现读本机工作目录：快照 3 枚、`.export-summary.json` 3 枚、`.sha256` 0 枚（当天删除前那份全列也是 0 枚，sidecar 那栏只列出 export-summary）。所以「被删 sidecar 的 sha」在本机侧没有对象，别照它报。
- NAS 侧 sidecar **永远不作为独立删除候选**：`backup_retain.py` 的删除候选只认 `xiaoman-asuna-backup-*.jsonl`（`mine()` 过滤）。但它也不是跟着快照一直活着——保留策略删掉某枚 NAS 快照时，脚本紧跟着把它的 `.sha256` 一起删（现读脚本：第 125 行 `smbclient.remove(np_)` 删快照，第 128 行 `smbclient.remove(np_ + ".sha256")` 删它的 sidecar；删掉印「并删它的 sidecar」，删不动印「sidecar 没删（本来可能没有）」），**不留孤儿 sidecar**。
- 所以 NAS 侧的报告分两句，别写成 sidecar 一定活着：**这一轮没被删的那些快照**，它们的 sidecar 报「还在＋它自身 sha」（读回来算，别拿快照那把冒充）；**这一轮被删的那一枚**，sidecar 随快照一起没了，报「随快照一起删了」，脚本不报它的 sha——那把要在带 `--do` 之前自己现读，事后补不回来。
- 本机侧那两枚后缀照旧：`backup_retain.py` 的本机删除循环（现读第 114 行）带着 `.sha256` 与 `.export-summary.json` 两个后缀，本机没有 `.sha256` 就对它什么也不做，只删得掉 `.export-summary.json`（它自身那把 sha 见上面第一条，删前自己算）。

## 四、恢复演练的靶子：现读，不写死

旧做法把靶子写死成一个节号，哪天那一节被改了或换了口径，演练就在比一个会变的东西。现在 `backup_drill.py` 每次现读：

- 在活库 `journal_entries` 里取 `slug` 下 `created_at` 早于今天本地 00:00 的最近 20 条（按 `created_at` 倒序）；
- 挑第一条 `revision == 1` 且 `updated_at` 与 `created_at` 相差不到 1 秒的那一节。
- 「不可变」是现读时的证据（建出来后没被改过），不是库的保证；挑中的节号要在报告里照抄。
- 实测（11-18）：从没改过的行 `updated_at` 与 `created_at` 也差几微秒，所以判据不能写成「两者相等」——第一版写成相等，20 行全判不合格，是现场跑出来的。
- 候选里一条合格的都没有就停下报，不拿别的节号凑。
- 读回快照必须 `bson.json_util.loads`；直接拿 `seq == 数字` 比会判成找不到，因为 int32 在快照里是 `{"$numberInt": ...}`。

## 五、报告怎么写

- 数从脚本输出抄，带来源：写侧 sha、本进程重读 sha、NAS 读回 sha（第一把同会话、第二把新会话）逐个列，不互相借壳。
- 导出时刻用快照 meta 里的 `taken_at_local`，不用计划时刻。
- 引脚本输出被截断就是没读到，分段重打，不按「这段该长什么样」补中段。
- 没跑的格写没跑：推 NAS 与保留是写 NAS 的步骤，没真跑就不报「已推」。

## 六、哪些段真跑过（NAS 写侧、NAS 删除、本机删除都已真跑）

- **NAS 写侧天天在真跑，不是「第一趟」。** 现读今天 push log 里 NAS 那批条目的 mtime：11-17 到 11-23 每天各一枚快照加一枚 sidecar，七天连续（`2026-11-17 11:48:53` → `2026-11-23 12:31:56`，今天那枚 sidecar 12:32:01）；今天这趟 sidecar 读回字节 `013b1c29…`，脚本自己印「里面那把 == 第一把: True」。写侧的规矩照旧：第一把与第二把 SMB 读回 sha 都要与本机那把逐字一致、目录前后 stat，两把都过才报「已推」，措辞只到「SMB 读回一致」。
- **NAS 首删＝2026-11-25（`retain --do`），形状与本机侧一致：删前先核 NAS 同日同 sha、脚本自带并删 sidecar、删后新进程列目录双向确认无孤儿。** 那趟删的是 NAS 日份 `xiaoman-asuna-backup-2026-11-17T1148.jsonl`（167,120,475 字节，删前 SMB 读回 sha 前 12 `1f9a5f2d33d4`）和它的 sidecar（109 B，删前当场抓 sha 前 12 `1cebbdfe83ef`）；删前先核过 NAS 有同日同 sha（`--verify-only --extra` 新会话一把，retain 内另一把，都 True），删后新进程列目录两者都不在、无孤儿。**从明天起 NAS 日份稳定在 7 枚滚动**（weekly 不计入）。凭据：work_log「11-25 115x 每日备份：NAS 首删落地」那节。以后每趟照旧：先不带 `--do` 看拟删清单，带了再逐枚核，删完列目录双向确认。
- 本机侧删除是真跑过的：今天这趟带 `--do` 删掉了 11-20 那枚，删前本机与 NAS 两份的 size 与 sha 逐字节比过（日志里 `SMB 读回一致=True`，那是围栏 3 那道核），删后本机列目录里没有它。
- 11-18 现场验过：导出、恢复演练（含现读靶子）、保留的只读列目录与拟删清单、私网守卫。

## 七、周留档和探针文件谁清

- **周留 `-weekly` 档有自己的上限：最多 4 份（我这侧的规矩）。脚本不清它。** 含 `weekly` 的名字不进删除候选、也不计入日留份数；超过 4 份时 `backup_retain.py` 只在报告里打一行「周留档 N 份，超过上限 4，未清」，超了怎么办由我手动判断。
- **「星期日」这把尺写死（12-01 定）：判周日一律按本地日历日（`datetime.now().weekday()==6` 那一类），不按 UTC。** 字面凭据（12-01 现读盘上产物）：`_bk1123_retain_dry_log.txt` 第 21 行印 `今天: 2026-11-23 Monday （-weekly 改名不在本脚本里）`，同趟 `_bk1123_export_log.txt` 第 19 行印 `taken_at_utc   : 2026-11-22T23:31:36Z`——那一刻 UTC 还是周日 23:31，本机钟面（+1300）已是周一 12:31，那一趟没出 weekly。盘上现存两枚 `-weekly` 各自落在本地日历日的周日（11-22、11-29，`calendar.day_name` 独立核算），它们的 `taken_at_utc` 分别是 `2026-11-21T22:49:27Z`／`2026-11-28T22:56:26Z`，按 UTC 那把尺反而两枚都是周六。这一格原来只写「星期日」没写尺，歧义就出在这里：拿 UTC 量，11-22 与 11-29 都不该出 weekly、11-23 那趟反倒该出；盘上做的和脚本 `今天:` 那一行走的都是本地日历日这一把。
- **星期日那一份怎么变成 `-weekly`**（裁决 A，11-22 拍死的形状，一字不改；11-23 起这一格有原文可照，就是下面七条；11-30 起第 2 条多一格死规定：改名同拍重写 sidecar 两栏——改名之后本机与 NAS 仍同名、不留同日普通日份这些形状一条没动）：
  1. 第 1、2 步（导出、恢复演练）照常跑在普通名字 `xiaoman-asuna-backup-<日期>T<时分>.jsonl` 上：靶子、两把 sha、readout 都在改名之前拿全。**收紧（12-01 定）：凡读普通日份名的动作——导出、drill 连同它自己那份 `drill_readout-*`——必须全部跑完才做改名；drill 一律不许在改名之后跑。** 改名仍夹在第 2、3 步之间，那是下面第 4 条已有的规定，这里不另立一条。凭据（12-01 现读）：11-22 那趟 drill 跑在改名**之后**——盘上 `drill_readout-xiaoman-asuna-backup-2026-11-22T1149-weekly.txt` 名字带 `-weekly`，正文第 6 行也印 `snapshot path : xiaoman-asuna-backup-2026-11-22T1149-weekly.jsonl`；`backup_drill.py` 的 readout 文件名与那行 `snapshot path` 同源（都取 `os.path.basename(SNAP)`，现读该脚本第 51 与第 90 行），所以正文带 weekly＝那一发真拿 weekly 路径当 `--snapshot` 跑的。11-29 那趟跑在改名**之前**——`_bk1129_drill_log.txt` 第 7 行印 `snapshot path : xiaoman-asuna-backup-2026-11-29T1156.jsonl`（普通名），第 44 行 readout 落在 `drill_readout-xiaoman-asuna-backup-2026-11-29T1156.txt`（生成时不带 weekly）。两趟形状不一致，11-22 那趟不合本条。
  2. 第 3 步**之前**改名，本机侧只有两枚要跟：`X.jsonl` → `X-weekly.jsonl`，`X.jsonl.export-summary.json` → `X-weekly.jsonl.export-summary.json`。**死规定（11-30 定）：改名＝同拍重写 sidecar 里 `"file"`／`"path"` 两栏**——`"file"` 写改名后的文件名，`"path"` 写改名后快照的绝对路径，两者与改名后的实际文件名**逐字一致**；写完读回那份 sidecar 核一遍（下面那发命令自己打印核对结果）。只动文件名、不动这两栏的改名**不算做完**——读回那份 sidecar 时它指着谁，下次的我就以为谁是正本。能照抄的形状（Windows 原生沙箱没有 shell 变量展开，走 `-c`；11-23 在 scratch 目录实测 exit 0，改出来的两个名字和 11-22 现场那两枚一字一样；11-30 这趟把 sidecar 两栏的读写与读回核对并进同一发，只用 `os` 与 `json`，哪一枚解释器都跑得动，第一节那条只针对 `backup_*.py` 的 import）：

     ```sh
     python3 -c "import os,json;d=r'<工作目录>';a='xiaoman-asuna-backup-<日期>T<时分>';j=a+'-weekly.jsonl';s=j+'.export-summary.json';[os.rename(os.path.join(d,x),os.path.join(d,y)) for x,y in ((a+'.jsonl',j),(a+'.jsonl.export-summary.json',s))];p=os.path.join(d,s);u=json.load(open(p,encoding='utf-8'));u['file']=j;u['path']=os.path.join(d,j);f=open(p,'w',encoding='utf-8');json.dump(u,f,ensure_ascii=False,indent=1);f.close();v=json.load(open(p,encoding='utf-8'));print('改名后:',j,'| file 一致:',v['file']==j,'| path 一致:',v['path']==os.path.join(d,j),'| 旧普通日份已不在:',not os.path.exists(os.path.join(d,a+'.jsonl')))"
     ```

     **验收（12-01 定，补死规定那一格缺的下一半）：两栏重写之后必须当场把那份 sidecar 的字节读回来，证明 `"file"`／`"path"` 两栏都是改名后的名字，并把读回的字节抄进下面那枚 rename log。** 命令末尾那句打印（`改名后: … | file 一致: … | path 一致: …`）只是自证的一半，日志里再没有那两栏的字节，这一趟过后就查不到「当时到底读回过什么」。凭据：现存两枚 `-weekly` 的 sidecar 两栏都还指着改名前的名字——`xiaoman-asuna-backup-2026-11-22T1149-weekly.jsonl.export-summary.json`（1,123 字节）`"file"`＝`xiaoman-asuna-backup-2026-11-22T1149.jsonl`、`xiaoman-asuna-backup-2026-11-29T1156-weekly.jsonl.export-summary.json`（1,125 字节）`"file"`＝`xiaoman-asuna-backup-2026-11-29T1156.jsonl`，两枚 `"path"` 同指普通名（12-01 现读这两枚 JSON）。这两枚都是死规定（11-30 升）之前的旧账，按第 7 条不回改；死规定之后还没跑过周日——11-30 是 Monday，下一个周日是 12-06，**12-06 是这一格的第一趟实例**，那一拍之前这一格只有规矩没有实例。

     **改名那一发的 stdout 必须落成一枚日志（12-01 定）**：命名跟着当日既有前缀走，例 `_bkMMDD_rename_log.txt`（与同趟 `_bkMMDD_export_log.txt`／`_bkMMDD_push_log.txt` 一家），内容＝改名命令自己的输出重定向落盘（`>` 到那枚文件，别只留在回合里），至少含：改名前后两个文件名＋两侧 size／sha、上面读回的 sidecar 两栏字节、readout 改名前后的名字。凭据：11-22 与 11-29 两趟都没有这一枚——12-01 现读工作目录：`_bk1122*` 0 枚，`_bk1129*` 前缀 9 枚（export／drill／push／push_verify／retain_dry／retain_do／final_check／findhost／nas_ls）里没有 rename 那一枚，整个目录 glob `*rename*` 0 命中。所以「改名到底做了什么」到今天只能靠盘上名字差反推。

     **readout 的名字跟着改、正文一个字不改（12-01 定）**：改名时 `drill_readout-*.txt` 的名字一起改（一趟产物同名一家），但它正文里那行 `snapshot path` 记的是「当时读的是哪个文件」，是历史事实不是索引，不许回填成 weekly。这一格与 sidecar 那一族正相反，别混：`.export-summary.json` 的 `"file"`／`"path"` 是索引，必须同拍改（上面死规定）；readout 正文不是索引，不许动。rename log 里写明「readout 改名前后名＋正文保持生成时名字」。凭据：盘上 `drill_readout-xiaoman-asuna-backup-2026-11-29T1156-weekly.txt` 名字带 weekly、正文第 6 行是普通名 `xiaoman-asuna-backup-2026-11-29T1156.jsonl`，而 `_bk1129_drill_log.txt` 第 44 行显示它生成时叫普通名——它是生成之后被改的名、正文没动（是谁改的属推断：那一趟没有改名那一发的日志，正是上面 rename log 要补的形状）。

  3. 本机侧没有 `.sha256` 要跟着改名（见第三节那格），别去找它；`.sha256` 那一枚是第 3 步在 NAS 上生成的，本来就带 weekly 名字。
  4. 第 3 步用改完的名字推：`--snapshot <工作目录>\X-weekly.jsonl` → NAS 上得到同名的 `X-weekly.jsonl` 和 sidecar `X-weekly.jsonl.sha256`，本机与 NAS 同名。sidecar 文本形状是「sha＋两个空格＋文件名＋换行」：11-23 现读当天那枚 109 字节（普通日份名字长 42），weekly 名字长 49 → 116 字节，NAS 上 11-22 那枚正是 116 —— 这一条是拿长度对出来的推断，不是当场读到的 sidecar 正文。
  5. **不留同日普通日份**：改完名之后，本机与 NAS 上当天就只有 weekly 这一枚，不再另存普通日份。
  6. **保留段当天一份都不删**：weekly 的名字不进删除候选、也不计日份；`drop` 取的是名字升序最前面（最旧）的几枚，当天那份排最后，正常情况下选不中。带 `--do` 之前照旧先看拟删清单里有没有今天的日期。
  7. 历史账（11-30 起这一格不再是「已知的走样」，那条已经升级成上面第 2 条的死规定）：旧做法留下的 sidecar 仍照实存在，**不回改**（拿今天的手去改昨天的证据）——11-22 那枚现读：文件名带 `-weekly`，里面写 `...2026-11-22T1149.jsonl`；11-29 那枚（盘上 `...T1156-weekly.jsonl.export-summary.json`，1,125 字节）里面 `"file"`＝`xiaoman-asuna-backup-2026-11-29T1156.jsonl`、`"path"` 也指改名前那一枚。报告里点一句「这一枚是死规定之前的改名」就行。死规定之后再看到两栏带改名前名字的，那是那一趟改名没做完，照字面报，不许再当「已知走样」放行。
- 这一格还是靠腿，没进脚本：`backup_retain.py` 每趟照旧印一行「（-weekly 改名不在本脚本里）」，上面七条要执行腿照着做；真要它进脚本得动代码，本趟没动。
- **NAS 上的 `probe-<日期>.txt` 不清。** 脚本每跑一次留一枚，11-18 我数到 3 枚，没有人清、也没有规矩要清；要清由我手动，只动 `xiaoman-backups` 里 `probe-` 开头的那几枚。
