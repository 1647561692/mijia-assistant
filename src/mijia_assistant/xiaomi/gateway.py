"""米家网关适配层。

界面和后续插件只依赖本文件中的稳定接口，不直接调用 mijiaAPI。
当前适配并锁定验证的是 mijiaAPI 5.0.0；该库的扫码流程只公开了阻塞式 login()，
因此这里使用其已拆分的非阻塞二维码获取和长轮询完成方法。
"""

from __future__ import annotations

import io
import json
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import qrcode
import requests

from mijiaAPI import mijiaAPI, mijiaDevice

from ..core.device_names import DeviceNameStore, format_device_display_name
from ..core.logging_setup import get_logger

logger = get_logger(__name__)


class GatewayError(RuntimeError):
    """米家网关可展示错误。"""


class NotLoggedInError(GatewayError):
    """没有可用登录凭证或登录已失效。"""


class SpeakerActionUnsupportedError(GatewayError):
    """当前音箱规格不支持 play-text 动作。"""


class DeliveryUncertainError(GatewayError):
    """请求超时或连接中断，无法确认音箱是否已经播报。"""


@dataclass(frozen=True)
class QrLoginSession:
    """一次等待扫码的登录会话。"""

    login_url: str
    qr_png: bytes
    raw: dict[str, Any]


@dataclass(frozen=True)
class Home:
    """米家家庭摘要。"""

    id: str
    name: str
    owner_id: str = ""


@dataclass(frozen=True)
class Speaker:
    """音箱设备摘要。"""

    did: str
    name: str
    model: str
    online: bool
    home_name: str = ""
    room_name: str = ""
    alias: str = ""

    @property
    def full_name(self) -> str:
        location = self.room_name or self.home_name
        primary = self.alias or self.name
        return format_device_display_name(primary, location, self.did)

    @property
    def display_name(self) -> str:
        status = "在线" if self.online else "状态未知/离线"
        return f"{self.full_name}（{status}）"


