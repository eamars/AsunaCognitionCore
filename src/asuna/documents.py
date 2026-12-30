"""Document layer ``doc:<persona>:<slug>`` (ADR-009 ARCHITECTURE §5).

Persona, voice, ledger and working documents are whole revisable texts
stored by section on the existing state_heads/state_revisions ledger (scope
``global-safe``; visibility lives on each section). Package markdown only
seeds a missing head. There is no delete: only operator erasure writes a
tombstone section. A document's head carries its kind, so a reader of one kind
reads only those documents (`DocumentStore.of_kind`).

A running record (JOURNALS) reads and writes the same way, but is stored one row per entry (journal_entries), each
change kept beside its entry (journal_revisions): as one document every write copied the whole record.
"""
from __future__ import annotations

import copy
import json
import re
import unicodedata

from .config import echoed
from .evidence import canonical, sha
from .records import heads as head_records
from .records.view import ANY, View, fenced, is_text, pinned
from .state import Conflict, now

SCOPE = 'global-safe'
VISIBILITIES = ('public', 'owner_private')
INJECTS = ('always', 'on_demand', 'never')
ALWAYS_KINDS = ('persona', 'voice', 'ledger', 'self')
PREAMBLE = '_preamble'
MAX_REVISION_BYTES = 1024 * 1024
FRONT_MATTER = re.compile(r'\A\s*<!--\s*asuna-seed\s+(\{.*?\})\s*-->\s*\n?', re.S)
OPS = ('replace_section', 'append_section', 'set_tags', 'adopt_seed')
WRITE_STAGE_OPS = ('replace_section', 'append_section')
# Running records: one row per entry. As one document, work_log neared the 1 MiB revision limit within a week (about
# 100 KB a day, 45 MB of whole-record copies).
JOURNALS = ('work_log',)
# What she may make a new document (ADR-062): a ledger reaches every turn where it is readable (ledgers_from_program),
# a journal is a running record like work_log (rows), a working document is read by recall.
NEW_KINDS = ('ledger', 'journal', 'working')
# ADR-126 (her wording, agent line 0359): a word the program shows for a kind of document (memory_tiers.STORE_WORDS)
# is never a document's name, and a name she gives that is not a document makes one only when she says which kind.
STORE_WORD_NAME = '「%s」是屏幕上标一类文档的词，不是文档名；这一类的文档：%s。doc 照抄其中一个。'
STORE_WORD_EMPTY = ('「%s」是屏幕上标一类文档的词，不是文档名；这一类还没有文档；要新建就另起一个名字，'
                    '写 kind（journal、ledger 或 working）。')
NEW_NEEDS_KIND = ('「%s」不存在；已有的文档：%s。要新建一本就写 kind（ledger、journal 或 working）；'
                  '要写已有的，照抄它的名字。')
SECTION_KEYS = ('sid', 'heading', 'body', 'body_sha256', 'visibility', 'inject', 'tags', 'entry_date', 'corrects', 'pin')


# ── the owner of the running records' rows (journal_entries, journal_revisions) ──
# Read and written only through these: an entry or a revision as stored (`fields` names what to return; `_id` always
# comes back). None follows the store's rule (ADR-104 section 4): an id or a fence (the persona, the record) given
# None, or a value not of its kind, finds nothing without a read; a value condition (the mutation that last wrote an
# entry, a section, a body's hash) given None finds the rows whose field is null or missing. Views are `View`s, in the
# replaced read's order.
ENTRIES, REVISIONS = 'journal_entries', 'journal_revisions'


def _rows(store, collection, where, by=()):
    by = (by,) if isinstance(by, str) else tuple(by)
    return View(store, collection, where, tuple((path, 1) for path in by))


def _of(persona, slug, pins=None):
    where = fenced({}, {'persona': (persona, is_text), 'slug': (slug, is_text)})
    return pinned(where, {path: (value, is_text) for path, value in (pins or {}).items()})


def entry(store, entry_id, fields=None):
    """A running record's entry by id, or None."""
    return store.collection(ENTRIES).get(entry_id, fields) if is_text(entry_id) else None


def slugs(store, persona):
    """The names of a persona's running records (the values of their entries' `slug`), ascending. A document whose
    rows an import is still making is not one yet: while its head is there it reads as the document
    (DocumentStore._journal_import drops the head last)."""
    where = fenced({}, {'persona': (persona, is_text)})
    names = [] if where is None else store.collection(ENTRIES).group(where, ['slug'], None)
    if not names:
        return names
    held = {row['_id'] for row in head_records.with_prefix(store, f'doc:{persona}:').rows(fields=['_id'])}
    return [name for name in names if name in JOURNALS or f'doc:{persona}:{name}|{SCOPE}' not in held]


def entries(store, persona, slug):
    """View: a running record's entries, in their order (`seq`)."""
    return _rows(store, ENTRIES, _of(persona, slug), 'seq')


def entry_of(store, persona, slug, *, mutation=ANY, fields=None):
    """An entry of a running record (the one this mutation last wrote), or None."""
    return _rows(store, ENTRIES, _of(persona, slug, {'last_mutation': mutation})).first(fields=fields)


