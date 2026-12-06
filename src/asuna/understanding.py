"""Her understanding of a person, in two layers (owner 2026-10-08, with her wording).

- The person layer: one record per person (`relationship:<canonical person>|person`), shown wherever she meets
  them. What she thinks holds of them anywhere.
- The here layer: one record per person and conversation (`relationship:<person>|scene:<scene>`, as before), shown
  only there. How they are in this place; someone may speak differently in one group than in another.

She chooses the layer each time she writes (`understand_person`). The program does not filter what goes where: the
note gives her three questions to ask on the spot, and the person layer always opens with the line that it is only
part of them. Each person-layer revision records where it was written; it is read with that conversation's name and
the time (a timestamp field, shown on the local clock).

In groups (ADR-082) she reads the room by people: each layer carries her one line for herself (`short`, written with
the body). The person who starts a turn, and anyone whose @ or reply to her waits behind it, come in as an entry
(`group_people`: familiarity, stance, the shorts); the full layers come with `recall`'s `person` (`read`), and at home
「名单」 lists everyone she has written (`listing`). A layer written before shorts shows its body in the short's place.
One-to-one conversations keep the `relationship` block as before.
"""
from __future__ import annotations

from .records import scenes as scene_records
from .records import messages as message_records
from .records import heads as head_records
from . import clock
from .config import echoed
from .context_budget import SINGLE_BODY_CHARS

PERSON_SCOPE = 'person'
NO_PERSON = '你还没写过这个人在哪儿都成立的那一层。'
NO_HERE = '你还没写过这个人在这里是什么样。'
LENGTH = '当前 %d／%d 字'            # a layer's text against the most a layer holds, beside it wherever she reads it
PART = '这只是这个人的一部分，不是全部'
PART_ELSEWHERE = '；你在另外 %d 个对话里还各有一份这个人在那儿的样子，这里看不到'
ASK = ('写之前当场问自己三句：① 这条换个群还成立吗？成立才写进 person（人那层），不成立写 here（这里那层）。'
       '② 这条在一个正经的场合说出口，当事人会不会不舒服？会就别进人那层，留在这里那层。'
       '③ 这条是他说的、你看到的，还是你推的？推的标明是推的。人那层不是他的全部。')


def person_entity(config, store, person_id):
    from .scene_links import canonical_person_id
    return 'relationship:' + (canonical_person_id(config, store, person_id) or person_id)


def person_ids(config, store, person_id):
    """Every id this person goes by: the account, its canonical person, and configured aliases."""
    from .scene_links import canonical_person_id, extra_person_values
    canonical = canonical_person_id(config, store, person_id) or person_id
    return sorted({person_id, canonical, *extra_person_values(config, store, canonical)} - {None, ''})


def _elsewhere(store, person_id, here_scope):
    prefixes = ['relationship:%s|scene:' % i for i in person_ids(store.config, store, person_id)]
    return sum(1 for head in head_records.with_prefix(store, *prefixes).rows(fields=['scope_key'])
               if head.get('scope_key') != here_scope)


def _written(store, revision, moment):
    """(where it was last written, when) or None; the time is a field, shown on the local clock."""
    from .people import People
    origin = revision.get('origin') or {}
    scene = scene_records.get(store, origin.get('scene_id')) if origin.get('scene_id') else None
    at = origin.get('at')
    if not at:
        return None                     # no time kept: nothing to say where or when
    try:
        clock.moment(at)
    except clock.BadTime:
        from .local_time import UNKNOWN
        at = UNKNOWN                    # she reads it: a time that does not read is shown as not known
    return ('最后是在%s里改的' % (People(store).scene_title(scene) if scene else '一个现在已经没有的对话'), at)


def length(body):
    """How long a layer's text is against the most a layer holds, so she knows it before she writes."""
    return LENGTH % (len(body), SINGLE_BODY_CHARS)


def here_fields(here):
    """The here layer as the one-to-one relationship block shows it: her text, and its length beside it."""
    body = (here[1].get('content') or {}).get('body') if here else None
    return {'here': body or NO_HERE, **({'here_chars': length(body)} if body else {})}


def person_view(store, person_id, here_scope, head, moment=None):
    """The person layer as she reads it: the fixed line first, then her text and where it was last written."""
    moment = moment or clock.now()
    others = _elsewhere(store, person_id, here_scope)
    view = {'first': PART + (PART_ELSEWHERE % others if others else '') + '。'}
    if not head:
        view['text'] = NO_PERSON
        return view
    body = (head[1].get('content') or {}).get('body')
    view['text'] = body or NO_PERSON
    if body:
        view['chars'] = length(body)
    written = _written(store, head[1], moment)
    if written:
        view['written'], view['written_at'] = written
    return view



# ---- groups (ADR-082) -------------------------------------------------------------------------------------------
SHORT_CHARS = 80                     # a word in the description; a longer one is kept and the result says by how much
ENTRY_MAX = 8                        # people in one turn's entry: the trigger and the queued addresses behind it
EXPLICIT = ('mentioned_account', 'reply_to_character', 'catchup_mention')    # a waiting line addressed to her
LIST_WORD = '名单'
NOT_WRITTEN = '还没写过'


