import re
draft = open('anchors_2026-12-24.md', encoding='utf-8').read()
rep = open('daily-review_2026-12-24.md', encoding='utf-8').read()

m = re.search(r'## 分表[^\n]*\n(.*?)(?=\n---|\n## )', draft, re.S)
assert m, 'draft 分表 not found'
draft_body = m.group(1).strip()
rows = re.findall(r'^\|\s*群\s*g[0-9a-f]{6}', draft_body, re.M)
print('底稿分表群行数:', len(rows))

i = rep.find('\n## 分表（')
j = rep.find('\n## 主动开话题读数表')
assert i > -1 and j > i, (i, j)
appendix = '''
附注（不改底稿行，两把账并排）：

- **XP g41690f＝罚期**（底稿行写「歇着」是机械值）：XP 自肃 12-24 08:12 判～12-25 08:00（XP 簿 rev 263c88424a86 字面「本群自肃起 12-24 08:2x 至 12-25 08:00，只看不说」＋work_log seq 2807 created 12-24 08:12，均 12-25 现读）——该群 0 出站按罚期读，不计闲场交行。
- **主动发起手判终数**（底稿列＝机械候选，不换算）：g68847c 2→1（75764 挂进行为中的重名话题 75757–75763，从严判回复；75853 场冷自开成立）；g497c2d 1→0（51333 续 30 分钟内活跃话题 51326–51332，判回复）；ge852aa 1→1（27510 场冷探针成立）。合计机械 4→手判 2；手判发起被接 0/2（机）。
- **家里线（非群，底稿不计群）**：seq 夹 18525–18562 内出站 6 行→并句 5 句（18533 为贴纸段并入 18532；18526 归属存疑见未决 1）。底稿 6 行与手读 5 句并排，不合并、不悄悄改。
- g9a8e3b＝小满家群，整群剔出范围（底稿照列，其行照抄）。
'''
newsec = '\n## 分表（按群一行，底稿机械值照抄）\n\n' + draft_body + '\n' + appendix
rep = rep[:i] + newsec + rep[j:]

rep = rep.replace('相邻 occurred_at 行推的标〔推断〕）逐句', '相邻 occurred_at 行推的标〔推断〕）逐行看')
open('daily-review_2026-12-24.md', 'w', encoding='utf-8').write(rep)
print('patched, bytes:', len(rep.encode('utf-8')))
