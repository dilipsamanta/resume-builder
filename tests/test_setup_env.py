"""Run from the plugin folder:  python -m unittest discover -s tests -v

test_create_then_reuse downloads the pinned packages, so it needs internet access.
"""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import setup_env  # noqa: E402


def call(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = setup_env.main(list(args))
    return code, json.loads(out.getvalue())


class SetupEnvTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # A space and non-English letters, as in many real user folders.
        self.data = Path(temp.name) / "Zoë 山田 data"

    def test_check_changes_nothing(self):
        code, result = call("--data-dir", str(self.data), "--check")
        self.assertEqual((code, result["ready"], result["python"]), (0, False, None))
        self.assertFalse(self.data.exists())

    def test_unfilled_variable_is_rejected(self):
        code, result = call("--data-dir", "${CLAUDE_PLUGIN_DATA}")
        self.assertEqual((code, result["ok"]), (1, False))

    def test_missing_python_gives_install_steps(self):
        with mock.patch.object(setup_env, "run", return_value=None):
            code, result = call("--data-dir", str(self.data))
        self.assertEqual(code, 1)
        self.assertIn("Python was not found", result["error"])
        self.assertIn("Install it", result["error"])

    def test_old_python_is_named(self):
        old = mock.Mock(returncode=0, stdout=b"3.8\n/usr/bin/python3\n")
        with mock.patch.object(setup_env, "run", return_value=old):
            with self.assertRaisesRegex(setup_env.SetupError, "Only Python 3.8 was found"):
                setup_env.find_python()

    def test_create_then_reuse(self):
        code, first = call("--data-dir", str(self.data))
        self.assertEqual((code, first.get("created")), (0, True), first)
        self.assertTrue(Path(first["python"]).is_file())

        _, second = call("--data-dir", str(self.data))
        self.assertEqual((second["ready"], second["created"]), (True, False))

        # A change to the pinned versions must trigger a reinstall.
        with mock.patch.object(setup_env, "requirements_hash", return_value="changed"):
            _, changed = call("--data-dir", str(self.data), "--check")
        self.assertFalse(changed["ready"])

        # A broken environment is noticed and repaired.
        Path(first["python"]).unlink()
        _, broken = call("--data-dir", str(self.data), "--check")
        self.assertFalse(broken["ready"])
        code, repaired = call("--data-dir", str(self.data))
        self.assertEqual((code, repaired.get("created")), (0, True), repaired)


if __name__ == "__main__":
    unittest.main()
