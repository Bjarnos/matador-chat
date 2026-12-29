import logging
from contextvars import ContextVar

current_shard = ContextVar("matador_shard", default=None)


class ShardLog(logging.LoggerAdapter):
    def process(self, message, options):
        shard = current_shard.get()
        return ("[shard {}/{}] {}".format(*shard, message) if shard else message), options


log = ShardLog(logging.getLogger("matador"), {})
