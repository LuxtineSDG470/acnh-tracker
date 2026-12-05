"""Ensure workflow syntax is checked even without Flask or Docker."""
import tempfile
import unittest
from pathlib import Path

from scripts.check_workflow_smoke import WORKFLOW, check_workflow


class WorkflowSmokeTests(unittest.TestCase):
    def test_workflow_scripts_compile(self):
        blocks, scripts = check_workflow()
        self.assertGreaterEqual(blocks, 2)
        self.assertGreaterEqual(scripts, 2)

    def test_rejects_regression_in_dashboard_assertion(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        corrected = "                  assert html.index(b'YOUR ISLAND JOURNAL')"
        self.assertIn(corrected, text)
        broken = text.replace(corrected, corrected[4:], 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'broken.yml'
            path.write_text(broken, encoding='utf-8')
            with self.assertRaises(IndentationError):
                check_workflow(path)


if __name__ == '__main__':
    unittest.main()
