"""Keep table credentials out of the outbound request log.

supabase-py talks to PostgREST through httpx, and httpx logs every request at
INFO as `HTTP Request: GET <url> "HTTP/2 200 OK"`. PostgREST filters travel in
that URL's query string, so a lookup such as `.eq("qr_token", token)` printed
the printed table token in plain text into the container log and the Vercel
function log. This filter rewrites the value of every sensitive filter to
[REDACTED] and leaves the rest of the line, which is still useful for
debugging, as it was.
"""
import logging
import re

# Columns whose values are credentials. qr_token is the printed table token;
# session_token, join_code and token are per-session secrets that are not
# filtered on in a URL today, listed so that a future lookup cannot leak them.
SENSITIVE_PARAMS = ("qr_token", "session_token", "join_code", "token")

_SENSITIVE_QUERY = re.compile(
    r"(?<=[?&])(" + "|".join(SENSITIVE_PARAMS) + r")=[^&\s\"]*"
)


def redact(text: str) -> str:
    return _SENSITIVE_QUERY.sub(r"\1=[REDACTED]", text)


class RedactSensitiveQueryFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # httpx passes the URL as an httpx.URL in record.args, not inside
        # record.msg, so the message has to be rendered before it can be
        # searched. Freezing it here also stops a later handler from
        # re-rendering the original arguments.
        message = record.getMessage()
        redacted = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


def install() -> None:
    """Attach the filter to the httpx logger. Safe to call more than once."""
    logger = logging.getLogger("httpx")
    if not any(isinstance(f, RedactSensitiveQueryFilter) for f in logger.filters):
        logger.addFilter(RedactSensitiveQueryFilter())
