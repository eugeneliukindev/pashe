"""What the Postgres backends run on their table: one for every library, as they share the table.

A key is bytes: text of Postgres takes no NUL, which a key of a user may have. An entry is live while expires_at is
after now, of the clock of the server; infinity never comes. Each query is one statement, so it is atomic with no
transaction of its own. The rows of many keys are locked in the order of their keys: two statements that meet there
wait, and no deadlock is left.
"""

from __future__ import annotations

import re
from typing import Any, Final

from pashe._internal.checks import validate_type
from pashe.errors import InvalidOptionsError

# two processes that create it at once would both find none, so the second waits
type Row = tuple[Any, ...]
"""A row a driver returns."""

CREATE_TABLE: Final = """
DO $$ BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('{table}'));
    CREATE UNLOGGED TABLE IF NOT EXISTS {table} (
        key bytea PRIMARY KEY,
        value bytea NOT NULL,
        expires_at timestamptz NOT NULL
    ) WITH (fillfactor = 80);
END $$
"""
GET_MANY: Final = "SELECT key, value FROM {table} WHERE key = ANY($1::bytea[]) AND expires_at > now()"
SET_MANY: Final = """
INSERT INTO {table}
SELECT key, value, coalesce(now() + $3::float8 * interval '1 second', 'infinity')
FROM unnest($1::bytea[], $2::bytea[]) AS new (key, value)
ORDER BY key
ON CONFLICT (key) DO UPDATE SET value = excluded.value, expires_at = excluded.expires_at
"""
ADD: Final = """
INSERT INTO {table} AS c
VALUES ($1::bytea, $2::bytea, coalesce(now() + $3::float8 * interval '1 second', 'infinity'))
ON CONFLICT (key) DO UPDATE SET value = excluded.value, expires_at = excluded.expires_at
WHERE c.expires_at <= now() OR c.value = excluded.value
RETURNING 1
"""
DELETE_MANY: Final = """
DELETE FROM {table} AS c
USING (SELECT key FROM {table} WHERE key = ANY($1::bytea[]) ORDER BY key FOR UPDATE) AS locked
WHERE c.key = locked.key
RETURNING c.expires_at > now()
"""
DELETE_STARTING_WITH: Final = """
DELETE FROM {table}
WHERE substring(key FROM 1 FOR length($1::bytea)) = $1::bytea
    AND (length($2::bytea) = 0 OR substring(key FROM 1 FOR length($2::bytea)) <> $2::bytea)
RETURNING expires_at > now()
"""
DELETE_IF_EQUALS: Final = """
DELETE FROM {table} WHERE key = $1::bytea AND value = $2::bytea AND expires_at > now() RETURNING 1
"""
# rows others hold are left for the next time
DELETE_EXPIRED: Final = """
DELETE FROM {table} WHERE ctid = ANY(ARRAY(
    SELECT ctid FROM {table} WHERE expires_at <= now() LIMIT $1::int FOR UPDATE SKIP LOCKED
))
RETURNING 1
"""
EXPIRE: Final = """
UPDATE {table} SET expires_at = coalesce(now() + $2::float8 * interval '1 second', 'infinity')
WHERE key = $1::bytea AND expires_at > now()
RETURNING 1
"""
EXPIRE_IF_EQUALS: Final = """
UPDATE {table} SET expires_at = coalesce(now() + $3::float8 * interval '1 second', 'infinity')
WHERE key = $1::bytea AND value = $2::bytea AND expires_at > now()
RETURNING 1
"""
SET_IF_EQUALS: Final = """
UPDATE {table} SET value = $3::bytea, expires_at = coalesce(now() + $4::float8 * interval '1 second', 'infinity')
WHERE key = $1::bytea AND value = $2::bytea AND expires_at > now()
RETURNING 1
"""
# no row: what is there is no integer; as in Redis, one has no leading 0 and is not -0
INCR: Final = """
INSERT INTO {table} AS c VALUES (
    $1::bytea,
    convert_to(($2::bigint)::text, 'UTF8'),
    coalesce(now() + $3::float8 * interval '1 second', 'infinity')
)
ON CONFLICT (key) DO UPDATE SET
    value = CASE
        WHEN c.expires_at > now() THEN convert_to((encode(c.value, 'escape')::bigint + $2::bigint)::text, 'UTF8')
        ELSE excluded.value
    END,
    expires_at = CASE WHEN c.expires_at > now() THEN c.expires_at ELSE excluded.expires_at END
WHERE CASE
    WHEN c.expires_at <= now() THEN true
    WHEN encode(c.value, 'escape') ~ '^(0|-?[1-9][0-9]*)$'
        THEN encode(c.value, 'escape')::numeric BETWEEN -9223372036854775808 AND 9223372036854775807
    ELSE false
END
RETURNING encode(value, 'escape')::bigint
"""
# before Postgres 17 infinity minus a moment is an error
TTL: Final = """
SELECT CASE
    WHEN expires_at = 'infinity' THEN 'Infinity'::float8
    ELSE extract(epoch FROM expires_at - now())::float8
END
FROM {table} WHERE key = $1::bytea AND expires_at > now()
"""

# what Postgres takes with no quotes, with its schema or without
_TABLE: Final = re.compile("([a-z_][a-z0-9_]*[.])?[a-z_][a-z0-9_]*")


def parse_table(table: str) -> str:
    validate_type("table", table, str)

    if _TABLE.fullmatch(table) is None:
        msg = f"table is {table!r}: lower case letters, digits and _, with a schema or without, such as cache.entries"
        raise InvalidOptionsError(msg)
    return table
