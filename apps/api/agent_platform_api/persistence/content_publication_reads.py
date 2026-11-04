"""Read-only exact publication union; old facts are never backfilled or reinterpreted."""

from typing import Any

import psycopg
from psycopg.rows import tuple_row


def publication_relation(connection: psycopg.Connection[Any]) -> str | None:
    """Only fixed platform table identifiers; absent proposals are normal, never startup DDL.

    A revision with two publication origins is ambiguous and deliberately unavailable.
    Formal coverage claims remain empty unless separately projected from verified evidence;
    a release receipt by itself does not invent semantic requirement coverage.
    """
    with connection.cursor(row_factory=tuple_row) as cursor:
        cursor.execute(
            "SELECT to_regclass('platform_content.publication'), "
            "to_regclass('platform_content.live_publication'), "
            "to_regclass('platform_content.live_coverage_acceptance'), "
            "to_regclass('platform_knowledge_execution.publication')"
        )
        tables = cursor.fetchone()
    assert tables is not None
    sources = []
    if tables[0] is not None:
        sources.append(
            "SELECT asset_id,revision,coverage,'legacy'::text AS origin "
            "FROM platform_content.publication"
        )
    if tables[1] is not None:
        if tables[2] is not None:
            sources.append(
                "SELECT p.asset_id,p.source_revision AS revision,"
                "coalesce(a.coverage,'[]'::jsonb) AS coverage,"
                "CASE WHEN a.id IS NULL THEN 'live_rc2' ELSE 'live_rc2_confirmed' END AS origin "
                "FROM platform_content.live_publication p LEFT JOIN "
                "platform_content.live_coverage_acceptance a ON a.publication_id=p.id "
                "AND a.report_id::text=p.payload#>>'{validation,coverage,id}' "
                "AND a.report_digest=p.payload#>>'{validation,coverage,sha256}' "
                "AND a.id::text=p.payload#>>'{validation,human_acceptance,id}' "
                "AND a.digest=p.payload#>>'{validation,human_acceptance,sha256}'"
            )
        else:
            sources.append(
                "SELECT asset_id,source_revision AS revision,'[]'::jsonb AS coverage,"
                "'live_rc2'::text AS origin FROM platform_content.live_publication"
            )
    if tables[3] is not None:
        sources.append(
            "SELECT asset_id,source_revision AS revision,coverage,'normal_rc2'::text AS origin "
            "FROM platform_knowledge_execution.publication"
        )
    if not sources:
        return None
    return (
        "SELECT asset_id,revision,coverage,origin FROM (SELECT facts.*,"
        "count(*) OVER (PARTITION BY asset_id,revision) AS origins FROM ("
        + " UNION ALL ".join(sources)
        + ") facts) distinct_facts WHERE origins=1"
    )
