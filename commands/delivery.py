"""单服、仅本机回环。模型与聊天消息均不能指定 RCON 端点或命令。"""
import re

from .rcon_log import run_logged
from collections.abc import Mapping
import secrets
from uuid import UUID

from astrbot.api import logger

from .item_requests import CATALOG
from .approval_replies import RequestMessage
from ..utils.sql_ops import SqlOps

RESULTS = {
    "pending": "等管理员回复", "expired": "这条申请过期了", "rejected": "这次没通过",
    "running": "正在处理，稍后再查一下",
    "offline": "没在服里找到对应的玩家", "failed": "没能查到在线名单",
    "unknown": "没看懂服务器的回复，帮我看一眼背包吧",
    "accepted": "服务器说已经给你啦",
    "no_player": "服务器没找到这名玩家", "permission": "服务器没给我发物品的权限",
    "bad_item": "服务器不认识这个物品", "bad_command": "服务器没认出这条发放指令",
    "empty": "服务器没回消息，看看背包里有没有吧",
    "timeout": "等回执超时了，看看背包里有没有吧",
    "interrupted": "发放时连接出了点问题，看看背包里有没有吧",
}


def config(settings):
    """只使用本插件面板配置；不允许通过配置改写端点、物品或数量上限。"""
    raw = settings if isinstance(settings, Mapping) else {}

    def field(key):
        value = raw.get(key)
        return value.strip() if isinstance(value, str) else ""

    identity_errors = {}

    def qq(key):
        value = raw.get(key)
        if type(value) is int:
            value = str(value)
        if isinstance(value, str):
            value = value.strip()
        if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{4,19}", value):
            return value
        identity_errors[key] = "未读取到值" if value is None or value == "" else "格式错误"
        return ""

    password = raw.get("password")
    admin, requester = qq("admin"), qq("player_qq")
    name, uid = field("player_name"), field("player_uuid")
    players = {}
    if requester and re.fullmatch(r"[A-Za-z0-9_]{1,16}", name):
        try:
            parsed = UUID(uid)
            if parsed.version == 4:
                players[requester] = {name: str(parsed)}
        except ValueError:
            pass
    return {
        "server": "BEE", "port": 25575,
        "bot": qq("bot"), "group": qq("group"), "admins": [admin] if admin else [],
        "players": players, "identity_errors": identity_errors,
        "password": password if isinstance(password, str) and password.strip() else "",
        "enabled": raw.get("enabled") is True,
    }


def enabled(cfg, bot, group):
    return bool(cfg["enabled"] and cfg["password"] and cfg["players"] and cfg["admins"]
                and bot and group and cfg["bot"] == bot and cfg["group"] == group)


# 只从随插件发布的原版目录选择普通物品，不接受聊天中的组件或命令。
EXCLUDED = {
    "air", "bundle", "barrier", "structure_void", "structure_block", "jigsaw",
    "debug_stick", "command_block", "chain_command_block", "repeating_command_block",
    "command_block_minecart", "light", "bedrock", "end_portal_frame", "spawner",
    "trial_spawner", "vault", "knowledge_book", "written_book", "tipped_arrow",
    "potion", "splash_potion", "lingering_potion", "filled_map", "enchanted_book",
    "suspicious_stew", "goat_horn", "reinforced_deepslate", "budding_amethyst",
}


def ordinary(item):
    return (item in CATALOG and item not in EXCLUDED and not item.endswith("_spawn_egg")
            and re.fullmatch(r"[a-z0-9_]+", item))


def online_uuid(cfg, player):
    from rcon.source import Client
    with Client("127.0.0.1", cfg["port"], passwd=cfg["password"], timeout=5) as client:
        players = run_logged(client, cfg["server"], "list", "uuids")
    matches = re.findall(
        rf"(?<!\w){re.escape(player)}\s*\(([0-9a-f-]{{36}})\)", players, re.I | re.ASCII
    )
    if len(matches) != 1:
        raise ValueError("offline")
    return str(UUID(matches[0]))


def target(cfg, requester, player, item, qty, saved_uuid=None):
    if not re.fullmatch(r"[A-Za-z0-9_]{1,16}", player) or not ordinary(item) or not 1 <= qty <= 64:
        raise ValueError("invalid request")
    pinned = cfg["players"].get(requester)
    if pinned and player not in pinned:
        raise ValueError("binding changed")
    uid = UUID(pinned[player] if pinned else (saved_uuid or online_uuid(cfg, player)))
    if uid.version != 4:
        raise ValueError("online UUID required")
    return cfg["server"], cfg["port"], str(uid)


def receipt(row):
    item = CATALOG[row.item_id][2]
    return (f"{row.player} 想在 {row.server_name} 领 {row.quantity} 个{item}，"
            "管理员，这次给他吗？")


def status_text(row, state):
    return f"{row.player} 的{CATALOG[row.item_id][2]} × {row.quantity}：{RESULTS[state]}。"


def submit(cfg, bot, group, sender, source, item, qty):
    with SqlOps() as sql:
        player = sql.mc_player(sender) if sql.mc_accounts_ready() else None
        if not player:
            return "请先联系管理员绑定正版游戏名。"
        if not ordinary(item):
            return "这个物品暂时还发不了，换个普通原版物品试试？"
        try:
            server, port, uid = target(cfg, sender, player, item, qty)
        except (KeyError, ValueError, TypeError, AttributeError):
            return f"没在 BEE 找到 {player} 的在线身份，进服后再叫我吧。"
        except Exception as exc:
            logger.warning(f"BEE 在线查询失败：{type(exc).__name__}")
            return "我这会儿没查到 BEE 的在线名单，稍后再试试吧。"
        ticket = "R" + secrets.token_hex(6).upper()
        if not sql.create_delivery(ticket, bot, group, sender, source, player, uid, server, port, item, qty):
            return "这条申请已经收到了。"
        return RequestMessage(ticket, receipt(sql.delivery(ticket, bot, group)))


