"""单个游戏账号的 OP 授予和撤销。"""
import re

from .rcon_log import run_logged


def change_operator(client, server, action, player, body):
    if (action not in ("op", "deop") or not isinstance(player, str)
            or not re.fullmatch(r"[A-Za-z0-9_]{1,16}", player)
            or not re.search(r"(?<![A-Za-z0-9_@])" + player + r"(?![A-Za-z0-9_])", body, re.I | re.ASCII)):
        return "请把要操作的游戏名和要改的权限一起告诉我。"
    if action == "op":
        online = run_logged(client, server, "list", "uuids")
        matches = re.findall(r"(?<!\w)(" + player + r")\s*\([0-9a-f-]{36}\)", online or "", re.I | re.ASCII)
        if len(matches) != 1:
            return f"在线名单里没找到 {player}，等他上线再给吧。"
        player = matches[0]
    raw = run_logged(client, server, action, player) or ""
    text = re.sub("§.", "", raw).strip().lower()
    if action == "op":
        if "already" in text or "已经是" in text:
            return f"{player} 已经有 OP 了。"
        if text.startswith("made ") and "server operator" in text and player.lower() in text:
            return f"已给 {player} 开了 OP。"
    else:
        if "nothing changed" in text or "not an operator" in text:
            return f"{player} 本来就没有 OP。"
        if text.startswith("removed ") and "server operator" in text and player.lower() in text:
            return f"已收回 {player} 的 OP。"
    return f"没能确认 {player} 的 OP 状态，看看控制台回执吧。"
