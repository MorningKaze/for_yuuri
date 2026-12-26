"""玩家名按服绑定，仅作查询，不提供游戏权限。"""
import asyncio
import re

from .server_list import query_server_status
from ..utils.sql_ops import SqlOps

SERVERS = ("BEE", "neh", "ssibalnh", "susy")
ALIASES = {name.lower(): name for name in SERVERS}
ALIASES.update(dict.fromkeys(("蜜蜂服", "蜂服", "蜜蜂空岛"), "BEE"))
PLAYER = re.compile(r"[A-Za-z0-9_]{1,16}")
QQ = re.compile(r"[1-9][0-9]{4,19}")
LIMIT = asyncio.Semaphore(4)
HELP = "/mc me 查看绑定；/mc where 查自己；/mc find 玩家名；/mc online BEE"


def resolve_server(value):
    return ALIASES.get(value.strip().lower()) if isinstance(value, str) else None


def load_targets(servers, qq):
    with SqlOps() as sql:
        bindings = sql.mc_bindings(qq) if qq else {}
        addresses = {s: sql.get_ip(s) for s in servers if not qq or s in bindings}
    return bindings, addresses


async def inspect_server(server, address, player):
    if not address or address == "null":
        return f"{server}：未取得登记地址"
    try:
        async with LIMIT:
            status = await asyncio.to_thread(query_server_status, address)
        names = sorted({n for n in status["sample_names"] if PLAYER.fullmatch(n)})
        if player:
            found = any(n.lower() == player.lower() for n in names)
            return f"{server}：{player} " + ("出现在在线样本中" if found else "未出现在样本中，无法确认是否在线")
        shown = "、".join(names[:30]) or "未提供有效玩家名"
        return f"{server}：在线 {status['online']}/{status['max']}，玩家样本（最多30人，可能不全）：{shown}"
    except Exception:
        return f"{server}：查询失败，无法确认"


async def query_players(sender, mode, value=""):
    if mode not in ("online", "find", "where", "me") or not isinstance(value, str):
        return HELP
    value = value.strip()
    server = resolve_server(value)
    if mode == "online" and not server:
        return "请选择一个服务器：" + "、".join(SERVERS)
    if mode == "find" and not PLAYER.fullmatch(value):
        return "请输入准确的游戏名（1-16 位英文、数字或下划线）。"
    personal = mode in ("me", "where")
    if personal and not QQ.fullmatch(sender):
        return "无法确认发送者 QQ。"
    try:
        servers = (server,) if mode == "online" else SERVERS
        if mode == "me":
            servers = ()
        bindings, addresses = await asyncio.to_thread(load_targets, servers, sender if personal else None)
        if personal and not bindings:
            return "你还没有绑定游戏名，请联系机器人管理员在游戏内核实后绑定。"
        if mode == "me":
            return "你的绑定：" + "、".join(f"{s}：{n}" for s, n in bindings.items())
        if not addresses:
            return "当前支持的服务器没有对应绑定。"
        results = await asyncio.gather(*(
            inspect_server(s, addr, bindings[s] if personal else value if mode == "find" else None)
            for s, addr in addresses.items()
        ))
        return "\n".join(results)
    except Exception:
        return "暂时无法读取玩家信息，请管理员检查数据库连接及绑定表。"


def manage_binding(args):
    if args == ["init"]:
        with SqlOps() as sql:
            sql.create_mc_bindings()
        return "玩家绑定表已就绪。"
    if len(args) != 4 or args[0] not in ("add", "del"):
        return "/mcbind init 或 /mcbind add|del 服务器 QQ号 游戏名"
    action, raw, qq, player = args
    server = resolve_server(raw)
    if not server or not QQ.fullmatch(qq) or not PLAYER.fullmatch(player):
        return "请核对服务器、QQ号及游戏名。"
    with SqlOps() as sql:
        if action == "del":
            changed = sql.remove_mc_binding(server, qq, player)
            return "已解除绑定。" if changed else "没有完全匹配的绑定。"
        if server not in (sql.list_server() or []):
            return "无法确认该服务器已登记。"
        if not sql.add_mc_binding(server, qq, player):
            return "本服已有该账号或游戏名的绑定，未覆盖。"
        return f"已绑定 {server} 的 {player}，仅供查询。"
