"""默认模拟；受限实单由独立表和独立确认语句处理。"""
import re
import secrets

from ..utils.sql_ops import SqlOps
from . import delivery
from .item_requests import CATALOG

TICKET = re.compile(r"[A-F0-9]{12}")
STATES = {"pending": "待审批", "expired": "已过期", "rejected": "已拒绝",
          "simulated": "已模拟批准，未发放物品"}
HELP = "管理员：!approval init、!approval show 编号、!approval approve 编号、!approval reject 编号。"


def receipt(ticket, player, item, quantity):
    return (f"【模拟申请 #{ticket}】{player} 申请 {item} × {quantity}\n"
            "5 分钟内请管理员引用本条回复「允许一次」或「拒绝」。仅模拟，不发放物品。")


def process(bot, group, sender, source, admin, text, quote, request=None, *, rcon=None):
    args = text.split()
    quoted = text in ("允许一次", "拒绝", "确认发放")
    if not request and not admin:
        return "只有 AstrBot 管理员能审批。" if quoted or text.startswith("approval") else HELP
    if text == "approval init":
        with SqlOps() as sql:
            sql.init_approvals()
            sql.init_delivery()
        return "模拟和实单审批表已就绪，不会自动启用发放。"
    if not group or group == "0":
        return "请在申请所在群操作。"
    cfg = delivery.config(rcon)
    if text == "approval check":
        return delivery.check(cfg, bot, group, sender)
    if quoted and quote.startswith("【真实发放】#"):
        return delivery.review(cfg, bot, group, sender, text, quote.split("#", 1)[1].split()[0], quote)
    if text == "确认发放":
        return "只能引用本群真实发放原回执，不可用模拟单。"
    if len(args) == 3 and args[:2] == ["approval", "show"] and args[2].lstrip("#").upper().startswith("R"):
        return delivery.review(cfg, bot, group, sender, "show", args[2].lstrip("#").upper(), "")
    if request:
        key, quantity = request
        item = CATALOG[key][2]
        if not 1 <= int(quantity) <= 64 or item.isdigit() or item == "个":
            return "请填写 1–64 的数量及物品名称。"
        if not source or source in ("None", "0"):
            return "未取得原消息编号，未创建申请。"
        if delivery.enabled(cfg, bot, group):
            return delivery.submit(cfg, bot, group, sender, source, key, quantity)
    elif quoted:
        match = re.match(r"^(?:【模拟申请 )?#([A-F0-9]{12})(?:】| )", quote)
        if not match:
            return "请引用机器人的原始回执或待审批状态，或使用 !approval approve 编号 / !approval reject 编号。"
        ticket = match[1]
        action = "approve" if text == "允许一次" else "reject"
    elif len(args) == 3 and args[0] == "approval" and args[1] in ("show", "approve", "reject"):
        action, ticket = args[1], args[2].lstrip("#").upper()
        if not TICKET.fullmatch(ticket):
            return HELP
    else:
        return HELP

    with SqlOps() as sql:
        if not sql.approvals_ready():
            return "请管理员先发送 !approval init。"
        if request:
            player = sql.mc_player(sender) if sql.mc_accounts_ready() else None
            if not player:
                return "请先联系管理员绑定正版游戏名。"
            ticket = secrets.token_hex(6).upper()
            if not sql.submit_approval(ticket, bot, group, sender, source, player, item, int(quantity)):
                return "未新增申请，请检查是否重复提交。"
            return receipt(ticket, player, item, int(quantity))

        row = sql.approval(bot, group, ticket)
        if not row:
            return "本群没有这条申请。"
        summary = f"#{ticket} {row.player} · {row.item} × {row.quantity}"
        if quoted and quote not in (
            receipt(ticket, row.player, row.item, row.quantity),
            f"{summary}：{STATES['pending']}。",
        ):
            return "引用内容与原申请不符，未审批。"
        if action == "show" or row.current_state != "pending":
            return f"{summary}：{STATES[row.current_state]}。"
        outcome = "simulated" if action == "approve" else "rejected"
        if not sql.decide_approval(bot, group, ticket, sender, outcome):
            return "申请已过期或已处理，本次未操作。"
        return f"{summary}：{STATES[outcome]}。"
