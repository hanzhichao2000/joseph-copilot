import subprocess
import sys


def test_core_imports_without_mini():
    code = """\
import sys
sys.modules['joseph_mini'] = None
import joseph_copilot.copilot, joseph_copilot.generic, joseph_copilot.signal_report
import joseph_copilot.report, joseph_copilot.strategy
"""
    subprocess.run([sys.executable, "-c", code], check=True)
