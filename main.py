import asyncio
from astrbot.api.provider import ProviderRequest
from pathlib import Path

from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import AstrBotConfig, logger
import astrbot.api.message_components as Comp
from .commands.mcmod_search import search_mcmod
from .commands.mc_players import HELP, manage_binding, query_players, resolve_server
from .commands.item_intent import parse_intent
from .commands.item_requests import ItemRequests, Pending
from .commands.approval_replies import ReplyIndex, RequestMessage
from .commands.approval import process as process_approval
from .commands.meow import configure_cat_api, get_cat_pic_url
from .commands.osu import configure_osu_api, get_recent_render_data, handle_osu_command
from .commands.server_list import build_server_status_render_data, query_server_status
from .utils.sql_ops import DatabaseConfig, SqlOps, configure_database

from .commands import delivery, mc_ops
from .commands.approval_intent import interpret_reply


_index = ReplyIndex()


class ApprovalReply(filter.CustomFilter):
    def filter(self, event, cfg):
        if event.get_platform_name() != "aiocqhttp" or event.is_private_chat() or not event.is_admin():
            return False
        replies = [p for p in event.get_messages() if isinstance(p, Comp.Reply)]
        return len(replies) == 1 and _index.lookup(
            str(event.get_self_id()), str(event.get_group_id()), replies[0]
        ) is not None