def delivery_result(reply, row):
    """只根据明确的服务端回执判断成功，不把任意非空回复当成成功。"""
    text = re.sub(r"§.", "", reply or "").strip()
    if not text:
        return "empty"
    player = re.escape(row.player)
    if (re.search(rf"\bGave\s+{row.quantity}\b.+?\bto\s+{player}(?:\s|$|[.!])", text, re.I)
            or re.search(rf"已将\s*{row.quantity}\s*个?.+?(?:给予|给了)\s*{player}\s*[。！]?$", text)):
        return "accepted"
    folded = text.casefold()
    for state, markers in (
        ("no_player", ("no player was found", "player not found", "no entity was found",
                       "unknown player", "找不到玩家", "未找到玩家")),
        ("permission", ("permission", "not allowed", "没有权限", "权限不足")),
        ("bad_item", ("unknown item", "invalid item", "未知物品", "不存在的物品")),
        ("bad_command", ("unknown or incomplete command", "incorrect argument",
                         "unknown command", "usage:", "未知或不完整", "参数错误")),
    ):
        if any(marker in folded for marker in markers):
            return state
    return "unknown"


def execute(row, sql, cfg):
    issued = False
    try:
        from rcon.source import Client
        with Client("127.0.0.1", row.port, passwd=cfg["password"], timeout=5) as client:
            players = run_logged(client, cfg["server"], "list", "uuids")
            expected = rf"(?<!\w)({re.escape(row.player)})\s*\({re.escape(row.player_uuid)}\)"
            match = re.search(expected, players, re.I | re.ASCII)
            if not match or sql.mc_player(row.requester) != row.player:
                return "offline"
            # 仅使用与配置 UUID 成对匹配的在线名，保留服务器返回的大小写。
            issued = True
            reply = run_logged(client, cfg["server"], "give", match[1], "minecraft:" + row.item_id, str(row.quantity))
            state = delivery_result(reply, row)
            if state != "accepted":
                logger.warning(f"BEE 发放 {row.ticket}：{state}，回包长度 {len(reply or '')}")
            return state
    except Exception as exc:
        stage = "give" if issued else "list"
        logger.warning(f"BEE 发放 {row.ticket}：{stage} {type(exc).__name__}")
        if not issued:
            return "failed"
        return "timeout" if isinstance(exc, TimeoutError) else "interrupted"


def review(cfg, bot, group, sender, action, ticket, quote):
    if not re.fullmatch(r"R[A-F0-9]{12}", ticket):
        return "没找到这条申请。"
    with SqlOps() as sql:
        row = sql.delivery(ticket, bot, group)
        if not row:
            return "本群无此实单。"
        if action == "show" or row.status_name != "pending":
            return status_text(row, row.status_name)
        if quote != receipt(row) or action not in ("approve", "reject"):
            return "请引用我刚才问管理员的那条消息。"
        admins = cfg.get("admins", [])
        if not enabled(cfg, bot, group) or not isinstance(admins, list) or sender not in admins:
            return "这次得请负责 BEE 的管理员点头。"
        if action == "reject":
            return f"好，这次就不给 {row.player} 发啦。" if sql.claim_delivery(row, sender, "rejected") else "已处理或过期。"
        try:
            current = target(cfg, row.requester, row.player, row.item_id, row.quantity, row.player_uuid)
        except (KeyError, TypeError, ValueError, AttributeError):
            return "授权已变更，未发放。"
        if current != (row.server_name, row.port, row.player_uuid):
            return "目标服或玩家身份已变更，未发放。"
        if not sql.claim_delivery(row, sender, "running"):
            return "这条申请已经结束啦。"
        result = execute(row, sql, cfg)
        sql.finish_delivery(ticket, result)
        logger.info(f"BEE 申请 {ticket} 处理结果：{result}")
        if result == "accepted":
            return f"{row.player}，{row.quantity} 个{CATALOG[row.item_id][2]}发好啦。"
        return status_text(row, result)


def check(cfg, bot, group, sender):
    checks = (
        ("bot", "机器人 QQ", cfg["bot"] == bot),
        ("group", "授权群号", cfg["group"] == group),
        ("admin", "授权管理员 QQ", sender in cfg["admins"]),
    )
    failures = []
    for key, label_name, matches in checks:
        reason = cfg["identity_errors"].get(key)
        if reason or not matches:
            failures.append(label_name + "：" + (reason or "与当前消息不匹配"))
    if failures:
        return ("未连接 RCON。前置核对未通过：" + "；".join(failures)
                + "。请核对当前机器人、群和发消息的账号；若已填写请保存并重载插件。")
    if not cfg["password"]:
        return "请在受保护的插件配置中填写 RCON 密码，不要发到聊天中。"
    try:
        from rcon.source import Client
        with Client("127.0.0.1", cfg["port"], passwd=cfg["password"], timeout=5) as client:
            response = run_logged(client, cfg["server"], "list", "uuids")
        if response and "players online" in response:
            state = "开启" if enabled(cfg, bot, group) else "关闭"
            return f"BEE RCON 只读查询成功，实单{state}，未执行发放。"
        return "回包格式未识别，请核对服务端版本与日志。"
    except ImportError:
        return "请在 AstrBot 环境安装 rcon 依赖。"
    except Exception:
        return "RCON 检查失败，请核对本机端口、依赖及服务端配置。"