def layers(store, scene, person_id):
    """(person head, here head) of this person as this conversation reads them; each (head, revision) or None."""
    from .scene_links import relationship_target
    target = relationship_target(store.config, store, scene, person_id)
    here = head_records.current(store, target['entity'], target['scope'])
    person = head_records.current(store, person_entity(store.config, store, person_id), PERSON_SCOPE)
    return person, here


def line(pair):
    """Her line for a layer: its short, or its body while it has none (written before shorts); None when unwritten."""
    content = (pair[1].get('content') or {}) if pair else {}
    return content.get('short') or content.get('body') or None


def pins(person, here):
    """The revisions a view showed, for the write rule: {'person': id or None, 'here': id or None}."""
    return {'person': person[0]['revision_id'] if person else None, 'here': here[0]['revision_id'] if here else None}


def _written_at(person, here):
    times = [((person or [None, {}])[1].get('origin') or {}).get('at'), (here or [None, {}])[1].get('created_at')]
    times = [t for t in times if isinstance(t, str) and t]
    return max(times) if times else None


def entry(store, scene, person_id, persona, people, ledger=None):
    """One person as a group turn shows them: label, familiarity and stance (as every turn did), her shorts when she
    has written them. Every field is the same from turn to turn until something changes, so delivery folds it."""
    from .familiarity import words
    person, here = layers(store, scene, person_id)
    item = {'who': people.speaker(scene, person_id), **words(store, person_id, persona)}
    from . import intake
    if intake.on():
        # ADR-137 D1 (rule 3): every person's entry states owner and the group role as the platform reported it.
        from .people import ROLES
        doc = people.entry(scene, person_id)
        item.update(owner=people.is_owner(doc), role=doc.get('role') if doc.get('role') in ROLES else None)
    for key, pair in (('short', person), ('here', here)):
        content = (pair[1].get('content') or {}) if pair else {}
        if content.get('short'):
            item[key] = content['short']
        elif content.get('body'):            # written before shorts: the body, named as one (ADR-082 D4)
            item[key + '_body'] = content['body']
    written = _written_at(person, here) if (person or here) else None
    if written:
        item['written_at'] = written
    # ADR-086 D1: her live feelings toward this person (a group entry is public: the feeling and how long ago).
    from . import visibility
    if ledger is None:
        from .affect import AffectLedger
        from .render import model_and_policy
        ledger = AffectLedger(store, persona, *model_and_policy(store, persona))
    felt = ledger.person_feelings(person_id, visibility.PUBLIC)
    if felt:
        item['feelings_toward'] = felt
    return item, pins(person, here)


def group_people(store, scene, event, persona, source):
    """people_from_program for a group turn: the person who started it, then whoever's @ or reply to her waits behind
    it in this scene's queue (at most ENTRY_MAX); and what each item showed ({person_id: pins})."""
    from .people import People
    people = People(store, persona)
    ids = [event['person_id']]
    if source:
        # the program's lines are nobody waiting
        for row in message_records.inbound(store, scene['_id'], people_only=True, after=source['scene_seq'],
                                           wakes=EXPLICIT).rows(limit=ENTRY_MAX * 4, fields=['author']):
            if row.get('author') and row['author'] not in ids:
                ids.append(row['author'])
    from .affect import AffectLedger
    from .render import model_and_policy
    ledger = AffectLedger(store, persona, *model_and_policy(store, persona))     # once for every entry of the turn
    items, shown = [], {}
    for person_id in ids[:ENTRY_MAX]:
        if person_id == people.self_id:
            continue
        item, showed = entry(store, scene, person_id, persona, people, ledger)
        items.append(item)
        shown[person_id] = showed
    return items, shown


def read(store, scene, person_id, moment=None):
    """What `recall`'s `person` returns: the person layer as she reads it (with its short), this conversation's here
    layer, and the revisions shown."""
    person, here = layers(store, scene, person_id)
    view = person_view(store, person_id, scene.get('scope_key'), person, moment)
    if person and (person[1].get('content') or {}).get('short'):
        view['short'] = person[1]['content']['short']
    body = (here[1].get('content') or {}).get('body') if here else None
    here_view = {'text': body or NO_HERE, **({'chars': length(body)} if body else {})}
    if here and (here[1].get('content') or {}).get('short'):
        here_view['short'] = here[1]['content']['short']
    return {'person': view, 'here': here_view}, pins(person, here)


def _name(store, people, person):
    from .people import safe_name
    from .peer_context import speaker_name
    if people.named(person):
        return people.named(person)
    from .records import people as people_records
    seen = people_records.label_of_person(store, person, ['card', 'nickname'])
    return (safe_name((seen or {}).get('card')) or safe_name((seen or {}).get('nickname'))
            or speaker_name(store.config, person, None, store))


