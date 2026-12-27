"""BEE 运维：模型只选动作，命令和启动入口固定。"""
import re

from .rcon_log import run_logged
import subprocess
import threading
import time
from pathlib import Path

from astrbot.api import logger


DIFFICULTY = {"peaceful": "和平", "easy": "简单", "normal": "普通", "hard": "困难"}
WEATHER = {"clear": "晴天", "rain": "下雨", "thunder": "雷暴"}
TIME = {"day": "白天", "night": "夜晚", "noon": "正午", "midnight": "午夜"}
WORLD = {"overworld": "主世界", "the_nether": "下界", "the_end": "末地"}
LOCK = threading.Lock()


def allowed(cfg, bot, group, sender):
    return (cfg["enabled"] and cfg["password"] and cfg["bot"] == bot
            and cfg["group"] == group and sender in cfg["admins"])


def plan(data, body):
    action = data.get("action")
    value = data.get("value")
    if action == "tp":
        player, xyz = data.get("player"), data.get("xyz")
        if (not isinstance(player, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,16}", player)
                or not re.search(r"(?<![A-Za-z0-9_])" + player + r"(?![A-Za-z0-9_])", body, re.I)
                or not isinstance(xyz, list) or len(xyz) != 3
                or not all(type(i) is int for i in xyz)):
            return None
        x, y, z = xyz
        numbers = re.findall(r"(?<![0-9A-Za-z_.~^+-])-?[0-9]+(?![0-9A-Za-z_.])", body)
        if "~" in body or "^" in body or numbers != list(map(str, xyz)) or max(abs(x), abs(z)) > 29999984 or not -64 <= y <= 319:
            return None
        point = f"{x} {y} {z}"
        return f"execute at {player} run tp {player} {point}", f"已把 {player} 传送到 {point}。"
    if action == "clean":
        if value == "all":
            return "kill @e[type=minecraft:item]", "已清理所有维度里加载着的掉落物。"
        if isinstance(value, str) and value in WORLD:
            return (f"execute in minecraft:{value} run kill @e[type=minecraft:item,distance=0..]",
                    f"已清理{WORLD[value]}里加载着的掉落物。")
    for name, options, prefix, message in (
        ("difficulty", DIFFICULTY, "difficulty", "难度已调成"),
        ("weather", WEATHER, "weather", "天气已改成"),
        ("time", TIME, "time set", "时间已调到"),
    ):
        if action == name and isinstance(value, str) and value in options:
            return f"{prefix} {value}", message + options[value] + "。"
    if action == "save":
        return "save-all flush", "世界已保存。"
    if action == "restart":
        return "restart", ""
    if action in ("difficulty_query", "time_query", "players"):
        return {"difficulty_query": "difficulty", "time_query": "time query daytime",
                "players": "list"}[action], ""


def result(command, message, raw):
    text = re.sub("§.", "", raw or "").strip()
    low = text.lower()
    if command == "difficulty":
        for key, name in DIFFICULTY.items():
            if key in low or name in text:
                return f"蜜蜂服现在是{name}难度。"
    if command == "time query daytime":
        match = re.search(r"\d+", text)
        if match:
            minutes = (int(match[0]) + 6000) % 24000 * 60 // 1000
            return f"游戏里现在大约是 {minutes // 60:02d}:{minutes % 60:02d}。"
    if command == "list":
        match = re.search(r"(\d+)\D+(\d+).*?[:：]\s*(.*)", text)
        if match:
            return f"蜜蜂服在线 {match[1]}/{match[2]} 人。" + match[3]
    if "kill " in command and ("no entity was found" in low or "未找到实体" in text):
        return "没发现需要清理的掉落物。"
    if " run tp " in command and ("no entity was found" in low or "no player was found" in low):
        return "没找到这位在线玩家，看看游戏名对不对？"
    if "already" in low and command.startswith("difficulty "):
        return "已经是这个难度啦。"
    if message and re.search(r"^(killed |teleported |the difficulty has been set|set the difficulty|set the time|set time|set the weather|changing to |saved the game|已清除|已杀死|已将|已设置|已保存)", low):
        return message
    if command == "save-all flush" and "saved the game" in low:
        return message
    return "服务器回了消息，但我没看出操作是否成功。"


def connect(cfg):
    from rcon.source import Client
    return Client("127.0.0.1", cfg["port"], passwd=cfg["password"], timeout=10)


