import contextlib
import io
import subprocess
import sys
import unittest

import cbench_pkg.cli


class SmokeIntegrationTestCase(unittest.TestCase):
    def test_cli_smoke_execution(self):
        """Test cbench CLI execution with minimal workload flags."""
        cmd = [
            sys.executable,
            "cbench",
            "--fc=10",
            "--fd=10",
            "--rc=1",
            "--languages=C:tcc,Python:python3,Lua:luajit,Perl:perl"
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(
            res.returncode,
            0,
            f"cbench failed with exit code {res.returncode}.\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
        # Check stderr has no python tracebacks or unhandled errors
        self.assertNotIn("Traceback (most recent call last)", res.stderr)
        self.assertNotIn("Exception:", res.stderr)

        # Check stdout contains markdown table headers and formatting
        self.assertIn("Language (Exec)", res.stdout)
        self.assertIn("|", res.stdout)
        self.assertIn("C (tcc", res.stdout)
        self.assertIn("Python (python3", res.stdout)
        self.assertIn("Lua (luajit", res.stdout)
        self.assertIn("Perl (perl", res.stdout)
    def test_cli_interruption(self):
        """Test cbench CLI execution interrupted by SIGINT."""
        import time
        import signal
        cmd = [
            sys.executable,
            "cbench",
            "--fc=50",
            "--fd=50",
            "--rc=5",
            "--languages=C:tcc,Python:python3,Lua:luajit,Perl:perl"
        ]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        time.sleep(0.4)
        proc.send_signal(signal.SIGINT)
        try:
            stdout, stderr = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()

        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback (most recent call last)", stderr)
        self.assertNotIn("IndexError", stderr)
        self.assertNotIn("Fatal Python error", stderr)

    def test_programmatic_main_invocation(self):
        """Test invoking cbench_pkg.cli.main programmatically."""
        old_argv = sys.argv
        sys.argv = [
            "cbench",
            "--fc=10",
            "--fd=10",
            "--rc=1",
            "--languages=C:tcc,Lua:luajit"
        ]
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        try:
            with contextlib.redirect_stdout(stdout_capture), contextlib.redirect_stderr(stderr_capture):
                cbench_pkg.cli.main()
        except SystemExit as e:
            self.assertEqual(e.code, 0, f"cbench main exited with code {e.code}")
        finally:
            sys.argv = old_argv

        stdout = stdout_capture.getvalue()
        stderr = stderr_capture.getvalue()

        self.assertIn("Language (Exec)", stdout)
        self.assertIn("C (tcc", stdout)
        self.assertIn("Lua (luajit", stdout)

    def test_all_languages_documented_in_readme(self):
        """Ensure every registered language is documented in README.md."""
        import re
        import cbench_pkg.types
        import cbench_pkg.cli  # noqa: F401
        with open("README.md", "r") as f:
            readme = f.read()
        for lang_name in cbench_pkg.types.LANGUAGES:
            pattern = rf'(?:\[{re.escape(lang_name)}\]|\b{re.escape(lang_name)}\s*\()'
            found = bool(re.search(pattern, readme))
            cell_pattern = rf'\|\s*{re.escape(lang_name)}\s*\|'
            if not found:
                found = bool(re.search(cell_pattern, readme))
            self.assertTrue(found, f"Language '{lang_name}' is registered in code but missing from README.md tables")

    def test_lean_language_support(self):
        """Test Lean language registration and benchmark configuration."""
        import cbench_pkg.types
        import cbench_pkg.cli  # noqa: F401
        spec = cbench_pkg.types.lang_support('Lean')
        self.assertEqual(str(spec.name), 'Lean')
        self.assertEqual([str(e) for e in spec.exes], ['lean'])
        self.assertEqual(str(spec.extension), 'lean')
        self.assertEqual(str(spec.int_type), 'Int')
        self.assertIn('check', spec.ops)
        self.assertIn('build', spec.ops)
        self.assertEqual(tuple(spec.templated_variants), (False,))
        self.assertEqual(tuple(spec.aliases), ('lean4',))
        self.assertEqual(spec.tier, 2)

    def test_gig_language_support(self):
        """Test Gig language support."""
        import cbench_pkg.types
        import cbench_pkg.cli  # noqa: F401
        spec = cbench_pkg.types.lang_support('Gig')
        self.assertEqual(str(spec.name), 'Gig')
        self.assertEqual([str(e) for e in spec.exes], ['gig'])
        self.assertEqual(str(spec.extension), 'gig')
        self.assertEqual(str(spec.int_type), 'u64')
        self.assertIn('check', spec.ops)
        self.assertIn('build', spec.ops)
        self.assertEqual(tuple(spec.templated_variants), (False, True))
        self.assertEqual(tuple(spec.aliases), ('gig',))
        self.assertEqual(spec.tier, 2)


if __name__ == "__main__":
    unittest.main()
