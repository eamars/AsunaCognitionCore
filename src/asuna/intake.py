"""The intake (ADR-137 D1): the plugin's table of her words for the program's keys, as the Host hands it to the worker.

The Host plugin draws her turn notices in the intake's form from the context this worker prepares, by one table it
ships (`packages/cognition-core/src/intake.json`) and names to the worker at start (`ASUNA_INTAKE_TABLE`). With the
table the worker words its own side the same way: it sends the intake's system text beside today's, adds the facts the
render needs, gives the tools as the intake has them and names a notice key in a refusal by its wording. Without it (an
older plugin, a test, the worker's own render) nothing here changes anything: today's form throughout.
"""
from __future__ import annotations

import json
import os
import re
import threading

ENV = 'ASUNA_INTAKE_TABLE'
_LOCK = threading.Lock()
_CACHE: dict = {}


def table():
    """The table the Host named, or None (no table named, or none readable there)."""
    path = os.environ.get(ENV)
    if not path:
        return None
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return None
    with _LOCK:
        cached = _CACHE.get(path)
        if cached and cached[0] == stamp:
            return cached[1]
    try:
        with open(path, encoding='utf-8') as handle:
            loaded = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(loaded, dict) or not isinstance(loaded.get('version'), int):
        return None
    with _LOCK:
        _CACHE[path] = (stamp, loaded)
    return loaded


def version():
    """The table's version, or None without one."""
    found = table()
    return found['version'] if found else None


def on():
    """Whether this worker words its side for the intake."""
    return table() is not None


def place_of(row):
    """A line's place as the intake names it (map G3: 〔n〕, its conversation's own number), or None: without the
    intake, or for a row without its number."""
    seq = (row or {}).get('scene_seq')
    return '〔%d〕' % seq if on() and isinstance(seq, int) and not isinstance(seq, bool) else None


def wording(key):
    """A block's wording in her notices, or None (no table, or a key it does not name)."""
    found = table()
    spec = ((found or {}).get('blocks') or {}).get(key)
    if isinstance(spec, str):
        return spec
    return (spec or {}).get('listed_as') or (spec or {}).get('as') if isinstance(spec, dict) else None


def named(code, words=None):
    """How a refusal names a notice key: by its wording with the code name in brackets while either form can be on her
    surface (map §8), or by the code name alone without the table."""
    shown = words or wording(code.split('.', 1)[0])
    return '「%s」（%s）' % (shown, code) if on() and shown else code


def worded(block, value, *path):
    """A value of one of her notice's blocks with its keys in her words, as the plugin draws that block (intake.js
    `word`): the block's own keys, else the table's common ones; a key the table lacks keeps its code name; codes,
    yes/no and empty values in words. Ids and places are values and stay as they are. `path`: the keys inside the
    block the value sits at (`items`). The value as it is without the table. For a tool's result that shows what a
    notice block shows (map §8)."""
    found = table()
    if not found:
        return value
    spec = _spec(((found.get('blocks') or {}).get(block)))
    for key in path:
        spec = _spec(((spec or {}).get('keys') or {}).get(key))
    return _word(spec, value, found)


def _spec(sub):
    return {'as': sub} if isinstance(sub, str) else sub if isinstance(sub, dict) else None


def _word(s, value, found):
    s = s or {}
    if value is None or value == '' or value == [] or value == {}:
        return s.get('empty', '没有')
    if isinstance(value, list):
        return [_word(s, item, found) for item in value]
    if isinstance(value, bool):
        return s['bool'][0 if value else 1] if s.get('bool') else value
    if isinstance(value, str):
        values = s.get('values')
        values = (found.get('values') or {}).get(values, {}) if isinstance(values, str) else values or {}
        return values.get(value, value)
    if not isinstance(value, dict) or s.get('data'):
        return value
    out = {}
    for key, inner in value.items():
        sub = _spec((s.get('keys') or {}).get(key) or (found.get('common') or {}).get(key))
        if sub is None:
            out[key] = inner
        elif not sub.get('drop'):
            out[sub.get('as', key)] = _word(sub, inner, found)
    return out


def cause(text):
    """What failed, in words (map §7, §10): the first line of a stored failure that is not a traceback's frame, without
    paths; the record keeps the whole."""
    first = next((line.strip() for line in str(text or '').splitlines() if line.strip()
                  and not line.startswith(('Traceback', '  File ', '    '))), '')
    first = re.sub(r'([A-Za-z]:)?[\\/][^\s，。；]+', '', first).strip()
    return (first[:200] or '没留下原因') + '。'


CODE_NAME = re.compile(r'[_.]')


def prose(text, both=False):
    """Program text that names a key by its code name, with her wording instead (the table's `prose`, map §8); the
    text as it is without the table. Only code identifiers (a name with `_` or `.`) are rewritten, never a bare word,
    which may be English in her own words (the plugin's `prose`, the same rule)."""
    found = table()
    names = sorted((name for name in ((found or {}).get('prose') or {}) if CODE_NAME.search(name)), key=len, reverse=True)
    if not isinstance(text, str) or not names:
        return text
    pattern = re.compile(r'(?<![A-Za-z_.])(%s)(?![A-Za-z_])' % '|'.join(re.escape(name) for name in names))
    return pattern.sub(lambda m: '「%s」%s' % (found['prose'][m.group(1)], '（%s）' % m.group(1) if both else ''), text)
