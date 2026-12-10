import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXECUTION = ROOT / "src" / "execution.py"


def run_import(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


class ExecutionLoggingTests(unittest.TestCase):
    def test_import_does_not_configure_the_root_logger(self):
        load = f"""
import importlib.util
spec = importlib.util.spec_from_file_location("execution", {str(EXECUTION)!r})
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
"""
        with_handler = (
            "import logging\n"
            "root = logging.getLogger()\n"
            "handler = logging.StreamHandler()\n"
            "root.addHandler(handler)\n"
            "root.setLevel(logging.WARNING)\n"
            + load
            + "assert root.handlers == [handler], root.handlers\n"
            "assert root.level == logging.WARNING, root.level\n"
        )
        clean_root = (
            "import logging\n"
            "import types\n"
            + load
            + "assert logging.getLogger().handlers == [], "
            "logging.getLogger().handlers\n"
        )
        for code in (with_handler, clean_root):
            result = run_import(code)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
