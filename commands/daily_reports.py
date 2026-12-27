import asyncio
import json
from pathlib import Path

from astrbot.api import logger
from astrbot.api.event import MessageChain


def render(report):
    lines = ["每日游戏报告 · " + report["finished_at"]]
    for key, title, ok in (("MAA", "明日方舟", "任务已全部完成"),
                           ("AALC", "边狱巴士", "脚本自然结束")):
        result = report["results"].get(key, "")
        if result == ok:
            detail = "✅ " + ok
        elif result.startswith(ok):
            detail = "⚠️ 已结束，期间有错误，请核对日志"
        elif not result:
            detail = "⚪ 未取得结果，请检查本机日志"
        elif "超时" in result:
            detail = "⏳ 等待超时，未确认完成"
        elif result in ("停止或连接失败", "停止或异常"):
            detail = "❌ " + result
        else:
            detail = "❌ 启动或执行异常，请检查本机日志"
        lines.append(title + "：" + detail)
    return "\n".join(lines)


async def deliver(context, target, path, archive):
    dest = archive / path.name
    if dest.exists():
        path.unlink()
        return
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    marker = path.with_suffix(".text-sent")
    if not marker.exists():
        message = MessageChain().message(render(report))
        if await context.send_message(target, message) is False:
            raise RuntimeError("发送未成功")
        marker.touch()
    if isinstance(report.get("shots"), dict):
        await send_record(context, target, report["shots"])
    path.replace(dest)
    marker.unlink(missing_ok=True)


async def send_record(context, target, shots):
    platform_id, kind, group = target.split(":", 2)
    if kind != "GroupMessage":
        raise ValueError("需要群会话")
    client = context.get_platform_inst(platform_id).get_client()
    login = await client.api.call_action("get_login_info")
    nodes = []
    for key, title in (("MAA", "明日方舟"), ("AALC", "边狱巴士")):
        png = shots.get(key)
        label = f"{key} · {title}" + (" 结束截图" if png else " 未取得窗口截图")
        content = [{"type": "text", "data": {"text": label}}]
        if png:
            content.append({"type": "image", "data": {"file": "base64://" + png}})
        nodes.append({"type": "node", "data": {
            "uin": str(login["user_id"]), "name": "每日游戏报告", "content": content
        }})
    result = await client.api.call_action(
        "send_group_forward_msg", group_id=int(group), messages=nodes
    )
    if not result or not result.get("message_id"):
        raise RuntimeError("合并转发未确认")


def group_number(value):
    group = str(value or "").strip()
    if not group:
        return None
    if not group.isascii() or not group.isdecimal() or group.startswith("0"):
        logger.warning("每日游戏报告未开启，请只填写数字 QQ 群号")
        return None
    return group


def resolve_target(context, group, platform_id=""):
    ids = [p.meta().id for p in context.platform_manager.platform_insts
           if p.meta().name == "aiocqhttp"]
    if platform_id:
        if platform_id not in ids:
            return None
    elif len(ids) == 1:
        platform_id = ids[0]
    else:
        return None
    return f"{platform_id}:GroupMessage:{group}"


async def watch_reports(context, group, platform_id=""):
    inbox = Path("C:/GameReports/inbox")
    archive = inbox.parent / "archive"
    while True:
        delay = 5
        try:
            target = resolve_target(context, group, platform_id)
            if not target:
                logger.warning("未找到唯一的 QQ 机器人，请检查连接或填写机器人实例 ID")
                await asyncio.sleep(60)
                continue
            inbox.mkdir(parents=True, exist_ok=True)
            archive.mkdir(parents=True, exist_ok=True)
            for path in sorted(inbox.glob("*.json")):
                try:
                    await deliver(context, target, path, archive)
                except Exception as exc:
                    logger.warning("游戏报告暂未发出：%s", type(exc).__name__)
                    delay = 60
        except OSError:
            logger.warning("游戏报告目录不可用")
            delay = 60
        await asyncio.sleep(delay)
