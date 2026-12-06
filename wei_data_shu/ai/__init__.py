"""AI integrations domain exports."""

from importlib import import_module

from .._api import make_dir, make_getattr

__all__ = ["ChatBot", "ChatBotError"]

_EXPORTS = {
    "ChatBot": ("wei_data_shu.ai.chatbot", "ChatBot"),
    "ChatBotError": ("wei_data_shu.ai.chatbot", "ChatBotError"),
}

__getattr__ = make_getattr(__name__, _EXPORTS)
__dir__ = make_dir(__name__, _EXPORTS, extra=["__all__"])
