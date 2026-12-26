"""单服、仅本机回环。模型与聊天消息均不能指定 RCON 端点或命令。"""
import re
from collections.abc import Mapping
import secrets
from uuid import UUID

from .item_requests import CATALOG
from ..utils.sql_ops import SqlOps

RESULTS = {
    "pending": "待审批", "expired": "已过期", "rejected": "已拒绝",
    "running": "执行中或中断，请核对游戏记录，禁止重发",
    "offline": "未核实在线身份，未发放", "failed": "连接或检查失败，未发放",
    "unknown": "发放结果不确定，请查游戏记录，禁止重发",
    "accepted": "服务器已确认 give，背包满时可能掉落",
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
        "server": "BEE", "port": 25575, "items": {"cobblestone": 1},
        "bot": qq("bot"), "group": qq("group"), "admins": [admin] if admin else [],
        "players": players, "identity_errors": identity_errors,
        "password": password if isinstance(password, str) and password.strip() else "",
        "enabled": raw.get("enabled") is True,
    }


def enabled(cfg, bot, group):
    return bool(cfg["enabled"] and cfg["password"] and cfg["players"] and cfg["admins"]
                and bot and group and cfg["bot"] == bot and cfg["group"] == group)


def target(cfg, requester, player, item, qty):
    server, port = cfg["server"], cfg["port"]
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,32}", server) or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("invalid target")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,16}", player):
        raise ValueError("invalid player")
    uid = UUID(cfg["players"][requester][player])
    if uid.version != 4:
        raise ValueError("online UUID required")
    limit = cfg["items"][item]
    if (not re.fullmatch(r"[a-z0-9_]+", item) or item not in CATALOG or item in ("air", "bundle")
            or type(limit) is not int or not 1 <= qty <= limit <= 64):
        raise ValueError("invalid item")
    return server, port, str(uid)


def label(row):
    return (f"#{row.ticket} {row.server_name} · {row.player} · "
            f"{CATALOG[row.item_id][2]} (minecraft:{row.item_id}) × {row.quantity}")


def receipt(row):
    return f"【真实发放】{label(row)}\n5 分钟内仅授权管理员引用回复「确认发放」或「拒绝」。"


def submit(cfg, bot, group, sender, source, item, qty):
    with SqlOps() as sql:
        player = sql.mc_player(sender) if sql.mc_accounts_ready() else None
        if not player:
            return "请先联系管理员绑定正版游戏名。"
        try:
            server, port, uid = target(cfg, sender, player, item, qty)
        except (KeyError, ValueError, TypeError, AttributeError):
            return "未建单，请核对玩家授权、物品白名单和数量上限。"
        ticket = "R" + secrets.token_hex(6).upper()
        if not sql.create_delivery(ticket, bot, group, sender, source, player, uid, server, port, item, qty):
            return "未新增申请，请检查重复提交。"
        return receipt(sql.delivery(ticket, bot, group))


def execute(row, sql, cfg):
    issued = False
    try:
        from rcon.source import Client
        with Client("127.0.0.1", row.port, passwd=cfg["password"], timeout=5) as client:
            players = client.run("list", "uuids")
            expected = rf"(?<!\w){re.escape(row.player)}\s*\({re.escape(row.player_uuid)}\)"
            if not re.search(expected, players, re.I) or sql.mc_player(row.requester) != row.player:
                return "offline"
            issued = True
            reply = client.run("give", row.player_uuid, "minecraft:" + row.item_id, str(row.quantity))
            if re.search(rf"\bGave {row.quantity}\b.*\bto {re.escape(row.player)}\s*$", reply, re.I):
                return "accepted"
            return "unknown"
    except Exception:
        return "unknown" if issued else "failed"


def review(cfg, bot, group, sender, action, ticket, quote):
    if not re.fullmatch(r"R[A-F0-9]{12}", ticket):
        return "实单编号无效。"
    with SqlOps() as sql:
        row = sql.delivery(ticket, bot, group)
        if not row:
            return "本群无此实单。"
        summary = label(row)
        if action == "show" or row.status_name != "pending":
            return f"{summary}：{RESULTS[row.status_name]}。"
        if quote != receipt(row) or action not in ("确认发放", "拒绝"):
            return "实单只能引用完整原始回执回复「确认发放」或「拒绝」。"
        admins = cfg.get("admins", [])
        if not enabled(cfg, bot, group) or not isinstance(admins, list) or sender not in admins:
            return "当前群或管理员未获实单授权。"
        if action == "拒绝":
            return "已拒绝。" if sql.claim_delivery(row, sender, "rejected") else "已处理或过期。"
        try:
            current = target(cfg, row.requester, row.player, row.item_id, row.quantity)
        except (KeyError, TypeError, ValueError, AttributeError):
            return "授权已变更，未发放。"
        if current != (row.server_name, row.port, row.player_uuid):
            return "目标服或玩家身份已变更，未发放。"
        if not sql.claim_delivery(row, sender, "running"):
            return "申请已处理或过期。"
        result = execute(row, sql, cfg)
        sql.finish_delivery(ticket, result)
        return f"{summary}：{RESULTS[result]}。"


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
            response = client.run("list", "uuids")
        if response and "players online" in response:
            state = "开启" if enabled(cfg, bot, group) else "关闭"
            return f"BEE RCON 只读查询成功，实单{state}，未执行发放。"
        return "回包格式未识别，请核对服务端版本与日志。"
    except ImportError:
        return "请在 AstrBot 环境安装 rcon 依赖。"
    except Exception:
        return "RCON 检查失败，请核对本机端口、依赖及服务端配置。"
