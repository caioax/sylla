import re
import unittest

import sylla
from sylla import cli


class PackageTest(unittest.TestCase):
    def test_version_is_pep440_like(self):
        self.assertRegex(sylla.__version__, r"^\d+\.\d+\.\d+")

    def test_cli_has_entry_point(self):
        self.assertTrue(callable(cli.main))

    def test_pyproject_entry_point_matches(self):
        with open("pyproject.toml", encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(re.search(r'^sylla = "sylla\.cli:main"$', text, re.M))


if __name__ == "__main__":
    unittest.main()
