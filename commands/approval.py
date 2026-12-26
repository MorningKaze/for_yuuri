"""模拟物品申请：只读绑定、写审批记录，不接入游戏执行接口。"""
import re
import secrets

from ..utils.sql_ops import SqlOps

REQUEST = re.compile(r"(?:申请|奖励我|给我)\s*([1-9][0-9]?)(?![0-9])\s*个?\s*([\w\u4e00-\u9fff·-]{1,32})")
TICKET = re.compile(r"[A-F0-9]{12}")
STATES = {"pending": "待审批", "expired": "已过期", "rejected": "已拒绝",
          "simulated": "已模拟批准，未发放物品"}
HELP = "申请示例：!申请 7 钻石；管理员：!审批 init、!审批 查 编号、!审批 允许 编号、!审批 拒绝 编号。"


def receipt(ticket, player, item, quantity):
    return (f"【模拟申请 #{ticket}】{player} 申请 {item} × {quantity}\n"
            "5 分钟内请管理员引用本条回复「允许一次」或「拒绝」。仅模拟，不发放物品。")


def process(bot, group, sender, source, admin, text, quote):
    request = REQUEST.fullmatch(text)
    args = text.split()
    quoted = text in ("允许一次", "拒绝")
    if not request and not admin:
        return "只有 AstrBot 管理员能审批。" if quoted or text.startswith("审批") else HELP
    if text == "审批 init":
        with SqlOps() as sql:
            sql.init_approvals()
        return "模拟审批表已就绪。"
    if not group or group == "0":
        return "请在申请所在群操作。"
    if request:
        quantity, item = request.groups()
        if not 1 <= int(quantity) <= 64 or item.isdigit() or item == "个":
            return "请填写 1–64 的数量及物品名称。"
        if not source or source in ("None", "0"):
            return "未取得原消息编号，未创建申请。"
    elif quoted:
        match = re.match(r"【模拟申请 #([A-F0-9]{12})】", quote)
        if not match:
            return "请引用尤莉的原始申请回执，或使用 !审批 允许 编号 / !审批 拒绝 编号。"
        ticket = match[1]
        action = "允许" if text == "允许一次" else "拒绝"
    elif len(args) == 3 and args[0] == "审批" and args[1] in ("查", "允许", "拒绝"):
        action, ticket = args[1], args[2].lstrip("#").upper()
        if not TICKET.fullmatch(ticket):
            return HELP
    else:
        return HELP

    with SqlOps() as sql:
        if not sql.approvals_ready():
            return "请管理员先发送 !审批 init。"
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
        if quoted and quote != receipt(ticket, row.player, row.item, row.quantity):
            return "引用内容与原申请不符，未审批。"
        summary = f"#{ticket} {row.player} · {row.item} × {row.quantity}"
        if action == "查" or row.current_state != "pending":
            return f"{summary}：{STATES[row.current_state]}。"
        outcome = "simulated" if action == "允许" else "rejected"
        if not sql.decide_approval(bot, group, ticket, sender, outcome):
            return "申请已过期或已处理，本次未操作。"
        return f"{summary}：{STATES[outcome]}。"