def last_entry(store, persona, slug, fields=None):
    """A running record's last entry (the highest `seq`), or None."""
    return _rows(store, ENTRIES, _of(persona, slug), 'seq').first(newest_first=True, fields=fields)


def revision(store, revision_id=None, *, mutation=ANY, fields=None):
    """A running record's revision by id, or the one a mutation id wrote; None when there is none."""
    if mutation is not ANY:
        return _rows(store, REVISIONS, {'mutation_id': mutation} if is_text(mutation) else None).first(fields=fields)
    return store.collection(REVISIONS).get(revision_id, fields) if is_text(revision_id) else None


def revisions(store, persona, slug, *, sid=ANY, sectioned=False):
    """View: a running record's revisions (of this section; `sectioned`: of any section), by `created_at`."""
    from .store.words import Exists
    where = _of(persona, slug, {'sid': sid})
    if sectioned and where is not None:
        where['sid'] = Exists(True)
    return _rows(store, REVISIONS, where, 'created_at')


def revision_of_body(store, persona, slug, sid, body_sha256):
    """The revision of a section whose body had this hash, or None."""
    return _rows(store, REVISIONS, _of(persona, slug, {'sid': sid, 'body_sha256': body_sha256})).first()


def last_revision(store, persona, slug, fields=None):
    """A running record's newest revision (by `created_at`, then `_id`), or None."""
    return _rows(store, REVISIONS, _of(persona, slug), ('created_at', '_id')).first(newest_first=True, fields=fields)


def save_entry(store, row, **kwargs):
    """The revisioned write of an entry (`Store.put`: `expected`, `stream`)."""
    return store.put(ENTRIES, row, **kwargs)


def save_revision(store, row, **kwargs):
    """The write of a running record's revision (`Store.put`)."""
    return store.put(REVISIONS, row, **kwargs)


class DocumentError(ValueError):
    """A refused document operation; ``code`` is the stable reason."""
    def __init__(self, code, detail=''):
        super().__init__(code + (': ' + detail if detail else ''))
        self.code, self.detail = code, detail


def stale(slug):
    """A Conflict message for a document someone else wrote between her read and her write."""
    return 'BASE_REVISION_STALE: 「%s」刚被改过（不是你的错）；先 recall 读最新的那一节，再改一次' % slug


def missing_section(slug, sid, sections):
    sids = [s['sid'] for s in sections]
    listed = '、'.join(sids[:30]) + ('…' if len(sids) > 30 else '')
    return ('「%s」里没有 section「%s」' % (slug, sid) if sid else '没写 section') + (
        '；有的是：%s，照抄一个' % listed if sids else '；这份文档还没有节，用 append_section 开第一节')


def named_section(sections, wanted):
    """The section she names: by its sid, by its heading as written, or by a heading whose slug only it has (a
    remembered heading with other punctuation still finds it). None when nothing, or more than one, fits."""
    if not wanted:
        return None
    wanted = str(wanted)
    for key in ('sid', 'heading'):
        found = [s for s in sections if s.get(key) == wanted]
        if len(found) == 1:
            return found[0]
    found = [s for s in sections if slugify(s.get('heading') or '') == slugify(wanted)]
    return found[0] if len(found) == 1 else None


def _named_by_program(slug):
    """A document whose name the program gives, made by her first write without a kind: her self and core, a group's
    notes (and the retired person files, refused where they are made)."""
    from .memory_tiers import SELF_DOCS
    return slug in SELF_DOCS or str(slug).startswith(('group:', 'dossier:'))


def _bad_tag(field, value, allowed):
    return '%s「%s」不行，只能是 %s' % (field, value, ' 或 '.join(allowed))


def slugify(heading: str) -> str:
    """GitHub-style: lowercase, drop punctuation, spaces to hyphens (CJK kept)."""
    text = unicodedata.normalize('NFKC', heading).strip().lower()
    text = ''.join(ch for ch in text if ch.isalnum() or ch in ' -_' or unicodedata.category(ch).startswith('M'))
    return re.sub(r'\s', '-', text) or 'section'


def unique_sid(base: str, taken) -> str:
    sid, n = base, 1
    while sid in taken:
        n += 1
        sid = f'{base}-{n}'
    return sid


def _checked_tags(tags):
    """Free tags, except `place:` ones (ADR-032), which must name a place: a typo there would hide a rule silently."""
    from .visibility import PLACES, PLACE_TAG
    tags = list(tags)
    for tag in tags:
        if str(tag).startswith(PLACE_TAG) and str(tag)[len(PLACE_TAG):] not in PLACES:
            raise DocumentError('DOC_TAGS_INVALID', '「%s」不是地方：place: 后面只能写 %s（home 家里、peer 旧居那类桥接线、'
                                'group 群里、dm 别人的私聊）；不写 place: 就是 visibility 让读的地方都带' % (tag, '、'.join(PLACES)))
    return tags


def _pin(section, intent):
    """A group-notes section she pins never folds when the notes are over their limit (ADR-096); unpinned, the field
    goes."""
    if intent.get('pin') is True:
        section['pin'] = True
    elif intent.get('pin') is False:
        section.pop('pin', None)


