"""Every persona preset in the repository can be condensed on demand (ADR-049), and declares what it mounts.

A persona's compaction group must carry DSH's `/compact` command: the program condenses a quiet group through it, and
without it the attempt answers `no_compact_command`. Each DSH plugin a preset mounts must be a peer dependency of its
package, so installing the persona brings it. No row of any bundle names a DSH package Asuna patches (tools/dsh-inline):
DSH's loader answers such a name with its released copy, so the patch would be installed and never run (ADR-114 §11).
"""
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PRESETS = sorted([*ROOT.glob('packages/personas/*/cordis.patch.yml'), *ROOT.glob('tests/fixtures/personas/*/cordis.patch.yml')])
BUNDLES = sorted([*PRESETS, *ROOT.glob('packages/cognition-core/cordis.patch.yml'), *ROOT.glob('packages/channels/*/cordis.patch.yml')])


def plugins(node):
    """Every plugin row ({id?, name, ...}) anywhere in a patch document."""
    if isinstance(node, dict):
        if isinstance(node.get('name'), str):
            yield node
        for value in node.values():
            yield from plugins(value)
    elif isinstance(node, list):
        for value in node:
            yield from plugins(value)


def compaction_groups(node):
    """The plugin groups that isolate a compaction service (a character preset's compaction)."""
    if isinstance(node, dict):
        if node.get('name') == 'cordis:group' and (node.get('isolate') or {}).get('compaction'):
            yield node
        for value in node.values():
            yield from compaction_groups(value)
    elif isinstance(node, list):
        for value in node:
            yield from compaction_groups(value)


@pytest.mark.parametrize('patch', PRESETS, ids=lambda p: p.parent.name)
def test_every_compaction_group_carries_the_compact_command(patch):
    groups = list(compaction_groups(yaml.safe_load(patch.read_text(encoding='utf-8'))))
    assert groups, '%s mounts no compaction group' % patch
    for group in groups:
        names = [row.get('name') for row in group.get('config') or [] if isinstance(row, dict)]
        assert '@deepseek-ai/dsh-command-compact' in names, (
            '%s: add `- id: command-compact / name: \'@deepseek-ai/dsh-command-compact\'` to the compaction group' % patch)


@pytest.mark.parametrize('patch', PRESETS, ids=lambda p: p.parent.name)
def test_every_dsh_plugin_a_preset_mounts_is_declared(patch):
    used = {row['name'] for row in plugins(yaml.safe_load(patch.read_text(encoding='utf-8')))
            if row['name'].startswith('@deepseek-ai/')}
    declared = set((json.loads((patch.parent / 'package.json').read_text(encoding='utf-8')).get('peerDependencies') or {}))
    assert used <= declared, '%s: declare %s in peerDependencies' % (patch.parent / 'package.json', sorted(used - declared))


def patched_packages():
    """The host packages `tools/build_dsh_inline.mjs` builds from the fork, read from its own list."""
    text = (ROOT / 'tools/build_dsh_inline.mjs').read_text(encoding='utf-8')
    return {'@deepseek-ai/' + name for name in re.findall(r"\['(dsh-[a-z-]+)', 'packages/", text)}


@pytest.mark.parametrize('patch', BUNDLES, ids=lambda p: p.parent.name)
def test_no_row_names_a_patched_dsh_package(patch):
    patched = patched_packages()
    assert '@deepseek-ai/dsh-compaction-basic' in patched, 'the list of patched packages was not found in the builder'
    rows = list(plugins(yaml.safe_load(patch.read_text(encoding='utf-8').replace('!!js ', ''))))
    assert rows, '%s mounts nothing' % patch
    named = sorted({row['name'] for row in rows} & patched)
    assert not named, ('%s names %s: DSH loads its released copy for that name; mount it through a module of the core '
                       '(packages/cognition-core/src/compaction-engine.js)' % (patch, named))
