import io
import unittest
import urllib.error
from unittest import mock

from sylla import __version__, net


def answer(body):
    """What urlopen returns, used as a context manager."""
    return mock.MagicMock(__enter__=lambda s: io.BytesIO(body), __exit__=lambda *a: None)


class GetJsonTest(unittest.TestCase):
    def get(self, **kw):
        with mock.patch.object(net.urllib.request, "urlopen", **kw) as op:
            result = net.get_json("https://example.invalid/x")
        return result, op

    def test_json_and_honest_user_agent(self):
        result, op = self.get(return_value=answer(b'{"a": 1}'))
        self.assertEqual(result, {"a": 1})
        req = op.call_args.args[0]
        self.assertEqual(req.get_header("User-agent"),
                         f"sylla/{__version__} (+https://github.com/caioax/sylla)")

    def test_server_errors_and_bad_json_give_none(self):
        err = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        self.assertIsNone(self.get(side_effect=err)[0])
        self.assertIsNone(self.get(return_value=answer(b"<html>"))[0])

    def test_no_answer_raises_offline(self):
        for err in (urllib.error.URLError("dns"), TimeoutError("slow"), ConnectionResetError()):
            with self.assertRaises(net.Offline):
                self.get(side_effect=err)


if __name__ == "__main__":
    unittest.main()