def _section(sid, heading, body, *, visibility, inject, tags=(), entry_date=None):
    value = {'sid': sid, 'heading': heading, 'body': body, 'visibility': visibility, 'inject': inject,
             'tags': list(tags), 'body_sha256': sha(body.encode())}
    if entry_date:
        value['entry_date'] = entry_date
    return value


def parse_markdown(text: str, kind: str):
    """(front_matter, sections) from seed markdown split on '##'; deterministic sids."""
    front = {}
    match = FRONT_MATTER.match(text)
    if match:
        front = json.loads(match.group(1))
        text = text[match.end():]
    # Package seeds are public by default (§2.2).
    default_visibility = front.get('visibility', 'public')
    default_inject = front.get('inject', 'always' if kind in ALWAYS_KINDS else 'on_demand')
    default_tags = front.get('tags', [])
    parts = re.split(r'(?m)^## +(.*)$', text)
    raw = [(None, parts[0])] + [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]
    sections, taken = [], set()
    for heading, body in raw:
        body = body.strip('\n')
        if heading is None:
            if not body.strip():
                continue
            sid = PREAMBLE
        else:
            sid = unique_sid(slugify(heading), taken)
        taken.add(sid)
        override = (front.get('sections') or {}).get(sid, {})
        sections.append(_section(sid, heading or '', body,
                                 visibility=override.get('visibility', default_visibility),
                                 inject=override.get('inject', default_inject),
                                 tags=override.get('tags', default_tags),
                                 entry_date=override.get('entry_date')))
    unknown = sorted(set(front.get('sections') or {}) - taken)
    return front, sections, unknown


def render_markdown(sections) -> str:
    out = []
    for section in sections:
        out.append(section['body'] if section['sid'] == PREAMBLE else '## ' + section['heading'] + '\n' + section['body'])
    return '\n'.join(out)


