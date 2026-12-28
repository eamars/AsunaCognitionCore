/** The Web page's Asuna parts in DSH's browser client: the memory tab, the settings card, the two brains' thread,
 * her tool rows, conversation marks and turn titles. React and controls come from the Host bundle.
 *
 * Every word this UI shows comes from the `asuna` locale namespace (zh, en) and follows DSH's
 * language setting; only her own content (what she says and thinks, her documents, her persona's
 * names and words) is shown in the persona's language (ADR-011 §2.8). */
window.__ModuleLoader__.load({ id: '@asuna/cognition-core', factory: require => {
  const React = require('react');
  const primitives = require('@deepseek-ai/dsh-client-ui-primitives');
  const { Button, Input, Menu, Pill, IconChevronDownOutlineRegular, DisclosureRow, MarkdownText, SettingsForm,
    SettingsFormModel, SettingsValueField, SettingsSecretField } = primitives;
  const h = React.createElement;
  const NS = 'asuna';

  // ── words ───────────────────────────────────────────────────────────
  const DICTIONARY = {
    zh: {
      'date.locale': 'zh-CN',
      'brain.character': '角色脑', 'brain.executor': '行动脑', 'brain.executorHigh': '行动脑·高档', 'brain.appraiser': '情绪评估',
      'trigger.message': '收到消息', 'trigger.task_result': '行动脑交回了结果', 'trigger.question': '行动脑在问她',
      'collab.tier.low': '低档', 'collab.tier.high': '高档', 'collab.tier.fell': '选{chosen}，跑{ran}：{why}',
      'collab.tier.why.refused': '高档没接这件', 'collab.tier.why.down': '高档连不上、超时或服务器出错',
      'collab.tier.why.busy': '高档被限流', 'collab.tier.why.owner': '高档的钥匙、凭据或额度出了问题',
      'collab.tier.midRun': '；做到一半落下来的',
      'trigger.internal': '她的内部时间', 'trigger.visit': '她自己来看看', 'trigger.note': '她自己留的便条', 'trigger.schedule': '到了安排的时间', 'trigger.brief': '她的交代',
      'trigger.follow-up': '她的补充',
      'collab.header': '{character} ⇄ {action}', 'collab.untitled': '一件事',
      'collab.state.queued': '排队中', 'collab.state.running': '进行中', 'collab.state.waiting': '等她回答',
      'collab.state.done': '已完成', 'collab.state.failed': '没做成', 'collab.state.stopped': '已叫停',
      'collab.state.paused': '已暂停', 'collab.paused': '宿主重启时暂停了；要接着做，在本机私聊里请她继续。',
      'collab.outcome.done': '做完了', 'collab.outcome.failed': '没做成',
      'collab.handback.handing': '{outcome} · 正在交给她', 'collab.handback.taken': '{outcome} · 她看过了',
      'collab.handback.missed': '{outcome} · 没交到她手上',
      'collab.missed.report': '报告在上面，但交回给她时程序出错（{error}）。',
      'collab.missed.turn': '报告交回了，但她读它的那一轮没走完（{error}）。',
      'collab.missed.restart': '报告在上面，宿主重启前没来得及交给她。', 'collab.missed.retry': '程序会再交给她。',
      'collab.missed.final': '全文和短版都没交成，已经告诉开发者；报告还存着。', 'collab.handback.handingShort': '{outcome} · 正在补交短版',
      'workspace.local': '本机', 'session.group': '群聊', 'session.dm': '私聊',
      'collab.state.continued': '下面接着', 'collab.working': '正在做 {duration}', 'collab.watch': '展开看实时过程',
      'collab.stopped': '已叫停：{reason}', 'collab.open': '在侧栏打开完整过程',
      'collab.work': '工作了 {duration}', 'collab.call': '{n} 次工具调用', 'collab.calls': '{n} 次工具调用', 'collab.loading': '读取行动脑记录…',
      'collab.more': '展开全文', 'collab.less': '收起', 'collab.progress': '进展',
      'duration.seconds': '{n} 秒', 'duration.minutes': '{n} 分钟', 'duration.hours': '{h} 小时 {m} 分钟',
      'tool.think': '心里话', 'tool.speak': '说话', 'tool.end_turn': '结束回合', 'tool.ask': '问主人', 'tool.await_answer': '等回话', 'tool.credential': '保险箱',
      'tool.errand': '差事', 'tool.find_member': '找群友', 'tool.group_focus': '群里的心思', 'tool.note': '便条', 'tool.peer_line': '旧居的线',
      'tool.private_words': '私密名单', 'tool.restart': '重启',
      'tool.sticker': '表情包架子', 'tool.watch': '盯人',
      'speak.sticker': '［表情包：{name}］', 'speak.picture': '［图片］', 'speak.file': '［文件］', 'speak.poke': '［戳了 {who}］', 'speak.react': '［给 {line} 点了「{face}」］',
      'speak.recall': '［撤回 {line}：{why}］', 'speak.other': '［{kind}］', 'tool.recall': '回想', 'tool.delegate': '交给行动脑', 'tool.message_action': '给行动脑补话',
      'tool.stop_action': '叫停', 'tool.answer_action': '回答行动脑', 'tool.task': '行动脑的事', 'tool.ideas': '想法本', 'tool.stay_silent': '不说话',
      'tool.attach_image': '配图', 'tool.received_file': '读文件', 'tool.write_document': '写文档', 'tool.update_self': '更新自我',
      'tool.understand_person': '理解这个人', 'tool.set_policy': '调参数',
      'tool.feel': '心情', 'tool.plan': '安排', 'tool.group_action': '群管理', 'tool.promote_memory': '沉淀记忆',
      'tool.visit': '出门', 'tool.note_idea': '记想法', 'tool.read_ideas': '读想法本', 'tool.read_report': '翻读报告', 'tool.review_idea': '处理想法', 'tool.ask_character': '问她', 'tool.report_progress': '报进展',
      'tool.refused': '被退回', 'tool.preparing': '正在写…', 'repair.title': '草稿退回重写',
      'input.checking': '正在确认会话输入权限…', 'input.internal': '这是内部工作会话，请回到本地私聊。',
      'input.schedules': '这是定时提醒的投递会话，只用来送达她的计划和闹钟，在这里写的话她收不到；跟她说话请回到本地私聊。',
      'input.readOnly': '{platform} 会话仅供查看，请在 {platform} 中回复。', 'input.readOnlyLocal': '这个会话仅供查看。',
      'markdown.copy': '复制', 'markdown.copied': '已复制', 'markdown.footnotes': '来源',
      'memory.tab': '记忆', 'memory.guide': '当前角色、场景与授权来源', 'memory.aria': 'Asuna 记忆',
      'memory.category': '记忆类型', 'memory.search': '搜索记忆', 'memory.searchPlaceholder': '搜索当前类型的全部记录',
      'memory.refresh': '刷新记忆',
      'memory.notBound': '当前会话尚无 Asuna 场景绑定。完成角色交互后可查看。', 'memory.loading': '读取当前场景…',
      'memory.detailLoading': '读取详情…', 'memory.compiled': '整理于 {time}',
      'memory.sourcesTruncated': '以下显示前 12 条来源。', 'memory.noMatch': '未找到匹配的记录。', 'memory.then': '然后',
      'memory.empty': '当前范围暂无记录。', 'memory.previous': '上一页', 'memory.next': '下一页',
      'memory.corrected': '这条记录之后出现了更正；请结合后续原话查看。', 'memory.separator': '、',
      'memory.kind.documents': '文档', 'memory.kind.affect': '情感',
      'memory.group.everywhere': '所有对话共用', 'memory.group.here': '这个对话', 'memory.readable': '本对话可读：{titles}',
      'memory.from': '来自：{title}', 'memory.heading': '### {text}', 'memory.kind.people': '她认识的人',
      'memory.kind.here_people': '这里的人', 'memory.kind.group_notes': '这个群的笔记', 'memory.category.group_notes': '群笔记',
      'memory.kind.ideas': '改进想法', 'memory.category.idea': '改进想法',
      'memory.idea.state.open': '待处理', 'memory.idea.state.adopted': '已采纳', 'memory.idea.state.deferred': '暂缓',
      'memory.idea.state.dropped': '已放弃', 'memory.idea.why': '为什么：{text}', 'memory.idea.from.character': '她自己记下的 · {where}',
      'memory.idea.from.action': '行动脑做事时记下的 · {where}', 'memory.idea.decision.adopt': '采纳：{why}',
      'memory.idea.decision.defer': '暂缓：{why}', 'memory.idea.decision.drop': '放弃：{why}',
      'memory.status.idea.open': '待处理', 'memory.status.idea.adopted': '已采纳', 'memory.status.idea.deferred': '暂缓',
      'memory.status.idea.dropped': '已放弃',
      'memory.kind.self': '自我', 'memory.kind.summary': '交流摘要',
      'memory.kind.interpretation': '当时的理解', 'memory.kind.source': '原始消息',
      'memory.category.self': '自我', 'memory.category.relation': '对人的认识', 'memory.category.derived_summary': '交流摘要',
      'memory.category.character_interpretation': '当时的理解', 'memory.category.public_statement': '角色的发言',
      'memory.category.reported_speech': '他人的原话', 'memory.category.observed_fact': '事实记录',
      'memory.category.source': '原始消息', 'memory.category.document': '文档', 'memory.category.affect': '情感',
      'memory.category.affect_event': '情感', 'memory.category.persona_job_report': '作业报告', 'memory.category.other': '记忆',
      'memory.status.empty': '还没有写过', 'memory.status.recorded': '已记录',
      'memory.hint.self': '她只在每天一次的内部自省时间里决定要不要写下或改写。',
      'memory.hint.relation': '她在对话中觉得对这个人的理解有了变化时才会写下。',
      'memory.title.character_core': '核心自我', 'memory.title.current_self': '当前自我', 'memory.title.person': '关系与偏好 · 哪儿都成立',
      'memory.title.mood': '此刻的心情', 'memory.title.moved': '{feeling}',
      'memory.title.job': '作业报告', 'memory.title.said': '原话 · {speaker}', 'memory.title.blank': '无正文的记忆',
      'memory.title.document': '{kind}', 'memory.title.documentNamed': '{kind} · {name}',
      'memory.doc.persona': '人格设定', 'memory.doc.voice': '说话方式', 'memory.doc.ledger': '承诺与挂账',
      'memory.doc.working': '工作笔记', 'memory.doc.other': '文档', 'memory.doc.self': '自我', 'memory.doc.core': '核心自我',
      'memory.doc.journal': '工作记录', 'memory.doc.groupNotes': '群笔记 · {name}',
      'memory.doc.sections': '{label} {n} 节', 'memory.doc.overBudget': '有地方超出随身上限',
      'memory.visibility.public': '公开', 'memory.visibility.owner_private': '仅主人可见',
      'memory.inject.always': '每轮都用', 'memory.inject.on_demand': '相关时才用', 'memory.inject.never': '不放进对话',
      'memory.mood.calm': '平静', 'memory.mood.line': '{label}{open}', 'memory.mood.open': ' · {n} 件事还挂着',
      'memory.mood.head': '**{label}**',
      'memory.mood.policy': '此刻的倾向：{text}', 'memory.mood.tendencies': '主要的情绪带来：{text}', 'memory.mood.from': '来自：',
      'memory.mood.contribution': '- {feeling} · {ago}{held}：{why}', 'memory.mood.held': '（还挂着，不会淡去）',
      'memory.mood.fade': '每次心情变化会随时间淡去（各种情绪淡得快慢不同）；还挂着的事要等了结后才开始淡。',
      'memory.event.line': '{why}{held}', 'memory.event.held': ' · 还挂着',
      'memory.event.kind': '种类：{feeling}', 'memory.event.cost': '代价：{text}',
      'memory.event.open': '这是一件还挂着的事：了结之前不会淡去。', 'memory.event.noReason': '（未写原因）',
      'memory.amendment.close': '已了结：{why}', 'memory.amendment.void': '作废（前提不成立）：{why}', 'memory.amendment.fix_ts': '更正时间：{why}',
      'memory.amendment.fix_kind': '更正种类：{why}', 'memory.doc.meta': '*{visibility} · {inject}{date}*',
      'memory.report.status': '状态：{status} · 作业 {job} · {run}',
      'memory.ago.now': '刚才', 'memory.ago.minutes': '{n} 分钟前', 'memory.ago.hours': '{n} 小时前', 'memory.ago.days': '{n} 天前',
      'memory.scene.shared': '所有对话共用', 'memory.scene.local': '本地聊天', 'memory.scene.group': '群聊 · {name}',
      'memory.scene.dm': '私聊 · {name}',
      'memory.usage.none': '', 'memory.usage.used': '最近一轮（{time}）用到了',
      'memory.usage.older': '最近一轮（{time}）用的是旧版', 'memory.usage.formed': '最近一轮里想的',
      'memory.usage.input': '最近一轮（{time}）收到的就是它', 'memory.usage.unused': '最近一轮（{time}）没用到',
      'memory.readback': '——回读（{path} 第 {from}–{to} 行，导入时快照）——',
      'settings.loading': '读取设置…', 'settings.unavailable': '配置暂不可用。', 'settings.aria': 'Asuna 设置',
      'settings.persona': '当前角色', 'settings.channelAdmission': '外部渠道接入策略', 'settings.python': 'Python',
     
      'settings.route': '{brain} · {field}', 'settings.route.provider': '模型服务', 'settings.route.model': '模型',
      'settings.route.reasoningEffort': '推理强度', 'settings.route.maxTokens': '最大输出 token',
      'settings.route.idleMinutes': '闲置多久后重开上下文（分钟）',
      'settings.highNone': '不用（没有高档）', 'settings.appraiserNone': '不用（不开情绪评估）',
      'settings.appraiserHint': '空着就不开情绪评估。选了模型，一个不带工具、从不说话的会话会给她的情绪提出事件，记不记由她定。',
      'settings.route.summaryEffort': '后台摘要的推理强度',
      'settings.highHint': '空着就没有高档：她派活时不出现档位。选了模型，她才能把一件活交给高档；高档出错时这件落到行动脑接着做。'
        + '闲置分钟数也是高档线路出错后歇多久。',
      'settings.highResting': '高档在歇，最早 {at} 再试：{reason}',
      'settings.highWaiting': '高档用不了，要等你处理：{reason}（重新应用设置或重启后再试）',
      'settings.highReason.down': '连不上、超时或服务器出错', 'settings.highReason.busy': '被限流',
      'settings.highReason.owner': '钥匙、凭据或额度',
      'settings.route.attendEffort': '要不要接话时的推理强度', 'settings.route.groupEffort': '群聊里的推理强度',
      'settings.routeEffort': '同这个脑的推理强度',
      'settings.newSecrets': '新增或更新凭据（JSON）', 'settings.overridden': '已覆盖', 'settings.reset': '恢复默认',
      'settings.choose': '请选择', 'settings.unavailableValue': '{value}（当前不可用）',
      'settings.admission.automatic': '开放：私聊、群和群成员第一次来就接入', 'settings.admission.explicit': '封闭：只接入已配置的身份',
      'settings.providerDefault': '使用模型服务默认值', 'settings.routeHint': '选项来自 DSH 已配置的模型服务及其能力。',
      'settings.secretMapHint': '例如 {"ASUNA_CHANNELS_NEW_TOKEN":"值"}：存进凭据库，设置里只写引用。只更新列出的名称；留空不修改。', 'settings.secretHint': '留空保留现有凭据。',
      'settings.secretAdd': '可添加凭据引用', 'settings.secretSet': '已配置', 'settings.secretUnset': '未配置',
      'settings.jsonHint': 'JSON 配置；凭据使用 {"$secret":"名称"} 引用。', 'settings.pythonHint': '留空：首次启动时在数据目录里按包里的锁文件建好 Python 环境（需要 uv 或 Python 3.12+）。', 'settings.invalidNumber': '请输入正整数',
      'settings.invalidJson': '请输入有效的 JSON 值', 'settings.form.unavailable': '配置暂不可用', 'settings.form.readOnly': '当前配置只读',
      'settings.form.saveFailed': '保存失败，草稿已保留。', 'settings.form.save': '保存设置', 'settings.form.saving': '保存中…',
      'settings.status': '业务进程：{state} · Mongo：{database}', 'settings.disconnected': '未连接',
      'settings.restartWaiting': '{project} 的已发布改动（{time}）要重启宿主后才生效；在那之前这个项目不接新的发布。',
      'settings.readingStatus': '读取状态…',
      'settings.note': '配置由 DSH 保存；凭据只写不回显。模型与 API key 在 DSH 原生 provider 设置管理。会话中的模型选择优先于下方默认路由。',
      'settings.savedPending': '已保存，尚未应用。', 'settings.savedApplied': '已保存，与当前应用配置一致。',
      'settings.activated': '已应用到业务 worker 与后续模型请求。',
      'settings.selfSource': '自我来源：{source}', 'settings.waiting': '等待连接', 'settings.channelsFallback': '外部渠道',
      'settings.deployment.database': "数据库名", 'settings.deployment.allowed_databases': "允许的数据库",
      'settings.deployment.mongo_uri': "Mongo 连接",
      'settings.deployment.embedding': "向量模型",
      'settings.deployment.workflow_timeout_seconds': "阶段超时（秒）",
      'settings.deployment.sandbox': "沙箱", 'settings.deployment.character_git': "她提交用的 git 名字",
      'settings.deployment.persona_sources': "人格来源目录",
      'settings.deployment.chat': "本机对话", 'settings.deployment.self_development': "自我改进",
      'settings.deployment.timezone': "时区", 'settings.deployment.home_groups': "算家里的群", 'settings.deployment.persona_runtime': "人格运行参数",
      'settings.deployment.integration': "设备集成", 'settings.deployment.channels': "外部渠道",
      'settings.deployment.channel_port': "渠道端口", 'settings.deployment.context_links': "关联对话",
      'settings.deployment.canonical_persons': "同一个人的账号", 'settings.deployment.vision': "看图",
      'settings.deployment.search': "网页搜索", 'settings.deployment.active_groups': "常驻群（平常的数目）", 'settings.deployment.thoughts': "心里话从哪来（tool：她用 think 写；thinking：取模型自己的思考摘要）", 'settings.deployment.classifier': "安全检查（off：不检查；shadow：检查并记录，不拦；stop：有风险的拦下）",
      'settings.deployment.access': '访问权限',
      'settings.access.hint': '每一行是一样东西，每一列是一种来路。勾一格，它左边的也勾上；取消一格，它右边的也取消。保存后「应用已保存设置」或下次启动时生效。',
      'settings.access.resource': '能用什么', 'settings.access.home': '家里', 'settings.access.home_from_outside': '外面托、家里办',
      'settings.access.outside': '外面', 'settings.access.changed': '改过', 'settings.access.wider': '比默认宽',
      'settings.access.notAvailable': '这一格不能开', 'settings.access.cell': '{resource}：{origin}',
      'settings.access.row.own_files': '这个对话自己的文件（在这里收到的、做的、发到或带到这里的）：读、列出',
      'settings.access.row.all_files': '每个对话的文件，按 id，不查是哪个对话的、多久以前的，字节还在就行',
      'settings.access.row.list_files': '在她能看到的清单里列出别的对话的文件',
      'settings.access.row.disk': '电脑上她数据之外的文件（给 read_image 一个盘上的路径）',
      'settings.access.row.commands': 'sandbox_run（用你自己的系统账户，带你的 ssh 和 git 钥匙）',
      'settings.access.row.credentials': '命令可以带上的凭据',
      'settings.access.row.local_network': 'web_fetch 和命令连到你自己的网络（范围 any）',
      'settings.access.row.internet': 'web_fetch、web_search 上公网（范围 public）',
      'settings.access.row.integrations': '你的集成工具，按挣到的档位',
      'settings.access.row.development': '自我开发工具，在挣到的地方',
      'settings.access.row.drawing': 'generate_image、render_svg、她的私密名单',
      'settings.access.row.send_any': '把存着的任何文件或图发到她能说话的任何对话',
      'settings.access.row.send_to_asker': '把存着的任何文件或图发到托这件事的那个对话',
      'settings.access.row.send_own': '把这个对话自己的文件发到这里',
      'settings.access.level.home': '只在家里', 'settings.access.level.home_from_outside': '家里和外面托、家里办',
      'settings.access.level.everywhere': '所有地方', 'settings.access.level.none': '哪里都不行',
      'settings.accessWider': '访问权限有比默认宽的：{list}', 'settings.access.widerItem': '{resource}（{level}）',
      'settings.state.unconfigured': "未配置", 'settings.state.inert': "未启用", 'settings.state.starting': "启动中",
      'settings.state.ready': "就绪", 'settings.state.failed': "失败", 'settings.state.preparing': "准备中",
      'settings.state.restarting': "重启中", 'settings.step.uv': "用 uv 建 Python 环境",
      'settings.step.python': "用本机 Python 建环境", 'settings.step.ready': "Python 环境就绪",
      'settings.database.connected': "已连接", 'settings.database.unavailable': "不可用",
      'settings.selfSource.mongo': "Mongo 里已有的自我状态", 'settings.integration.RUNNING': "运行中",
      'settings.integration.STARTING': "启动中", 'settings.integration.STOPPED': "已停止",
      'settings.integration.EXITED': "已退出", 'settings.integration.DISABLED': "未启用", 'settings.sandbox.dsh': "DSH 沙箱",
      'settings.sandboxReason.off': "设置里关掉了", 'settings.sandboxReason.no_host': "宿主没有沙箱",
      'settings.channels': '{titles}：{state}', 'settings.channelOn': '本机入口已启动；适配器 {state}；平台连接未验证',
      'settings.channelOff': '未启用', 'settings.schedule': '定时：{state}', 'settings.sandbox': '沙箱：{state}', 'settings.sandboxNone': '无（{reason}）：跑代码、自开发与集成已关闭', 'settings.scheduleOn': '原生调度',
      'settings.roots': '本机路径表：{roots} 个根，这次启动后 {sessions} 个对话的请求改写了 {rewritten}／{requests} 次',
      'settings.rootsMissing': '本机路径表没有建好（{reason}）：她的对话都不发给模型，直到修好',
      'settings.pending': '已保存的配置尚未应用。', 'settings.applied': '保存配置与当前应用配置一致。',
      'settings.apply': '应用已保存设置', 'settings.refresh': '刷新状态',
      'persona.aria': '人格数据', 'persona.title': '人格数据 · {persona}',
      'persona.render': '随身身份估算（最大的一处） {estimate} / 上限 {limit}', 'persona.unlimited': '未设', 'persona.overBudget': '超出预算',
      'persona.sources': '源根：{list}', 'persona.source': '{id}（{state}，{path}）', 'persona.noSources': '未配置源根（本机配置 persona_sources）。',
      'persona.job': '作业 {id} · 源根 {sources}', 'persona.dryRun': '试运行', 'persona.run': '运行',
      'persona.runs': '最近运行：{list}', 'persona.runDry': '（试）', 'persona.export': '导出文档',
      'persona.exportUnset': '导出（未配置 export_dir）', 'persona.exported': '已导出 {n} 份文档。',
      'persona.jobResult': '作业 {job}{dry}：{status}{code}{reason} · 报告在「记忆 → 文档」中查看。',
      'persona.exitCode': ' · 退出码 {code}',
    },
    en: {
      'date.locale': 'en-US',
      'brain.character': 'Character brain', 'brain.executor': 'Action brain', 'brain.executorHigh': 'Action brain · high tier', 'brain.appraiser': 'Affect appraiser',
      'trigger.message': 'Message received', 'trigger.task_result': 'The action brain reported back',
      'collab.tier.low': 'Low tier', 'collab.tier.high': 'High tier', 'collab.tier.fell': 'Chose {chosen}, ran {ran}: {why}',
      'collab.tier.why.refused': 'the high tier refused this job', 'collab.tier.why.down': 'the high tier was unreachable, timed out or erred',
      'collab.tier.why.busy': 'the high tier was rate limited', 'collab.tier.why.owner': "the high tier's key, credential or quota failed",
      'collab.tier.midRun': '; it fell partway through',
      'trigger.question': 'The action brain asks her', 'trigger.internal': 'Her inner time', 'trigger.visit': 'Her own visit', 'trigger.note': 'A note from herself', 'trigger.schedule': 'A plan came due',
      'trigger.brief': 'Her brief', 'trigger.follow-up': 'Her follow-up',
      'collab.header': '{character} ⇄ {action}', 'collab.untitled': 'A task',
      'collab.state.queued': 'Queued', 'collab.state.running': 'In progress', 'collab.state.waiting': 'Waiting for her answer',
      'collab.state.done': 'Done', 'collab.state.failed': 'Not finished', 'collab.state.stopped': 'Stopped',
      'collab.state.paused': 'Paused', 'collab.paused': 'Paused when the Host restarted; ask her in the local chat to continue.',
      'collab.outcome.done': 'Done', 'collab.outcome.failed': 'Not finished',
      'collab.handback.handing': '{outcome} · Handing it to her', 'collab.handback.taken': '{outcome} · She has read it',
      'collab.handback.missed': '{outcome} · Never reached her',
      'collab.missed.report': 'The report is above, but handing it back to her failed ({error}). ',
      'collab.missed.turn': 'The report was handed back, but her turn reading it did not finish ({error}). ',
      'collab.missed.restart': 'The report is above; the Host restarted before it reached her. ',
      'collab.missed.retry': 'The program will hand it back again.',
      'collab.missed.final': 'Neither the full nor the short version reached her; the developer has been told. The report is still stored.',
      'collab.handback.handingShort': '{outcome} · Handing her a short version',
      'workspace.local': 'Local', 'session.group': 'Group chat', 'session.dm': 'Direct message',
      'collab.state.continued': 'Continued below', 'collab.working': 'Working {duration}', 'collab.watch': 'Expand to watch it live',
      'collab.stopped': 'Stopped: {reason}', 'collab.open': 'Open the full record in the sidebar',
      'collab.work': 'Worked {duration}', 'collab.call': '{n} tool call', 'collab.calls': '{n} tool calls', 'collab.loading': 'Loading the action brain’s record…',
      'collab.more': 'Show all', 'collab.less': 'Show less', 'collab.progress': 'Progress',
      'duration.seconds': '{n}s', 'duration.minutes': '{n} min', 'duration.hours': '{h} h {m} min',
      'tool.think': 'Thought', 'tool.speak': 'Speak', 'tool.end_turn': 'End turn', 'tool.ask': 'Ask the owner', 'tool.await_answer': 'Wait for an answer',
      'tool.credential': 'Vault', 'tool.errand': 'Errand', 'tool.find_member': 'Find a member', 'tool.group_focus': 'Group focus',
      'tool.note': 'Note', 'tool.peer_line': 'Peer line', 'tool.private_words': 'Private words',
      'tool.restart': 'Restart', 'tool.sticker': 'Sticker shelf', 'tool.watch': 'Watch someone',
      'speak.sticker': '[sticker: {name}]', 'speak.picture': '[picture]', 'speak.file': '[file]', 'speak.poke': '[poked {who}]', 'speak.react': '[reacted {face} to {line}]',
      'speak.recall': '[recalled {line}: {why}]', 'speak.other': '[{kind}]', 'tool.recall': 'Recall', 'tool.delegate': 'Hand to the action brain',
      'tool.message_action': 'Message the action brain', 'tool.stop_action': 'Stop a task', 'tool.answer_action': 'Answer the action brain', 'tool.task': 'A task', 'tool.ideas': 'Her ideas',
      'tool.stay_silent': 'Stay silent', 'tool.attach_image': 'Attach a picture', 'tool.received_file': 'Read a file', 'tool.write_document': 'Write document',
      'tool.update_self': 'Update self', 'tool.understand_person': 'Understand this person', 'tool.set_policy': 'Adjust a setting',
      'tool.feel': 'Feeling', 'tool.plan': 'Plan', 'tool.group_action': 'Group action',
      'tool.promote_memory': 'Keep a memory', 'tool.visit': 'Go and see a group', 'tool.note_idea': 'Note an idea', 'tool.read_ideas': 'Read her ideas', 'tool.read_report': 'Read on in a report', 'tool.review_idea': 'Review an idea', 'tool.ask_character': 'Ask her',
      'tool.report_progress': 'Report progress', 'tool.refused': 'Refused', 'tool.preparing': 'Writing…',
      'repair.title': 'Draft sent back',
      'input.checking': 'Checking who may write here…', 'input.internal': 'This is an internal work conversation; go back to the local chat.',
      'input.schedules': 'This conversation only delivers her plans and alarms; nothing written here reaches her. Talk to her in the local chat.',
      'input.readOnly': '{platform} conversations are read-only here; reply in {platform}.', 'input.readOnlyLocal': 'This conversation is read-only.',
      'markdown.copy': 'Copy', 'markdown.copied': 'Copied', 'markdown.footnotes': 'Sources',
      'memory.tab': 'Memory', 'memory.guide': 'The character, this scene and its authorized sources', 'memory.aria': 'Asuna memory',
      'memory.category': 'Kind of memory', 'memory.search': 'Search memory', 'memory.searchPlaceholder': 'Search every record of this kind',
      'memory.refresh': 'Refresh',
      'memory.notBound': 'This conversation has no Asuna scene yet. It appears after she has taken part.',
      'memory.loading': 'Loading this scene…', 'memory.detailLoading': 'Loading…',
      'memory.compiled': 'Compiled {time}', 'memory.sourcesTruncated': 'Showing the first 12 sources.', 'memory.then': 'Then',
      'memory.noMatch': 'No matching records.', 'memory.empty': 'Nothing here yet.', 'memory.previous': 'Previous', 'memory.next': 'Next',
      'memory.corrected': 'This record was corrected later; read it with the later messages.', 'memory.separator': ', ',
      'memory.kind.documents': 'Documents', 'memory.kind.affect': 'Feelings',
      'memory.group.everywhere': 'Every conversation', 'memory.group.here': 'This conversation', 'memory.readable': 'Readable here: {titles}',
      'memory.from': 'From: {title}', 'memory.heading': '### {text}', 'memory.kind.people': 'People she knows',
      'memory.kind.here_people': 'People here', 'memory.kind.group_notes': "This group's notes", 'memory.category.group_notes': 'Group notes',
      'memory.kind.ideas': 'Improvement ideas', 'memory.category.idea': 'Improvement idea',
      'memory.idea.state.open': 'Open', 'memory.idea.state.adopted': 'Adopted', 'memory.idea.state.deferred': 'Deferred',
      'memory.idea.state.dropped': 'Dropped', 'memory.idea.why': 'Why: {text}', 'memory.idea.from.character': 'Noted by her · {where}',
      'memory.idea.from.action': 'Noted by the action brain while working · {where}', 'memory.idea.decision.adopt': 'Adopted: {why}',
      'memory.idea.decision.defer': 'Deferred: {why}', 'memory.idea.decision.drop': 'Dropped: {why}',
      'memory.status.idea.open': 'Open', 'memory.status.idea.adopted': 'Adopted', 'memory.status.idea.deferred': 'Deferred',
      'memory.status.idea.dropped': 'Dropped',
      'memory.kind.self': 'Self', 'memory.kind.summary': 'Summaries',
      'memory.kind.interpretation': 'Her readings', 'memory.kind.source': 'Messages',
      'memory.category.self': 'Self', 'memory.category.relation': 'People', 'memory.category.derived_summary': 'Summary',
      'memory.category.character_interpretation': 'Her reading', 'memory.category.public_statement': 'What she said',
      'memory.category.reported_speech': 'What others said', 'memory.category.observed_fact': 'Recorded fact',
      'memory.category.source': 'Original message', 'memory.category.document': 'Document', 'memory.category.affect': 'Feelings',
      'memory.category.affect_event': 'Feelings', 'memory.category.persona_job_report': 'Job report', 'memory.category.other': 'Memory',
      'memory.status.empty': 'Not written yet', 'memory.status.recorded': 'Recorded',
      'memory.hint.self': 'She decides whether to write or rewrite this only in her daily time for reflection.',
      'memory.hint.relation': 'She writes this when, in a conversation, her understanding of the person changes.',
      'memory.title.character_core': 'Core self', 'memory.title.current_self': 'Current self', 'memory.title.person': 'Relationship and preferences · everywhere',
      'memory.title.mood': 'Her mood now', 'memory.title.moved': '{feeling}',
      'memory.title.job': 'Job report', 'memory.title.said': 'Said · {speaker}', 'memory.title.blank': 'A memory without text',
      'memory.title.document': '{kind}', 'memory.title.documentNamed': '{kind} · {name}',
      'memory.doc.persona': 'Persona', 'memory.doc.voice': 'Voice', 'memory.doc.ledger': 'Promises and open items',
      'memory.doc.working': 'Working notes', 'memory.doc.other': 'Document', 'memory.doc.self': 'Self', 'memory.doc.core': 'Core self',
      'memory.doc.journal': 'Work log', 'memory.doc.groupNotes': 'Group notes · {name}',
      'memory.doc.sections': '{label}: {n} sections', 'memory.doc.overBudget': 'a place is over its carried limit',
      'memory.visibility.public': 'Public', 'memory.visibility.owner_private': 'Owner only',
      'memory.inject.always': 'used every turn', 'memory.inject.on_demand': 'used when relevant', 'memory.inject.never': 'never in conversation',
      'memory.mood.calm': 'Calm', 'memory.mood.line': '{label}{open}', 'memory.mood.open': ' · {n} things still open',
      'memory.mood.head': '**{label}**',
      'memory.mood.policy': 'Leaning now: {text}', 'memory.mood.tendencies': 'Her main feelings bring: {text}', 'memory.mood.from': 'From:',
      'memory.mood.contribution': '- {feeling} · {ago}{held}: {why}', 'memory.mood.held': ' (still open, not fading)',
      'memory.mood.fade': 'Each mood change fades with time (some feelings faster than others); open things fade only once settled.',
      'memory.event.line': '{why}{held}', 'memory.event.held': ' · still open',
      'memory.event.kind': 'Kind: {feeling}', 'memory.event.cost': 'Cost: {text}',
      'memory.event.open': 'This is still open: it does not fade until settled.', 'memory.event.noReason': '(no reason written)',
      'memory.amendment.close': 'Settled: {why}', 'memory.amendment.void': 'Voided (its premise was wrong): {why}', 'memory.amendment.fix_ts': 'Time corrected: {why}',
      'memory.amendment.fix_kind': 'Kind corrected: {why}', 'memory.doc.meta': '*{visibility} · {inject}{date}*',
      'memory.report.status': 'Status: {status} · job {job} · {run}',
      'memory.ago.now': 'just now', 'memory.ago.minutes': '{n} min ago', 'memory.ago.hours': '{n} h ago', 'memory.ago.days': '{n} days ago',
      'memory.scene.shared': 'Shared by every conversation', 'memory.scene.local': 'Local chat', 'memory.scene.group': 'Group · {name}',
      'memory.scene.dm': 'Direct · {name}',
      'memory.usage.none': '', 'memory.usage.used': 'Used in the latest turn ({time})',
      'memory.usage.older': 'The latest turn ({time}) used an older version', 'memory.usage.formed': 'Thought in the latest turn',
      'memory.usage.input': 'What the latest turn ({time}) received', 'memory.usage.unused': 'Not used in the latest turn ({time})',
      'memory.readback': '— read back ({path}, lines {from}–{to}, snapshot taken at import) —',
      'settings.loading': 'Loading settings…', 'settings.unavailable': 'Settings are unavailable.', 'settings.aria': 'Asuna settings',
      'settings.persona': 'Character', 'settings.channelAdmission': 'Channel admission', 'settings.python': 'Python',
     
      'settings.route': '{brain} · {field}', 'settings.route.provider': 'Model service', 'settings.route.model': 'Model',
      'settings.route.reasoningEffort': 'Reasoning effort', 'settings.route.maxTokens': 'Max output tokens',
      'settings.route.idleMinutes': 'Fresh context after idle (minutes)',
      'settings.highNone': 'None (no high tier)', 'settings.appraiserNone': 'None (no affect appraiser)',
      'settings.appraiserHint': 'Empty means no affect appraiser. With a model chosen, a tool-free session that never speaks '
        + 'proposes affect events for her; she decides whether they are recorded.',
      'settings.route.summaryEffort': 'Reasoning effort of background summaries',
      'settings.highHint': 'Empty means no high tier: she is offered no tier when handing over work. With a model chosen she may '
        + 'send a job to the high tier; when it fails there, the job continues on the action brain. The idle minutes are also how '
        + 'long the high tier rests after its line failed.',
      'settings.highResting': 'High tier resting, retried at {at} at the earliest: {reason}',
      'settings.highWaiting': 'High tier unavailable until you see to it: {reason} (applying the settings or a restart tries again)',
      'settings.highReason.down': 'unreachable, timed out or a server error', 'settings.highReason.busy': 'rate limited',
      'settings.highReason.owner': 'key, credential or quota',
      'settings.route.attendEffort': 'Reasoning effort when deciding whether to reply', 'settings.route.groupEffort': 'Reasoning effort in groups',
      'settings.routeEffort': "Same as this brain's reasoning effort",
      'settings.newSecrets': 'Add or update credentials (JSON)', 'settings.overridden': 'Overridden', 'settings.reset': 'Reset to default',
      'settings.choose': 'Choose', 'settings.unavailableValue': '{value} (unavailable now)',
      'settings.admission.automatic': 'Open: admit direct chats, groups and members on their first line', 'settings.admission.explicit': 'Closed: admit configured identities only',
      'settings.providerDefault': 'Model service default', 'settings.routeHint': 'Choices come from the model services configured in DSH and what they offer.',
      'settings.secretMapHint': 'For example {"ASUNA_CHANNELS_NEW_TOKEN":"value"}: stored in the credential store; the settings keep only the reference. Only the listed names change; leave empty for no change.',
      'settings.secretHint': 'Leave empty to keep the current credential.',
      'settings.secretAdd': 'Credential references can be added', 'settings.secretSet': 'Configured', 'settings.secretUnset': 'Not configured',
      'settings.jsonHint': 'JSON; refer to credentials as {"$secret":"name"}.', 'settings.pythonHint': 'Leave empty to build a Python environment from the package lock in the data folder on first start (needs uv or Python 3.12+).', 'settings.invalidNumber': 'Enter a positive whole number',
      'settings.invalidJson': 'Enter a valid JSON value', 'settings.form.unavailable': 'Settings are unavailable', 'settings.form.readOnly': 'Settings are read-only',
      'settings.form.saveFailed': 'Saving failed; your draft is kept.', 'settings.form.save': 'Save settings', 'settings.form.saving': 'Saving…',
      'settings.status': 'Business process: {state} · Mongo: {database}', 'settings.disconnected': 'not connected',
      'settings.restartWaiting': 'A published change to {project} ({time}) takes effect after a Host restart; until then that project takes no new publication.',
      'settings.readingStatus': 'Reading status…',
      'settings.note': 'DSH stores these settings; credentials are write-only. Models and API keys are managed in DSH’s own provider settings. A model chosen in a conversation takes precedence over the routes below.',
      'settings.savedPending': 'Saved, not applied yet.', 'settings.savedApplied': 'Saved; matches what is running.',
      'settings.activated': 'Applied to the business worker and later model requests.',
      'settings.selfSource': 'Self from: {source}', 'settings.waiting': 'waiting for connection', 'settings.channelsFallback': 'Channels',
      'settings.deployment.database': "Database name", 'settings.deployment.allowed_databases': "Allowed databases",
      'settings.deployment.mongo_uri': "Mongo connection",
      'settings.deployment.embedding': "Embedding model",
      'settings.deployment.workflow_timeout_seconds': "Stage timeout (seconds)",
      'settings.deployment.sandbox': "Sandbox", 'settings.deployment.character_git': "Her git name on commits",
      'settings.deployment.persona_sources': "Persona source folders",
      'settings.deployment.chat': "Local chat", 'settings.deployment.self_development': "Self-improvement",
      'settings.deployment.timezone': "Time zone", 'settings.deployment.home_groups': "Groups trusted as home", 'settings.deployment.persona_runtime': "Persona runtime",
      'settings.deployment.integration': "Device integration", 'settings.deployment.channels': "Channels",
      'settings.deployment.channel_port': "Channel port",
      'settings.deployment.context_links': "Linked conversations",
      'settings.deployment.canonical_persons': "One person's accounts", 'settings.deployment.vision': "Vision",
      'settings.deployment.search': "Web search", 'settings.deployment.active_groups': "Active groups (the usual number)", 'settings.deployment.thoughts': "Where her thoughts come from (tool: she writes them with think; thinking: the model's own thinking summary)", 'settings.deployment.classifier': "Safety check (off: none; shadow: checked and recorded, nothing stopped; stop: a flagged crossing is held)",
      'settings.deployment.access': 'Access',
      'settings.access.hint': 'Each row is a resource, each column where the work comes from. Ticking a cell ticks the cells to its left; unticking one unticks the cells to its right. Saved changes apply with "Apply saved settings" or at the next start.',
      'settings.access.resource': 'Resource', 'settings.access.home': 'Home', 'settings.access.home_from_outside': 'Home from outside',
      'settings.access.outside': 'Outside', 'settings.access.changed': 'Changed', 'settings.access.wider': 'Wider',
      'settings.access.notAvailable': 'Not available', 'settings.access.cell': '{resource}: {origin}',
      'settings.access.row.own_files': "This conversation's own files (received, made, sent or carried here): read, list",
      'settings.access.row.all_files': "Every conversation's files by id, with no conversation or age check while the bytes exist",
      'settings.access.row.list_files': "Other conversations' files in the lists she is shown",
      'settings.access.row.disk': 'Files on the computer outside her data (a disk path to read_image)',
      'settings.access.row.commands': 'sandbox_run (your own user, with your ssh and git keys)',
      'settings.access.row.credentials': 'The credentials a command may carry',
      'settings.access.row.local_network': 'web_fetch and commands reaching your own network (scope any)',
      'settings.access.row.internet': 'web_fetch, web_search on the public internet (scope public)',
      'settings.access.row.integrations': 'Your integration tools, by the profile earned',
      'settings.access.row.development': 'Self-development tools, where earned',
      'settings.access.row.drawing': 'generate_image, render_svg, her private-words list',
      'settings.access.row.send_any': 'Send any stored file or picture to any conversation she may speak in',
      'settings.access.row.send_to_asker': 'Send any stored file or picture to the conversation the work is for',
      'settings.access.row.send_own': "Send this conversation's own files there",
      'settings.access.level.home': 'home only', 'settings.access.level.home_from_outside': 'home and home from outside',
      'settings.access.level.everywhere': 'everywhere', 'settings.access.level.none': 'nowhere',
      'settings.accessWider': 'Access set wider than its default: {list}', 'settings.access.widerItem': '{resource} ({level})',
      'settings.state.unconfigured': "not configured", 'settings.state.inert': "inactive",
      'settings.state.starting': "starting", 'settings.state.ready': "ready", 'settings.state.failed': "failed",
      'settings.state.preparing': "preparing", 'settings.state.restarting': "restarting",
      'settings.step.uv': "building the Python environment with uv",
      'settings.step.python': "building the Python environment with the local Python",
      'settings.step.ready': "Python environment ready", 'settings.database.connected': "connected",
      'settings.database.unavailable': "unavailable", 'settings.selfSource.mongo': "the self state already in Mongo",
      'settings.integration.RUNNING': "running", 'settings.integration.STARTING': "starting",
      'settings.integration.STOPPED': "stopped", 'settings.integration.EXITED': "exited",
      'settings.integration.DISABLED': "off", 'settings.sandbox.dsh': "DSH sandbox",
      'settings.sandboxReason.off': "turned off in the settings",
      'settings.sandboxReason.no_host': "the Host has no sandbox",
      'settings.channels': '{titles}: {state}', 'settings.channelOn': 'local entry running; adapter {state}; platform connection not verified',
      'settings.channelOff': 'off', 'settings.schedule': 'Schedules: {state}', 'settings.sandbox': 'Sandbox: {state}', 'settings.sandboxNone': 'none ({reason}): running code, self-development and integration are off', 'settings.scheduleOn': 'native scheduler',
      'settings.roots': 'Local root table: {roots} roots; since this start {rewritten} of {requests} requests rewritten in {sessions} conversations',
      'settings.rootsMissing': 'No local root table ({reason}): none of her conversations reaches the model until it is fixed',
      'settings.pending': 'Saved settings are not applied yet.', 'settings.applied': 'Saved settings match what is running.',
      'settings.apply': 'Apply saved settings', 'settings.refresh': 'Refresh status',
      'persona.aria': 'Persona data', 'persona.title': 'Persona data · {persona}',
      'persona.render': 'Identity carried, largest place {estimate} / limit {limit}', 'persona.unlimited': 'none', 'persona.overBudget': 'over budget',
      'persona.sources': 'Source roots: {list}', 'persona.source': '{id} ({state}, {path})', 'persona.noSources': 'No source roots (configure persona_sources locally).',
      'persona.job': 'Job {id} · sources {sources}', 'persona.dryRun': 'Dry run', 'persona.run': 'Run',
      'persona.runs': 'Recent runs: {list}', 'persona.runDry': ' (dry)', 'persona.export': 'Export documents',
      'persona.exportUnset': 'Export (export_dir not configured)', 'persona.exported': 'Exported {n} documents.',
      'persona.jobResult': 'Job {job}{dry}: {status}{code}{reason} · the report is under Memory → Documents.',
      'persona.exitCode': ' · exit code {code}',
    },
  };

  const stack = { display: 'flex', flexDirection: 'column', gap: 12, padding: 16, minWidth: 0,
    overflowWrap: 'anywhere', fontSize: 14, lineHeight: 1.6 };
  const small = { fontSize: 12, color: 'var(--dsw-alias-label-tertiary)' };
  const markdownLabels = t => ({ code: { copyLabel: t('markdown.copy'), copiedLabel: t('markdown.copied') }, footnotes: t('markdown.footnotes') });
  const formatDate = (t, value, compact = false) => {
    const date = new Date(value);
    return value && Number.isFinite(date.getTime()) ? date.toLocaleString(t('date.locale'), {
      ...(compact ? {} : { year: 'numeric' }), month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hour12: false,
    }) : '';
  };
  const duration = (t, ms) => {
    const seconds = Math.max(0, Math.round(ms / 1000));
    if (seconds < 60) return t('duration.seconds', { n: seconds });
    const minutes = Math.round(seconds / 60);
    return minutes < 60 ? t('duration.minutes', { n: minutes })
      : t('duration.hours', { h: Math.floor(minutes / 60), m: minutes % 60 });
  };
  const ago = (t, hours) => hours * 60 < 5 ? t('memory.ago.now') : hours < 1 ? t('memory.ago.minutes', { n: Math.round(hours * 60) })
    : hours < 48 ? t('memory.ago.hours', { n: Math.round(hours) }) : t('memory.ago.days', { n: Math.round(hours / 24) });
  // A platform person id (qq:<account>) reads as `QQ · <account>`; local ids read as themselves.
  const memoryAuthor = value => typeof value === 'string'
    ? value.replace(/^([a-z][a-z0-9_]{0,15}):/, (_, kind) => kind.toUpperCase() + ' · ') : '';
  // A server label: a locale key with its parameters, or content text shown as it is.
  // A list of parts is concatenated (the server puts its own paragraph breaks in).
  const say = (t, label) => !label ? '' : typeof label === 'string' ? label
    : Array.isArray(label) ? label.map(part => say(t, part)).join('')
    : t(label.key, Object.fromEntries(Object.entries(label.params ?? {}).map(([name, value]) =>
      [name, value && typeof value === 'object' ? say(t, value) : value])));

  // A program value (a state, a code) in the viewer's words; one this version has no words for is shown as it is.
  const EFFORTS = ['reasoningEffort', 'attendEffort', 'groupEffort', 'summaryEffort'];
  const DEPLOYMENT_KEYS = new Set(['database', 'allowed_databases', 'mongo_uri', 'embedding', 'workflow_timeout_seconds', 'chat', 'self_development', 'timezone', 'home_groups', 'persona_runtime', 'integration', 'channels', 'channel_port', 'context_links', 'canonical_persons', 'vision', 'search', 'active_groups', 'thoughts', 'classifier', 'sandbox', 'character_git', 'persona_sources', 'access']);
  const word = (t, prefix, value) => { const key = prefix + value, text = t(key); return text && text !== key ? text : String(value); };
  const deploymentLabel = key => DEPLOYMENT_KEYS.has(key) ? { key: 'settings.deployment.' + key } : key;

  // The access table (deployment.access): each row with its default level, as the worker's access.py has them
  // (RESOURCES; tests/test_access.py compares the two). Columns are the origins from home outwards; a level is how many
  // of them it allows. `integrations` and `development` take only home or none.
  const ACCESS_ROWS = [['own_files', 'everywhere'], ['all_files', 'home_from_outside'], ['list_files', 'home_from_outside'],
    ['disk', 'home'], ['commands', 'home'], ['credentials', 'home'], ['local_network', 'home'], ['internet', 'everywhere'],
    ['integrations', 'home'], ['development', 'home'], ['drawing', 'everywhere'], ['send_any', 'home'],
    ['send_to_asker', 'home_from_outside'], ['send_own', 'everywhere']];
  const ACCESS_HOME_OR_NONE = ['integrations', 'development'];
  const ACCESS_ORIGINS = ['home', 'home_from_outside', 'outside'];
  const ACCESS_LEVELS = ['none', 'home', 'home_from_outside', 'everywhere'];
  /** The setting's rows as written, or {} when it is not a table. */
  const accessValue = text => { try { const value = text ? JSON.parse(text) : {};
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}; } catch { return {}; } };
  /** A row's level in the setting, else its default. */
  const accessLevel = (value, resource) => ACCESS_LEVELS.includes(value[resource]) ? value[resource]
    : ACCESS_ROWS.find(([name]) => name === resource)[1];
  /** The setting after ticking (or unticking) one cell: ticking a cell ticks the cells to its left, unticking one
   * unticks the cells to its right, so a row is always one level. Only rows away from their default are kept; null
   * when none is. */
  function accessEdit(value, resource, column, ticked) {
    const level = ACCESS_LEVELS[ticked ? column + 1 : column];
    const next = { ...value };
    if (level === ACCESS_ROWS.find(([name]) => name === resource)[1]) delete next[resource]; else next[resource] = level;
    return Object.keys(next).length ? next : null;
  }

  // ── which brain ─────────────────────────────────────────────────────
  const stageLabel = (t, stage) => ['character', 'executor'].includes(stage?.lane) ? t('brain.' + stage.lane) : null;
  const brainClass = lane => ['character', 'executor'].includes(lane) ? 'asuna-brain-' + lane : undefined;

  function subscribeInputPolicies(ctx, rpc, t) {
    let controller, previous = '', owned = new Map();
    const unconfirmed = new Set();
    const clear = id => {
      if (ctx.conversation.blocks.storeFor(id).getSnapshot() === owned.get(id))
        ctx.conversation.blocks.set(id, undefined);
      owned.delete(id);
      unconfirmed.delete(id);
    };
    const reasonOf = policy => policy.key === 'internal' ? t('input.internal')
      : policy.key === 'schedules' ? t('input.schedules')
      : policy.platform ? t('input.readOnly', { platform: policy.platform }) : t('input.readOnlyLocal');
    const update = () => {
      const list = ctx.sessions.list.getSnapshot();
      const ids = Object.keys(list.byId).filter(id => list.byId[id]?.retainedBy.mainView > 0);
      const key = ids.join('\n');
      if (key === previous) return;
      previous = key; controller?.abort(); controller = new AbortController();
      const signal = controller.signal;
      for (const id of owned.keys()) if (!ids.includes(id)) clear(id);
      if (!ids.length) return;
      // Resolve policy before enabling the shipped composer on a cold selection.
      // Confirmed blocks survive request failure; temporary ones do not prevent
      // ordinary DSH or the independent recovery preset from being used.
      for (const id of ids) if (!owned.has(id) && !ctx.conversation.blocks.storeFor(id).getSnapshot()) {
        const block = { reason: t('input.checking') };
        owned.set(id, block); unconfirmed.add(id); ctx.conversation.blocks.set(id, block);
      }
      rpc('inputPolicies', { sessionIds: ids }, signal).then(policies => {
        if (signal.aborted) return;
        for (const id of ids) {
          const policy = policies[id];
          if (!policy) { if (owned.has(id)) clear(id); continue; }
          unconfirmed.delete(id);
          const block = { reason: reasonOf(policy) }; owned.set(id, block); ctx.conversation.blocks.set(id, block);
        }
      }).catch(() => {
        if (signal.aborted) return;
        for (const id of ids) if (unconfirmed.has(id)) clear(id);
        previous = '';
      });
    };
    const unsubscribe = ctx.sessions.list.subscribe(update); update();
    return () => { unsubscribe(); controller?.abort(); for (const id of owned.keys()) clear(id); };
  }
  // Pill's static branch forwards className, but not style. Scope just the
  // palette to these existing labels; native Pill still owns their geometry.
  const brainPalette = `
    body .asuna-brain-character { color: #7e22ce; background: color-mix(in srgb, #7e22ce 10%, var(--dsw-alias-bg-base)); }
    body .asuna-brain-executor { color: var(--dsw-static-blue-600); background: color-mix(in srgb, var(--dsw-static-blue-600) 10%, var(--dsw-alias-bg-base)); }
    body[data-ds-dark-theme] .asuna-brain-character { color: #c4b5fd; background: color-mix(in srgb, #c4b5fd 10%, var(--dsw-alias-bg-base)); }
    body[data-ds-dark-theme] .asuna-brain-executor { color: var(--dsw-static-blue-300); background: color-mix(in srgb, var(--dsw-static-blue-300) 10%, var(--dsw-alias-bg-base)); }
    body .asuna-collab { border: .5px solid var(--dsw-alias-border-l1); border-radius: var(--dsw-radius-lg, 12px);
      padding: 10px 12px; margin: 8px 0; display: flex; flex-direction: column; gap: 8px; min-width: 0; }
    body .asuna-collab-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13px;
      color: var(--dsw-alias-label-secondary); }
    body .asuna-collab-title { font-weight: 500; color: var(--dsw-alias-label-primary); min-width: 0; overflow-wrap: anywhere; }
    body .asuna-collab-bubble { border-left: 3px solid; border-radius: 4px; padding: 4px 10px; min-width: 0;
      background: color-mix(in srgb, currentColor 4%, transparent); }
    body .asuna-collab-character { border-color: #7e22ce; }
    body .asuna-collab-executor { border-color: var(--dsw-static-blue-600); }
    body[data-ds-dark-theme] .asuna-collab-character { border-color: #c4b5fd; }
    body[data-ds-dark-theme] .asuna-collab-executor { border-color: var(--dsw-static-blue-300); }
    body .asuna-collab-bubble .asuna-collab-text { color: var(--dsw-alias-label-primary); }
    body .asuna-collab-clipped { max-height: 9.6em; overflow: hidden; }
    body .asuna-collab-cut { -webkit-mask-image: linear-gradient(to bottom, #000 65%, transparent);
      mask-image: linear-gradient(to bottom, #000 65%, transparent); }
    body .asuna-collab-missed { color: var(--dsw-alias-status-danger, #c00);
      background: color-mix(in srgb, var(--dsw-alias-status-danger, #c00) 10%, var(--dsw-alias-bg-base)); }
    body .asuna-collab-missed-note { margin: 0; font-size: 12px; color: var(--dsw-alias-status-danger, #c00); }
    body .asuna-access-cell { width: 16px; height: 16px; margin: 0; accent-color: var(--dsw-alias-brand-primary);
      cursor: pointer; }
    body .asuna-access-cell:disabled { cursor: default; }
    body .asuna-access code { color: var(--dsw-alias-label-primary); }
    body .asuna-access-wider { color: var(--dsw-alias-state-warn-label);
      background: color-mix(in srgb, var(--dsw-alias-state-warn-label) 12%, var(--dsw-alias-bg-base)); }
  `;
  // Palette only: DSH's meter is the character-brain purple, the second instance of the same meter (the action session)
  // the action-brain blue. The ring is found by its place in the composer's dock and the readable end of its class,
  // never by the hash before it.
  const meterPalette = `
    [data-composer-dock] circle[class$="_fill"] { stroke: #7e22ce; }
    body[data-ds-dark-theme] [data-composer-dock] circle[class$="_fill"] { stroke: #c4b5fd; }
    .asuna-action-meter { display: contents; }
    [data-composer-dock] .asuna-action-meter circle[class$="_fill"] { stroke: var(--dsw-static-blue-600); }
    body[data-ds-dark-theme] [data-composer-dock] .asuna-action-meter circle[class$="_fill"] { stroke: var(--dsw-static-blue-300); }
  `;
  /** DSH's own ContextMeter, read from the meter it already renders next to this dock, with the locale seat and the
   * document portal DSH renders it with. DSH does not export it; when the lookup fails (another DSH revision) the
   * action meter is simply absent. The meter is a child of the dock (`[data-composer-dock]`); this anchor sits a few
   * layout-neutral wrappers below it (DSH's slot outlets, `display: contents`), so the lookup climbs to the dock. */
  function shippedContextMeter(anchor) {
    for (let parent = anchor?.parentElement, up = 0; parent && up < 6; parent = parent.parentElement, up++) {
      for (const element of parent.children) {
        if (element.contains(anchor)) continue;
        const key = Object.keys(element).find(name => name.startsWith('__reactFiber$'));
        for (let fiber = key && element[key], depth = 0; fiber && depth < 4; fiber = fiber.return, depth++)
          if (typeof fiber.type === 'function' && fiber.type.name === 'ContextMeter' && fiber.memoizedProps?.t
            && fiber.memoizedProps.Portal)
            return { Meter: fiber.type, t: fiber.memoizedProps.t, Portal: fiber.memoizedProps.Portal };
      }
      if (parent.hasAttribute?.('data-composer-dock')) break;
    }
    return null;
  }
  function stageIdentity(source) {
    if (typeof source?.phase !== 'string' || !source.phase) return null;
    // Older source notices have phase but no lane. Infer only documented
    // business phases, never a brain from the selected provider/model.
    const lane = source.lane ?? (['execution', 'execution-repair', 'EXECUTE'].includes(source.phase) ? 'executor'
      : source.phase === 'dialogue-summary' ? 'summary'
      : ['MONOLOGUE', 'DECIDE', 'REFLECT', 'SELF', 'CONSULT', 'SPEAK', 'TURN', 'REPAIR'].includes(source.phase) ? 'character' : undefined);
    return ['character', 'executor', 'summary'].includes(lane) ? { lane, phase: source.phase, operation: source.operation } : null;
  }
  function stageDefinitions() {
    const matchStep = event => ['asuna/stage', 'asuna/stage-result', 'assistant/live-chunk', 'assistant/message'].includes(event.type)
      && Number.isInteger(event.data.turn) && Number.isInteger(event.data.step);
    const stageState = (match, reader) => {
      const { event } = match;
      const prior = reader.previous('asuna-stage-source')?.state;
      return { stage: event.type.startsWith('asuna/') ? stageIdentity(event.data)
        : prior?.turn === event.data.turn ? prior.stage : null,
        turn: event.data.turn, step: event.data.step, anchor: event.seq,
        sourceSeq: prior?.turn === event.data.turn ? prior.seq : undefined };
    };
    // Words a reader sees, not only thinking or tool calls: a Turn that ends in a tool (her answer to the
    // action brain, a speak call) shows only its folded process, so the brain label waits for text.
    const hasText = event => event.type === 'assistant/message'
      ? (event.data.message?.content ?? []).some(block => block.type === 'text' && block.text?.trim())
      : event.type === 'assistant/live-chunk' && event.data.chunk?.type === 'text-delta' && !!event.data.chunk.text?.trim();
    const markerState = (match, reader) => {
      const state = stageState(match, reader);
      const responseSeen = match.event.type.startsWith('assistant/');
      return { ...state, responseSeen, textSeen: hasText(match.event),
        anchor: responseSeen ? state.sourceSeq ?? state.anchor - 0.2 : state.anchor, markerLocation: { kind: 'session' } };
    };
    return [{ kind: 'asuna-stage-source',
      match: event => event.type === 'user/message' && event.data.source?.kind === 'asuna'
        ? { id: String(event.seq), role: 'start' } : null,
      start: (_context, match) => ({ stage: stageIdentity(match.event.data.source),
        turn: match.location.turn?.turn, seq: match.event.seq }),
      update: context => context.state,
    }, { kind: 'asuna-stage',
      match: event => matchStep(event)
        ? { id: event.data.turn + ':' + event.data.step, role: 'start' } : null,
      start: (_context, match, reader) => stageState(match, reader),
      update: (context, match) => match.event.type === 'asuna/stage'
        ? { ...context.state, stage: stageIdentity(match.event.data) } : context.state,
      // No token buffer: subscribe to native events only for their placement.
      publication: match => match.event.type === 'assistant/live-chunk' ? 'animation-frame' : 'immediate',
      buildLocationData: (context, scope, previous) => {
        if (scope !== 'step' || !context.state?.stage) return null;
        if (previous?.value === context.state.stage) return previous;
        return { kind: 'step', turn: context.state.turn, step: context.state.step,
          key: 'asuna-stage', value: context.state.stage };
      },
    }, { kind: 'asuna-brain-marker', target: 'chat',
      match: event => matchStep(event) ? { id: String(event.data.turn), role: 'start' } : null,
      start: (_context, match, reader) => markerState(match, reader),
      update: (context, match) => {
        const state = context.state, stage = state.stage ?? stageIdentity(match.event.data);
        // The explicit notice precedes native input materialization. Place
        // identity immediately before the first response/process control,
        // after user input, rather than anchoring it to that early notice.
        const textSeen = state.textSeen || hasText(match.event);
        if (!state.responseSeen && match.event.type.startsWith('assistant/')) return { ...state,
          stage, textSeen, responseSeen: true, anchor: match.event.seq - 0.2 };
        return stage === state.stage && textSeen === state.textSeen ? state : { ...state, stage, textSeen };
      },
      publication: match => match.event.type === 'assistant/live-chunk' ? 'animation-frame' : 'immediate',
      buildViewNode: context => {
        // Keep one brain label with a native Turn's records, outside its
        // disclosure. Attribute every step separately, but never repeat the
        // label for tool followups. A cold partial Turn can use its first
        // loaded explicit notice without guessing unloaded attribution.
        const nativeStep = context.matches.some(match => match.location.kind === 'step');
        if (!['character', 'executor'].includes(context.state?.stage?.lane) || !nativeStep || !context.state.responseSeen
            || !context.state.textSeen) return null;
        const location = context.state.markerLocation;
        const previous = context.current.get('chat');
        if (previous?.data === context.state.stage && previous.location === location
            && previous.anchorSeq === context.state.anchor) return previous;
        return { key: context.key, kind: 'asuna-stage',
          id: context.id, target: 'chat', anchorSeq: context.state.anchor, location,
          visibility: 'visible', data: context.state.stage };
      },
    }, { kind: 'asuna-stage-finish',
      // How the Turn's last stage ended. DSH keeps a Turn's end at max-tokens once any step hit the
      // cap, even when the platform retried that stage in the same Turn and the retry finished.
      match: event => event.type === 'asuna/stage-result' && Number.isInteger(event.data.turn)
        ? { id: String(event.data.turn), role: 'start' } : null,
      start: (_context, match) => ({ turn: match.event.data.turn, finish: match.event.data.finish_reason }),
      update: (_context, match) => ({ turn: match.event.data.turn, finish: match.event.data.finish_reason }),
      buildLocationData: (context, scope, previous) => {
        if (scope !== 'turn' || !context.state) return null;
        if (previous?.value === context.state.finish) return previous;
        return { kind: 'turn', turn: context.state.turn, key: 'asuna-stage-finish', value: context.state.finish };
      },
    }];
  }

  /** The program's note that sends her final text back to be rewritten in the same Turn (ADR-011 §3.5).
   * DSH draws a mid-Turn message only when a person sent it, so without this row the rejected draft and
   * the rewrite read as two answers. It sits where the note was given, between the two. Like the brain
   * label it is placed in the session, not the Turn: DSH folds a Turn's unknown process rows into the next
   * reasoning group, which would hide it a level deeper; so it also shows above the answer when folded. */
  function repairDefinitions() {
    return [{ kind: 'asuna-repair', target: 'chat',
      match: event => event.type === 'user/message' && event.data.source?.kind === 'asuna' && event.data.source.phase === 'REPAIR'
        ? { id: String(event.seq), role: 'start' } : null,
      start: (_context, match) => ({ seq: match.event.seq,
        text: (match.event.data.content ?? []).filter(part => part.type === 'text').map(part => part.text).join('\n').trim() }),
      update: context => context.state,
      buildViewNode: context => !context.state ? null : ({ key: context.key, kind: 'asuna-repair', id: context.id,
        target: 'chat', anchorSeq: context.state.seq, location: { kind: 'session' }, visibility: 'visible',
        data: { text: context.state.text } }),
    }];
  }

  /** What she said through speak (ADR-129 D5(a)): a node of its own for each call whose result is not an error,
   * placed in the session at the call as the repair note is, so it shows whether DSH folds the Turn's process or not.
   * It carries the call as recorded and the operation of its step's stage (the `asuna-stage` context), by which the
   * page asks what the call sent. */
  const SPEAK_NAMES = ['speak', 'reply'];
  function speakDefinitions() {
    const isCall = event => event.type === 'tool/call' && SPEAK_NAMES.includes(event.data?.name);
    const isResult = event => event.type === 'tool/result' && typeof event.data?.message?.toolCallId === 'string';
    const resulted = (state, event) => isResult(event) && state && event.data.message.toolCallId === state.callId
      ? { ...state, done: true, ok: event.data.message.isError !== true } : state;
    // Every match is a start, as asuna-stage's are (a start on a started Context is an update): DSH refuses a start
    // after an update in one Context, and a call's first loaded event may be its result (its call on an older page).
    return [{ kind: 'asuna-speak', target: 'chat',
      // Keyed by Turn and call id: some providers number calls per request, so an id comes back in a later Turn.
      match: event => isCall(event) && typeof event.data.callId === 'string'
        ? { id: event.data.turn + ':' + event.data.callId, role: 'start' }
        : isResult(event) ? { id: event.data.turn + ':' + event.data.message.toolCallId, role: 'start' } : null,
      start: (_context, match, reader) => {
        const event = match.event;
        if (!isCall(event)) return resulted({ callId: event.data.message.toolCallId, called: false }, event);
        const stage = reader.previous('asuna-stage')?.state;
        const here = stage && stage.turn === event.data.turn && stage.step === event.data.step;
        return { seq: event.seq, callId: event.data.callId, args: parseArgs(event.data.arguments), called: true,
          operation: here ? stage.stage?.operation : undefined, done: false, ok: false };
      },
      update: (context, match) => isCall(match.event) ? context.state : resulted(context.state, match.event),
      buildViewNode: context => !context.state?.called || !context.state.done || !context.state.ok ? null : ({
        key: context.key, kind: 'asuna-speak', id: context.id, target: 'chat', anchorSeq: context.state.seq,
        location: { kind: 'session' }, visibility: 'visible', data: context.state }),
    }];
  }

  // ── the two brains' thread (ADR-011 §7.1) ───────────────────────────
  /** One node per block of a task thread (collab.js: an entry after the conversation moved on starts a new
   * block where it happens), from her session's `asuna/collab` entries, anchored at the block's first. */
  function collabDefinitions() {
    return [{ kind: 'asuna-collab', target: 'chat',
      match: event => event.type === 'asuna/collab' && event.data?.thread
        ? { id: String(event.data.block ?? event.data.thread), role: 'start' } : null,
      start: (_context, match) => ({ anchor: match.event.seq, entries: [match.event.data] }),
      update: (context, match) => context.state.entries.some(entry => entry.id === match.event.data.id) ? context.state
        : { ...context.state, entries: [...context.state.entries, match.event.data] },
      buildViewNode: context => !context.state ? null : ({ key: context.key, kind: 'asuna-collab', id: context.id,
        target: 'chat', anchorSeq: context.state.anchor, location: { kind: 'session' }, visibility: 'visible',
        data: context.state }),
    }];
  }
  /** What a block of a thread reads as: its title, its sessions, its state, how long it has run, and the
   * action brain's work still going on (`live`: the range after its last work row). */
  // The action brain's tiers as she names them (ADR-075), to the view's words.
  const TIERS = { '低': 'low', '高': 'high' };
  function threadOf(entries) {
    const open = entries.findLast(entry => entry.kind === 'open');
    const title = entries.find(entry => entry.title)?.title;
    const statuses = entries.filter(entry => entry.kind === 'status');
    const last = entries.at(-1);
    const asked = entries.findLast(entry => entry.kind === 'question');
    const answered = asked && entries.slice(entries.indexOf(asked)).some(entry => entry.kind === 'answer');
    let state = statuses.at(-1)?.state ?? (open ? 'running' : 'queued');
    if (asked && !answered && !['done', 'failed', 'stopped', 'paused'].includes(state)) state = 'waiting';
    // A continuation runs again after a finished or paused run.
    if (['done', 'failed', 'paused'].includes(state) && last && last !== statuses.at(-1) && ['message', 'open'].includes(last.kind)) state = 'queued';
    // The thread went on in a later block, below.
    if (entries.some(entry => entry.kind === 'continued')) state = 'continued';
    // A finished run's result on its way back to her: handing, taken (her turn on it finished) or missed. It may
    // stand in a block of its own (her conversation moved to a new session after the run), so it carries the outcome.
    const lastHandback = entries.findLast(entry => entry.kind === 'handback');
    const after = lastHandback ? entries.slice(entries.indexOf(lastHandback) + 1) : [];
    const handback = lastHandback && state !== 'continued' && entries.indexOf(lastHandback) > entries.indexOf(statuses.at(-1))
      && !after.some(entry => ['message', 'open'].includes(entry.kind)) ? lastHandback : null;
    const outcome = handback?.outcome ?? statuses.findLast(entry => ['done', 'failed'].includes(entry.state))?.state ?? 'done';
    if (handback && !['done', 'failed', 'paused'].includes(state)) state = outcome;
    const started = Date.parse(entries[0]?.at), ended = Date.parse(last?.at);
    const child = open?.child_session_id ?? entries.findLast(entry => entry.child_session_id)?.child_session_id;
    const work = open && entries.slice(entries.indexOf(open)).findLast(entry => entry.kind === 'work');
    const live = state === 'running' && child && (work?.through_seq ?? open?.after_seq) !== undefined
      ? { child, after: work?.through_seq ?? open.after_seq, since: Date.parse(work?.at ?? open.at) } : null;
    // The tier the job was given and the one that ran it (ADR-075): the latest entry's word on it.
    const tier = entries.findLast(entry => entry.tier)?.tier ?? null;
    return { title, open, child, live, state, handback, outcome, tier, stopped: statuses.findLast(entry => entry.state === 'stopped'),
      // A block of hand-back entries alone holds none of the run, so it has no run time to show.
      elapsed: entries.every(entry => entry.kind === 'handback') ? null
        : Number.isFinite(started) ? (['done', 'failed', 'stopped', 'paused', 'continued'].includes(state) && Number.isFinite(ended) ? ended : Date.now()) - started : null };
  }

  // ── her tool rows (ADR-011 §7.2) ────────────────────────────────────
  // A retired tool keeps its row (update_self, reply, stay_silent): its calls stay in her history.
  const TOOL_ICONS = { think: 'IconThinkOutlineRegular', recall: 'IconSearchOutlineRegular', delegate: 'IconSendOutlineRegular',
    message_action: 'IconPaperPlaneOutlineRegular', stop_action: 'IconPauseOutlineRegular', answer_action: 'IconQuestionOutlineRegular',
    stay_silent: 'IconMicrophoneOutlineRegular', end_turn: 'IconPauseOutlineRegular', attach_image: 'IconPaperclipOutlineRegular', write_document: 'IconEditOutlineRegular',
    update_self: 'IconPersonalizationOutlineRegular', understand_person: 'IconUserOutlineRegular', set_policy: 'IconSlidersTwoOutlineRegular',
    feel: 'IconLikeOutlineRegular', plan: 'IconAlarmClockOutlineRegular',
    group_action: 'IconUsersOutlineRegular', promote_memory: 'IconArchiveOutlineRegular', note_idea: 'IconLightOutlineRegular',
    read_ideas: 'IconListPenOutlineRegular', read_report: 'IconFlatListOutlineRegular', received_file: 'IconFlatListOutlineRegular', review_idea: 'IconChecklistOutlineRegular', visit: 'IconRightUpOutlineRegular',
    ask_character: 'IconQuestionOutlineRegular', report_progress: 'IconInfoOutlineRegular',
    task: 'IconPaperPlaneOutlineRegular', ideas: 'IconLightOutlineRegular',
    speak: 'IconSendOutlineRegular', reply: 'IconSendOutlineRegular', ask: 'IconQuestionOutlineRegular', await_answer: 'IconAlarmClockOutlineRegular',
    credential: 'IconArchiveOutlineRegular', errand: 'IconRightUpOutlineRegular', find_member: 'IconSearchOutlineRegular',
    group_focus: 'IconUsersOutlineRegular', note: 'IconListPenOutlineRegular', peer_line: 'IconPaperPlaneOutlineRegular',
    private_words: 'IconChecklistOutlineRegular',
    restart: 'IconInfoOutlineRegular', sticker: 'IconLikeOutlineRegular',
    watch: 'IconUserOutlineRegular' };
  // A record holds the call as she wrote it: the names she is shown (param_names.RENAMED), or an old name that still
  // runs. A row reads the shown name, then the old one.
  const OLD_NAMES = { do: 'op', why: 'reason', content: 'body', section: 'sid', place: 'line' };
  const arg = (args, field) => field ? args[field] ?? args[OLD_NAMES[field]] : undefined;
  // A tool with options (role_tools.OPS): the option written, or the one its fields plainly say (role_tools.OP_FIELDS).
  const OPTION_FIELDS = { task: { message: 'message', answer: 'answer', why: 'stop', page: 'page', as: 'settle' },
    ideas: { idea: 'note', id: 'review', decision: 'review', search: 'read', page: 'read' } };
  const optionOf = (tool, args) => {
    const written = arg(args, 'do');
    if (written) return written;
    const said = new Set(Object.entries(OPTION_FIELDS[tool] ?? {}).filter(([field]) => arg(args, field) !== undefined).map(([, op]) => op));
    return said.size === 1 ? [...said][0] : undefined;
  };
  // A tool with options shows each option as the row its old name had; a record by the old name shows the same row.
  const OPTION_ROWS = { 'task.message': 'message_action', 'task.answer': 'answer_action', 'task.stop': 'stop_action',
    'task.page': 'read_report', 'ideas.note': 'note_idea', 'ideas.read': 'read_ideas', 'ideas.review': 'review_idea' };
  // The argument that says what a call was about (her own words), and the one shown in full when opened.
  const TOOL_SUMMARY = { think: 'thought', recall: 'query', delegate: 'title', message_action: 'message', stop_action: 'why',
    answer_action: 'answer', stay_silent: 'why', attach_image: 'why', write_document: 'doc', update_self: 'target',
    understand_person: 'content', set_policy: 'key', feel: 'why', plan: 'intent', group_action: 'who',
    promote_memory: 'fact', note_idea: 'idea', review_idea: 'why', ask_character: 'question', report_progress: 'note',
    visit: 'topic', ask: 'question', await_answer: 'why', credential: 'name', errand: 'request', find_member: 'name',
    group_focus: 'place', note: 'text', peer_line: 'place', private_words: 'category',
    restart: 'why', sticker: 'name', watch: 'person' };
  const TOOL_BODY = { think: 'thought', delegate: 'brief', message_action: 'message', answer_action: 'answer',
    write_document: 'content', update_self: 'content', understand_person: 'content', note_idea: 'idea', ask_character: 'question',
    report_progress: 'note', promote_memory: 'fact', ask: 'question', errand: 'request', note: 'text' };
  const parseArgs = raw => { try { const value = JSON.parse(raw ?? ''); return value && typeof value === 'object' ? value : {}; } catch { return {}; } };
  const firstSentence = text => String(text ?? '').split(/(?<=[。！？!?.\n])/)[0].trim();
  const resultText = block => (block?.content ?? []).filter(part => part.type === 'text').map(part => part.text).join('\n');
  // read_image is DSH's own tool (shared with the action brain) and DSH draws its row: a second row for it would stop
  // this plugin from starting.
  const ROLE_TOOLS = Object.keys(TOOL_ICONS);
  /** A call's row, read from the call as recorded: which row, what it was about, and the body it opens to. */
  const toolRow = (tool, args) => {
    if (tool === 'speak' || tool === 'reply') {
      const parts = Array.isArray(args.parts) ? args.parts.filter(part => part && typeof part === 'object') : [];
      const text = parts.find(part => part.kind === 'text' && typeof part.text === 'string');
      return { name: 'speak', said: text ? text.text : parts[0]?.kind ?? '', body: '', parts };
    }
    const name = OPTION_ROWS[tool + '.' + optionOf(tool, args)] ?? tool, body = arg(args, TOOL_BODY[name]);
    return { name, said: arg(args, TOOL_SUMMARY[name]), body: typeof body === 'string' ? body : '' };
  };
  // A part of hers that is not words, named the way her history names it.
  const partLine = (t, part) => part.kind === 'text' ? String(part.text ?? '')
    : t('speak.' + (['sticker', 'picture', 'file', 'poke', 'react', 'recall'].includes(part.kind) ? part.kind : 'other'),
      { name: part.name ?? '', who: part.who ?? '', line: part.line ?? '', face: part.face ?? '', why: part.why ?? '',
        kind: part.kind ?? '' });

  /** One tool row's registration on its own (her ask): DSH refusing a row (2026-10-18: a name its own tool UI draws)
   * threw out of the plugin's start and left the page with "Failed to load plugins". Now that row is skipped and named
   * with DSH's reason, and every other row and the rest of this page start. A row that fails to draw is caught by DSH's
   * own slot boundary. */
  function isolatedRow(ctx, name, register) {
    return () => {
      try {
        return register();
      } catch (error) {
        const text = 'Asuna: the ' + name + ' tool row was not registered and is skipped: ' + (error?.message ?? error);
        if (ctx.logger?.warn) ctx.logger.warn(text); else console.error(text);
        return () => {};
      }
    };
  }

  function apply(ctx) {
    ctx.effect(() => ctx.locale.register(NS, DICTIONARY));
    const t = ctx.locale.bind(NS);
    const rpc = async (method, payload = {}, signal) => {
      const result = await ctx.connection.rpc.call('/api', 'asunaApi/' + method, { args: payload }, signal);
      if (!result.ok) throw new Error(result.error.message);
      return result.value;
    };
    const describe = ctx.configForms.describe();
    // Host validation callbacks cannot travel in a serialized schema. Read
    // the native mirror's redacted value, as DSH's cross-namespace editors do.
    // The shipped form model still owns drafts, revisions and save recovery.
    describe.ensure();
    const subscribe = fn => describe.subscribe(fn);
    let described, describedValue;
    const snapshot = () => {
      const next = describe.getSnapshot();
      if (next !== described) {
        described = next;
        const view = next.view?.namespaces.find(row => row.ns === 'asuna-cognition-core');
        describedValue = { status: view ? 'ready' : next.view ? 'unavailable' : 'loading',
          writable: next.view?.writable ?? false, ...view };
      }
      return describedValue;
    };

    // Use the shipped composer's block service, including blank/cold platform
    // sessions. This is a service subscription, not a new UI slot/component.
    ctx.effect(() => subscribeInputPolicies(ctx, rpc, t));

    // Same anchored Menu/Button primitives used by DSH's own preference rows.
    // The native form model still owns the staged value, reset and save.
    function Select({ id, label, value, options, onChange, disabled, overridden, onReset, hint, t }) {
      const [open, setOpen] = React.useState(false);
      const selected = options.find(option => Array.isArray(option) && option[0] === value);
      return h('div', { style: { display: 'flex', flexDirection: 'column', gap: 8 } },
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8 } },
          h('label', { htmlFor: id }, label), overridden && h(Pill, null, t('settings.overridden')),
          overridden && h(Button, { size: 'sm', disabled, onClick: onReset }, t('settings.reset'))),
        h(Menu, { open: open && !disabled, portal: true, selectedId: value,
          // An option is [id, label]; anything else is a menu entry as it is (a group heading).
          items: options.map(option => Array.isArray(option) ? { id: option[0], label: option[1] } : option), onClose: () => setOpen(false),
          onSelect: value => { onChange(value); setOpen(false); },
          anchor: h(Button, { id, variant: 'outline', 'aria-label': label, 'aria-haspopup': 'menu',
            'aria-expanded': open && !disabled, disabled: disabled || !options.length,
            onClick: () => setOpen(value => !value) },
          selected?.[1] ?? (value ? t('settings.unavailableValue', { value }) : t('settings.choose')),
          h(IconChevronDownOutlineRegular, null)) }),
        hint && h('p', { style: small }, hint));
    }

    // The access table as one field of the native form: a row per resource, a column per origin, a tick box per cell.
    // The form owns the staged value (only rows away from their default), its reset and its save.
    function AccessTable({ id, label, text, disabled, overridden, onEdit, onReset, t }) {
      const value = accessValue(text);
      const cell = { padding: '6px 8px', textAlign: 'center', verticalAlign: 'middle',
        borderBottom: '.5px solid var(--dsw-alias-border-l1)' };
      const edit = (resource, column, ticked) => {
        const next = accessEdit(value, resource, column, ticked);
        onEdit(next ? JSON.stringify(next) : '');
      };
      return h('div', { id, role: 'group', 'aria-label': label, style: { display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0 } },
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8 } },
          h('span', null, label), overridden && h(Pill, null, t('settings.overridden')),
          overridden && h(Button, { size: 'sm', disabled, onClick: onReset }, t('settings.reset'))),
        h('p', { style: { ...small, margin: 0 } }, t('settings.access.hint')),
        h('div', { style: { overflowX: 'auto', minWidth: 0 } },
          h('table', { className: 'asuna-access', style: { borderCollapse: 'collapse', width: '100%', fontSize: 13 } },
            h('thead', null, h('tr', null,
              h('th', { scope: 'col', style: { ...cell, textAlign: 'left' } }, t('settings.access.resource')),
              ...ACCESS_ORIGINS.map(origin => h('th', { key: origin, scope: 'col', style: { ...cell, whiteSpace: 'nowrap' } },
                t('settings.access.' + origin))),
              // Room for the marks from the start, so a tick that adds one moves no column under the pointer.
              h('th', { scope: 'col', style: { ...cell, minWidth: 140 } }))),
            h('tbody', null, ...ACCESS_ROWS.map(([resource, fallback]) => {
              const level = accessLevel(value, resource);
              const count = ACCESS_LEVELS.indexOf(level), base = ACCESS_LEVELS.indexOf(fallback);
              return h('tr', { key: resource },
                h('th', { scope: 'row', style: { ...cell, textAlign: 'left', fontWeight: 'normal' } },
                  h('code', null, resource), h('div', { style: small }, t('settings.access.row.' + resource))),
                ...ACCESS_ORIGINS.map((origin, column) => h('td', { key: origin, style: cell },
                  ACCESS_HOME_OR_NONE.includes(resource) && column > 0
                    ? h('span', { title: t('settings.access.notAvailable'), 'aria-label': t('settings.access.notAvailable'),
                      style: { color: 'var(--dsw-alias-label-tertiary)' } }, '—')
                    : h('input', { type: 'checkbox', className: 'asuna-access-cell', checked: column < count, disabled,
                      'aria-label': t('settings.access.cell', { resource, origin: t('settings.access.' + origin) }),
                      onChange: event => edit(resource, column, event.target.checked) }))),
                h('td', { style: { ...cell, textAlign: 'left', whiteSpace: 'nowrap' } },
                  h('span', { style: { display: 'inline-flex', gap: 4 } },
                    level !== fallback && h(Pill, null, t('settings.access.changed')),
                    count > base && h(Pill, { className: 'asuna-access-wider' }, t('settings.access.wider')))));
            })))));
    }

    // ── memory ────────────────────────────────────────────────────────
    const EVERYWHERE = ['self', 'affect', 'ideas', 'people', 'documents'];
    const categoryLabel = (t, category) => t('memory.category.' + (DICTIONARY.en['memory.category.' + category] ? category : 'other'));
    function Memory(props) {
      const t = props.t;
      const visible = props.useTabInfo().tab.visible;
      const [category, setCategory] = React.useState('self'), [offset, setOffset] = React.useState(0);
      const [search, setSearch] = React.useState(''), [query, setQuery] = React.useState('');
      const [composing, setComposing] = React.useState(false);
      const [page, setPage] = React.useState(null), [error, setError] = React.useState('');
      const [selected, setSelected] = React.useState(null), [detail, setDetail] = React.useState(null);
      const [refresh, setRefresh] = React.useState(0);
      React.useEffect(() => {
        if (!visible || composing) return;
        const timer = setTimeout(() => { setQuery(search.trim()); setOffset(0); }, 250);
        return () => clearTimeout(timer);
      }, [visible, search, composing]);
      React.useEffect(() => {
        if (!visible) return;
        const controller = new AbortController(); setPage(null); setError(''); setSelected(null); setDetail(null);
        rpc('memory', { request: { session_id: props.sessionId, category, offset, search: query } }, controller.signal)
          .then(value => { if (!controller.signal.aborted) setPage(value); })
          .catch(error => { if (!controller.signal.aborted) setError(error.message); });
        return () => controller.abort();
      }, [visible, props.sessionId, category, offset, query, refresh]);
      React.useEffect(() => {
        setDetail(null);
        if (!visible || !selected) return;
        const controller = new AbortController();
        rpc('memory', { request: { session_id: props.sessionId, id: selected } }, controller.signal)
          .then(value => { if (!controller.signal.aborted) setDetail(value); })
          .catch(error => { if (!controller.signal.aborted) setError(error.message); });
        return () => controller.abort();
      }, [visible, props.sessionId, selected]);
      const labels = markdownLabels(t);
      const usage = detail => detail.usage && t('memory.usage.' + detail.usage, { time: formatDate(t, detail.context_at, true) });
      return h('section', { style: { ...stack, height: '100%', minHeight: 0, overflow: 'hidden' }, 'aria-label': t('memory.aria') },
        h('div', { style: { display: 'flex', flexDirection: 'column', gap: 8, flexShrink: 0 } },
        h(Select, { t, label: t('memory.category'), value: category,
          // Two scopes under DSH's own menu headings: what is the same in every conversation, and what this
          // conversation reads. A group's notes are offered only in that group.
          options: [['everywhere', EVERYWHERE], ['here', ['here_people',
            ...(page?.scene_kind === 'group' ? ['group_notes'] : []), 'summary', 'interpretation', 'source']]].flatMap(([group, kinds]) => [
            { type: 'label', id: 'group-' + group, text: t('memory.group.' + group) },
            ...kinds.map(kind => [kind, t('memory.kind.' + kind)])]),
          onChange: value => { setCategory(value); setOffset(0); } }),
        h(Input, { 'aria-label': t('memory.search'), placeholder: t('memory.searchPlaceholder'), value: search, maxLength: 160,
          onChange: event => setSearch(event.target.value),
          onCompositionStart: () => setComposing(true), onCompositionEnd: () => setComposing(false) }),
        h(Button, { size: 'sm', onClick: () => setRefresh(x => x + 1) }, t('memory.refresh')),
        page && h('p', { style: { ...small, margin: 0 } }, EVERYWHERE.includes(category) ? t('memory.scene.shared')
          : t('memory.readable', { titles: [page.scene_title, ...(page.linked_scene_titles ?? [])].map(title => say(t, title)).join(t('memory.separator')) }))),
        h('div', { style: { display: 'flex', flexDirection: 'column', gap: 12, flex: 1, minHeight: 0, overflowY: 'auto' } },
        error && h('p', { role: 'alert' }, error.includes('NOT_BOUND') ? t('memory.notBound') : error),
        !page && !error && h('p', null, t('memory.loading')),
        page?.rows.map(row => h('article', { key: row.id },
          h(DisclosureRow, { icon: h(IconChevronDownOutlineRegular), previewChevron: false,
            title: formatDate(t, row.updated_at, true) || (row.status ? t('memory.status.' + row.status) : categoryLabel(t, row.kind)),
            collapsedContent: h('span', { style: { marginLeft: 8, minWidth: 0, overflow: 'hidden',
              textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--dsw-alias-label-primary)' } }, say(t, row.title)),
            keepContentWhenOpen: true,
            open: selected === row.id, expandable: true,
            expandOnRowClick: true, onToggle: () => setSelected(selected === row.id ? null : row.id) },
            selected === row.id && (detail ? h('div', { style: { padding: '8px 0', color: 'var(--dsw-alias-label-primary)' } },
              h('p', { style: small }, [categoryLabel(t, detail.category), detail.status && t('memory.status.' + detail.status)].filter(Boolean).join(' · ')),
              h(MarkdownText, { text: say(t, detail.body), labels }),
              detail.then?.length > 0 && h('div', null, h('p', { style: small }, t('memory.then')),
                ...detail.then.map((line, index) => h('p', { key: index, style: { margin: '2px 0' } }, line))),
              usage(detail) && h('p', { style: small }, usage(detail)),
              detail.corrected && h('p', null, t('memory.corrected')),
              h('p', { style: small }, [memoryAuthor(detail.speaker || detail.author),
                detail.generated_at ? t('memory.compiled', { time: formatDate(t, detail.generated_at) }) : formatDate(t, detail.occurred_at)].filter(Boolean).join(' · ')),
              detail.sources_truncated && h('p', { style: small }, t('memory.sourcesTruncated')),
              ...detail.sources.map(source => h('blockquote', { key: source._id },
                h('p', { style: small }, [categoryLabel(t, source.category ?? 'source'), memoryAuthor(source.author), say(t, source.scene_title),
                  formatDate(t, source.occurred_at)].filter(Boolean).join(' · ')),
                h(MarkdownText, { text: source.text, labels })))) : h('p', null, t('memory.detailLoading')))),
          selected !== row.id && row.excerpt && h('p', { style: { margin: '4px 0', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' } }, say(t, row.excerpt)),
          // Where a row comes from, only when that is another conversation than this one.
          row.scene_title && say(t, row.scene_title) !== say(t, page.scene_title) && h('p', { style: { ...small, margin: 0 } },
            t('memory.from', { title: say(t, row.scene_title) })))),
        page && !page.rows.length && h('p', null, query ? t('memory.noMatch') : t('memory.empty'))),
        page && h('div', { style: { display: 'flex', gap: 8, flexShrink: 0 } },
          h(Button, { disabled: offset === 0, onClick: () => setOffset(Math.max(0, offset - 24)) }, t('memory.previous')),
          h(Button, { disabled: page.next_offset === null, onClick: () => setOffset(page.next_offset) }, t('memory.next'))));
    }

    // ── settings ──────────────────────────────────────────────────────
    function Settings(props) {
      const saved = React.useSyncExternalStore(subscribe, snapshot);
      return saved.value ? h(SettingsEditor, { initial: saved.value, t: props.t })
        : h('p', null, saved.status === 'unavailable' ? props.t('settings.unavailable') : props.t('settings.loading'));
    }

    function SettingsEditor({ initial, t }) {
      const [status, setStatus] = React.useState(null);
      // Whether each credential the card shows has a value: asked of DSH's credential store, never the value.
      const [credentialState, setCredentialState] = React.useState({});
      const describeCredentials = async refs => {
        if (!refs.length) return {};
        const response = await ctx.remote.credentials.describe(refs);
        const states = response?.ok ? Object.fromEntries(refs.map(ref => [ref, response.value[ref]?.configured === true])) : {};
        setCredentialState(previous => ({ ...previous, ...states }));
        return states;
      };
      const [notice, setNotice] = React.useState(''), [busy, setBusy] = React.useState(false);
      const [persona, setPersona] = React.useState(null);
      const loadPersona = () => rpc('personaSources').then(setPersona).catch(() => setPersona(null));
      React.useEffect(() => { loadPersona(); }, []);
      const runJob = async (job, dryRun) => { setBusy(true); setNotice('');
        try { const result = await rpc('personaJob', { request: { job, dry_run: dryRun } });
          setNotice(t('persona.jobResult', { job, dry: dryRun ? t('persona.runDry') : '', status: result.status,
            code: result.exit_code !== undefined ? t('persona.exitCode', { code: result.exit_code }) : '',
            reason: result.reason ? ' · ' + result.reason : '' }));
          loadPersona(); } catch (error) { setNotice(error.message); } finally { setBusy(false); } };
      const exportDocs = async () => { setBusy(true); setNotice('');
        try { const result = await rpc('personaExport'); setNotice(t('persona.exported', { n: result.exported.length })); }
        catch (error) { setNotice(error.message); } finally { setBusy(false); } };
      const [editor] = React.useState(() => {
        // Labels are read at render (the language may change); fields carry keys and parameters.
        const fields = [], add = (path, label, type = 'text') => fields.push({ path, label, type, field: JSON.stringify(path) });
        for (const key of ['persona', 'channelAdmission', 'python'])
          add([key], { key: 'settings.' + key }, ['persona', 'channelAdmission'].includes(key) ? 'choice' : 'text');
        // The character route also carries the effort of her relevance gate and of her group turns.
        // The action route also carries the effort of her background summaries. The action brain's 高 (ADR-075) and the
        // affect appraiser (ADR-009 §6.7) are routes of their own, empty when there is none.
        const brains = { character: 'character', action: 'executor', actionHigh: 'executorHigh', appraiser: 'appraiser' };
        const extra = { character: ['attendEffort', 'groupEffort'], action: ['idleMinutes', 'summaryEffort'], actionHigh: ['idleMinutes'], appraiser: [] };
        for (const lane of ['character', 'action', 'actionHigh', 'appraiser']) for (const key of ['provider', 'model', 'reasoningEffort', 'maxTokens',
          ...extra[lane]])
          add(['routes', lane, key], { key: 'settings.route', params: { brain: { key: 'brain.' + brains[lane] },
            field: { key: 'settings.route.' + key } } }, ['maxTokens', 'idleMinutes'].includes(key) ? 'number' : 'choice');
        // Business values use the shipped settings fields. Structured settings
        // retain their JSON type; no second schema editor or settings store.
        for (const [key, value] of Object.entries(initial.deployment ?? {}))
          if (key !== 'access') add(['deployment', key], deploymentLabel(key), typeof value === 'string' ? 'text' : 'json');
        // The access table is always shown, drawn as the table (AccessTable); a profile without the setting has the
        // default table.
        add(['deployment', 'access'], deploymentLabel('access'), 'access');
        // A new profile has no deployment yet: its required sections appear with a starting value staged
        // (the Mongo URI already pointing at a credential), so the page alone can configure it (ADR-010 M1).
        const starters = [];
        for (const [key, type, text] of [['database', 'text', ''], ['mongo_uri', 'json', '{"$secret":"ASUNA_MONGO_URI"}'],
          ['embedding', 'json', '{"base_url":"","model":""}']]) {
          if (initial.deployment?.[key] !== undefined) continue;
          add(['deployment', key], deploymentLabel(key), type);
          if (text) starters.push([JSON.stringify(['deployment', key]), text]);
        }
        const secretNames = new Set(initial.deployment?.mongo_uri === undefined ? ['ASUNA_MONGO_URI'] : []);
        const collect = value => { if (!value || typeof value !== 'object') return;
          if (typeof value.$secret === 'string') secretNames.add(value.$secret);
          else Object.values(value).forEach(collect); };
        collect(initial.deployment);
        // Credentials are write-only controls into DSH's credential store, never settings (ADR-010 D6): one per
        // reference the settings name, and one that stores values for references a new section names.
        for (const key of secretNames) add(['credentials', key], key, 'secret');
        add(['credentials'], { key: 'settings.newSecrets' }, 'secret-map');
        const byId = new Map(fields.map(field => [field.field, field]));
        const flatten = value => Object.fromEntries(fields.flatMap(field => {
          const entry = field.path.reduce((value, key) => value?.[key], value);
          return entry === undefined || field.type.startsWith('secret') ? [] : [[field.field, entry]];
        }));
        const scope = { subscribe, getSnapshot: () => {
          const saved = snapshot();
          return { ...saved, value: flatten(saved.value), base: flatten(saved.base), user: flatten(saved.user) };
        }, mutate: async (ops, revision) => {
          try {
            const edits = ops.map(op => ({ ...op, path: byId.get(op.path[0]).path }));
            await rpc('saveSettings', { ops: edits, revision });
            const response = await ctx.remote.settings.describe();
            if (response.ok) {
              const view = response.value.namespaces.find(row => row.ns === 'asuna-cognition-core');
              if (view) ctx.configForms.describe().acceptView(view);
            }
            const current = await rpc('status');
            setStatus(current); setNotice(current.pending ? t('settings.savedPending') : t('settings.savedApplied')); return true;
          } catch (error) { setNotice(error.message); return false; }
        } };
        const store = async values => {
          for (const [ref, value] of Object.entries(values)) {
            const response = await ctx.remote.credentials.set(ref, value);
            if (response && response.ok === false) throw new Error(response.error?.message ?? 'CREDENTIAL_NOT_STORED');
          }
          const states = await describeCredentials(Object.keys(values));
          return Object.keys(values).every(ref => states[ref]);
        };
        const secrets = fields.filter(field => field.type.startsWith('secret')).map(field => ({ field: field.field,
          write: async text => { try {
            if (field.type === 'secret') return await store({ [field.path[1]]: text });
            const value = JSON.parse(text);
            if (!value || Array.isArray(value) || typeof value !== 'object' || Object.entries(value).some(([ref, item]) =>
              typeof item !== 'string' || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(ref))) throw new Error(t('settings.secretMapHint'));
            return await store(value);
          } catch (error) { setNotice(error.message); return false; } } }));
        const model = new SettingsFormModel(scope, fields.filter(field => !field.type.startsWith('secret')).map(field => ({ field: field.field,
          format: value => value === undefined ? '' : ['json', 'access'].includes(field.type) ? JSON.stringify(value) : String(value),
          parse: text => { try {
            // An empty reasoning choice explicitly uses the provider default;
            // clearing an override would instead re-inherit a previous effort.
            if (EFFORTS.includes(field.path[2])) return { kind: 'set', value: text };
            if (field.type === 'choice') return text ? { kind: 'set', value: text } : undefined;
            if (!text.trim()) return { kind: 'clear' };
            const value = ['json', 'number', 'access'].includes(field.type) ? JSON.parse(text) : text;
            if (field.type === 'number' && (!Number.isSafeInteger(value) || value < 1)) return undefined;
            return { kind: 'set', value };
          } catch { return undefined; } } })), secrets);
        return { fields, model, starters, actions: model.actions(), store: model.bind(() => ({ shell: model.shell(),
          fields: Object.fromEntries(fields.map(field => [field.field, model.field(field.field)])) })) };
      });
      const state = React.useSyncExternalStore(editor.store.subscribe, editor.store.getSnapshot);
      const routeValue = (lane, key) => state.fields[JSON.stringify(['routes', lane, key])].text;
      // The action brain's 高: what it is for, or why it is resting now (ADR-075).
      const highHint = () => {
        const rest = status?.actionHigh?.rest;
        if (!rest) return t('settings.highHint');
        const reason = word(t, 'settings.highReason.', rest.reason);
        return rest.until ? t('settings.highResting', { at: new Date(rest.until).toLocaleTimeString(t('date.locale'),
          { hour: '2-digit', minute: '2-digit' }), reason }) : t('settings.highWaiting', { reason });
      };
      const choices = field => {
        if (field.path[0] === 'channelAdmission') return [['automatic', t('settings.admission.automatic')], ['explicit', t('settings.admission.explicit')]];
        if (field.path[0] === 'persona') return (status?.personas ?? []).map(persona => [persona.id, persona.name || persona.id]);
        const [, lane, key] = field.path, providers = status?.providers ?? [];
        if (key === 'provider') return [...(lane === 'actionHigh' ? [['', t('settings.highNone')]] : lane === 'appraiser' ? [['', t('settings.appraiserNone')]] : []),
          ...providers.map(provider => [provider.id, provider.name || provider.id])];
        const provider = providers.find(provider => provider.id === routeValue(lane, 'provider'));
        if (key === 'model') return (provider?.models ?? []).map(model => [model.id, model.name || model.id]);
        const model = provider?.models.find(model => model.id === routeValue(lane, 'model'));
        // DSH's levels for this model, under DSH's own names.
        return model ? [['', t(key === 'reasoningEffort' ? 'settings.providerDefault' : 'settings.routeEffort')],
          ...(model.reasoning?.efforts ?? []).map(effort => [effort.id, effort.name])] : [];
      };
      const choose = (field, value) => {
        editor.actions.edit(field.field, value);
        const [, lane, key] = field.path;
        if (field.path[0] !== 'routes' || !['provider', 'model'].includes(key)) return;
        const provider = status?.providers.find(provider => provider.id === (key === 'provider' ? value : routeValue(lane, 'provider')));
        let model = provider?.models.find(model => model.id === (key === 'model' ? value : routeValue(lane, 'model')));
        if (key === 'provider') {
          if (!model && provider?.models.length === 1) model = provider.models[0];
          editor.actions.edit(JSON.stringify(['routes', lane, 'model']), model?.id ?? '');
        }
        for (const effort of EFFORTS) if (state.fields[JSON.stringify(['routes', lane, effort])]
            && !model?.reasoning?.efforts.some(offered => offered.id === routeValue(lane, effort)))
          editor.actions.edit(JSON.stringify(['routes', lane, effort]), '');
      };
      React.useEffect(() => () => editor.model.dispose(), [editor]);
      React.useEffect(() => {
        const refs = editor.fields.filter(field => field.type === 'secret').map(field => field.path[1]);
        describeCredentials(refs).catch(error => setNotice(error.message));
        return ctx.remote.$on('credentials/reference-updated', ref => {
          if (refs.includes(ref)) describeCredentials([ref]).catch(() => {});
        });
      }, [editor]);
      React.useEffect(() => { for (const [field, text] of editor.starters) editor.actions.edit(field, text); }, [editor]);
      React.useEffect(() => { const controller = new AbortController();
        rpc('status', {}, controller.signal).then(setStatus).catch(error => { if (!controller.signal.aborted) setNotice(error.message); });
        return () => controller.abort(); }, []);
      const activate = async () => { setBusy(true); setNotice('');
        try { setStatus(await rpc('applySettings')); setNotice(t('settings.activated')); }
        catch (error) { setNotice(error.message); } finally { setBusy(false); } };
      const worker = status?.worker;
      return h('section', { style: stack, 'aria-label': t('settings.aria') },
        h('h3', null, 'Asuna'),
        h('p', null, status ? t('settings.status', { state: word(t, 'settings.state.', status.lifecycle.state)
            + (status.lifecycle.step ? ' · ' + word(t, 'settings.step.', status.lifecycle.step) : ''),
          database: worker?.database ? word(t, 'settings.database.', worker.database) : t('settings.disconnected') })
          : t('settings.readingStatus')),
        status?.lifecycle.error && h('p', { role: 'alert' }, status.lifecycle.error),
        // ADR-098: without the worker's root table her lanes are refused, said here, never left silent.
        status?.roots?.refused && h('p', { role: 'alert' }, t('settings.rootsMissing', { reason: status.roots.refused })),
        // What the running worker's access table sets wider than its default, named once per start.
        Object.keys(status?.access?.wider ?? {}).length > 0 && h('p', { role: 'alert' }, t('settings.accessWider', {
          list: Object.entries(status.access.wider).map(([resource, level]) => t('settings.access.widerItem',
            { resource, level: word(t, 'settings.access.level.', level) })).join(t('memory.separator')) })),
        // A publication that only a Host restart puts into effect is said, never left silent (ADR-021 D4).
        ...(status?.publications ?? []).filter(p => p.state === 'HOST_RESTART_REQUIRED').map(p => h('p', { key: 'restart-' + p.project,
          role: 'status' }, t('settings.restartWaiting', { project: p.project,
            time: p.published_at ? new Date(p.published_at).toLocaleString() : '?' }))),
        h('p', { style: small }, t('settings.note')),
        h(SettingsForm, { state: state.shell, onSave: editor.actions.save, onDiscard: editor.actions.discard,
          labels: { unavailable: t('settings.form.unavailable'), readOnly: t('settings.form.readOnly'),
            saveFailed: t('settings.form.saveFailed'), save: t('settings.form.save'), saving: t('settings.form.saving') } },
          ...editor.fields.map(field => {
            // A valid element id (the field key is JSON, which no selector or label-for can address).
            const props = { key: field.field, id: 'asuna-setting-' + field.path.join('-').replace(/[^A-Za-z0-9_-]/g, '_'), label: say(t, field.label),
              ...state.fields[field.field], disabled: busy || state.shell.saving || !state.shell.writable,
              overriddenLabel: t('settings.overridden'), resetLabel: t('settings.reset'),
              invalidLabel: field.type === 'number' ? t('settings.invalidNumber') : t('settings.invalidJson'),
              onEdit: text => editor.actions.edit(field.field, text), onReset: () => editor.actions.resetField(field.field) };
            if (field.type === 'access') return h(AccessTable, { ...props, t });
            if (field.type === 'choice') return h(Select, { ...props, t, value: props.text, options: choices(field),
              onChange: value => choose(field, value),
              hint: field.path[0] !== 'routes' ? undefined
                : field.path[1] === 'actionHigh' && field.path[2] === 'provider' ? highHint()
                : field.path[1] === 'appraiser' && field.path[2] === 'provider' ? t('settings.appraiserHint') : t('settings.routeHint') });
            return field.type.startsWith('secret') ? h(SettingsSecretField, { ...props, configured: credentialState[field.path[1]] ?? false,
              hint: field.type === 'secret-map' ? t('settings.secretMapHint') : t('settings.secretHint'),
              stateLabel: field.type === 'secret-map' ? t('settings.secretAdd') : credentialState[field.path[1]] ? t('settings.secretSet') : t('settings.secretUnset') })
              : h(SettingsValueField, { ...props, numeric: field.type === 'number',
                hint: field.type === 'json' ? t('settings.jsonHint') : field.path[0] === 'python' ? t('settings.pythonHint') : undefined });
          })),
        status && h('p', { style: small }, [
          t('settings.selfSource', { source: worker?.self_source ? word(t, 'settings.selfSource.', worker.self_source) : t('settings.waiting') }),
          t('settings.channels', { titles: worker?.channel_titles?.join(t('memory.separator')) || t('settings.channelsFallback'),
            state: worker?.channels_active ? t('settings.channelOn', { state: word(t, 'settings.integration.', worker.integration_state) }) : t('settings.channelOff') })
            + (worker?.integration_error ? ' · ' + worker.integration_error : ''),
          t('settings.schedule', { state: worker?.schedules_active ? t('settings.scheduleOn') : t('settings.channelOff') }),
          ...(worker?.sandbox ? [t('settings.sandbox', { state: worker.sandbox.backend === 'none'
            ? t('settings.sandboxNone', { reason: worker.sandbox.reason_code ? word(t, 'settings.sandboxReason.', worker.sandbox.reason_code)
              : worker.sandbox.reason }) : word(t, 'settings.sandbox.', worker.sandbox.backend) })] : []),
          ...(status.roots && !status.roots.refused && status.roots.roots ? [t('settings.roots', status.roots)] : [])].join(' · ')),
        status && h('p', { role: 'status' }, status.pending ? t('settings.pending') : t('settings.applied')),
        h('div', { style: { display: 'flex', gap: 8, flexWrap: 'wrap' } },
          h(Button, { disabled: busy || state.shell.dirty || state.shell.saving, onClick: activate, variant: 'outline' }, t('settings.apply')),
          h(Button, { disabled: busy, onClick: () => rpc('status').then(setStatus).catch(error => setNotice(error.message)) }, t('settings.refresh'))),
        persona && h('section', { style: stack, 'aria-label': t('persona.aria') },
          h('h4', null, t('persona.title', { persona: persona.persona })),
          persona.render && h('p', { role: persona.render.over_budget ? 'alert' : 'status',
            style: persona.render.over_budget ? { color: 'var(--dsw-alias-status-danger, #c00)' } : small },
            t('persona.render', { estimate: persona.render.estimate_tokens, limit: persona.render.limit_tokens ?? t('persona.unlimited') })
              + (persona.render.over_budget ? ' · ' + t('persona.overBudget') : '')),
          h('p', { style: small }, persona.sources.length
            ? t('persona.sources', { list: persona.sources.map(source => t('persona.source', source)).join(t('memory.separator')) })
            : t('persona.noSources')),
          ...persona.jobs.map(job => h('div', { key: job.id, style: { display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' } },
            h('span', null, t('persona.job', { id: job.id, sources: job.sources.join(t('memory.separator')) })),
            h(Button, { size: 'sm', disabled: busy, onClick: () => runJob(job.id, true) }, t('persona.dryRun')),
            h(Button, { size: 'sm', disabled: busy, variant: 'outline', onClick: () => runJob(job.id, false) }, t('persona.run')))),
          persona.runs.length > 0 && h('p', { style: small }, t('persona.runs', { list: persona.runs.map(run =>
            run.job + ' ' + run.status + (run.dry_run ? t('persona.runDry') : '')).join(t('memory.separator')) })),
          h(Button, { size: 'sm', disabled: busy || !persona.export_configured, onClick: exportDocs },
            persona.export_configured ? t('persona.export') : t('persona.exportUnset'))),
        notice && h('p', { role: 'status' }, notice));
    }

    ctx.effect(() => ctx.sidebarRightTabs.register({ id: '@asuna/memory', kind: 'asuna-memory', title: () => t('memory.tab'),
      guide: [{ id: 'asuna-memory', order: 50, title: () => t('memory.tab'), description: () => t('memory.guide') }] }));
    ctx.slots.inject('sidebar.right.pane.tab', () => ctx.slots.register({ name: 'sidebar.right.pane.tab', key: '@asuna/memory', locale: NS }, Memory));
    ctx.slots.inject('plugins.bundle.config', () => ctx.slots.register({ name: 'plugins.bundle.config', key: '@asuna/cognition-core', locale: NS }, Settings));

    // Two context wheels in a character conversation (owner-approved, 2026-10-04): DSH's own meter is
    // the character brain (purple); a second instance of that same meter, fed the latest action
    // session's projections, is the action brain (blue). Nothing is shown in other sessions.
    function BrainMeters({ sessionId }) {
      const [state, setState] = React.useState(null), [shipped, setShipped] = React.useState(null);
      const anchor = React.useRef(null);
      React.useEffect(() => {
        if (!sessionId) return undefined;
        let alive = true;
        const load = () => rpc('brainContext', { sessionId }).then(value => {
          if (!alive) return;
          setState(value);
          setShipped(current => current ?? shippedContextMeter(anchor.current));
        }).catch(() => {});
        load();
        const timer = setInterval(load, 5000);
        return () => { alive = false; clearInterval(timer); setState(null); };
      }, [sessionId]);
      const action = state?.action;
      return h('span', { ref: anchor, className: 'asuna-action-meter' },
        state && h('style', null, meterPalette),
        action && shipped && h(shipped.Meter, { useProjection: key => action[key], t: shipped.t, Portal: shipped.Portal }));
    }
    ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({
      name: 'conversation.composer.dock', id: 'asuna-brain-meters', order: 100 }, BrainMeters));

    // Add only Asuna business attribution in public extension points. Never
    // shadow assistant-step or replace the native Chat grouping definition.
    ctx.effect(() => {
      const style = document.createElement('style');
      style.textContent = brainPalette;
      document.head.append(style);
      return () => style.remove();
    });
    for (const definition of [...stageDefinitions(), ...collabDefinitions(), ...repairDefinitions(), ...speakDefinitions()])
      ctx.effect(() => ctx.uiConversation.events.register(definition));

    // ── the collaboration thread ──────────────────────────────────────
    // The action brain's records render inline only where DSH's Chat offers its fragment factory (the local
    // rendering extension, ADR-010 D7); elsewhere a work row opens the action session in DSH's own subagent view.
    const inlineChat = () => ctx.slots.snapshot('factory:conversation.chat.content').length > 0;
    const openSubagent = (child, parent) => ctx.sidebarRight.openResource('dsh-resource://subagentchat/session/'
      + encodeURIComponent(child) + '?' + new URLSearchParams({ parent, mode: 'one-shot' }),
      { kind: 'subagentchat', preferNewPane: true });
    function Work(props) {
      if (inlineChat()) return h(InlineWork, props);
      const { entry, parent, t } = props;
      return h(Button, { size: 'sm', variant: 'ghost', onClick: () => openSubagent(entry.child_session_id, parent) },
        t('collab.open'));
    }
    /** The action session's own records for one stretch of work, as DSH renders them (a fragment). */
    function InlineWork(props) {
      const { entry, parent } = props;
      const [reference, setReference] = React.useState(null), [error, setError] = React.useState('');
      React.useEffect(() => {
        const controller = new AbortController();
        const target = { parentSessionId: parent, childSessionId: entry.child_session_id, mode: 'unknown' };
        // Its conversation's records, which the fragment renders (DSH retains them only when asked).
        const ref = ctx.sessions.retain(target, { source: 'asunaCollab', facets: { conversation: true },
          signal: controller.signal });
        ref.ready.then(() => { if (!controller.signal.aborted) setReference(ref); })
          .catch(error => { if (!controller.signal.aborted) setError(error.message); });
        return () => { controller.abort(); ref.release(); };
      }, [entry.child_session_id, parent]);
      return reference ? h(props.SessionProvider, { session: reference },
        props.renderSlot('asuna.collab.work', { owner: { node: { data: entry } } }))
        : h('p', { role: error ? 'alert' : 'status', style: small }, error || props.t('collab.loading'));
    }
    const workKinds = ['turn-process', 'assistant-step', 'tool-call', 'turn-error', 'turn-max-tokens',
      'model-retry', 'compaction', 'manual-compaction', 'command'];
    function WorkFragment(props) {
      const range = props.owner.node.data;
      return props.renderFactorySlot('conversation.chat.content', { variant: 'fragment', kinds: workKinds,
        after: range.after_seq, through: range.through_seq });
    }
    /** Whether an element's text is really cut off as rendered (vertically or on one line), measured again when its
     * size changes. A length guessed from characters is wrong at some width: it offered a toggle with nothing more to
     * show, or hid text with no way to read it. */
    function useCut(ref, deps, active = true) {
      const [cut, setCut] = React.useState(false);
      React.useLayoutEffect(() => {
        const element = ref.current;
        if (!element || !active) return undefined;
        const measure = () => setCut(element.scrollHeight > element.clientHeight + 1 || element.scrollWidth > element.clientWidth + 1);
        measure();
        const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null;
        observer?.observe(element);
        return () => observer?.disconnect();
      }, [...deps, active]);
      return cut;
    }
    function Bubble({ entry, t }) {
      const lane = entry.from === 'action' ? 'executor' : 'character';
      const [all, setAll] = React.useState(false);
      const text = String(entry.text ?? '');
      // The button shows only when the clipped text is really cut off, as rendered.
      const box = React.useRef(null);
      const cut = useCut(box, [text], !all);
      return h('div', { className: 'asuna-collab-bubble asuna-collab-' + lane },
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 6 } },
          h(Pill, { className: brainClass(lane) }, t('brain.' + lane)),
          entry.kind === 'progress' && h('span', { style: small }, t('collab.progress'))),
        // A cut can fall between paragraphs and look complete: the clipped text fades out where it is cut.
        h('div', { ref: box, className: 'asuna-collab-text' + (all ? '' : ' asuna-collab-clipped' + (cut ? ' asuna-collab-cut' : '')) },
          h(MarkdownText, { text, labels: markdownLabels(t) })),
        (cut || all) && h(Button, { size: 'sm', variant: 'ghost', onClick: () => setAll(value => !value) },
          all ? t('collab.less') : t('collab.more')));
    }
    function WorkRow(props) {
      const { entry, t } = props;
      const [open, setOpen] = React.useState(false);
      return h(DisclosureRow, { icon: h(IconChevronDownOutlineRegular), previewChevron: false,
        title: t('collab.work', { duration: duration(t, entry.duration_ms ?? 0) }),
        collapsedContent: h('span', { style: { marginLeft: 8, ...small } },
          t(entry.tool_calls === 1 ? 'collab.call' : 'collab.calls', { n: entry.tool_calls ?? 0 })),
        keepContentWhenOpen: true, open, expandable: true, expandOnRowClick: true, onToggle: () => setOpen(value => !value) },
        open && h(Work, { ...props }));
    }
    /** The action brain's work still going on: its native records after the last work row, as they come. */
    function LiveWorkRow(props) {
      const { live, t } = props;
      const [open, setOpen] = React.useState(false), now = Date.now();      // the thread re-renders while running
      return h(DisclosureRow, { icon: h(IconChevronDownOutlineRegular), previewChevron: false,
        title: t('collab.working', { duration: duration(t, Math.max(0, now - (Number.isFinite(live.since) ? live.since : now))) }),
        collapsedContent: h('span', { style: { marginLeft: 8, ...small } }, t('collab.watch')),
        keepContentWhenOpen: true, open, expandable: true, expandOnRowClick: true, onToggle: () => setOpen(value => !value) },
        open && h(Work, { ...props, entry: { child_session_id: live.child, after_seq: live.after } }));
    }
    function CollabThread(props) {
      const t = props.t, { entries } = props.node.data;
      const thread = threadOf(entries);
      // While the thread goes on, its clock and the live work row's tick together.
      const [, tick] = React.useState(0);
      React.useEffect(() => {
        if (!['running', 'queued', 'waiting'].includes(thread.state)) return undefined;
        const timer = setInterval(() => tick(count => count + 1), 15000);
        return () => clearInterval(timer);
      }, [thread.state]);
      const parent = thread.open?.parent_session_id ?? props.sessionId;
      const child = thread.child;
      const openAside = child && parent ? () => openSubagent(child, parent) : null;
      return h('section', { className: 'asuna-collab', 'aria-label': t('collab.header', {
        character: t('brain.character'), action: t('brain.executor') }) },
        h('div', { className: 'asuna-collab-head' },
          h('span', null, t('collab.header', { character: t('brain.character'), action: t('brain.executor') }), ' · '),
          h('span', { className: 'asuna-collab-title' }, thread.title || t('collab.untitled')),
          thread.handback
            ? h(Pill, { className: thread.handback.state === 'missed' ? 'asuna-collab-missed' : undefined },
              t('collab.handback.' + thread.handback.state + (thread.handback.state === 'handing' && thread.handback.short ? 'Short' : ''),
                { outcome: t('collab.outcome.' + thread.outcome) }))
            : h(Pill, null, t('collab.state.' + thread.state)),
          thread.tier && h(Pill, null, thread.tier.chosen === thread.tier.ran ? t('collab.tier.' + TIERS[thread.tier.ran])
            : t('collab.tier.fell', { chosen: t('collab.tier.' + TIERS[thread.tier.chosen]), ran: t('collab.tier.' + TIERS[thread.tier.ran]),
              why: t('collab.tier.why.' + thread.tier.reason) + (thread.tier.mid_run ? t('collab.tier.midRun') : '') })),
          thread.elapsed !== null && h('span', { style: small }, duration(t, thread.elapsed)),
          openAside && h(Button, { size: 'sm', variant: 'ghost', onClick: openAside }, t('collab.open'))),
        ...entries.filter(entry => entry.kind !== 'open' && entry.kind !== 'continued').map(entry =>
          entry.kind === 'handback' ? entry === thread.handback && entry.state === 'missed'
              && h('p', { key: entry.id, role: 'status', className: 'asuna-collab-missed-note' },
                entry.final ? t('collab.missed.final')
                  : t('collab.missed.' + (entry.cause ?? 'report'), { error: entry.error ?? '' }) + t('collab.missed.retry'))
            : entry.kind === 'work' ? h(WorkRow, { key: entry.id, entry, t, parent, SessionProvider: props.SessionProvider,
              renderSlot: props.renderSlot })
            : entry.kind === 'status' ? (entry.state === 'stopped' ? h('p', { key: entry.id, style: small },
              t('collab.stopped', { reason: entry.reason ?? '' }))
              : entry.state === 'paused' && entry === entries.at(-1) && h('p', { key: entry.id, style: small }, t('collab.paused')))
            : h(Bubble, { key: entry.id, entry, t })),
        thread.live && h(LiveWorkRow, { key: 'live:' + thread.live.after, live: thread.live, t, parent,
          SessionProvider: props.SessionProvider, renderSlot: props.renderSlot }));
    }
    ctx.slots.inject('conversation.chat.node', () => ctx.slots.register({
      name: 'conversation.chat.node', key: 'asuna-collab', locale: NS, children: {
        'asuna.collab.work': { kind: 'single', scope: 'session' },
      },
    }, CollabThread));
    ctx.slots.inject('asuna.collab.work', () => ctx.slots.register({ name: 'asuna.collab.work' }, WorkFragment));

    // ── her tool rows and the action brain's ways to reach her ────────
    function RoleToolRow(props) {
      const t = props.t;
      const disclosure = props.useDisclosure();
      const raw = props.phase === 'start' ? props.block.argsRaw : props.phase === 'result' ? props.block.call?.argsRaw : '';
      const args = parseArgs(raw);
      const { name, said, body: written, parts } = toolRow(props.toolName, args);
      const refused = props.phase === 'result' && props.block.isError;
      const summary = name === 'think' ? firstSentence(said) : typeof said === 'string' ? said : said === undefined ? '' : JSON.stringify(said);
      // A call whose only text is its summary (stay_silent's reason, feel's why…) opens to that text in full when
      // the one-line row really cuts it off at this width; a call with a body opens to the body.
      const line = React.useRef(null);
      const cut = useCut(line, [summary], !disclosure.expanded);       // measured while closed; kept while open
      const body = written || (name !== 'think' && name !== 'speak' && typeof said === 'string' && cut ? said : '');
      const result = props.phase === 'result' ? resultText(props.block) : '';
      const Icon = primitives[TOOL_ICONS[name]] ?? primitives.IconInfoOutlineRegular;
      // Her own words in a tool (a thought, a brief, a note) read as DSH reads reasoning: the compact text, under the
      // title; what speak sent is her speech and reads as speech.
      const spoken = name === 'speak' && parts?.length ? parts.map(part => partLine(t, part)).join('\n\n') : '';
      const detail = [body && h('div', { key: 'body', style: { padding: '4px 0 4px calc(22px + var(--dsh-content-font-delta, 0px))', minWidth: 0 } },
          h(MarkdownText, { text: body, labels: markdownLabels(t), variant: 'compact' })),
        spoken && h('div', { key: 'spoken', style: { padding: '4px 0 4px calc(22px + var(--dsh-content-font-delta, 0px))', minWidth: 0 } },
          h(MarkdownText, { text: spoken, labels: markdownLabels(t) })),
        refused && h('p', { key: 'refused', style: { ...small, color: 'var(--dsw-alias-state-error-primary)' } }, t('tool.refused') + ' · ' + result)]
        .filter(Boolean);
      return h(DisclosureRow, { icon: h(Icon), previewChevron: false,
        title: t('tool.' + name),
        // DSH's own row text: the secondary size, a dot between the title and what the call was about.
        collapsedContent: h('span', { ref: line, style: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
          fontSize: 'var(--dsh-content-font-size-secondary, 13px)',
          ...(refused ? { color: 'var(--dsw-alias-state-error-primary)' } : {}) } },
          h('span', { 'aria-hidden': true, style: { margin: '0 6px', opacity: .6 } }, '·'),
          props.phase === 'preparing' ? t('tool.preparing') : refused ? t('tool.refused') : summary),
        keepContentWhenOpen: true, open: disclosure.expanded, expandable: detail.length > 0,
        expandOnRowClick: true, onToggle: disclosure.toggle }, ...detail);
    }
    for (const name of ROLE_TOOLS) ctx.slots.inject('tool.call.toolview', isolatedRow(ctx, name, () => ctx.slots.register({
      name: 'tool.call.toolview', key: name, locale: NS }, RoleToolRow)));
    // The program's note between a rejected draft and her rewrite, drawn like her tool rows.
    function RepairNote(props) {
      const t = props.t, text = props.node.data.text;
      const [open, setOpen] = React.useState(false);
      const line = React.useRef(null);
      const long = useCut(line, [text], !open);   // opens only when the one-line row really cuts the note off
      return h(DisclosureRow, { icon: h(primitives.IconInfoOutlineRegular), previewChevron: false,
        title: t('repair.title'),
        collapsedContent: h('span', { ref: line, style: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
          fontSize: 'var(--dsh-content-font-size-secondary, 13px)' } },
          h('span', { 'aria-hidden': true, style: { margin: '0 6px', opacity: .6 } }, '·'), text),
        keepContentWhenOpen: true, open, expandable: long, expandOnRowClick: true, onToggle: () => setOpen(value => !value) },
        ...(long ? [h('p', { key: 'note', style: { ...small, whiteSpace: 'pre-wrap' } }, text)] : []));
    }
    ctx.slots.inject('conversation.chat.node', () => ctx.slots.register({
      name: 'conversation.chat.node', key: 'asuna-repair', locale: NS }, RepairNote));

    // ── what she said through speak (ADR-129 D5(a), (b)) ──────────────
    // What a call sent, and each picture by its bytes' hash (a sticker sent again is fetched once), fetched once per
    // page (DSH remounts nodes as the list scrolls); each cache keeps its newest CACHED, the oldest dropped. A failed
    // fetch is kept as null, so the node draws her call's own words; a picture's is not kept by its hash, which
    // another call may still be served.
    const CACHED = 64;
    const sentCache = new Map(), pictureCache = new Map();
    const remembered = (cache, key, fetch, keepFailure = true) => {
      if (!cache.has(key)) {
        const found = fetch().catch(() => null);
        cache.set(key, found);
        if (cache.size > CACHED) cache.delete(cache.keys().next().value);
        if (!keepFailure) found.then(value => { if (value === null && cache.get(key) === found) cache.delete(key); });
      }
      return cache.get(key);
    };
    function useFetched(cache, key, fetch, keepFailure) {
      const [value, setValue] = React.useState(undefined);
      React.useEffect(() => {
        if (!key) return undefined;
        let live = true;
        remembered(cache, key, fetch, keepFailure).then(found => { if (live) setValue(found); });
        return () => { live = false; };
      }, [key]);
      return key ? value : null;
    }
    const spokenStyle = { padding: '4px 0', minWidth: 0 };
    function SpokenWords({ parts, t }) {
      return h('div', { style: spokenStyle },
        h(MarkdownText, { text: parts.map(part => partLine(t, part)).join('\n\n'), labels: markdownLabels(t) }));
    }
    function SpokenPicture({ request, part, t }) {
      const byHash = typeof part.sha256 === 'string' && part.sha256;
      const key = byHash ? 'sha256:' + part.sha256 : [request.session_id, request.operation, request.call_id, part.index].join('|');
      const found = useFetched(pictureCache, key, () => rpc('speakPicture', { request: { ...request, index: part.index } }),
        !byHash);
      if (!found?.data || typeof found.media_type !== 'string') return h(SpokenWords, { parts: [part], t });
      return h('img', { src: 'data:' + found.media_type + ';base64,' + found.data, alt: partLine(t, part),
        style: { display: 'block', maxWidth: 240, maxHeight: 240, borderRadius: 8, margin: '4px 0' } });
    }
    function SpeakNode(props) {
      const t = props.t, data = props.node.data;
      const words = toolRow('speak', data.args).parts;
      const request = data.operation && props.sessionId
        ? { session_id: props.sessionId, operation: data.operation, call_id: data.callId } : null;
      const sent = useFetched(sentCache, request && [request.session_id, request.operation, request.call_id].join('|'),
        () => rpc('speakParts', { request }));
      // While loading, on any error, and for a call with no link to its rows: her call's own words, as today.
      if (!Array.isArray(sent?.parts)) return words.length ? h(SpokenWords, { parts: words, t }) : null;
      if (!sent.parts.length) return null;
      // A part that is not words or a picture (a poke, a reaction) reads as her call wrote it: the same kind's part in
      // the same order; its row's text is the program's words to her.
      const seen = {};
      const asWritten = part => {
        const nth = seen[part.kind] = (seen[part.kind] ?? -1) + 1;
        return words.filter(written => written.kind === part.kind)[nth] ?? { kind: 'text', text: part.text };
      };
      return h('div', null, ...sent.parts.map(part => part.picture
        ? h(SpokenPicture, { key: part.index, request, part, t })
        : h(SpokenWords, { key: part.index, t, parts: [part.kind === 'text' ? { kind: 'text', text: part.text }
          : ['sticker', 'picture'].includes(part.kind) ? part : asWritten(part)] })));
    }
    ctx.slots.inject('conversation.chat.node', () => ctx.slots.register({
      name: 'conversation.chat.node', key: 'asuna-speak', locale: NS }, SpeakNode));

    // ── where a conversation is: the local workspace's name, a group or a DM ──
    // DSH stores workspace titles as plain text: the client gives the words it shows, again on a switch.
    let titledIn;
    const titleWorkspaces = () => {
      const active = ctx.locale.getSnapshot().active;
      if (!active || active === titledIn) return;       // empty while the page is still resolving its language
      titledIn = active;
      rpc('workspaceTitles', { titles: { Local: t('workspace.local') } }).catch(() => { titledIn = undefined; });
      // The names the program gives in the task page and the scheduler session follow this language too.
      rpc('uiLanguage', { locale: active }).catch(() => { titledIn = undefined; });
    };
    ctx.effect(() => ctx.locale.subscribe(titleWorkspaces)); titleWorkspaces();
    // A small mark before each of her platform conversations in the sidebar (DSH's leading row slot).
    const sceneKinds = { value: {}, listeners: new Set(), asked: new Set() };
    const subscribeKinds = listener => { sceneKinds.listeners.add(listener); return () => sceneKinds.listeners.delete(listener); };
    const askKinds = () => {
      const ids = Object.keys(ctx.sessions.list.getSnapshot().byId).filter(id => !sceneKinds.asked.has(id)).slice(0, 500);
      if (!ids.length) return;
      for (const id of ids) sceneKinds.asked.add(id);
      rpc('sessionKinds', { sessionIds: ids }).then(kinds => {
        sceneKinds.value = { ...sceneKinds.value, ...kinds }; for (const listener of sceneKinds.listeners) listener();
      }).catch(() => { for (const id of ids) sceneKinds.asked.delete(id); });
    };
    ctx.effect(() => ctx.sessions.list.subscribe(askKinds)); askKinds();
    function SceneKindMark({ sessionId, t }) {
      const kind = React.useSyncExternalStore(subscribeKinds, () => sceneKinds.value)[sessionId];
      if (kind !== 'group' && kind !== 'dm') return null;
      const Icon = kind === 'group' ? primitives.IconUsersOutlineRegular : primitives.IconUserOutlineRegular;
      const label = t(kind === 'group' ? 'session.group' : 'session.dm');
      return h('span', { title: label, 'aria-label': label, role: 'img',
        style: { display: 'inline-flex', color: 'var(--dsw-alias-label-tertiary)' } }, Icon ? h(Icon, { size: 12 }) : null);
    }
    ctx.slots.inject('sidebar.session.row.leading', () => ctx.slots.register({
      name: 'sidebar.session.row.leading', id: 'asuna-scene-kind', order: 0, locale: NS }, SceneKindMark));

    // ── DSH's permission picker, only where it does something ─────────
    // It sets DSH's shell sandbox and approval policy; her two brains use neither (api.js brainPresets).
    // In their sessions it is not shown; every other session renders DSH's own picker, given the same
    // injection and locale DSH gives it, so nothing about it changes there.
    const brainPresets = { value: new Set(), listeners: new Set() };
    rpc('brainPresets').then(list => {
      brainPresets.value = new Set(list); for (const listener of brainPresets.listeners) listener();
    }).catch(error => ctx.logger?.warn?.(String(error)));
    const subscribePresets = listener => { brainPresets.listeners.add(listener); return () => brainPresets.listeners.delete(listener); };
    const shippedPermission = () => ctx.slots.entries('conversation.input.permission')
      .find(entry => entry.component !== PermissionPicker);
    function PermissionPicker(props) {
      const presets = React.useSyncExternalStore(subscribePresets, () => brainPresets.value);
      const preset = props.useSessions(state => state.byId[props.sessionId]?.projectionValues?.agentPreset);
      if (typeof preset === 'string' && presets.has(preset)) return null;
      const shipped = shippedPermission();
      return shipped ? h(shipped.component, props) : null;
    }
    ctx.slots.inject('conversation.input.permission', () => ctx.slots.register({
      name: 'conversation.input.permission', priority: -1, locale: 'permission.access',
      inject: sessionId => shippedPermission()?.inject?.(sessionId) ?? {},
    }, PermissionPicker));

    // ── DSH's model seat, shown and locked where the program routes (ADR-121) ─────────
    // Every request of her routed sessions takes the program's route (index.js requestRoute), so a model chosen there
    // would last one step. Their seat is DSH's own with DSH's own lock: it names the model and level of the session's
    // selection and does not open. Every other session renders DSH's seat live, with DSH's injection and locale.
    const routedPresets = { value: new Set(), listeners: new Set() };
    rpc('routedPresets').then(list => {
      routedPresets.value = new Set(list); for (const listener of routedPresets.listeners) listener();
    }).catch(error => ctx.logger?.warn?.(String(error)));
    const subscribeRouted = listener => { routedPresets.listeners.add(listener); return () => routedPresets.listeners.delete(listener); };
    const shippedModel = () => ctx.slots.entries('conversation.input.model').find(entry => entry.component !== ModelSeat);
    function ModelSeat(props) {
      const presets = React.useSyncExternalStore(subscribeRouted, () => routedPresets.value);
      const preset = props.useSessions(state => state.byId[props.sessionId]?.projectionValues?.agentPreset);
      const shipped = shippedModel();
      if (!shipped) return null;
      const routed = typeof preset === 'string' && presets.has(preset);
      return h(shipped.component, { ...props, renderSlot: modelLabel, ...(routed ? { locked: true } : {}) });
    }
    // DSH gives `renderSlot` only to the entry that declares the seat's label child (its own entry; a second declaration
    // stops this package from activating). The label renders DSH's own fallback, the model's name and badge: what DSH
    // shows while that child seat has no occupant.
    const modelLabel = (_name, _props, options) => options?.fallback ?? null;
    ctx.slots.inject('conversation.input.model', () => ctx.slots.register({
      name: 'conversation.input.model', priority: -1, locale: 'model',
      inject: sessionId => shippedModel()?.inject?.(sessionId) ?? {},
    }, ModelSeat));

    // ── a turn's trigger, titled in the viewer's language ─────────────
    // DSH titles a turn started by a notice "execution requested"; an Asuna notice says what started it.
    function AsunaTrigger(props) {
      const source = props.node?.data?.source;
      const shipped = ctx.slots.entries('conversation.chat.node')
        .find(entry => entry.options.key === 'turn-trigger' && entry.component !== AsunaTrigger);
      if (!shipped) return null;
      if (source?.kind !== 'asuna' || !source.trigger) return h(shipped.component, props);
      const title = t('trigger.' + source.trigger);
      return h(shipped.component, { ...props, t: (key, params) => key === 'message.trigger.request' ? title : props.t(key, params) });
    }
    ctx.slots.inject('conversation.chat.node', () => ctx.slots.register({
      name: 'conversation.chat.node', key: 'turn-trigger', priority: -1, locale: 'chat',
    }, AsunaTrigger));

    // DSH's max-tokens notice says the reply was cut off and asks for "continue". A Turn whose last
    // stage finished (the platform retried the cut-off attempt itself) was not cut off, so it has no
    // notice; every other Turn, in any session, renders DSH's own notice unchanged.
    function MaxTokensNotice(props) {
      const finish = props.useTurnData('asuna-stage-finish');
      if (finish === 'stop') return null;
      const shipped = ctx.slots.entries('conversation.chat.node')
        .find(entry => entry.options.key === 'turn-max-tokens' && entry.component !== MaxTokensNotice);
      return shipped ? h(shipped.component, props) : null;
    }
    ctx.slots.inject('conversation.chat.node', () => ctx.slots.register({
      name: 'conversation.chat.node', key: 'turn-max-tokens', priority: -1, locale: 'chat',
    }, MaxTokensNotice));
    ctx.slots.inject('conversation.chat.node', () => ctx.slots.register({
      name: 'conversation.chat.node', key: 'asuna-stage', locale: NS,
    }, props => stageLabel(props.t, props.node.data)
      ? h(Pill, { className: brainClass(props.node.data.lane) }, stageLabel(props.t, props.node.data)) : null));
    const injectChat = sessionId => ({ hooks: { chat: ctx.uiConversation.binding(ctx.sessions.binding(sessionId)).target('chat') } });
    function ActiveStage(props) {
      const stage = props.useChat(snapshot => {
        const timeline = snapshot?.timeline;
        const turn = timeline?.turns.get(timeline.turnOrder.at(-1));
        return turn?.status === 'open' ? turn.steps.at(-1)?.data.get('asuna-stage') : undefined;
      });
      return stageLabel(props.t, stage) ? h(Pill, { className: brainClass(stage.lane) }, stageLabel(props.t, stage)) : null;
    }
    ctx.slots.inject('conversation.session.header.actions', () => ctx.slots.register({
      name: 'conversation.session.header.actions', id: 'asuna-active-stage', order: 50, inject: injectChat, locale: NS,
    }, ActiveStage));

  }
  return { apply, isolatedRow, toolRow, stageDefinitions, collabDefinitions, repairDefinitions, speakDefinitions, threadOf, stageIdentity, stageLabel, subscribeInputPolicies, DICTIONARY,
    ACCESS_ROWS, accessEdit,
    inject: ['slots', 'locale', 'sidebarRight', 'sidebarRightTabs', 'connection', 'remote', 'remote:settings', 'remote:credentials', 'configForms',
      'sessions', 'conversation', 'uiConversation', 'uiWorkspace'] };
} });
