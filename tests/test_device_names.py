from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mijia_assistant.core.device_names import DeviceNameStore
from mijia_assistant.xiaomi import MijiaGateway


class _FakeMijiaAPI:
    def __init__(self) -> None:
        self.requested_home_id = None

    def get_devices_list(self, home_id=None):
        self.requested_home_id = home_id
        if home_id == "home-2":
            return [
                {
                    "did": "did-home-2",
                    "name": "第二套房子音箱",
                    "model": "xiaomi.wifispeaker.oh2p",
                    "isOnline": True,
                    "home_id": "home-2",
                }
            ]
        return [
            {
                "did": "fake-speaker-did",
                "name": "Xiaomi 智能音箱 Pro",
                "model": "xiaomi.wifispeaker.oh2p",
                "isOnline": True,
                "home_id": "fake-home-id",
                "token": "must-not-be-saved",
            }
        ]

    def get_homes_list(self):
        return [
            {
                "id": "fake-home-id",
                "name": "示例之家",
                "uid": "owner-1",
                "roomlist": [
                    {"id": "room-1", "name": "电竞房", "dids": ["fake-speaker-did"]}
                ],
            },
            {
                "id": "home-2",
                "name": "另一套房子",
                "uid": "owner-2",
                "roomlist": [
                    {"id": "room-2", "name": "客厅", "dids": ["did-home-2"]}
                ],
            },
        ]


class DeviceNameStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "device_names.json"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_display_name_prefers_room_and_persists_without_sensitive_fields(self):
        store = DeviceNameStore(self.path)
        info = store.upsert(
            "fake-speaker-did",
            name="Xiaomi 智能音箱 Pro",
            room_name="电竞房",
            home_name="示例之家",
            model="xiaomi.wifispeaker.oh2p",
        )
        store.update_many([info])

        self.assertEqual(info.display_name, "Xiaomi 智能音箱 Pro（电竞房）")

        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertNotIn("token", raw["fake-speaker-did"])
        self.assertNotIn("localip", raw["fake-speaker-did"])

        reloaded = DeviceNameStore(self.path)
        self.assertEqual(
            reloaded.resolve("fake-speaker-did"),
            "Xiaomi 智能音箱 Pro（电竞房）",
        )
        self.assertEqual(reloaded.resolve("missing", "999"), "999")

    def test_alias_is_persisted_and_preserved_by_device_sync(self):
        store = DeviceNameStore(self.path)
        info = store.upsert(
            "fake-speaker-did",
            name="Xiaomi 智能音箱 Pro",
            room_name="电竞房",
        )
        store.update_many([info])

        aliased = store.set_alias("fake-speaker-did", "电竞大屏")
        self.assertEqual(aliased.display_name, "电竞大屏（电竞房）")

        # 模拟下一次从米家同步：接口不返回别名，本地别名不能被覆盖。
        synced = store.upsert(
            "fake-speaker-did",
            name="Xiaomi 智能音箱 Pro",
            room_name="电竞房",
        )
        self.assertEqual(synced.alias, "电竞大屏")
        self.assertEqual(synced.display_name, "电竞大屏（电竞房）")

        reloaded = DeviceNameStore(self.path)
        self.assertEqual(reloaded.resolve("fake-speaker-did"), "电竞大屏（电竞房）")

        cleared = reloaded.set_alias("fake-speaker-did", "")
        self.assertEqual(cleared.display_name, "Xiaomi 智能音箱 Pro（电竞房）")

    def test_gateway_list_speakers_loads_room_mapping(self):
        auth_path = Path(self.temp_dir.name) / "auth.json"
        gateway = MijiaGateway(auth_path, self.path)
        gateway._api = _FakeMijiaAPI()

        speakers = gateway.list_speakers()

        self.assertEqual(len(speakers), 1)
        self.assertEqual(speakers[0].room_name, "电竞房")
        self.assertEqual(
            speakers[0].full_name,
            "Xiaomi 智能音箱 Pro（电竞房）",
        )
        self.assertEqual(
            gateway.resolve_device_name("fake-speaker-did"),
            "Xiaomi 智能音箱 Pro（电竞房）",
        )

        aliased_name = gateway.set_device_alias("fake-speaker-did", "游戏音箱")
        self.assertEqual(aliased_name, "游戏音箱（电竞房）")

    def test_home_list_and_selected_home_filter(self):
        auth_path = Path(self.temp_dir.name) / "auth.json"
        gateway = MijiaGateway(auth_path, self.path)
        api = _FakeMijiaAPI()
        gateway._api = api

        homes = gateway.list_homes()
        self.assertEqual({home.id for home in homes}, {"fake-home-id", "home-2"})
        first_home = next(home for home in homes if home.id == "fake-home-id")
        self.assertEqual(first_home.owner_id, "owner-1")

        speakers = gateway.list_speakers("home-2")

        self.assertEqual(api.requested_home_id, "home-2")
        self.assertEqual(len(speakers), 1)
        self.assertEqual(speakers[0].room_name, "客厅")
        self.assertEqual(speakers[0].home_name, "另一套房子")


if __name__ == "__main__":
    unittest.main()
