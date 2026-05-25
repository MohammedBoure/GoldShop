"""Small test doubles used by database-manager unit tests."""

from __future__ import annotations


class ScriptedCursor:
    def __init__(self, responses=None, lastrowid=1, rowcount=1):
        self.responses = list(responses or [])
        self.executed = []
        self.lastrowid = lastrowid
        self.rowcount = rowcount
        self._active = []

    def execute(self, query, params=None):
        self.executed.append((query, params))
        response = self.responses.pop(0) if self.responses else []
        if callable(response):
            response = response(query, params)
        if isinstance(response, BaseException):
            raise response
        self._active = response

    def executemany(self, query, params):
        self.executed.append((query, list(params)))

    def fetchone(self):
        if isinstance(self._active, list):
            return self._active[0] if self._active else None
        return self._active

    def fetchall(self):
        if isinstance(self._active, list):
            return list(self._active)
        if self._active is None:
            return []
        return [self._active]

    def close(self):
        pass


class FakeConnection:
    def __init__(self, cursor):
        self.cursor_instance = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.transactions = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self, dictionary=False):
        return self.cursor_instance

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def start_transaction(self):
        self.transactions += 1

    def close(self):
        self.closed = True


class FakeDB:
    def __init__(self, *connections):
        self.connections = list(connections)
        self.connection_calls = 0

    def get_db_connection(self):
        self.connection_calls += 1
        if not self.connections:
            raise AssertionError("No fake database connection was prepared.")
        if len(self.connections) == 1:
            return self.connections[0]
        return self.connections.pop(0)

    def get_raw_connection(self):
        return self.get_db_connection()
