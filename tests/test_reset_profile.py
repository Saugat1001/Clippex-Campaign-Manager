import json
from types import SimpleNamespace
import pytest

from bot.services.profile import (
    collect_removable_roles,
    fetch_clipper_profile_summary,
    parse_deleted_count,
    wipe_clipper_profile,
)


class FakeConn:
    def __init__(self, sub_rows=None, payment_count=0, audit_count=0, settings=None, exec_tags=None):
        self.sub_rows = sub_rows or []
        self.payment_count = payment_count
        self.audit_count = audit_count
        self.settings = settings
        self.exec_tags = exec_tags or {}
        self.executed = []
        self.in_transaction = False

    def transaction(self):
        conn = self

        class _Tx:
            async def __aenter__(self):
                conn.in_transaction = True
                return conn

            async def __aexit__(self, exc_type, exc, tb):
                conn.in_transaction = False
                return False

        return _Tx()

    async def fetch(self, query, *args):
        return self.sub_rows

    async def fetchrow(self, query, *args):
        if "FROM submissions" in query:
            accepted = sum(1 for r in self.sub_rows if r["status"] == "accepted")
            pending = sum(1 for r in self.sub_rows if r["status"] == "pending")
            rejected = sum(1 for r in self.sub_rows if r["status"] == "rejected")
            withdrawn = sum(1 for r in self.sub_rows if r["status"] == "withdrawn")
            total_views = sum(r.get("current_views", 0) or 0 for r in self.sub_rows)
            return {
                "total_submissions": len(self.sub_rows),
                "accepted_count": accepted,
                "pending_count": pending,
                "rejected_count": rejected,
                "withdrawn_count": withdrawn,
                "total_views": total_views,
            }
        return self.settings

    async def fetchval(self, query, *args):
        if "FROM payment_methods" in query:
            return self.payment_count
        if "FROM audit_log" in query:
            return self.audit_count
        return 0

    async def execute(self, query, *args):
        self.executed.append((query.strip(), args))
        for key, tag in self.exec_tags.items():
            if key in query:
                return tag
        return "DELETE 0"


def test_parse_deleted_count():
    assert parse_deleted_count("DELETE 5") == 5
    assert parse_deleted_count("DELETE 0") == 0
    assert parse_deleted_count("", fallback=3) == 3
    assert parse_deleted_count("UNKNOWN", fallback=2) == 2


def test_collect_removable_roles():
    roles = [
        SimpleNamespace(id=1, name="Bronze Clipper"),
        SimpleNamespace(id=2, name="Gold Clipper"),
        SimpleNamespace(id=3, name="Clipper"),
        SimpleNamespace(id=4, name="Member"),
    ]
    member = SimpleNamespace(roles=roles)
    rank_names = ["Bronze Clipper", "Silver Clipper", "Gold Clipper"]

    default_remove = collect_removable_roles(member, rank_names, clipper_role_id=3, remove_clipper_role=False)
    assert [r.id for r in default_remove] == [1, 2]

    with_clipper = collect_removable_roles(member, rank_names, clipper_role_id=3, remove_clipper_role=True)
    assert [r.id for r in with_clipper] == [1, 2, 3]

    assert collect_removable_roles(None, rank_names) == []


@pytest.mark.asyncio
async def test_fetch_clipper_profile_summary():
    conn = FakeConn(
        sub_rows=[
            {"id": 10, "status": "accepted", "admin_message_id": 101, "current_views": 5000},
            {"id": 11, "status": "pending", "admin_message_id": 102, "current_views": 100},
        ],
        payment_count=2,
        audit_count=4,
        settings={"admin_channel_id": 999, "clipper_role_id": 3},
    )

    summary = await fetch_clipper_profile_summary(conn, guild_id=123, user_id=456)
    assert summary["total_submissions"] == 2
    assert summary["accepted_count"] == 1
    assert summary["pending_count"] == 1
    assert summary["rejected_count"] == 0
    assert summary["total_views"] == 5100
    assert summary["payment_count"] == 2
    assert summary["audit_count"] == 4
    assert summary["admin_channel_id"] == 999
    assert summary["clipper_role_id"] == 3


@pytest.mark.asyncio
async def test_wipe_clipper_profile_full():
    conn = FakeConn(
        sub_rows=[
            {"id": 10, "status": "accepted", "admin_message_id": 101},
            {"id": 11, "status": "pending", "admin_message_id": 102},
            {"id": 12, "status": "rejected", "admin_message_id": 103},
        ],
        exec_tags={
            "DELETE FROM audit_log": "DELETE 4",
            "DELETE FROM submissions": "DELETE 3",
            "DELETE FROM payment_methods": "DELETE 2",
            "INSERT INTO audit_log": "INSERT 0 1",
        },
    )

    result = await wipe_clipper_profile(
        conn=conn,
        guild_id=123,
        target_user_id=456,
        target_user_name='clipper"one',
        actor_id=789,
        delete_payments=True,
        removed_role_names=["Bronze Clipper"],
    )

    assert result["deleted_submissions"] == 3
    assert result["deleted_payment_methods"] == 2
    assert result["deleted_audit_logs"] == 4
    assert result["had_accepted"] is True
    assert result["pending_admin_msg_ids"] == [102]

    queries = [q for q, _ in conn.executed]
    assert any("DELETE FROM audit_log" in q and "ANY($2::bigint[])" in q for q in queries)
    assert any("DELETE FROM submissions" in q for q in queries)
    assert any("DELETE FROM payment_methods" in q for q in queries)

    insert_args = next(args for q, args in conn.executed if "INSERT INTO audit_log" in q)
    parsed_details = json.loads(insert_args[2])
    assert parsed_details["reset_user_id"] == 456
    assert parsed_details["reset_user_name"] == 'clipper"one'
    assert parsed_details["removed_roles"] == ["Bronze Clipper"]


@pytest.mark.asyncio
async def test_wipe_clipper_profile_keep_payments():
    conn = FakeConn(
        sub_rows=[],
        exec_tags={
            "DELETE FROM audit_log": "DELETE 1",
            "DELETE FROM submissions": "DELETE 0",
            "INSERT INTO audit_log": "INSERT 0 1",
        },
    )

    result = await wipe_clipper_profile(
        conn=conn,
        guild_id=123,
        target_user_id=456,
        target_user_name="clipper",
        actor_id=789,
        delete_payments=False,
    )

    assert result["deleted_submissions"] == 0
    assert result["deleted_payment_methods"] == 0
    assert result["deleted_audit_logs"] == 1
    assert result["had_accepted"] is False
    assert result["pending_admin_msg_ids"] == []
    assert not any("DELETE FROM payment_methods" in q for q, _ in conn.executed)