@register("astrbot_plugin_for_yuuri", "mgKze", "一款为可爱的尤莉量身定制的 AstrBot 插件", "1.2.18")
class MyPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.item_provider_context = context
        self.ops_pending = {}
        self.item_requests = ItemRequests()
        _index.entries.clear()
        self.approval_replies = _index
        self.report_task = None
        self.config = config
        self._apply_config()

    def _apply_config(self):
        osu_config = self.config.get("osu", {})
        configure_osu_api(
            api_key=osu_config.get("api_key", ""),
            user_agent=osu_config.get("user_agent", "yuuri"),
        )

        cat_config = self.config.get("cat_api", {})
        configure_cat_api(
            api_key=cat_config.get("api_key", ""),
            user_agent=cat_config.get("user_agent", "yuuri"),
        )

        database_config = self.config.get("database", {})
        configure_database(DatabaseConfig(
            server=database_config.get("server", "localhost"),
            port=int(database_config.get("port", 1433)),
            database=database_config.get("database", "forYuuri"),
            username=database_config.get("username", ""),
            password=database_config.get("password", ""),
            driver=database_config.get("driver", "ODBC Driver 17 for SQL Server"),
            trust_server_certificate=bool(database_config.get("trust_server_certificate", True)),
        ))

    async def initialize(self):
        """可选择实现异步的插件初始化方法，当实例化该插件类之后会自动调用该方法。"""

        from .commands.daily_reports import group_number, watch_reports
        group = group_number(self.config.get("daily_group"))
        if group and self.report_task is None:
            platform = (self.config.get("daily_platform") or "").strip()
            self.report_task = asyncio.create_task(watch_reports(self.context, group, platform))

    # 注册指令的装饰器。指令名为 helloworld。注册成功后，发送 `/helloworld` 就会触发这个指令，并回复 `你好, {user_name}!`
    @filter.command("helloworld")
    async def helloworld(self, event: AstrMessageEvent):
        """这是一个 hello world 指令""" # 这是 handler 的描述，将会被解析方便用户了解插件内容。建议填写。
        user_name = event.get_sender_name()
        message_str = event.message_str # 用户发的纯文本消息字符串
        message_chain = event.get_messages() # 用户所发的消息的消息链 # from astrbot.api.message_components import *
        logger.info(message_chain)
        yield event.plain_result(f"Hello, {user_name}, 你发了 {message_str}!") # 发送一条纯文本消息

    # 指令名:s(search) 发送/s str 就会触发这个指令 并在mc百科(mcmod.cn)搜索str
    @filter.command("s")
    async def search_mcmod(self, event: AstrMessageEvent):
        """在 MC百科(mcmod.cn)搜索 Mod/整合包。用法：/s 关键词"""
        message_str = event.message_str.strip()
        parts = message_str.split(maxsplit=1)

        if len(parts) < 2 or not parts[1].strip():
            yield event.plain_result("请输入要搜索的内容，例如：/s 工业时代2")
            return

        keyword = parts[1].strip()

        try:
            results = search_mcmod(keyword)
        except Exception as e:
            logger.error(f"MC百科搜索失败：{e}")
            yield event.plain_result("搜索 MC百科时出错，请稍后再试。")
            return

        if not results:
            yield event.plain_result(f"没有在 MC百科找到与「{keyword}」相关的 Mod/整合包。")
            return

        result_text = "\n".join(
            f"{index}. {title}\n{url}"
            for index, (title, url) in enumerate(results, start=1)
        )
        yield event.plain_result(f"MC百科搜索：{keyword}\n{result_text}")

    @filter.command("osu")
    async def osu(self, event: AstrMessageEvent):
        """查询 osu! 相关数据。用法：/osu bind/profile/recent/unbind"""
        message_str = event.message_str.strip()
        parts = message_str.split()
        args = parts[1:] if len(parts) > 1 else []
        qq = self._get_sender_id(event)

        try:
            if args and args[0].lower() == "recent":
                data = get_recent_render_data(qq)
                if not data.get("ok"):
                    yield event.plain_result(data.get("message", "未查询到最近（24h 内）游玩数据~"))
                    return

                data = self._prepare_osu_recent_render_data(data)
                image_url = await self.html_render(
                    self._load_template("osu_recent.html"),
                    data,
                    options={
                        "type": "png",
                        "full_page": False,
                        "omit_background": True,
                        "animations": "disabled",
                        "clip": {
                            "x": 0,
                            "y": 0,
                            "width": 920,
                            "height": data["card_height"],
                        },
                    },
                )
                yield event.image_result(image_url)
                return

            result = handle_osu_command(args, qq)
        except Exception as e:
            logger.error(f"osu 指令执行失败：{e}")
            yield event.plain_result("osu 指令执行失败，请稍后再试。")
            return

        yield event.plain_result(result)

    @filter.command("meow")
    async def meow(self, event: AstrMessageEvent):
        """发出一张猫猫图。用法：/meow"""
        try:
            cat_pic_url = get_cat_pic_url()
            logger.info(f"这次获取到的猫猫图的 url: {cat_pic_url}")
        except Exception as e:
            logger.error(f"获取猫猫图失败：{e}")
            yield event.plain_result("猫猫暂时跑丢了，请稍后再试~")
            return

        chain = [
            Comp.Plain("\u200b喵~\n随着一声猫叫 一张猫猫图掉了出来~\n"),
            Comp.Image.fromURL(cat_pic_url),
        ]
        yield event.chain_result(chain)

    @filter.llm_tool(name="yuuri_mc_status")
    async def yuuri_mc_status(self, event: AstrMessageEvent, server: str) -> str:
        """只读查询指定 Minecraft 服是否响应、在线人数和容量。未指定服务器时先询问，不猜测玩家身份。

        Args:
            server(string): 服务器名，如 BEE、蜜蜂服、neh、ssibalnh 或 susy。
        """
        name = resolve_server(server)
        if not name:
            return "尤莉要查哪一个服呢？可以选 BEE、neh、ssibalnh 或 susy。"

        def lookup():
            with SqlOps() as sql:
                address = sql.get_ip(name)
            if not address or address == "null":
                return f"未取得 {name} 的登记地址，请核对服务器配置或数据库。"
            status = query_server_status(address)
            return f"{name} 已响应，在线人数：{status['online']}/{status['max']}。不提供玩家名单。"

        try:
            return await asyncio.to_thread(lookup)
        except Exception:
            return f"尤莉暂时无法确认 {name} 的状态，不一定是停服了哦。"

    @staticmethod
    def _item_scope(event):
        return (str(event.get_self_id()), str(event.get_group_id() or ""), str(event.get_sender_id()))

    @filter.on_llm_request()
    async def item_context(self, event: AstrMessageEvent, req: ProviderRequest):
        """在普通群聊生成前提取结构化意图，不依赖模型自主调用工具。"""
        if (event.is_private_chat() or event.get_platform_name() != "aiocqhttp"
                or event.get_extra("yuuri_item_processed")):
            return
        bot, group, sender = scope = self._item_scope(event)
        source = str(getattr(event.message_obj, "message_id", "") or "")
        parts = event.get_messages()
        body = "".join(p.text for p in parts if isinstance(p, Comp.Plain)).strip()
        replies = [p for p in parts if isinstance(p, Comp.Reply)]
        if (not body or not source or source == "0" or not group.isdigit() or group == "0"
                or not bot.isdigit() or not sender.isdigit()):
            return
        old = self.item_requests.active(scope)
        if not event.is_at_or_wake_command and not (old and replies):
            return
        event.set_extra("yuuri_item_processed", True)
        req.system_prompt = (req.system_prompt or "") + (
            "\n本群可以直接 @机器人用自然语言申请 Minecraft 物品，无需切换入口或找其他机器人。"
            "你和申请功能是同一个机器人。普通对话可解释流程，但不能虚构旧流程、停用、提交、审批或发放结果。"
            "被问到为什么追问时，按实际草稿解释。口语‘发个’通常就是一个，误解时简短致歉。"
        )
        if old:
            req.system_prompt += (
                "\n当前发言人有本人未提交的草稿：" + old.describe()
                + "。可直接在本群回复补充或纠正，不要让他重走流程。不要展示内部字段。"
            )
        reply_id = None
        if replies:
            if len(replies) != 1 or str(replies[0].sender_id) != bot:
                return
            reply_id = str(replies[0].id)
            if not old or not old.reply_id or old.reply_id != reply_id:
                return
        cfg = delivery.config(self.config.get("rcon", {}))
        now = asyncio.get_running_loop().time()
        expiry, pending = self.ops_pending.pop(scope, (0, None))
        if now >= expiry:
            pending = None
        operations = bool(not replies and event.is_admin() and mc_ops.allowed(cfg, *scope))
        try:
            intent = await parse_intent(
                self.item_provider_context, event.unified_msg_origin, body, old, operations, pending
            )
        except Exception as exc:
            logger.warning(f"物品意图解析失败：{type(exc).__name__}")
            if reply_id:
                event.stop_event()
                await event.send(event.plain_result("这次没能解析你的回答，草稿保留，请再试一次。"))
            return
        mode = intent["mode"]
        if mode == "ops":
            event.stop_event()
            if not operations or not event.is_admin():
                return
            cfg = delivery.config(self.config.get("rcon", {}))
            active = mc_ops.targets(cfg, self.config.get("ops_servers") or {})
            if intent.get("continuation") is True:
                if not pending or any(intent.get(k) != v for k, v in pending.items()):
                    await event.send(event.plain_result("再告诉我一次完整的操作吧。"))
                    return
            prior = pending.get("server") if pending and intent.get("continuation") is True else None
            target, reply = mc_ops.select_target(active, intent, body, prior)
            rule = intent["action"] in ("rule_get", "rule_set")
            incomplete = rule and (not intent.get("rule") or (
                intent["action"] == "rule_set" and intent.get("value") is None))
            if target and incomplete:
                from .commands.game_rules import RULES, LIMITS
                key = str(intent.get("rule"))
                label = RULES.get(key)
                reply = "你指的是哪条游戏规则？" if not label else (
                    f"{label}要调到多少？" if key in LIMITS else f"{label}要开启还是关闭？")
            if rule and (incomplete or (not target and intent.get("server") == "")):
                saved = {k: intent[k] for k in ("action", "rule", "value") if intent.get(k) is not None}
                if target:
                    saved["server"] = target
                if target or intent.get("server") == "":
                    self.ops_pending[scope] = (now + 90, saved)
            if target and not incomplete:
                reply = await asyncio.to_thread(mc_ops.run, active[target], scope, source, intent, body)
            await event.send(event.plain_result(reply))
            return
        if mode == "chat":
            return
        event.stop_event()
        if self.item_requests.active(scope) is not old:
            await event.send(event.plain_result("草稿已变更或过期，请按最新问题回复。"))
            return
        word = intent.get("word") or ""
        amount = intent.get("amount") or ""
        if old and mode != "cancel" and (reply_id or (amount and not word)):
            mode = "choose"
        try:
            resolved = self.item_requests.resolve(
                scope, source, body, mode, word, intent.get("suggestion") or "",
                intent.get("count", 0), intent.get("unit") or "unknown", reply_id, amount,
                basis=intent.get("basis"), alternatives=intent.get("alternatives"),
            )
            if isinstance(resolved, Pending):
                # 先保存草稿，后发追问；直接取得 OneBot 消息 ID，不在正文暴露标识。
                sent = await event.bot.send_group_msg(
                    group_id=int(group),
                    message=[{"type": "text", "data": {"text": resolved.question()}}],
                )
                if isinstance(sent, dict) and sent.get("message_id"):
                    resolved.reply_id = str(sent["message_id"])
                else:
                    logger.warning("追问未返回消息编号，仅支持原玩家直接 @ 补充。")
                return
            if isinstance(resolved, str):
                result = resolved
            else:
                result = await asyncio.to_thread(
                    process_approval, bot, group, sender, source, False, "", "", resolved,
                    rcon=self.config.get("rcon", {}),
                )
        except Exception as exc:
            logger.error(f"模拟申请异常：{type(exc).__name__}")
            result = "这次没拿到申请回执，我记下错误了。"
        if isinstance(result, RequestMessage):
            logger.info(f"物品申请 {result.ticket} 已创建")
            sent = await event.bot.send_group_msg(
                group_id=int(group), message=[{"type": "text", "data": {"text": result.text}}]
            )
            if isinstance(sent, dict) and sent.get("message_id"):
                self.approval_replies.remember(bot, group, sent["message_id"], result)
            else:
                logger.warning(f"申请 {result.ticket} 未收到 QQ 消息 ID")
                await event.send(event.plain_result("这条消息我没能关联上，麻烦重新申请一下。"))
            return
        await event.send(event.plain_result(result))

    @filter.regex(r"^approval(?:\s|$)")
    async def approval_command(self, event: AstrMessageEvent):
        if not event.is_at_or_wake_command or any(isinstance(p, Comp.Reply) for p in event.get_messages()):
            return
        event.should_call_llm(False)
        yield event.plain_result(await self._review(event, event.get_message_str().strip()))

    @filter.custom_filter(ApprovalReply)
    async def yuuri_approval(self, event: AstrMessageEvent):
        bot, group, sender = self._item_scope(event)
        parts = event.get_messages()
        reply = next(p for p in parts if isinstance(p, Comp.Reply))
        linked = self.approval_replies.lookup(bot, group, reply)
        body = "".join(p.text for p in parts if isinstance(p, Comp.Plain)).strip()
        if not linked or not body or not event.is_admin():
            return
        if linked.ticket.startswith("R"):
            cfg = delivery.config(self.config.get("rcon", {}))
            admins = cfg.get("admins", [])
            if not delivery.enabled(cfg, bot, group) or not isinstance(admins, list) or sender not in admins:
                return
        decision = await interpret_reply(self.item_provider_context, event.unified_msg_origin, linked.text, body)
        if decision == "chat":
            return
        event.should_call_llm(False)
        if self.approval_replies.lookup(bot, group, reply) != linked:
            yield event.plain_result("这条申请已经过期啦。")
        elif decision == "hold":
            yield event.plain_result("好，那就先等等。")
        elif decision == "clarify":
            yield event.plain_result("你的意思是按原申请发，还是先不发？")
        elif decision in ("approve", "reject"):
            yield event.plain_result(await self._review(event, "", linked, decision))
        else:
            yield event.plain_result("刚才没听清，能再引用原申请说一次吗？")

    async def _review(self, event, text, linked=None, decision=None):
        bot, group, sender = self._item_scope(event)
        if event.is_private_chat():
            group = ""
        if not bot.isdigit() or not sender.isdigit() or (group and not group.isdigit()):
            return "没认出这条消息的来源。"
        try:
            result = await asyncio.to_thread(
                process_approval, bot, group, sender,
                str(getattr(event.message_obj, "message_id", "")),
                event.is_admin(), text, linked, decision=decision, rcon=self.config.get("rcon", {}),
            )
        except Exception as exc:
            logger.error(f"审批异常：{type(exc).__name__}")
            result = "我没收到服务器的答复，先看看游戏里有没有吧。"
        return result

    @filter.command("mc")
    async def mc_players(self, event: AstrMessageEvent):
        """玩家查询：me、where、find 游戏名、online 服务器。"""
        args = event.message_str.split()[1:]
        if len(args) == 1 and args[0] in ("me", "where"):
            result = await query_players(str(event.get_sender_id()), args[0])
        elif len(args) == 2 and args[0] in ("online", "find"):
            result = await query_players("", *args)
        else:
            result = HELP
        yield event.plain_result(result)

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("mcbind")
    async def mc_admin_bind(self, event: AstrMessageEvent):
        """AstrBot 管理员可在群聊或私聊维护绑定，目标支持 QQ 号或真实提及。"""
        if not event.is_admin():
            yield event.plain_result("仅限 AstrBot 管理员操作。")
            return
        try:
            args = event.message_str.split()[1:]
            # 适配器可能把 @ 转成昵称或省略，提及目标只取消息组件里的 QQ。
            parts = []
            target = None
            for part in event.get_messages():
                if isinstance(part, Comp.Plain):
                    parts.append(part.text)
                elif isinstance(part, Comp.At):
                    qq = str(part.qq)
                    if qq == str(event.get_self_id()) and not "".join(parts).strip() and target is None:
                        continue
                    if target is not None or not qq.isascii() or not qq.isdigit():
                        yield event.plain_result("请只 @ 一位具体的群成员。")
                        return
                    target = qq
                    parts.append(" @target ")
            if target is not None:
                tokens = "".join(parts).split()
                if (len(tokens) != 4 or not tokens[0].endswith("mcbind")
                        or tokens[1] not in ("add", "del") or tokens[2] != "@target"):
                    yield event.plain_result("格式：/mcbind add|del @群成员 正版游戏名")
                    return
                args = [tokens[1], target, tokens[3]]
            result = await asyncio.to_thread(manage_binding, args)
        except Exception as exc:
            logger.error(f"维护 MC 绑定失败：{type(exc).__name__}")
            result = "操作未确认，请检查数据库权限、初始化状态及实际绑定。"
        yield event.plain_result(result)

    @filter.llm_tool(name="yuuri_mc_players")
    async def mc_player_tool(self, event: AstrMessageEvent, mode: str, value: str) -> str:
        """只读查 Minecraft 在线玩家样本。未命中不能断言离线，名字不代表已核验身份。不能修改绑定。

        Args:
            mode(string): online 查某服有谁；find 跨服查指定游戏名；where 查我在哪个服。
            value(string): online 传 BEE、蜜蜂服、neh、ssibalnh 或 susy；find 传游戏名；where 传空字符串。
        """
        if mode not in ("online", "find", "where"):
            return "请选择 online、find 或 where。"
        return await query_players(str(event.get_sender_id()), mode, value)

    @filter.command("list")
    async def list_server(self, event: AstrMessageEvent):
        """查询 Minecraft 服务器状态。用法：/list [服务器名]"""
        message_str = event.message_str.strip()
        parts = message_str.split()
        args = parts[1:] if len(parts) > 1 else []

        try:
            with SqlOps() as sql:
                sql.create_tables()

                if not args:
                    servers = sql.list_server() or []
                    if not servers:
                        yield event.plain_result("目前没有可查询服务器~")
                        return

                    result = "目前可查询服务器: \n"
                    result += "".join(
                        f"{index}. {server_name}\n"
                        for index, server_name in enumerate(servers, start=1)
                    )
                    result += "查询指令 /list 服务器名"
                    yield event.plain_result(result)
                    return

                server_name = args[0]
                ip = sql.get_ip(server_name)

            if ip == "null":
                yield event.plain_result(f"没有找到\"{server_name}\"这个服务器QAQ")
                return

            status = query_server_status(ip)
            render_data = build_server_status_render_data(server_name, status)
            image_url = await self.html_render(
                self._load_template("mc_server_status.html"),
                render_data,
                options={
                    "type": "png",
                    "full_page": False,
                    "omit_background": True,
                    "animations": "disabled",
                    "clip": {
                        "x": 0,
                        "y": 0,
                        "width": 760,
                        "height": 470,
                    },
                },
            )
            yield event.image_result(image_url)
        except Exception as e:
            logger.error(f"查询服务器状态失败：{e}")
            yield event.plain_result("查询失败喵~")

    def _load_template(self, template_name: str) -> str:
        template_path = Path(__file__).parent / "resources" / "templates" / template_name
        return template_path.read_text(encoding="utf-8")

    def _prepare_osu_recent_render_data(self, data: dict) -> dict:
        title = str(data.get("title") or "")
        subtitle = f"{data.get('artist') or ''} · {data.get('version') or ''}"

        title_lines = 2 if len(title) > 22 else 1
        subtitle_lines = 2 if len(subtitle) > 34 else 1
        card_height = 540 + (title_lines - 1) * 32 + (subtitle_lines - 1) * 24

        return {
            **data,
            "card_height": min(card_height, 620),
        }

    def _get_sender_id(self, event: AstrMessageEvent) -> str:
        """兼容不同 AstrBot 事件实现，尽量获取发送者 QQ/ID。"""
        for method_name in ("get_sender_id", "get_sender_user_id"):
            method = getattr(event, method_name, None)
            if callable(method):
                sender_id = method()
                if sender_id is not None:
                    return str(sender_id)

        sender_id = getattr(event, "sender_id", None)
        if sender_id is not None:
            return str(sender_id)

        sender = getattr(event, "sender", None)
        if sender is not None:
            sender_id = getattr(sender, "id", None) or getattr(sender, "user_id", None)
            if sender_id is not None:
                return str(sender_id)

        return event.get_sender_name()

    @filter.command("testdb")
    async def test_db(self, event: AstrMessageEvent):
        """测试数据库连接，并返回 serverTable 中的服务器列表。"""
        try:
            with SqlOps() as sql:
                sql.create_tables()
                servers = sql.list_server()
        except Exception as e:
            logger.error(f"数据库测试失败：{e}")
            yield event.plain_result("数据库连接或查询失败，请检查 SQL Server、ODBC Driver 和数据库配置。")
            return

        if not servers:
            yield event.plain_result("数据库连接成功，但 serverTable 中没有数据。")
            return

        result_text = "\n".join(
            f"{index}. {server_name}"
            for index, server_name in enumerate(servers, start=1)
        )
        yield event.plain_result(f"数据库连接成功，serverTable 当前服务器列表：\n{result_text}")

    async def terminate(self):
        """可选择实现异步的插件销毁方法，当插件被卸载/停用时会调用。"""

        if self.report_task:
            self.report_task.cancel()
            await asyncio.gather(self.report_task, return_exceptions=True)
            self.report_task = None
