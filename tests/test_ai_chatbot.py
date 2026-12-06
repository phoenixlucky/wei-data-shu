"""Tests for the ChatBot hardening in 0.11.0 (timeout/retries, callbacks, config validation)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import requests

from wei_data_shu.ai import ChatBot, ChatBotError


def _stream_line(content: str) -> bytes:
    return json.dumps({"message": {"content": content}}, ensure_ascii=False).encode("utf-8")


class _FakeResponse:
    """Minimal ``requests.Response`` stand-in (context manager + iter_lines/json)."""

    def __init__(self, payload=None, lines=None, status_code=200, text=""):
        self._payload = payload
        self._lines = lines or []
        self.status_code = status_code
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_lines(self):
        return iter(self._lines)

    def json(self):
        return self._payload


class ChatBotTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def make_bot(self, **kwargs) -> ChatBot:
        defaults = {
            "api_url": "http://localhost:11434/api/chat",
            "messages_file": str(self.tmp / "messages.toml"),
            "history_file": str(self.tmp / "chat_history.toml"),
            "timeout": 1.0,
            "retries": 0,
            "retry_backoff": 0.0,
        }
        defaults.update(kwargs)
        return ChatBot(**defaults)


class TestChatBotConfig(ChatBotTestCase):
    def test_missing_messages_key_raises(self):
        (self.tmp / "messages.toml").write_text("other = 1\n", encoding="utf-8")
        with self.assertRaises(ChatBotError):
            self.make_bot()

    def test_invalid_message_item_raises(self):
        (self.tmp / "messages.toml").write_text('[[messages]]\nrole = "system"\n', encoding="utf-8")
        with self.assertRaises(ChatBotError):
            self.make_bot()

    def test_valid_messages_file_is_loaded(self):
        (self.tmp / "messages.toml").write_text(
            '[[messages]]\nrole = "system"\ncontent = "你是助手"\n', encoding="utf-8"
        )
        bot = self.make_bot()
        self.assertEqual(bot.messages, [{"role": "system", "content": "你是助手"}])

    def test_history_file_is_created(self):
        bot = self.make_bot()
        self.assertTrue((self.tmp / "chat_history.toml").exists())
        self.assertEqual(len(bot.messages), 1)


class TestStreaming(ChatBotTestCase):
    def test_tokens_go_to_callback_and_content_is_returned(self):
        tokens: list[str] = []
        bot = self.make_bot(on_token=tokens.append)
        response = _FakeResponse(lines=[_stream_line("你"), _stream_line("好")])

        with patch("wei_data_shu.ai.chatbot.requests.post", return_value=response):
            answer = bot.send_message("你好", stream=True)

        self.assertEqual(answer, "你好")
        self.assertEqual(tokens, ["你", "好"])
        self.assertEqual(
            bot.messages[-2:],
            [{"role": "user", "content": "你好"}, {"role": "assistant", "content": "你好"}],
        )
        self.assertTrue((self.tmp / "chat_history.toml").exists())

    def test_no_stdout_output_without_callback(self):
        bot = self.make_bot()
        stdout = io.StringIO()
        response = _FakeResponse(lines=[_stream_line("hi")])

        with redirect_stdout(stdout), patch("wei_data_shu.ai.chatbot.requests.post", return_value=response):
            self.assertEqual(bot.send_message("hi"), "hi")

        self.assertEqual(stdout.getvalue(), "")

    def test_error_payload_raises_or_returns_none(self):
        bot = self.make_bot()
        response = _FakeResponse(lines=[json.dumps({"error": "model not found"}).encode("utf-8")])
        with patch("wei_data_shu.ai.chatbot.requests.post", return_value=response):
            self.assertIsNone(bot.send_message("hi"))

        strict = self.make_bot(raise_on_error=True)
        with patch("wei_data_shu.ai.chatbot.requests.post", return_value=response):
            with self.assertRaises(ChatBotError):
                strict.send_message("hi")


class TestNonStreaming(ChatBotTestCase):
    def test_returns_assistant_content(self):
        bot = self.make_bot()
        response = _FakeResponse(payload={"message": {"content": "回答"}})
        with patch("wei_data_shu.ai.chatbot.requests.post", return_value=response):
            self.assertEqual(bot.send_message("问题", stream=False), "回答")


class TestFailures(ChatBotTestCase):
    def test_connection_error_returns_none_and_keeps_history_clean(self):
        bot = self.make_bot()
        before = list(bot.messages)
        with patch(
            "wei_data_shu.ai.chatbot.requests.post",
            side_effect=requests.exceptions.ConnectionError("down"),
        ):
            self.assertIsNone(bot.send_message("hi"))
        self.assertEqual(bot.messages, before)

    def test_connection_error_can_raise(self):
        bot = self.make_bot(raise_on_error=True)
        with patch(
            "wei_data_shu.ai.chatbot.requests.post",
            side_effect=requests.exceptions.ConnectionError("down"),
        ):
            with self.assertRaises(ChatBotError):
                bot.send_message("hi")

    def test_retry_succeeds_on_second_attempt(self):
        bot = self.make_bot(retries=1)
        response = _FakeResponse(payload={"message": {"content": "重试成功"}})
        with patch(
            "wei_data_shu.ai.chatbot.requests.post",
            side_effect=[requests.exceptions.ConnectionError("down"), response],
        ):
            self.assertEqual(bot.send_message("hi", stream=False), "重试成功")

    def test_timeout_is_passed_to_requests(self):
        bot = self.make_bot(timeout=3.5)
        response = _FakeResponse(payload={"message": {"content": "ok"}})
        with patch("wei_data_shu.ai.chatbot.requests.post", return_value=response) as mocked:
            bot.send_message("hi", stream=False)
        self.assertEqual(mocked.call_args.kwargs["timeout"], 3.5)


if __name__ == "__main__":
    unittest.main()