class DocumentStore:
    def __init__(self, store, persona: str):
        self.store, self.persona = store, persona
        self._journals = None    # the running records' names as `slugs()` last read them, while this instance lives

    def entity(self, slug):
        return f'doc:{self.persona}:{slug}'

    def key(self, slug):
        return self.entity(slug) + '|' + SCOPE

    def is_journal(self, slug):
        """A running record: work_log, or a document she made with kind journal (it has rows, never a head). Once
        `slugs()` has run on this instance, the answer comes from the names that read grouped (and the records this
        instance started since); before, from a read of one entry."""
        if slug in JOURNALS:
            return True
        if self._journals is not None:
            return slug in self._journals
        # A document an import is making rows of stays the document until its head goes (`slugs`).
        return bool(entry_of(self.store, self.persona, slug, fields=['_id'])) and not head_records.head(
            self.store, self.key(slug), ['_id'])

    def head(self, slug):
        if self.is_journal(slug):
            revision_id, content = self._journal_read(slug)
            return ({'_id': self.key(slug), 'revision_id': revision_id}, {'content': content}) if content else None
        return head_records.current(self.store, self.entity(slug), SCOPE)

    def read(self, slug):
        """(revision id, content) or (None, None)."""
        if self.is_journal(slug):
            return self._journal_read(slug)
        pair = self.head(slug)
        return (pair[0]['revision_id'], pair[1]['content']) if pair else (None, None)

    def revision(self, revision_id):
        return head_records.revision(self.store, revision_id)

    def slugs(self, prefix=''):
        rows = head_records.with_prefix(self.store, f'doc:{self.persona}:' + prefix).rows(fields=['_id'])
        found = {row['_id'][len(f'doc:{self.persona}:'):-len('|' + SCOPE)] for row in rows}
        self._journals = set(slugs(self.store, self.persona))
        found |= {slug for slug in self._journals if slug.startswith(prefix)}
        return sorted(found)

    def of_kind(self, kind):
        """[(slug, revision id, content)] of the documents of this kind, by slug: the heads of that kind read once
        (a head carries its document's kind, `_commit`), then their revisions only. A running record has no head
        and is never one."""
        prefix = f'doc:{self.persona}:'
        heads = {row['_id'][len(prefix):-len('|' + SCOPE)]: row['revision_id']
                 for row in head_records.with_prefix(self.store, prefix, kind=kind).rows(fields=['revision_id'])
                 if row['_id'].endswith('|' + SCOPE)}
        heads = {slug: revision_id for slug, revision_id in heads.items() if slug not in JOURNALS}
        stored = {row['_id']: row.get('content') for row in
                  head_records.revisions(self.store, list(heads.values())).rows(fields=['content'])} if heads else {}
        return [(slug, heads[slug], stored[heads[slug]]) for slug in sorted(heads)
                if (stored.get(heads[slug]) or {}).get('kind') == kind]

    # ── running records (JOURNALS): one row per entry ───────────────
    def _journal_import(self, slug):
        """A record kept as one document before it became rows moves into rows once; its old revisions stay. Until its
        head goes, last, every reader still reads the document (`slugs`, `is_journal`), so a stopped import leaves the
        document whole. The head is dropped only while it still names the revision the rows were made from: a write of
        the document during the import keeps the head, and the next import brings the rows an earlier import made to
        the head's revision (rows written since through the record are left as they are). Its entries then get their
        tier rows (memory_tiers.Tiers.written), placed as sync places them and dated by each entry's own times. True
        when the head went, False when it was kept, None when there was none."""
        head = head_records.head(self.store, self.key(slug))
        if not head:
            return None
        mutation = 'import:' + head['revision_id']
        last = head_records.revision(self.store, head['revision_id']) or {}
        at = last.get('created_at') or now()
        times = self._section_times(slug)
        for seq, section in enumerate((last.get('content') or {}).get('sections') or [], 1):
            entry_id = self._journal_entry_id(slug, section['sid'])
            created, updated = times.get(section['sid'], (at, at))
            fields = {k: section[k] for k in SECTION_KEYS if k in section}
            stored = entry(self.store, entry_id)
            if not stored:
                save_entry(self.store, {
                    '_id': entry_id, 'persona': self.persona, 'slug': slug, 'seq': seq, 'scope_key': SCOPE,
                    **fields, 'created_at': created, 'updated_at': updated, 'last_mutation': mutation},
                    stream='doc:import:' + slug)
            elif (str(stored.get('last_mutation') or '').startswith('import:') and stored['last_mutation'] != mutation
                  and any(stored.get(k) != section.get(k) for k in SECTION_KEYS)):
                save_entry(self.store, {**{k: v for k, v in stored.items() if k not in SECTION_KEYS}, **fields,
                                        'updated_at': updated, 'last_mutation': mutation},
                           expected=stored['revision'], stream='doc:import:' + slug)
        if not revision(self.store, head['revision_id']):
            save_revision(self.store, {
                '_id': head['revision_id'], 'mutation_id': 'import:' + head['revision_id'], 'persona': self.persona,
                'slug': slug, 'op': 'import', 'reason': 'one document became one row per entry', 'author': 'program',
                'scope_key': SCOPE, 'created_at': now()}, stream='doc:import:' + slug)
        # The document's head goes; its revisions stay as they were (the record before rows).
        if not head_records.drop_head(self.store, head['_id'], revision_id=head['revision_id']):
            return False
        self.store.audit('doc:import:' + slug, 'journal.imported', {'entity': self.entity(slug),
                         'from_revision': head['revision_id']}, SCOPE)
        from . import memory_tiers
        # ADR-117 B3: its entries have their tier rows without a turn's sync (a running record's: at hand).
        dated = {row['sid']: (row.get('created_at'), row.get('updated_at')) for row in
                 entries(self.store, self.persona, slug).rows(fields=['sid', 'created_at', 'updated_at'])}
        memory_tiers.Tiers(self.store, self.persona).written(slug, {'op': 'import'}, None,
                                                             self._journal_read(slug)[1], dated=dated)
        return True

    def _section_times(self, slug):
        """When each section of a record kept as one document first appeared and when its text last changed, from the
        document's revisions: {sid: (created_at, updated_at)}."""
        times = {}
        for written in head_records.history(self.store, self.key(slug)).rows(
                fields=['created_at', 'content.sections.sid', 'content.sections.body_sha256']):
            for section in (written.get('content') or {}).get('sections') or []:
                created, updated, text = times.get(section['sid'], (written['created_at'],) * 2 + (None,))
                if section.get('body_sha256') != text:
                    updated, text = written['created_at'], section.get('body_sha256')
                times[section['sid']] = (created, updated, text)
        return {sid: (created, updated) for sid, (created, updated, _) in times.items()}

    def _journal_entry_id(self, slug, sid):
        return 'journal:' + sha(canonical([self.persona, slug, sid]))[:32]

    def _journal_read(self, slug):
        self._journal_import(slug)
        rows = entries(self.store, self.persona, slug).rows()
        if not rows:
            return None, None
        last = last_revision(self.store, self.persona, slug, ['_id'])
        return (last or {}).get('_id'), {'kind': 'journal', 'title': slug, 'source': {'origin': 'asuna'},
                                         'sections': [{k: row[k] for k in SECTION_KEYS if k in row} for row in rows]}

    def _journal_apply(self, slug, intent, body, *, base_revision_id, author, mutation_id):
        """One write intent on a running record: only the entry it names is written."""
        op = intent.get('op')
        done = revision(self.store, mutation=mutation_id)
        if done:
            return done                                    # the same intent already committed (crash recovery)
        revision_id, content = self._journal_read(slug)
        sections = (content or {}).get('sections') or []
        by_sid = {s['sid']: s for s in sections}
        written = entry_of(self.store, self.persona, slug, mutation=mutation_id)
        if not written:
            if revision_id != base_revision_id:
                raise Conflict(stale(slug))
            if op == 'adopt_seed':
                raise DocumentError('DOC_OP_NOT_ALLOWED', '「%s」是流水记录：补一节用 append_section，改一节用 replace_section'
                                    % slug)
            if op in WRITE_STAGE_OPS and (not isinstance(body, str) or not body.strip()):
                raise DocumentError('DOC_BODY_REQUIRED', '%s 的 content 是空的' % op)
            if body is not None and len(body.encode()) > MAX_REVISION_BYTES:
                raise DocumentError('DOC_REVISION_TOO_LARGE', '这一节有 %d 字节，上限 %d 字节；拆成几节写'
                                    % (len(body.encode()), MAX_REVISION_BYTES))
            if op == 'append_section':
                heading = intent.get('heading') or ''
                if not heading.strip():
                    raise DocumentError('DOC_HEADING_REQUIRED', 'append_section 要写 heading（新节的标题）')
                visibility = intent.get('visibility') or 'owner_private'
                inject = intent.get('inject') or 'on_demand'
                for field, value, allowed in (('visibility', visibility, VISIBILITIES), ('inject', inject, INJECTS)):
                    if value not in allowed:
                        raise DocumentError('DOC_TAGS_INVALID', _bad_tag(field, value, allowed))
                section = _section(unique_sid(slugify(heading), by_sid), heading, body, visibility=visibility,
                                   inject=inject, tags=_checked_tags(intent.get('tags') or []),
                                   entry_date=intent.get('entry_date'))
                last = last_entry(self.store, self.persona, slug, ['seq'])
                written = save_entry(self.store, {
                    '_id': self._journal_entry_id(slug, section['sid']), 'persona': self.persona, 'slug': slug,
                    'seq': (last or {}).get('seq', 0) + 1, 'scope_key': SCOPE,
                    **{k: section[k] for k in SECTION_KEYS if k in section},
                    'created_at': now(), 'updated_at': now(), 'last_mutation': mutation_id}, stream='doc:' + mutation_id)
                if self._journals is not None:
                    self._journals.add(slug)          # a record this instance starts is one from here on
            else:
                target = named_section(sections, intent.get('sid'))
                if not target:
                    raise DocumentError('DOC_SECTION_NOT_FOUND', missing_section(slug, intent.get('sid'), sections))
                if op == 'replace_section' and intent.get('body_sha256') and intent['body_sha256'] != target['body_sha256']:
                    raise Conflict(stale(slug))
                row = entry(self.store, self._journal_entry_id(slug, target['sid']))
                changed = dict(row)
                if op == 'replace_section':
                    changed.update(body=body, body_sha256=sha(body.encode()))
                for field, allowed in (('visibility', VISIBILITIES), ('inject', INJECTS)):
                    if intent.get(field) is not None:
                        if intent[field] not in allowed:
                            raise DocumentError('DOC_TAGS_INVALID', _bad_tag(field, intent[field], allowed))
                        changed[field] = intent[field]
                if intent.get('tags') is not None:
                    changed['tags'] = _checked_tags(intent['tags'])
                changed.update(updated_at=now(), last_mutation=mutation_id)
                written = save_entry(self.store, changed, expected=row['revision'], stream='doc:' + mutation_id)
        return save_revision(self.store, {
            '_id': sha(canonical({'mutation_id': mutation_id, 'entity': self.entity(slug)})), 'mutation_id': mutation_id,
            'persona': self.persona, 'slug': slug, 'entry_id': written['_id'], 'sid': written['sid'], 'op': op,
            'body': written.get('body'), 'visibility': written.get('visibility'),     # who may read this text later
            'reason': intent.get('reason'), 'author': author, 'parent_revision_id': revision_id,
            'scope_key': SCOPE, 'created_at': now()}, stream='doc:' + mutation_id)

    def store_word(self, name):
        """DOC_NAME_IS_A_STORE_WORD when `name` is a word shown for a kind of document, else None (ADR-126). The
        documents listed are the ones of that kind, never one named by such a word (a document made by one before
        this rule stays as history, unnamed)."""
        from .memory_tiers import STORE_WORDS
        stores = {word: store for store, word in STORE_WORDS.items() if word != store}
        if name not in stores:
            return None
        store, words = stores[name], set(stores)
        if store in ('persona', 'voice', 'self', 'core'):
            names = [store] if self.read(store)[1] is not None else []
        elif store == 'group_notes':
            names = ['group_notes']
        elif store == 'ledger':
            names = [slug for slug, _, _ in self.of_kind('ledger')]
        else:
            names = [slug for slug in self.slugs() if self.is_journal(slug)]
        names = [slug for slug in names if slug not in words]
        return DocumentError('DOC_NAME_IS_A_STORE_WORD', STORE_WORD_NAME % (name, '、'.join(names)) if names
                             else STORE_WORD_EMPTY % name)

    def _own_slugs(self):
        """Her documents by name, for a refusal (a group's notes are written as group_notes there); a name that is a
        word shown for a kind of document is not one of them (ADR-126)."""
        from .memory_tiers import STORE_WORDS
        words = {word for store, word in STORE_WORDS.items() if word != store}
        names = [slug for slug in self.slugs() if not slug.startswith(('group:', 'dossier:')) and slug not in words]
        return '、'.join(names[:30]) + ('…' if len(names) > 30 else '') if names else '还没有'

    # ── writes ─────────────────────────────────────────────────────
    def not_running_record(self, slug, head=ANY):
        """Refuse a whole-document write to a running record (DOC_IS_RUNNING_RECORD): its rows are what every reader
        reads, and a head written for it would hide them. A document whose rows an import is still making has its
        head and is still a document."""
        head = head_records.head(self.store, self.key(slug), ['_id']) if head is ANY else head
        if not head and (slug in JOURNALS or entry_of(self.store, self.persona, slug, fields=['_id'])):
            raise DocumentError('DOC_IS_RUNNING_RECORD', '「%s」是流水记录，一条一行；不再写成一整份文档' % slug)

    def _commit(self, slug, content, *, base_revision_id, reason, author, mutation_id, sources=(), extra=None):
        size = len(json.dumps(content, ensure_ascii=False).encode())
        if size > MAX_REVISION_BYTES:
            raise DocumentError('DOC_REVISION_TOO_LARGE', '「%s」写完有 %d 字节，上限 %d 字节；精简，或把一部分写进另一份文档'
                                % (slug, size, MAX_REVISION_BYTES))
        existing = head_records.by_mutation(self.store, mutation_id)
        if existing:
            if existing.get('entity_key') != self.key(slug) or existing['content'] != content:
                raise Conflict('MUTATION_ID_CONTENT_CHANGED')
            return existing
        head = head_records.head(self.store, self.key(slug))
        self.not_running_record(slug, head)
        current = head['revision_id'] if head else None
        if current != base_revision_id:
            self.store.audit('doc:' + mutation_id, 'state.conflict', {'entity': self.entity(slug),
                             'base_revision_id': base_revision_id, 'reason': 'BASE_REVISION_STALE'}, SCOPE)
            raise Conflict(stale(slug))
        revision_id = sha(canonical({'mutation_id': mutation_id, 'entity': self.entity(slug)}))
        written = head_records.save_revision(self.store, {
            '_id': revision_id, 'mutation_id': mutation_id, 'entity_key': self.key(slug), 'scope_key': SCOPE,
            'content': content, 'source_ids': list(sources), 'parent_revision_id': current, 'reason': reason,
            'author': author, 'created_at': now(), **(extra or {})}, stream='doc:' + mutation_id)
        try:
            # The head carries the document's kind, so a reader of one kind (`of_kind`) reads only its heads.
            if head:
                head_records.save_head(self.store, {**head, 'revision_id': revision_id, 'kind': content.get('kind')},
                                       expected=head['revision'], stream='doc:' + mutation_id)
            else:
                head_records.save_head(self.store, {'_id': self.key(slug), 'scope_key': SCOPE,
                                                    'revision_id': revision_id, 'kind': content.get('kind')},
                                       stream='doc:' + mutation_id)
        except Conflict:
            self.store.audit('doc:' + mutation_id, 'state.conflict', {'entity': self.entity(slug),
                             'base_revision_id': base_revision_id, 'reason': 'BASE_REVISION_STALE'}, SCOPE)
            raise Conflict(stale(slug)) from None
        return written

    def seed(self, slug, kind, text, *, path=None, title=None, subject=None):
        """Import a package seed only when the head is missing (package upgrades never overwrite)."""
        if self.head(slug):
            return None
        front, sections, unknown = parse_markdown(text, kind)
        content = {'kind': kind, 'title': title or front.get('title') or slug, 'sections': sections,
                   'source': {'origin': 'seed', 'path': path, 'sha256': sha(text.encode())}}
        if subject:
            content['subject'] = subject
        revision = self._commit(slug, content, base_revision_id=None, reason='package seed', author='seed',
                                mutation_id=f'seed:{self.persona}:{slug}', extra={'seed_unknown_sids': unknown} if unknown else None)
        return revision

    def problems(self, slug, intent, body=None, *, budget=None):
        """Every problem this write would meet before anything is written, as [DocumentError] (ADR-108 D4b): the intent's
        own fields, then the document's state, then the budget on the document the write would leave. `apply` stays the
        authority and refuses at the first it meets; this finds them together. A check whose input an earlier problem
        spoiled is not run on a guess: the section's tags when the section is not found, the budget unless the rest is
        clean. The reason's length is the caller's (it is her prose)."""
        op = intent.get('op')
        if op not in OPS or op == 'adopt_seed':
            return [DocumentError('DOC_OP_UNKNOWN', ('没写 do' if op is None else 'do「%s」不认识' % echoed(op))
                                  + '；do 是 replace_section、append_section、set_tags 或 adopt_seed')]
        found, kind = [], intent.get('kind')
        if kind is not None and kind not in NEW_KINDS:
            found.append(DocumentError('DOC_KIND_INVALID', _bad_tag('kind', kind, NEW_KINDS)))
        if op in WRITE_STAGE_OPS and (not isinstance(body, str) or not body.strip()):
            found.append(DocumentError('DOC_BODY_REQUIRED', '%s 的 content 是空的' % op))
        if op == 'append_section' and not (intent.get('heading') or '').strip():
            found.append(DocumentError('DOC_HEADING_REQUIRED', 'append_section 要写 heading（新节的标题）'))
        for field, allowed in (('visibility', VISIBILITIES), ('inject', INJECTS)):
            if intent.get(field) is not None and intent[field] not in allowed:
                found.append(DocumentError('DOC_TAGS_INVALID', _bad_tag(field, intent[field], allowed)))
        if intent.get('tags') is not None:
            try:
                _checked_tags(intent['tags'])
            except DocumentError as error:
                found.append(error)
        journal = self.is_journal(slug)
        revision_id, content = self.read(slug)
        if journal and op == 'adopt_seed':
            found.append(DocumentError('DOC_OP_NOT_ALLOWED', '「%s」是流水记录：补一节用 append_section，改一节用 replace_section' % slug))
            return found
        sections = []
        word = self.store_word(slug)
        if word:
            return [*found, word]
        if content is None:
            if op != 'append_section':
                found.append(DocumentError('DOC_NOT_FOUND', '「%s」不存在；已有的文档：%s' % (slug, self._own_slugs())))
            elif kind is None and not _named_by_program(slug):
                found.append(DocumentError('DOC_NEW_NEEDS_KIND', NEW_NEEDS_KIND % (slug, self._own_slugs())))
            elif slug.startswith('dossier:'):
                found.append(DocumentError('DOC_OP_NOT_ALLOWED', '人物档案不再使用；对一个人的理解用 understand_person 写'))
        else:
            sections = content['sections']
            if content['kind'] == 'contract':
                return [*found, DocumentError('DOC_OP_NOT_ALLOWED', '「%s」是只读的约定文档，哪种操作都改不了；重试也一样' % slug)]
            if kind is not None and kind != content['kind'] and not journal:
                found.append(DocumentError('DOC_KIND_FIXED', '「%s」已经是 %s；kind 只在新建文档时选，建好就不改' % (slug, content['kind'])))
        if op in ('replace_section', 'set_tags') and (content is not None or journal):
            if not named_section(sections, intent.get('sid')):
                found.append(DocumentError('DOC_SECTION_NOT_FOUND', missing_section(slug, intent.get('sid'), sections)))
        if not found and budget and not journal:
            try:
                # The reason is the caller's to judge; the budget measures what the write will carry, whatever it says.
                self.apply(slug, {**intent, 'reason': 'check'}, body, base_revision_id=revision_id, author='check',
                           mutation_id='check:' + slug, budget=budget, dry=True)
            except DocumentError as error:
                found.append(error)
        return found

    def apply(self, slug, intent, body=None, *, base_revision_id, author, mutation_id, budget=None, dry=False):
        """One write intent. ``budget(slug, new_content, intent)`` may refuse growth (PERSONA_RENDER_OVER_BUDGET,
        NOTE_OVER_LIMIT); it sees the intent, so it measures what the write will carry (carried.gate). ``dry``: run every
        check including the budget and write nothing (`problems` uses it); the document it would leave comes back."""
        op = intent.get('op')
        if op not in OPS or op == 'adopt_seed':
            raise DocumentError('DOC_OP_UNKNOWN', ('没写 do' if op is None else 'do「%s」不认识' % echoed(op))
                                + '；do 是 replace_section、append_section、set_tags 或 adopt_seed')
        reason = intent.get('reason')
        if not isinstance(reason, str) or not 1 <= len(reason) <= 2000:
            raise DocumentError('DOC_REASON_REQUIRED', 'why %d 字，上限 2000 字' % len(reason)
                                if isinstance(reason, str) and reason else 'why 没写')
        kind = intent.get('kind')
        if kind is not None and kind not in NEW_KINDS:
            raise DocumentError('DOC_KIND_INVALID', _bad_tag('kind', kind, NEW_KINDS))
        word = self.store_word(slug)
        if word:
            raise word
        if self.is_journal(slug) or (kind == 'journal' and op == 'append_section' and self.read(slug)[1] is None):
            if kind not in (None, 'journal'):
                raise DocumentError('DOC_KIND_FIXED', '「%s」已经是 journal；kind 只在新建文档时选，建好就不改' % slug)
            return self._journal_apply(slug, intent, body, base_revision_id=base_revision_id, author=author,
                                       mutation_id=mutation_id)
        replay = head_records.by_mutation(self.store, mutation_id)
        if replay and replay.get('entity_key') == self.key(slug):
            return replay                      # the same intent already committed (crash recovery)
        revision_id, content = self.read(slug)
        if revision_id != base_revision_id:
            raise Conflict(stale(slug))
        if content is None:
            if op != 'append_section':
                raise DocumentError('DOC_NOT_FOUND', '「%s」不存在；已有的文档：%s' % (slug, self._own_slugs()))
            if kind is None and not _named_by_program(slug):
                raise DocumentError('DOC_NEW_NEEDS_KIND', NEW_NEEDS_KIND % (slug, self._own_slugs()))
            if slug.startswith('dossier:'):
                # Person files are retired: what she knows about someone lives with that person (understand_person).
                raise DocumentError('DOC_OP_NOT_ALLOWED', '人物档案不再使用；对一个人的理解用 understand_person 写')
            from . import memory_tiers
            if slug in memory_tiers.SELF_DOCS:
                kind = 'self'                    # ADR-062: her self descriptions as documents of items
            content = {'kind': kind or 'working', 'title': slug, 'sections': [], 'source': {'origin': 'asuna'}}
        elif kind is not None and kind != content['kind']:
            raise DocumentError('DOC_KIND_FIXED', '「%s」已经是 %s；kind 只在新建文档时选，建好就不改'
                                % (slug, content['kind']))
        content = copy.deepcopy(content)
        kind, sections = content['kind'], content['sections']
        if kind == 'contract':
            raise DocumentError('DOC_OP_NOT_ALLOWED', '「%s」是只读的约定文档，哪种操作都改不了；重试也一样' % slug)
        by_sid = {s['sid']: s for s in sections}
        if op in WRITE_STAGE_OPS and (not isinstance(body, str) or not body.strip()):
            raise DocumentError('DOC_BODY_REQUIRED', '%s 的 content 是空的' % op)
        if op == 'replace_section':
            target = named_section(sections, intent.get('sid'))
            if not target:
                raise DocumentError('DOC_SECTION_NOT_FOUND', missing_section(slug, intent.get('sid'), sections))
            if intent.get('body_sha256') and intent['body_sha256'] != target['body_sha256']:
                raise Conflict(stale(slug))
            target.update(body=body, body_sha256=sha(body.encode()))
            # Tags given with a rewrite are meant (owner 2026-10-06: she passed visibility here twice and the receipt
            # said written while the tags stayed); they apply as set_tags would.
            for field, allowed in (('visibility', VISIBILITIES), ('inject', INJECTS)):
                if intent.get(field) is not None:
                    if intent[field] not in allowed:
                        raise DocumentError('DOC_TAGS_INVALID', _bad_tag(field, intent[field], allowed))
                    target[field] = intent[field]
            if intent.get('tags') is not None:
                target['tags'] = _checked_tags(intent['tags'])
            _pin(target, intent)
        elif op == 'append_section':
            heading = intent.get('heading') or ''
            if not heading.strip():
                raise DocumentError('DOC_HEADING_REQUIRED', 'append_section 要写 heading（新节的标题）')
            tags = _checked_tags(intent.get('tags') or [])
            # Her self descriptions are read wherever she is, as current_self was.
            visibility = intent.get('visibility') or ('public' if kind == 'self' else 'owner_private')
            inject = intent.get('inject') or ('always' if kind in ALWAYS_KINDS else 'on_demand')
            if visibility not in VISIBILITIES:
                raise DocumentError('DOC_TAGS_INVALID', _bad_tag('visibility', visibility, VISIBILITIES))
            if inject not in INJECTS:
                raise DocumentError('DOC_TAGS_INVALID', _bad_tag('inject', inject, INJECTS))
            section = _section(unique_sid(slugify(heading), by_sid), heading, body, visibility=visibility,
                               inject=inject, tags=tags, entry_date=intent.get('entry_date'))
            _pin(section, intent)
            sections.append(section)
        elif op == 'set_tags':
            target = named_section(sections, intent.get('sid'))
            if not target:
                raise DocumentError('DOC_SECTION_NOT_FOUND', missing_section(slug, intent.get('sid'), sections))
            for field, allowed in (('visibility', VISIBILITIES), ('inject', INJECTS)):
                if field in intent:
                    if intent[field] not in allowed:
                        raise DocumentError('DOC_TAGS_INVALID', _bad_tag(field, intent[field], allowed))
                    target[field] = intent[field]
            if 'tags' in intent:
                target['tags'] = _checked_tags(intent['tags'])
            _pin(target, intent)
        if budget:
            budget(slug, content, intent)
        if dry:
            return content
        return self._commit(slug, content, base_revision_id=base_revision_id, reason=reason, author=author,
                            mutation_id=mutation_id)

    def adopt_seed(self, slug, kind, text, *, base_revision_id, author, mutation_id, reason='adopt package seed',
                   budget=None):
        """Merge a newer package seed by sid; sections both sides changed are listed, never overwritten. ``budget``
        is the same gate as apply's."""
        revision_id, content = self.read(slug)
        if content is None:
            if budget:
                # A new document from the seed is measured as it will land, as every other write through this gate is.
                budget(slug, {'kind': kind, 'sections': parse_markdown(text, kind)[1]}, {'op': 'adopt_seed'})
            return {'state': 'seeded', 'revision': self.seed(slug, kind, text)}
        if revision_id != base_revision_id:
            raise Conflict(stale(slug))
        seed_rev = head_records.by_mutation(self.store, f'seed:{self.persona}:{slug}')
        seeded = {s['sid']: s for s in (seed_rev['content']['sections'] if seed_rev else [])}
        _, incoming, _ = parse_markdown(text, kind)
        content = copy.deepcopy(content)
        current = {s['sid']: s for s in content['sections']}
        conflicts, changed = [], []
        for section in incoming:
            mine = current.get(section['sid'])
            if mine is None:
                content['sections'].append(section); changed.append(section['sid'])
            elif mine['body_sha256'] == section['body_sha256']:
                continue
            elif seeded.get(section['sid'], {}).get('body_sha256') == mine['body_sha256']:
                mine.update(body=section['body'], body_sha256=section['body_sha256']); changed.append(section['sid'])
            else:
                conflicts.append(section['sid'])
        if not changed:
            return {'state': 'unchanged', 'conflicts': conflicts}
        if budget:
            budget(slug, content, {'op': 'adopt_seed'})
        revision = self._commit(slug, content, base_revision_id=base_revision_id, reason=reason, author=author,
                                mutation_id=mutation_id)
        return {'state': 'updated', 'changed': changed, 'conflicts': conflicts, 'revision_id': revision['_id']}