class MijiaGateway:
    """封装扫码登录、设备查询和小爱 TTS。"""

    MAX_SPEAK_TEXT_LENGTH = 1000
    VOLUME_SIID = 2
    VOLUME_PIID = 1

    def __init__(
        self,
        auth_path: str | Path,
        device_cache_path: str | Path | None = None,
    ) -> None:
        self.auth_path = Path(auth_path)
        self.device_names = DeviceNameStore(
            Path(device_cache_path)
            if device_cache_path is not None
            else self.auth_path.parent / "device_names.json"
        )
        self._api: mijiaAPI | None = None
        self.selected_home_id = ""

    @property
    def api(self) -> mijiaAPI:
        if self._api is None:
            self.auth_path.parent.mkdir(parents=True, exist_ok=True)
            self._api = mijiaAPI(str(self.auth_path))
        return self._api

    def has_saved_auth(self) -> bool:
        return self.auth_path.exists() and self.auth_path.stat().st_size > 0

    def resolve_device_name(self, did: str | None, fallback: str | None = None) -> str:
        return self.device_names.resolve(did, fallback)

    def set_device_alias(self, did: str, alias: str) -> str:
        """保存设备本地别名，并返回可直接展示的完整名称。"""

        info = self.device_names.set_alias(did, alias)
        return info.display_name

    def get_volumes(self, dids: list[str]) -> dict[str, int | None]:
        """批量读取音箱音量；单台失败时对应值为 None。"""

        normalized_dids = [str(did).strip() for did in dids if str(did).strip()]
        if not normalized_dids:
            return {}

        params = [
            {
                "did": did,
                "siid": self.VOLUME_SIID,
                "piid": self.VOLUME_PIID,
            }
            for did in normalized_dids
        ]
        try:
            results = self.api.get_devices_prop(params)
        except Exception as exc:
            if self._looks_like_auth_error(exc):
                raise NotLoggedInError("登录已失效，请重新扫码登录。") from exc
            raise GatewayError(f"获取音箱音量失败：{exc}") from exc

        if isinstance(results, dict):
            results = [results]

        volumes: dict[str, int | None] = {did: None for did in normalized_dids}
        for item in results or []:
            did = str(item.get("did", "")).strip()
            if did and item.get("code") == 0 and item.get("value") is not None:
                try:
                    volumes[did] = int(item["value"])
                except (TypeError, ValueError):
                    volumes[did] = None
        return volumes

    def set_volume(self, did: str, volume: int) -> None:
        """设置单台音箱音量。"""

        self.set_volumes({str(did): int(volume)})

    def set_volumes(self, did_volumes: dict[str, int]) -> None:
        """批量设置音箱音量；网关 code=1 表示已受理但结果不确定。"""

        params = []
        for raw_did, raw_volume in did_volumes.items():
            did = str(raw_did).strip()
            if not did:
                continue
            try:
                volume = int(raw_volume)
            except (TypeError, ValueError) as exc:
                raise GatewayError("音量必须是 0 到 100 的整数。") from exc
            if not 0 <= volume <= 100:
                raise GatewayError("音量范围为 0 到 100。")
            params.append(
                {
                    "did": did,
                    "siid": self.VOLUME_SIID,
                    "piid": self.VOLUME_PIID,
                    "value": volume,
                }
            )

        if not params:
            return

        try:
            results = self.api.set_devices_prop(params)
        except Exception as exc:
            if self._looks_like_auth_error(exc):
                raise NotLoggedInError("登录已失效，请重新扫码登录。") from exc
            if self.is_network_uncertain(exc):
                raise DeliveryUncertainError(
                    "网络异常，无法确认音量是否已经同步；请确认后再重试。"
                ) from exc
            raise GatewayError(f"设置音箱音量失败：{exc}") from exc

        if isinstance(results, dict):
            results = [results]

        failures = []
        for item in results or []:
            code = item.get("code", 0)
            if code not in (0, 1):
                did = item.get("did", "")
                message = item.get("message") or item.get("error") or f"错误码 {code}"
                failures.append(f"{did}: {message}")
        if failures:
            raise GatewayError("部分音箱音量设置失败：" + "；".join(failures))

    def auth_summary(self) -> dict[str, str] | None:
        """返回可展示的非敏感登录信息；绝不返回 token、cookie 或签名。"""

        if not self.has_saved_auth():
            return None
        try:
            data = json.loads(self.auth_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

        # 用户明确要求本机界面直接展示账号 ID；这里只读取账号标识，不返回 token。
        user_id = str(data.get("userId") or data.get("cUserId") or "已登录")

        expire_timestamp = self._timestamp(data.get("expireTime"))
        expire_state = "unknown"
        expire_days: int | None = None
        if expire_timestamp is not None:
            expire_days = int((expire_timestamp - datetime.now().timestamp()) / 86400)
            if expire_days < 0:
                expire_state = "expired"
            elif expire_days <= 7:
                expire_state = "expiring"
            else:
                expire_state = "valid"

        return {
            "user_id": user_id,
            "save_time": self._format_time(data.get("saveTime")),
            "expire_time": self._format_time(data.get("expireTime")),
            "expire_state": expire_state,
            "expire_days": str(expire_days) if expire_days is not None else "",
        }

    @staticmethod
    def _timestamp(value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            timestamp = float(value)
            if timestamp > 10_000_000_000:
                timestamp /= 1000
            return timestamp
        except (TypeError, ValueError):
            return None

    @classmethod
    def _format_time(cls, value: Any) -> str:
        timestamp = cls._timestamp(value)
        if timestamp is None:
            return "未知"
        try:
            return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, ValueError):
            return str(value)

    def check_available(self) -> bool:
        """检查已保存凭证是否可用；库内部会尝试用 passToken 刷新。"""

        if not self.has_saved_auth():
            return False
        try:
            return bool(self.api.available)
        except Exception:
            # 网络异常、风控、凭证损坏等都进入重新扫码流程；具体错误由调用方保留。
            return False

    def begin_qr_login(self) -> QrLoginSession | None:
        """获取二维码。若旧 Token 已成功刷新，则返回 None 表示无需扫码。"""

        try:
            data = self.api._get_qr_login_data()
        except Exception as exc:
            raise GatewayError(f"获取登录二维码失败：{exc}") from exc

        if data.get("refreshed"):
            return None

        login_url = data.get("loginUrl")
        if not login_url:
            raise GatewayError("小米登录接口未返回二维码链接，请稍后重试。")

        return QrLoginSession(
            login_url=login_url,
            qr_png=self.render_qr_png(login_url),
            raw=data,
        )

    def complete_qr_login(self, session: QrLoginSession) -> None:
        """长轮询等待扫码确认并保存凭证。"""

        try:
            self.api._complete_qr_login(session.raw)
        except Exception as exc:
            message = str(exc)
            if "超时" in message:
                raise GatewayError("二维码已超时，请点击刷新后重新扫码。") from exc
            raise GatewayError(f"扫码登录失败：{message}") from exc

    def list_homes(self) -> list[Home]:
        """列出账号可见的全部家庭。"""

        try:
            homes = self.api.get_homes_list()
        except Exception as exc:
            if self._looks_like_auth_error(exc):
                raise NotLoggedInError("登录已失效，请重新扫码登录。") from exc
            raise GatewayError(f"获取家庭列表失败：{exc}") from exc

        result = []
        for home in homes or []:
            home_id = str(home.get("id", "")).strip()
            if not home_id:
                continue
            result.append(
                Home(
                    id=home_id,
                    name=str(home.get("name", "")).strip() or f"家庭 {home_id}",
                    owner_id=str(home.get("uid", "")).strip(),
                )
            )
        result.sort(key=lambda item: item.name.casefold())
        return result

    def list_speakers(self, home_id: str | None = None) -> list[Speaker]:
        """列出指定家庭或全部家庭中的小爱/音箱类设备。"""

        effective_home_id = (
            home_id if home_id is not None else self.selected_home_id
        )
        effective_home_id = str(effective_home_id or "").strip() or None

        try:
            devices = self.api.get_devices_list(effective_home_id)
        except Exception as exc:
            if self._looks_like_auth_error(exc):
                raise NotLoggedInError("登录已失效，请重新扫码登录。") from exc
            raise GatewayError(f"获取设备列表失败：{exc}") from exc

        home_names, room_by_did = self._load_room_maps(effective_home_id)

        speakers: list[Speaker] = []
        name_infos = []
        for device in devices or []:
            if not self._is_speaker(device):
                continue
            did = str(device.get("did", "")).strip()
            name = str(device.get("name", "")).strip() or did or "未命名音箱"
            if not did:
                continue

            home_id = str(device.get("home_id", "")).strip()
            home_name = home_names.get(home_id, "")
            room_name = room_by_did.get(did, "")
            model = str(device.get("model", ""))
            name_info = self.device_names.upsert(
                did,
                name=name,
                room_name=room_name,
                home_name=home_name,
                model=model,
            )
            speaker = Speaker(
                did=did,
                name=name,
                model=model,
                online=bool(device.get("isOnline", False)),
                home_name=home_name,
                room_name=room_name,
                alias=name_info.alias,
            )
            speakers.append(speaker)
            name_infos.append(name_info)

        if name_infos:
            self.device_names.update_many(name_infos)

        speakers.sort(key=lambda item: item.full_name.casefold())
        return speakers

    def _load_room_maps(
        self, selected_home_id: str | None = None
    ) -> tuple[dict[str, str], dict[str, str]]:
        home_names: dict[str, str] = {}
        room_by_did: dict[str, str] = {}
        try:
            homes = self.api.get_homes_list()
        except Exception as exc:  # 房间信息失败不应影响设备列表主流程
            logger.warning("获取家庭房间信息失败：%s", exc)
            return home_names, room_by_did

        for home in homes or []:
            home_id = str(home.get("id", "")).strip()
            home_name = str(home.get("name", "")).strip()
            if home_id:
                home_names[home_id] = home_name

            if selected_home_id and home_id != selected_home_id:
                continue

            for room in home.get("roomlist", []) or []:
                room_name = str(room.get("name", "")).strip()
                for did in room.get("dids", []) or []:
                    did_text = str(did).strip()
                    if did_text and room_name:
                        room_by_did[did_text] = room_name

        return home_names, room_by_did

    def speak(self, speaker_did: str, text: str) -> None:
        """通过指定音箱执行 play-text，让音箱直接朗读文本。"""

        content = text.strip()
        if not content:
            raise GatewayError("播报内容不能为空。")
        if len(content) > self.MAX_SPEAK_TEXT_LENGTH:
            raise GatewayError(
                f"播报内容过长，第一版限制为 {self.MAX_SPEAK_TEXT_LENGTH} 字以内。"
            )

        try:
            speaker = mijiaDevice(self.api, did=speaker_did)
            speaker.run_action("play-text", _in=[content])
        except (requests.Timeout, requests.ConnectionError) as exc:
            raise DeliveryUncertainError(
                "网络超时或连接中断，无法确认音箱是否已经播报；请确认后再手动重发。"
            ) from exc
        except ValueError as exc:
            if "不支持的动作" in str(exc):
                raise SpeakerActionUnsupportedError(
                    "该音箱的设备规格中没有 play-text 动作，后续需要适配 MIoT 或 MiNA 接口。"
                ) from exc
            raise GatewayError(f"音箱参数错误：{exc}") from exc
        except Exception as exc:
            if self._looks_like_auth_error(exc):
                raise NotLoggedInError("登录已失效，请重新扫码登录。") from exc
            if self.is_network_uncertain(exc):
                raise DeliveryUncertainError(
                    "网络异常，无法确认音箱是否已经播报；请确认后再手动重发。"
                ) from exc
            raise GatewayError(f"发送播报失败：{exc}") from exc

    @staticmethod
    def render_qr_png(content: str) -> bytes:
        qr = qrcode.QRCode(border=2, box_size=8)
        qr.add_data(content)
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    @staticmethod
    def _is_speaker(device: dict[str, Any]) -> bool:
        model = str(device.get("model", "")).lower()
        spec_type = str(device.get("spec_type", "")).lower()
        return "xiaomi.wifispeaker" in model or "device:speaker" in spec_type

    @staticmethod
    def _looks_like_auth_error(exc: Exception) -> bool:
        text = str(exc).lower()
        markers = (
            "login failed",
            "not login",
            "unauthorized",
            "service token",
            "token",
            "登录",
            "未登录",
            "认证",
            "401",
        )
        return any(marker in text for marker in markers)

    @staticmethod
    def is_network_uncertain(exc: Exception) -> bool:
        """请求超时/连接中断时，无法确认音箱是否已经收到指令。"""

        return isinstance(exc, (requests.Timeout, requests.ConnectionError))
