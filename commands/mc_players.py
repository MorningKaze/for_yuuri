"""正版游戏名全局绑定，仅作查询，不提供游戏权限。"""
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
INIT_NOTICE = "请 AstrBot 管理员先执行 mcbind init 初始化全局绑定表。"
HELP = "/mc me 查看绑定；/mc where 查自己；/mc find 玩家名；/mc online BEE"


def resolve_server(value):
    return ALIASES.get(value.strip().lower()) if isinstance(value, str) else None


def load_targets(servers, qq):
    with SqlOps() as sql:
        if qq and not sql.mc_accounts_ready():
            return None, {}, INIT_NOTICE
        player = sql.mc_player(qq) if qq else None
        if qq and not player:
            return None, {}, "你还没有绑定正版游戏名，请联系管理员核实后绑定。"
        return player, {s: sql.get_ip(s) for s in servers}, None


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
        player, addresses, notice = await asyncio.to_thread(
            load_targets, servers, sender if personal else None
        )
        if notice:
            return notice
        if mode == "me":
            return f"你的正版游戏名：{player}（全服通用）"
        target = value if mode == "find" else player
        results = await asyncio.gather(*(
            inspect_server(s, addr, target)
            for s, addr in addresses.items()
        ))
        return "\n".join(results)
    except Exception:
        return "暂时无法读取玩家信息，请管理员检查数据库连接及绑定表。"


def manage_binding(args):
    if args == ["init"]:
        with SqlOps() as sql:
            return sql.create_mc_bindings()
    if len(args) != 3 or args[0] not in ("add", "del"):
        return "/mcbind init 或 /mcbind add|del QQ号 正版游戏名（无需服务器名）"
    action, qq, player = args
    if not QQ.fullmatch(qq) or not PLAYER.fullmatch(player):
        return "请核对 QQ 号和正版游戏名。"
    with SqlOps() as sql:
        if not sql.mc_accounts_ready():
            return INIT_NOTICE
        if action == "del":
            changed = sql.remove_mc_binding(qq, player)
            return "已解除全局绑定。" if changed else "没有完全匹配的绑定。"
        if not sql.add_mc_binding(qq, player):
            return "该 QQ 或游戏名已有绑定，未覆盖。"
        return f"已绑定正版游戏名 {player}，全服通用，仅供查询。"
