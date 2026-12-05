import sys
import unittest


class SmokeTests(unittest.TestCase):
    def test_python_311(self):
        self.assertEqual(sys.version_info[:2], (3, 11))

    def test_dependencies_import(self):
        import serial  # noqa: F401
        import PySide6  # noqa: F401


if __name__ == "__main__":
    unittest.main()
