"""群里只展示对话。QQ 消息 ID 在当前插件实例内关联数据库申请。"""
from dataclasses import dataclass
from time import monotonic


@dataclass(frozen=True)
class RequestMessage:
    ticket: str
    text: str


class ReplyIndex:
    def __init__(self):
        self.entries = {}

    def remember(self, bot, group, message_id, request):
        now = monotonic()
        self.entries = {k: v for k, v in self.entries.items() if v[0] > now}
        self.entries[bot, group, str(message_id)] = (now + 300, request)

    def lookup(self, bot, group, reply):
        if str(reply.sender_id) != bot:
            return None
        key = (bot, group, str(reply.id))
        deadline, message = self.entries.get(key, (0, None))
        if deadline <= monotonic():
            self.entries.pop(key, None)
            return None
        return message
