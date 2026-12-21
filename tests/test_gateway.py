import json
from pathlib import Path
import tempfile
import unittest

from mijia_assistant.xiaomi import MijiaGateway
from mijia_assistant.xiaomi.gateway import GatewayError


class GatewayHelperTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.gateway = MijiaGateway(Path(self.temp_dir.name) / "auth.json")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_detects_xiaomi_speaker_by_model(self) -> None:
        self.assertTrue(
            MijiaGateway._is_speaker({"model": "xiaomi.wifispeaker.lx04"})
        )
        self.assertFalse(MijiaGateway._is_speaker({"model": "yeelink.light.lamp1"}))

    def test_render_qr_png(self) -> None:
        png = MijiaGateway.render_qr_png("https://example.com/login")
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_empty_text_is_rejected_before_network(self) -> None:
        with self.assertRaises(Exception):
            self.gateway.speak("did", "   ")

    def test_get_volumes_uses_standard_speaker_property(self) -> None:
        class FakeMijiaAPI:
            def __init__(self) -> None:
                self.params = None

            def get_devices_prop(self, params):
                self.params = params
                return [{"did": "981", "code": 0, "value": 72}]

        fake_api = FakeMijiaAPI()
        self.gateway._api = fake_api

        volumes = self.gateway.get_volumes(["981"])

        self.assertEqual(volumes, {"981": 72})
        self.assertEqual(
            fake_api.params,
            [{"did": "981", "siid": 2, "piid": 1}],
        )

    def test_set_volumes_rejects_invalid_range_before_request(self) -> None:
        class FakeMijiaAPI:
            def set_devices_prop(self, params):
                raise AssertionError("不应发送请求")

        self.gateway._api = FakeMijiaAPI()

        with self.assertRaises(GatewayError):
            self.gateway.set_volume("981", 101)

    def test_set_volumes_accepts_code_one_as_accepted(self) -> None:
        class FakeMijiaAPI:
            def __init__(self) -> None:
                self.params = None

            def set_devices_prop(self, params):
                self.params = params
                return [{"did": "981", "code": 1}]

        fake_api = FakeMijiaAPI()
        self.gateway._api = fake_api

        self.gateway.set_volume("981", 35)

        self.assertEqual(
            fake_api.params,
            [{"did": "981", "siid": 2, "piid": 1, "value": 35}],
        )

    def test_auth_summary_shows_account_id_without_mask(self) -> None:
        auth_path = Path(self.temp_dir.name) / "auth.json"
        auth_path.write_text(
            json.dumps({"userId": "100000001", "serviceToken": "secret"}),
            encoding="utf-8",
        )
        gateway = MijiaGateway(auth_path)

        summary = gateway.auth_summary()

        self.assertIsNotNone(summary)
        self.assertEqual(summary["user_id"], "100000001")
        self.assertNotIn("***", summary["user_id"])
        self.assertNotIn("serviceToken", summary)


if __name__ == "__main__":
    unittest.main()
