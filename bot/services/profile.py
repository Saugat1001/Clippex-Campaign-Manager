import json
from typing import Iterable, Optional


def parse_deleted_count(command_tag: str, fallback: int = 0) -> int:
    """Extract row count from an asyncpg command status tag such as 'DELETE 3'."""
    if not command_tag:
        return fallback
    parts = str(command_tag).split()
    if len(parts) >= 2 and parts[-1].isdigit():
        return int(parts[-1])
    return fallback


def collect_removable_roles(
    member,
    rank_role_names: Iterable[str],
    clipper_role_id: Optional[int] = None,
    remove_clipper_role: bool = False,
) -> list:
    """Return Discord Role objects to strip when resetting a clipper profile."""
    if not member or not getattr(member, "roles", None):
        return []

    rank_names_set = set(rank_role_names)
    roles_to_remove = []
    for role in member.roles:
        if role.name in rank_names_set:
            roles_to_remove.append(role)
        elif remove_clipper_role and clipper_role_id and role.id == clipper_role_id:
            roles_to_remove.append(role)
    return roles_to_remove


async def fetch_clipper_profile_summary(conn, guild_id: int, user_id: int) -> dict:
    """Gather counts of all persisted records belonging to a clipper before resetting."""
    sub_row = await conn.fetchrow(
        """
        SELECT
            COUNT(*) AS total_submissions,
            COUNT(*) FILTER (WHERE status = 'accepted') AS accepted_count,
            COUNT(*) FILTER (WHERE status = 'pending') AS pending_count,
            COUNT(*) FILTER (WHERE status = 'rejected') AS rejected_count,
            COUNT(*) FILTER (WHERE status = 'withdrawn') AS withdrawn_count,
            COALESCE(SUM(current_views), 0) AS total_views
        FROM submissions
        WHERE guild_id = $1 AND user_id = $2
        """,
        guild_id,
        user_id,
    )

    payment_count = await conn.fetchval(
        "SELECT COUNT(*) FROM payment_methods WHERE user_id = $1",
        user_id,
    )

    audit_count = await conn.fetchval(
        """
        SELECT COUNT(*)
        FROM audit_log
        WHERE guild_id = $1
          AND (
              submission_id IN (SELECT id FROM submissions WHERE guild_id = $1 AND user_id = $2)
              OR details->>'target_user' = $3
              OR details->>'deleted_user_id' = $3
          )
        """,
        guild_id,
        user_id,
        str(user_id),
    )

    settings = await conn.fetchrow(
        "SELECT admin_channel_id, clipper_role_id FROM guild_settings WHERE guild_id = $1",
        guild_id,
    )

    return {
        "total_submissions": int(sub_row["total_submissions"] or 0) if sub_row else 0,
        "accepted_count": int(sub_row["accepted_count"] or 0) if sub_row else 0,
        "pending_count": int(sub_row["pending_count"] or 0) if sub_row else 0,
        "rejected_count": int(sub_row["rejected_count"] or 0) if sub_row else 0,
        "withdrawn_count": int(sub_row["withdrawn_count"] or 0) if sub_row else 0,
        "total_views": int(sub_row["total_views"] or 0) if sub_row else 0,
        "payment_count": int(payment_count or 0),
        "audit_count": int(audit_count or 0),
        "admin_channel_id": settings["admin_channel_id"] if settings else None,
        "clipper_role_id": settings["clipper_role_id"] if settings else None,
    }


async def wipe_clipper_profile(
    conn,
    guild_id: int,
    target_user_id: int,
    target_user_name: str,
    actor_id: int,
    delete_payments: bool = True,
    removed_role_names: Optional[list] = None,
) -> dict:
    """Atomically delete a clipper's submissions, submission audit logs, and payment methods."""
    role_names = list(removed_role_names or [])

    async with conn.transaction():
        sub_rows = await conn.fetch(
            """
            SELECT id, status, admin_message_id
            FROM submissions
            WHERE guild_id = $1 AND user_id = $2
            """,
            guild_id,
            target_user_id,
        )

        sub_ids = [r["id"] for r in sub_rows]
        had_accepted = any(r["status"] == "accepted" for r in sub_rows)
        pending_admin_msg_ids = [
            r["admin_message_id"]
            for r in sub_rows
            if r["status"] == "pending" and r["admin_message_id"]
        ]

        if sub_ids:
            audit_tag = await conn.execute(
                """
                DELETE FROM audit_log
                WHERE guild_id = $1
                  AND (
                      submission_id = ANY($2::bigint[])
                      OR details->>'target_user' = $3
                      OR details->>'deleted_user_id' = $3
                  )
                """,
                guild_id,
                sub_ids,
                str(target_user_id),
            )
        else:
            audit_tag = await conn.execute(
                """
                DELETE FROM audit_log
                WHERE guild_id = $1
                  AND (
                      details->>'target_user' = $2
                      OR details->>'deleted_user_id' = $2
                  )
                """,
                guild_id,
                str(target_user_id),
            )
        deleted_audit_logs = parse_deleted_count(audit_tag)

        subs_tag = await conn.execute(
            "DELETE FROM submissions WHERE guild_id = $1 AND user_id = $2",
            guild_id,
            target_user_id,
        )
        deleted_submissions = parse_deleted_count(subs_tag, fallback=len(sub_ids))

        deleted_payments = 0
        if delete_payments:
            pay_tag = await conn.execute(
                "DELETE FROM payment_methods WHERE user_id = $1",
                target_user_id,
            )
            deleted_payments = parse_deleted_count(pay_tag)

        details_json = json.dumps(
            {
                "reset_user_id": target_user_id,
                "reset_user_name": target_user_name,
                "deleted_submissions": deleted_submissions,
                "deleted_payment_methods": deleted_payments,
                "deleted_payments_enabled": delete_payments,
                "deleted_audit_logs": deleted_audit_logs,
                "removed_roles": role_names,
            }
        )
        await conn.execute(
            """
            INSERT INTO audit_log (guild_id, actor_id, action, details)
            VALUES ($1, $2, 'reset_profile', $3::jsonb)
            """,
            guild_id,
            actor_id,
            details_json,
        )

    return {
        "deleted_submissions": deleted_submissions,
        "deleted_payment_methods": deleted_payments,
        "deleted_audit_logs": deleted_audit_logs,
        "had_accepted": had_accepted,
        "pending_admin_msg_ids": pending_admin_msg_ids,
    }