# 「名单」 grows with everyone she writes: the newest that fit, then how many earlier ones there are (B15: a listing
# with no bound runs past what a tool result carries inline).
LISTED_CHARS = 8000
EARLIER_PEOPLE = '还有 %d 个人是更早写的，没列出（共 %d 个）：要看谁，recall 的 person 写这个人的标签。'


def listing(store, persona, limit=None):
    """「名单」 (home only): everyone she has written, each layer with its length, where and when it was last written;
    newest first, as many as fit `limit` characters (LISTED_CHARS), then one entry naming how many earlier ones are left
    out, with their count for the audit. [{'name', 'person', 'layers': [...]}, …, {'earlier': …, 'left_out': n}]"""
    import json
    limit = LISTED_CHARS if limit is None else limit
    rows = _everyone(store, persona)
    size, kept = 0, []
    for row in rows:
        size += len(json.dumps({k: v for k, v in row.items() if k != 'person'}, ensure_ascii=False, default=str)) + 2
        if size > limit:
            break
        kept.append(row)
    left = len(rows) - len(kept)
    return kept + ([{'earlier': EARLIER_PEOPLE % (left, len(rows)), 'left_out': left}] if left else [])


def _everyone(store, persona):
    """Everyone she has written, newest first."""
    from .people import People
    people = People(store, persona)
    heads = head_records.with_prefix(store, 'relationship:').rows()
    revisions = {row['_id']: row for row in head_records.revisions(store, [h['revision_id'] for h in heads]).rows(
        fields=['content', 'created_at', 'origin'])}
    found = {}
    for head in heads:
        entity, scope = head['_id'].rsplit('|', 1)
        person = entity.split(':', 1)[1]
        revision = revisions.get(head['revision_id']) or {}
        body = (revision.get('content') or {}).get('body') or ''
        if scope == PERSON_SCOPE:
            origin = revision.get('origin') or {}
            where = scene_records.get(store, origin.get('scene_id')) if origin.get('scene_id') else None
            layer = {'layer': '人那层', 'chars': len(body),
                     'written_in': people.scene_title(where) if where else '一个现在已经没有的对话',
                     'written_at': origin.get('at') or revision.get('created_at')}
        else:
            where = scene_records.by_scope(store, scope)
            layer = {'layer': '这里那层：%s' % (people.scene_title(where) if where else '一个现在已经没有的对话'),
                     'chars': len(body), 'written_at': revision.get('created_at')}
        layer['short'] = (revision.get('content') or {}).get('short') or '没有'      # every row says which it is
        found.setdefault(person, []).append(layer)
    rows = [{'name': _name(store, people, person), 'person': person,
             'layers': sorted(layers_, key=lambda l: l.get('written_at') or '', reverse=True)}
            for person, layers_ in found.items()]
    return sorted(rows, key=lambda r: max((l.get('written_at') or '') for l in r['layers']), reverse=True)


class Unknown(ValueError):
    """A `person` this turn cannot take; the message lists the ones it can."""


def present(ep):
    """The people whose own lines are in this turn (the manifest's `present`, recorded at prepare while the rows still
    carry ids), and whoever its entry listed (the queue behind it)."""
    manifest = ep.get('manifest') or {}
    ids = [*(manifest.get('present') or []), *((manifest.get('people_shown') or {}).keys())]
    return [i for i in dict.fromkeys(ids) if i]


def resolve(store, ep, scene, value, persona, home=False, for_read=False):
    """The person_id `value` names in this turn, or Unknown with the labels it can take. Groups: a label (or #n, or a
    name that names one person) among the people present; one-to-one: the speaker; at home a read may also name
    anyone on 「名单」 by the name it shows."""
    from .people import People
    people = People(store, persona)
    text = ' '.join(str(value or '').split()).lstrip('@')
    if scene.get('kind') == 'group':
        here = present(ep)
        found = [d for d in people.resolve(scene, text) if (d.get('author') or d.get('person')) in here] if text else []
        if not text and ep.get('person_id') in here:
            return ep['person_id']
        if len(found) == 1:
            return found[0].get('author') or found[0]['person']
        labels = [people.copyable_author(scene, i) for i in here if i != people.self_id]     # what resolve takes back
        raise Unknown(('「%s」指的不止一个人' % echoed(text) if len(found) > 1 else '这一次里没有「%s」' % echoed(text) if text else '要写 person')
                      + '：照抄标签，这一次能写的是 %s。' % ('、'.join(labels) or '（没有）'))
    if not text or text in (people.speaker(scene, ep['person_id']),) or people.person(text) == people.person(ep['person_id']):
        return ep['person_id']
    if home and for_read:
        rows = [r for r in listing(store, persona) if r['name'] == text]
        if len(rows) == 1:
            return rows[0]['person']
        raise Unknown('「%s」%s：照抄「名单」里的名字（recall 的 person 写「名单」看）。'
                      % (echoed(text), '指的不止一个人' if rows else '不在名单上'))
    raise Unknown('这里只有跟你说话的这个人，person 不写就是这个人。')
