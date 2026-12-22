"""An in-process stand-in for the async supabase-py client.

The routers only ever touch PostgREST through a chained builder
(``sb.table("x").select(...).eq(...).execute()``) or through ``sb.rpc``. This
records every such chain and replays canned rows for it, so a route can be
exercised end to end without a network call or a live project.

Rows are queued per ``(table, operation)``. The last queued batch repeats once
the queue is drained, which keeps a test from having to predict how many times
a route re-reads the same table.
"""

from types import SimpleNamespace


class FakeQuery:
    """One builder chain. Every filter call records itself and returns self."""

    _TERMINAL_OPS = ("select", "insert", "update", "upsert", "delete")

    def __init__(self, client, table):
        self.client = client
        self.table_name = table
        self.op = None
        self.columns = None
        self.payload = None
        self.filters = []

    def select(self, columns="*", **kwargs):
        self.op = "select"
        self.columns = columns
        return self

    def insert(self, payload, **kwargs):
        self.op = "insert"
        self.payload = payload
        return self

    def update(self, payload, **kwargs):
        self.op = "update"
        self.payload = payload
        return self

    def upsert(self, payload, **kwargs):
        self.op = "upsert"
        self.payload = payload
        return self

    def delete(self, **kwargs):
        self.op = "delete"
        return self

    def __getattr__(self, name):
        # Any other builder method (eq, is_, neq, gte, order, limit, single, ...)
        # is a filter or modifier. Record it and keep the chain going.
        if name.startswith("_"):
            raise AttributeError(name)

        def record(*args, **kwargs):
            self.filters.append((name,) + args)
            return self

        return record

    def filter_value(self, column):
        """The value the chain filtered `column` on, or None."""
        for entry in self.filters:
            if len(entry) >= 3 and entry[1] == column:
                return entry[2]
        return None

    async def execute(self):
        return self.client.respond(self)


class FakeResponse(SimpleNamespace):
    pass


class FakeSupabase:
    """Queues canned rows per (table, op) and records what the route asked for."""

    def __init__(self):
        self.queues = {}
        self.calls = []
        # Every authenticated staff request re-reads the staff row (A9), and
        # every authenticated customer request re-reads the customers row.
        # Those reads are auth plumbing, not the behaviour under test, so they
        # are served from here and recorded separately, leaving `calls` to mean
        # "what the route itself did". A test that queues ("staff", "select")
        # or ("customers", "select") explicitly takes over and gets the normal
        # path, which is how the liveness tests drive a dead session.
        self.auth_calls = []
        self.auth_staff = None
        # The customer half of the same plumbing. Every authenticated customer
        # request re-reads its customers row and the table it is seated at.
        self.auth_customer = None

    def queue(self, table, op, rows):
        self.queues.setdefault((table, op), []).append(rows)
        return self

    def table(self, name):
        return FakeQuery(self, name)

    def rpc(self, fn, params=None):
        query = FakeQuery(self, f"rpc:{fn}")
        query.op = "rpc"
        query.payload = params
        return query

    def respond(self, query):
        key = (query.table_name, query.op)
        if key == ("staff", "select") and key not in self.queues and self.auth_staff is not None:
            self.auth_calls.append(query)
            return FakeResponse(data=[self.auth_staff], count=1)

        if key == ("customers", "select") and key not in self.queues and self.auth_customer is not None:
            self.auth_calls.append(query)
            return FakeResponse(data=[self.auth_customer], count=1)

        self.calls.append(query)
        queue = self.queues.get(key)
        if queue is None:
            raise AssertionError(
                f"unexpected {query.op} on {query.table_name}; "
                f"queued: {sorted(self.queues)}"
            )
        rows = queue.pop(0) if len(queue) > 1 else queue[0]
        return FakeResponse(data=rows, count=len(rows) if rows else 0)

    def calls_for(self, table, op=None):
        return [
            call for call in self.calls
            if call.table_name == table and (op is None or call.op == op)
        ]

    def last_call(self, table, op=None):
        matches = self.calls_for(table, op)
        assert matches, f"no {op or 'any'} call recorded on {table}"
        return matches[-1]
