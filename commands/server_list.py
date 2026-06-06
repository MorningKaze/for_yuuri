import base64
import json
import socket
import struct
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_MC_PORT = 25565
PROTOCOL_VERSION = 765
TIMEOUT_SECONDS = 5


def query_server_status(address: str) -> Dict[str, Any]:
    """通过 Minecraft Server List Ping 查询服务器状态，不使用 RCON。"""
    host, port = _parse_address(address)

    with socket.create_connection((host, port), timeout=TIMEOUT_SECONDS) as sock:
        sock.settimeout(TIMEOUT_SECONDS)
        _send_packet(sock, 0x00, _build_handshake(host, port))
        _send_packet(sock, 0x00, b"")

        packet_id, payload = _read_packet(sock)
        if packet_id != 0x00:
            raise ValueError(f"Unexpected status response packet id: {packet_id}")

        status_json, _ = _read_string(payload, 0)
        data = json.loads(status_json)

    players = data.get("players") or {}
    version = data.get("version") or {}
    sample = players.get("sample") or []

    return {
        "address": address,
        "host": host,
        "port": port,
        "online": int(players.get("online") or 0),
        "max": int(players.get("max") or 0),
        "sample_names": [_player_name(player) for player in sample if _player_name(player)],
        "version_name": version.get("name") or "unknown",
        "favicon": data.get("favicon"),
    }


def save_favicon_to_temp_file(favicon: Optional[str]) -> Optional[str]:
    """将 Minecraft favicon 的 data URI/base64 保存为临时 png 文件，返回文件路径。"""
    if not favicon:
        return None

    base64_data = favicon.replace("\n", "")
    if "," in base64_data:
        base64_data = base64_data.split(",", 1)[1]

    image_bytes = base64.b64decode(base64_data)
    cache_dir = Path(tempfile.gettempdir()) / "foryuuri_mc_icons"
    cache_dir.mkdir(parents=True, exist_ok=True)
    icon_path = cache_dir / f"mc_icon_{int(time.time() * 1000)}.png"
    icon_path.write_bytes(image_bytes)
    return str(icon_path)


def build_server_status_render_data(name: str, status: Dict[str, Any]) -> Dict[str, Any]:
    sample_names: List[str] = status.get("sample_names") or []
    if status["online"] == 0:
        players_text = "当前没有玩家在线~"
    elif sample_names:
        players_text = " ".join(sample_names)
    else:
        players_text = "服务器没有公开玩家列表~"

    return {
        "name": name,
        "address": status["address"],
        "online": status["online"],
        "max": status["max"],
        "version_name": status.get("version_name") or "unknown",
        "players_text": players_text,
        "favicon": status.get("favicon"),
    }


def format_server_status_text(status: Dict[str, Any]) -> str:
    result = f"{status['address']}\n在线人数: {status['online']}/{status['max']}"
    sample_names: List[str] = status.get("sample_names") or []
    if status["online"] != 0 and sample_names:
        result += "\n" + " ".join(sample_names)
    return result


def _parse_address(address: str) -> Tuple[str, int]:
    address = address.strip()
    if not address:
        raise ValueError("服务器地址为空")

    if address.startswith("[") and "]" in address:
        host, _, port_text = address[1:].partition("]:")
        return host, int(port_text) if port_text else DEFAULT_MC_PORT

    if address.count(":") == 1:
        host, port_text = address.rsplit(":", 1)
        if port_text.isdigit():
            return host, int(port_text)

    return address, DEFAULT_MC_PORT


def _build_handshake(host: str, port: int) -> bytes:
    return b"".join([
        _write_varint(PROTOCOL_VERSION),
        _write_string(host),
        struct.pack(">H", port),
        _write_varint(1),
    ])


def _send_packet(sock: socket.socket, packet_id: int, payload: bytes):
    packet_data = _write_varint(packet_id) + payload
    sock.sendall(_write_varint(len(packet_data)) + packet_data)


def _read_packet(sock: socket.socket) -> Tuple[int, bytes]:
    packet_length = _read_varint_from_socket(sock)
    packet_data = _recv_exact(sock, packet_length)
    packet_id, offset = _read_varint_from_bytes(packet_data, 0)
    return packet_id, packet_data[offset:]


def _recv_exact(sock: socket.socket, length: int) -> bytes:
    data = b""
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if not chunk:
            raise ConnectionError("连接已关闭")
        data += chunk
    return data


def _read_varint_from_socket(sock: socket.socket) -> int:
    value = 0
    for position in range(5):
        current_byte = sock.recv(1)
        if not current_byte:
            raise ConnectionError("读取 VarInt 时连接已关闭")
        current = current_byte[0]
        value |= (current & 0x7F) << (7 * position)
        if not current & 0x80:
            return value
    raise ValueError("VarInt 过长")


def _read_varint_from_bytes(data: bytes, offset: int) -> Tuple[int, int]:
    value = 0
    for position in range(5):
        if offset >= len(data):
            raise ValueError("读取 VarInt 时数据不足")
        current = data[offset]
        offset += 1
        value |= (current & 0x7F) << (7 * position)
        if not current & 0x80:
            return value, offset
    raise ValueError("VarInt 过长")


def _write_varint(value: int) -> bytes:
    result = bytearray()
    while True:
        temp = value & 0x7F
        value >>= 7
        if value:
            temp |= 0x80
        result.append(temp)
        if not value:
            break
    return bytes(result)


def _write_string(value: str) -> bytes:
    encoded = value.encode("utf-8")
    return _write_varint(len(encoded)) + encoded


def _read_string(data: bytes, offset: int) -> Tuple[str, int]:
    length, offset = _read_varint_from_bytes(data, offset)
    value = data[offset:offset + length].decode("utf-8")
    return value, offset + length


def _player_name(player: Any) -> str:
    if isinstance(player, dict):
        return str(player.get("name") or "")
    return ""
