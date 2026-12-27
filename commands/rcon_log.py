"""只记录游戏命令及回包摘要，不接收连接配置或群消息。"""
import re

from astrbot.api import logger


def run_logged(client, server, *args):
    command = " ".join(args)
    try:
        response = client.run(*args)
    except Exception as exc:
        logger.warning(f"[MC] {server} | 执行：{command} | 未收到结果：{type(exc).__name__}")
        raise
    text = " ".join(re.sub(r"§.|[\x00-\x1f\x7f]", " ", response or "").split())
    if args[0] == "list":
        count = re.search(r"(\d+)\D+(\d+)", text.split(":")[0].split("：")[0])
        text = f"在线 {count[1]}/{count[2]}" if count else ("名单已隐藏" if text else "")
    if len(text) > 300:
        text = text[:300] + "…"
    logger.info(f"[MC] {server} | 执行：{command} | 返回：{text or '空回包'}")
    return response