def restart(cfg, client):
    # 独立助手先检查旧进程和启动文件，收到保存完成信号才等待旧进程退出。
    script = Path(__file__).with_name("bee_restart.ps1")
    with subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as helper:
        if helper.stdout.readline().strip() != b"READY":
            return "没找到蜜蜂服的启动入口，服务器还在运行。"
        if result("save-all flush", "ok", run_logged(client, cfg["server"], "save-all", "flush")) != "ok":
            return "没确认存档保存成功，先不重启。"
        run_logged(client, cfg["server"], "say", "Restarting in 10 seconds")
        time.sleep(10)
        helper.stdin.write(b"WAIT\n")
        helper.stdin.flush()
        try:
            run_logged(client, cfg["server"], "stop")
        except (EOFError, OSError):
            pass
        if helper.wait(timeout=135) != 0:
            return "没能完成重启，请看一下蜜蜂服控制台。"
    for _ in range(60):
        time.sleep(4)
        try:
            with connect(cfg) as fresh:
                if run_logged(fresh, cfg["server"], "list"):
                    return "蜜蜂服重启好了，可以进服啦。"
        except Exception:
            continue
    return "已经启动了蜜蜂服，但还没等到它响应。"



def targets(cfg, extra):
    from .mc_players import SERVERS
    active = {"BEE": cfg}
    for name in SERVERS:
        if name == "BEE":
            continue
        port, password = extra.get(name + "_port"), extra.get(name + "_password")
        if type(port) is int and 0 < port <= 65535 and isinstance(password, str) and password.strip():
            active[name] = dict(cfg, port=port, password=password, server=name)
    return active


def select_target(active, data, body, prior=None):
    from .mc_players import ALIASES, resolve_server
    name = data.get("server")
    mentions = {server for alias, server in ALIASES.items()
                if re.search(r"(?<![a-z0-9_])" + re.escape(alias) + r"(?![a-z0-9_])", body.lower())}
    if name == "" and not mentions and len(active) == 1:
        return "BEE", ""
    resolved = resolve_server(name)
    if not resolved or (mentions != {resolved} and (mentions or prior != resolved)):
        return None, "要操作哪个服？" + "、".join(active) + " 已接入。"
    if resolved not in active:
        return None, f"{resolved} 还没接入运维。"
    if sum(c["port"] == active[resolved]["port"] for c in active.values()) != 1:
        return None, "有两个服用了同一个运维端口，先检查一下配置吧。"
    return resolved, ""

def run(cfg, scope, source, data, body):
    if not allowed(cfg, *scope):
        return "这个操作需要蜜蜂服管理员来做。"
    name = cfg["server"]
    label = "蜜蜂服" if name == "BEE" else name
    rule = data.get("action") in ("rule_get", "rule_set")
    operator = data.get("action") in ("op", "deop")
    task = (data["action"], "") if rule or operator else plan(data, body)
    if name != "BEE" and task and task[0] == "restart":
        return f"{name} 还没配置重启入口。"

    if not task or not isinstance(data.get("action"), str):
        return {"tp": "要传送谁？请把游戏名和三个整数坐标一起告诉我。",
                "clean": "要清哪个维度的掉落物，还是全部清理？",
                "difficulty": "想调成哪个难度？"}.get(str(data.get("action")), "想对这个服做什么？一次说一件就好。")
    if not LOCK.acquire(False):
        return "我还在处理上一个操作，稍等一下。"
    command, message = task
    try:
        logger.info(f"{name} 运维 group={scope[1]} admin={scope[2]} source={source} action={command}")
        with connect(cfg) as client:
            if operator:
                from .mc_operator import change_operator
                reply = change_operator(client, name, command, data.get("player"), body)
            elif rule:
                from .game_rules import handle
                reply = handle(client, data, name)
            elif command == "restart":
                reply = restart(cfg, client)
            else:
                reply = result(command, message, run_logged(client, cfg["server"], *command.split()))
        logger.info(f"{name} 运维 source={source} result={reply if command != 'list' else 'list'}")
        reply = reply.replace("蜜蜂服", label)
        return reply if label in reply else f"{label}：{reply}"
    except Exception as exc:
        logger.warning(f"{name} 运维 source={source} error={type(exc).__name__}")
        return f"没能确认{label}的操作结果，先看一下服务器状态吧。"
    finally:
        LOCK.release()
