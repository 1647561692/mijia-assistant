import sys
import unittest

from mijia_assistant.app import ensure_standard_streams


class StartupStreamsTest(unittest.TestCase):
    def test_none_standard_streams_are_replaced_for_pythonw(self) -> None:
        original_stdout = sys.stdout
        original_stderr = sys.stderr
        created_streams = []

        try:
            sys.stdout = None
            sys.stderr = None

            ensure_standard_streams()

            self.assertIsNotNone(sys.stdout)
            self.assertIsNotNone(sys.stderr)
            self.assertFalse(sys.stdout.isatty())
            self.assertFalse(sys.stderr.isatty())
            created_streams.extend([sys.stdout, sys.stderr])
        finally:
            for stream in created_streams:
                if stream is not None:
                    stream.close()
            sys.stdout = original_stdout
            sys.stderr = original_stderr


if __name__ == "__main__":
    unittest.main()
