"""Server-only PostgreSQL storage. No database strings in UI or logs."""
from uuid import uuid4
import psycopg


def transact(url, source, expected, body, conflict):
    with psycopg.connect(url, connect_timeout=6, sslmode="require",
                         prepare_threshold=None) as db:
        db.execute("SET LOCAL statement_timeout = '6s'")
        if body is None:
            return db.execute("SELECT rev,body FROM tkb_sdh_test.calendar WHERE source=%s",
                              (source,)).fetchone() or ("", None)
        rev = uuid4().hex
        if expected == "":
            result = db.execute("""INSERT INTO tkb_sdh_test.calendar(source,rev,body)
                VALUES (%s,%s,%s) ON CONFLICT (source) DO NOTHING""", (source,rev,body))
        else:
            result = db.execute("""UPDATE tkb_sdh_test.calendar SET rev=%s,body=%s,saved_at=now()
                WHERE source=%s AND rev=%s""", (rev,body,source,expected))
        if result.rowcount != 1:
            raise conflict
        return rev, body
