"""ADR-137 D1, the worker's side of the two versions: without the plugin's table nothing changes; with it the worker's
second system text has no guide to the keys and keeps how a turn goes and the memory-source rules."""
import json
from pathlib import Path

from asuna import block_guide, intake

TABLE = Path(__file__).resolve().parents[1] / 'packages' / 'cognition-core' / 'src' / 'intake.json'


def test_the_worker_words_its_side_for_the_intake_only_with_the_plugins_table(world, monkeypatch):
    monkeypatch.delenv(intake.ENV, raising=False)
    assert intake.table() is None and intake.named('promotion_candidates') == 'promotion_candidates'
    today = block_guide.guide(world.config)
    assert '# 每次的资料' in today and '# 记忆的来源' in today

    monkeypatch.setenv(intake.ENV, str(TABLE))
    assert intake.version() == json.loads(TABLE.read_text(encoding='utf-8'))['version']
    drawn = block_guide.guide(world.config, intake=True)
    assert '# 每次的资料' not in drawn and '# 记忆的来源' in drawn and '# 记忆放在哪' in drawn
    for code in ('delivered_history', 'woken_by_program', '_from_program', 'reported_speech', 'source_event_ids'):
        assert code not in drawn, code
    # Today's text is the same with the table as without it: the plugin chooses which one it runs with.
    assert block_guide.guide(world.config) == today
