"""A validated SELECT may hold ``:name`` inside a string literal.

SQLAlchemy's ``text()`` reads ``:name`` as a bind parameter even inside quotes, so
``status = ':pending'`` used to be sent with a missing parameter and reported as
``DATABASE_UNAVAILABLE``. The statement now goes to the driver unchanged.
"""

import unittest

from sqlalchemy import text

from src.execution import execute_readonly_sql
from src.safety import exceeds_estimated_scan_rows

COLON_SQL = "SELECT * FROM retail.orders WHERE status = ':pending'"
EXPLAIN_SQL = f"EXPLAIN (FORMAT JSON) {COLON_SQL}"
PLAN = [{"Plan": {"Node Type": "Seq Scan", "Plan Rows": 1}}]


class _Row:
    def __init__(self, values):
        self._values = values

    @property
    def _mapping(self):
        return self._values


class _Result:
    def __init__(self, scalar=None, rows=()):
        self._scalar = scalar
        self._rows = list(rows)
        self._columns = ["status"] if rows else []

    def scalar_one(self):
        return self._scalar

    def keys(self):
        return self._columns

    def fetchmany(self, size):
        return self._rows[:size]


class _Connection:
    """Records which path each statement took.

    ``execute()`` raises on a bind parameter, which is what the real driver does with
    a parameter it never received.
    """

    def __init__(self, explain):
        self.text_sql = []
        self.driver_sql = []
        self.stream_options = {}
        self._explain = explain

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def execution_options(self, **kwargs):
        self.stream_options = kwargs
        return self

    def begin(self):
        return self

    def rollback(self):
        return None

    def execute(self, statement):
        if statement._bindparams:
            raise RuntimeError(
                f"missing bind parameter {sorted(statement._bindparams)}"
            )
        self.text_sql.append(str(statement))
        return _Result()

    def exec_driver_sql(self, statement):
        self.driver_sql.append(statement)
        if statement.startswith("EXPLAIN"):
            return _Result(scalar=self._explain)
        return _Result(rows=[_Row({"status": ":pending"})])


class _Engine:
    def __init__(self, explain=PLAN):
        self.connection = _Connection(explain)

    def connect(self):
        return self.connection

    def begin(self):
        return self.connection


class ColonStringLiteralTests(unittest.TestCase):
    def test_text_reads_a_colon_literal_as_a_bind_parameter(self):
        # This is the defect the fix works around; it documents why text() cannot be used.
        self.assertIn("pending", text(COLON_SQL)._bindparams)

    def test_execution_sends_the_colon_literal_to_the_driver(self):
        engine = _Engine()

        result = execute_readonly_sql(COLON_SQL, engine)

        self.assertEqual(engine.connection.driver_sql, [EXPLAIN_SQL, COLON_SQL])
        self.assertEqual(engine.connection.text_sql, ["SET TRANSACTION READ ONLY"])
        self.assertEqual(engine.connection.stream_options, {"stream_results": True})
        self.assertEqual(result["raw_results"], [{"status": ":pending"}])
        self.assertEqual(result["explain_plan"], PLAN[0])

    def test_scan_estimate_sends_the_colon_literal_to_the_driver(self):
        engine = _Engine()

        over_limit = exceeds_estimated_scan_rows(COLON_SQL, engine)

        self.assertFalse(over_limit)
        self.assertEqual(engine.connection.driver_sql, [EXPLAIN_SQL])
        self.assertEqual(engine.connection.text_sql, ["SET TRANSACTION READ ONLY"])

    def test_scan_estimate_still_reads_the_plan(self):
        engine = _Engine(
            [{"Plan": {"Node Type": "Seq Scan", "Plan Rows": 100_001}}]
        )

        self.assertTrue(exceeds_estimated_scan_rows(COLON_SQL, engine))


if __name__ == "__main__":
    unittest.main()
