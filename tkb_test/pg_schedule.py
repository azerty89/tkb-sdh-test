"""Server-only PostgreSQL storage. No database strings in UI or logs."""
from uuid import uuid4
import psycopg


def normalize_url(url):
    """Encode the password component once; keep the configured endpoint."""
    from urllib.parse import quote, unquote
    import re
    scheme, sep, rest = url.strip().partition("://")
    if not sep or scheme not in ("postgres", "postgresql"):
        raise ValueError("invalid URI")
    auth, at, endpoint = rest.rpartition("@")
    user, colon, password = auth.partition(":")
    if not at or not colon or not password or not user:
        raise ValueError("invalid URI")
    if not re.fullmatch(r"[a-zA-Z0-9.-]+(?::[0-9]+)?/postgres(?:\?sslmode=require)?", endpoint):
        raise ValueError("invalid URI")
    host = endpoint.split("/")[0].split(":")[0]
    if not ((user in ("postgres.pnrdusrzufhjqptirxne", "tkb_test_app.pnrdusrzufhjqptirxne") and host.endswith(".pooler.supabase.com"))
            or (user in ("postgres", "tkb_test_app") and host=="db.pnrdusrzufhjqptirxne.supabase.co")):
        raise ValueError("tenant or user not found")
    if user.startswith("postgres") and password.startswith("[") and password.endswith("]"):
        password = password[1:-1]
    if not password or password.upper()=="YOUR-PASSWORD":
        raise ValueError("invalid URI")
    return scheme + sep + user + ":" + quote(unquote(password, errors="strict"), safe="") + "@" + endpoint


def transact(url, source, expected, body, conflict):
    with psycopg.connect(normalize_url(url), connect_timeout=6, sslmode="require",
                         application_name="tkb-sdh-test", prepare_threshold=None) as db:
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
