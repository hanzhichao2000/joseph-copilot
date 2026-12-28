import subprocess
import sys


def test_delegated_modules_import_without_optional_or_heavy_imports():
    code = """\
import sys
import joseph_copilot.copilot, joseph_copilot.generic, joseph_copilot.signal_report
import joseph_copilot.report, joseph_copilot.strategy, joseph_copilot.factor, joseph_copilot.portfolio
assert "joseph_dal" not in sys.modules
assert "joseph_mini.batch_results" not in sys.modules
"""
    subprocess.run([sys.executable, "-c", code], check=True)
