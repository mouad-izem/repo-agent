"""Faux client Anthropic pour tester la boucle d'agent sans réseau."""

import copy
from types import SimpleNamespace as NS


class FakeStream:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        for b in self.message.content:
            if b.type == "text":
                yield b.text

    def get_final_message(self):
        return self.message


class FakeMessages:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def stream(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeStream(item)


class FakeClient:
    def __init__(self, script):
        self.messages = FakeMessages(script)


def _usage():
    return NS(input_tokens=10, output_tokens=5, cache_read_input_tokens=0)


def text_msg(text, stop_reason="end_turn"):
    return NS(content=[NS(type="text", text=text)], stop_reason=stop_reason, usage=_usage())


def tool_msg(name, args, tool_id="tu_1", text=""):
    content = ([NS(type="text", text=text)] if text else []) + [
        NS(type="tool_use", id=tool_id, name=name, input=args)
    ]
    return NS(content=content, stop_reason="tool_use", usage=_usage())
