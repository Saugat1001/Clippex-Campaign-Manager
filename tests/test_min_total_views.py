from types import SimpleNamespace
import pytest

from bot.services.budget import (
    calculate_spent_budget,
    fetch_qualifying_view_totals,
    sync_guild_budget_channel,
)


class FakeBudgetConn:
    def __init__(self, gs_row=None, totals_row=None):
        self.gs_row = gs_row
        self.totals_row = totals_row or {
            "raw_views": 0,
            "clip_qualifying_views": 0,
            "qualifying_views": 0,
            "qualifying_clippers": 0,
            "below_total_clippers": 0,
            "below_total_views": 0,
        }
        self.executed = []
        self.queries = []

    async def fetchrow(self, query, *args):
        self.queries.append((query, args))
        if "FROM guild_settings" in query:
            return self.gs_row
        return self.totals_row

    async def execute(self, query, *args):
        self.executed.append((query, args))
        return "UPDATE 1"


class FakeChannel:
    def __init__(self, name="old-name", fail_edit=None):
        self.name = name
        self.fail_edit = fail_edit
        self.edits = []
        self.messages = []

    async def edit(self, name):
        if self.fail_edit:
            raise self.fail_edit
        self.name = name
        self.edits.append(name)

    async def send(self, content):
        self.messages.append(content)


class FakeGuild:
    def __init__(self, guild_id=1, name="Test Guild", channels=None):
        self.id = guild_id
        self.name = name
        self._channels = channels or {}

    def get_channel(self, channel_id):
        return self._channels.get(channel_id)


def test_calculate_spent_budget():
    assert calculate_spent_budget(10_000, 2.0, 100.0) == (20.0, 20.0)
    assert calculate_spent_budget(100_000, 2.0, 100.0) == (200.0, 100.0)


@pytest.mark.asyncio
async def test_fetch_qualifying_view_totals_forwards_both_thresholds():
    conn = FakeBudgetConn(
        totals_row={
            "raw_views": 80_000,
            "clip_qualifying_views": 70_000,
            "qualifying_views": 50_000,
            "qualifying_clippers": 2,
            "below_total_clippers": 1,
            "below_total_views": 20_000,
        }
    )

    res = await fetch_qualifying_view_totals(conn, guild_id=99, season=2, min_clip_views=5_000, min_total_views=25_000)
    assert res["qualifying_views"] == 50_000
    assert res["below_total_clippers"] == 1
    assert res["below_total_views"] == 20_000
    _, args = conn.queries[0]
    assert args == (99, 2, 5_000, 25_000)


@pytest.mark.asyncio
async def test_sync_guild_budget_channel_unfreezes_and_updates_name():
    ch = FakeChannel(name="💰 Budget ($) : 100 / 100")
    guild = FakeGuild(guild_id=1, channels={55: ch})
    conn = FakeBudgetConn(
        gs_row={
            "budget_limit": 100.0,
            "budget_cpm": 2.0,
            "budget_currency": "$",
            "budget_channel_id": 55,
            "budget_finished": True,
            "clipper_role_id": None,
            "milestone_channel_id": None,
            "current_season": 1,
            "min_views_threshold": 0,
            "min_total_views_threshold": 25_000,
        },
        totals_row={
            "raw_views": 60_000,
            "clip_qualifying_views": 60_000,
            "qualifying_views": 30_000,
            "qualifying_clippers": 1,
            "below_total_clippers": 2,
            "below_total_views": 30_000,
        },
    )

    res = await sync_guild_budget_channel(bot=None, guild=guild, conn=conn)
    assert res["configured"] is True
    assert res["spent"] == 60.0
    assert res["display_spent"] == 60.0
    assert res["budget_unfrozen"] is True
    assert res["channel_updated"] is True
    assert ch.name == "💰 Budget ($) : 60 / 100"
    assert any("SET budget_finished = false" in q for q, _ in conn.executed)


@pytest.mark.asyncio
async def test_sync_guild_budget_channel_announces_finish_once():
    b_ch = FakeChannel(name="💰 Budget ($) : 80 / 100")
    m_ch = FakeChannel()
    guild = FakeGuild(guild_id=1, channels={55: b_ch, 77: m_ch})
    conn = FakeBudgetConn(
        gs_row={
            "budget_limit": 100.0,
            "budget_cpm": 2.0,
            "budget_currency": "$",
            "budget_channel_id": 55,
            "budget_finished": False,
            "clipper_role_id": 888,
            "milestone_channel_id": 77,
            "current_season": 1,
            "min_views_threshold": 0,
            "min_total_views_threshold": 10_000,
        },
        totals_row={
            "raw_views": 60_000,
            "clip_qualifying_views": 60_000,
            "qualifying_views": 60_000,
            "qualifying_clippers": 2,
            "below_total_clippers": 0,
            "below_total_views": 0,
        },
    )

    res = await sync_guild_budget_channel(bot=None, guild=guild, conn=conn, announce_finish=True)
    assert res["budget_just_finished"] is True
    assert res["announcement_sent"] is True
    assert b_ch.name == "💰 Budget ($) : 100 / 100"
    assert len(m_ch.messages) == 1
    assert any("SET budget_finished = true" in q for q, _ in conn.executed)


def test_help_cog_field_lengths_within_discord_limit():
    with open("bot/cogs/help.py", "r", encoding="utf-8") as f:
        src = f.read()
    assert "**/set_min_total_view**" in src
    # Verify admin_cmds2 string literal stays under Discord's 1024-char embed field limit
    ns = {}
    import ast
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in ("clipper_cmds", "admin_cmds1", "admin_cmds2", "admin_cmds3"):
                val = ast.literal_eval(node.value)
                assert len(val) <= 1024, f"{target.id} exceeds 1024 chars ({len(val)})"
