import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import localmd_links


class LocalMarkdownLinksTests(unittest.TestCase):
    def test_valid_file_and_heading_links(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            guide = root / "guide.md"
            guide.write_text(
                "# Getting Started\n\n"
                "## Install & Run\n\n"
                "## Install & Run\n",
                encoding="utf-8",
            )
            readme = root / "README.md"
            readme.write_text(
                "[guide](guide.md#install--run)\n"
                "[duplicate heading](guide.md#install--run-1)\n"
                "[same document](#top)\n\n"
                "# Top\n",
                encoding="utf-8",
            )

            issues = localmd_links.check_markdown([readme], root=root)

            self.assertEqual([], issues)

    def test_reports_missing_file_and_anchor(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            target = root / "guide.md"
            target.write_text("# Available Heading\n", encoding="utf-8")
            readme = root / "README.md"
            readme.write_text(
                "[missing](missing.md)\n"
                "[bad anchor](guide.md#not-there)\n"
                "[external](https://example.com/nope)\n"
                "`[inside code](not-real.md)`\n"
                "```md\n[inside fence](not-real-either.md)\n```\n",
                encoding="utf-8",
            )

            issues = localmd_links.check_markdown([readme], root=root)

            self.assertEqual(2, len(issues))
            self.assertIn("does not exist", issues[0].message)
            self.assertIn("anchor not found", issues[1].message)

    def test_reference_definitions_are_checked(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text(
                "See the [project][source].\n\n[source]: ./project\n",
                encoding="utf-8",
            )

            issues = localmd_links.check_markdown([readme], root=root)

            self.assertEqual(1, len(issues))
            self.assertEqual("./project", issues[0].target)

    def test_command_exit_code(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text("[broken](missing.md)\n", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(Path(localmd_links.__file__).resolve()),
                    str(root),
                ],
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(1, result.returncode)
            self.assertIn("README.md:1", result.stdout)


if __name__ == "__main__":
    unittest.main()
