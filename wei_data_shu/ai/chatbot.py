"""Ollama chatbot implementation.

请求带超时与有限重试；失败默认记日志并返回 ``None``（``raise_on_error=True`` 时改为抛
:class:`ChatBotError`）。流式输出不再直接 ``print``，而是逐段交给 ``on_token``
回调（需要终端打印时传 ``on_token=print``），便于嵌进 GUI、Web 或测试。
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Callable

import requests

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

try:  # pragma: no cover
    import toml
except ModuleNotFoundError:  # pragma: no cover
    toml = None

logger = logging.getLogger(__name__)


class ChatBotError(RuntimeError):
    """Raised when a chat request or configuration file is invalid."""


def _load_toml(path: Path) -> dict[str, Any]:
    if tomllib is not None:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    if toml is not None:
        return toml.load(path)
    raise ModuleNotFoundError("toml")


def _dump_messages(path: Path, messages: list[dict[str, str]]) -> None:
    if toml is not None:
        with path.open("w", encoding="utf-8") as handle:
            toml.dump({"messages": messages}, handle)
        return

    lines = ["messages = []", ""]
    for message in messages:
        role = json.dumps(message["role"], ensure_ascii=False)
        content = json.dumps(message["content"], ensure_ascii=False)
        lines.append("[[messages]]")
        lines.append(f"role = {role}")
        lines.append(f"content = {content}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _validate_messages(data: Any, path: Path) -> list[dict[str, str]]:
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list) or not messages:
        raise ChatBotError(f"{path} 缺少有效的 messages 列表，应为 [[messages]] 数组")
    validated: list[dict[str, str]] = []
    for index, message in enumerate(messages):
        if (
            not isinstance(message, dict)
            or not isinstance(message.get("role"), str)
            or not isinstance(message.get("content"), str)
        ):
            raise ChatBotError(f"{path} 的 messages[{index}] 必须包含字符串类型的 role 与 content")
        validated.append({"role": message["role"], "content": message["content"]})
    return validated


class ChatBot:
    def __init__(
        self,
        api_url: str,
        model: str = "llama3.2",
        messages_file: str = "messages.toml",
        history_file: str = "chat_history.toml",
        *,
        timeout: float = 60.0,
        retries: int = 1,
        retry_backoff: float = 2.0,
        on_token: Callable[[str], None] | None = None,
        raise_on_error: bool = False,
    ) -> None:
        self.api_url = api_url
        self.model = model
        self.messages_file = Path(messages_file)
        self.history_file = Path(history_file)
        self.timeout = timeout
        self.retries = max(0, retries)
        self.retry_backoff = max(0.0, retry_backoff)
        self.on_token = on_token
        self.raise_on_error = raise_on_error
        self.messages = self.load_initial_messages()
        self.initialize_history_file()

    def load_initial_messages(self) -> list[dict[str, str]]:
        if self.messages_file.exists():
            try:
                data = _load_toml(self.messages_file)
            except (OSError, ValueError) as exc:
                raise ChatBotError(f"读取初始消息文件失败: {self.messages_file}: {exc}") from exc
            return _validate_messages(data, self.messages_file)
        logger.info("文件 '%s' 不存在，加载默认初始消息。", self.messages_file)
        return [{"role": "system", "content": "你是一个帮助用户的助手。请"}]

    def initialize_history_file(self) -> None:
        if not self.history_file.exists():
            _dump_messages(self.history_file, [])
            logger.info("聊天记录文件 '%s' 已创建，路径: %s", self.history_file, self.history_file.resolve())
            return
        logger.info("聊天记录文件路径: %s", self.history_file.resolve())

    def record_chat_history(self) -> None:
        _dump_messages(self.history_file, self.messages)

    def send_message(self, user_input: str, stream: bool = True) -> str | None:
        """发送一条消息并返回助手回复；失败时返回 ``None``（或按配置抛错）。"""
        user_message = {"role": "user", "content": user_input}
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [*self.messages, user_message],
            "stream": stream,
        }
        attempts = self.retries + 1
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                with requests.post(
                    self.api_url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    stream=stream,
                    timeout=self.timeout,
                ) as response:
                    if response.status_code >= 500 and attempt + 1 < attempts:
                        last_error = ChatBotError(f"服务端返回 {response.status_code}")
                        logger.warning("第 %d 次请求返回 %s，准备重试", attempt + 1, response.status_code)
                        continue
                    if response.status_code != 200:
                        raise ChatBotError(f"请求失败，状态码: {response.status_code}: {response.text[:200]}")
                    content = (
                        self.handle_stream_response(response) if stream else self.handle_non_stream_response(response)
                    )
            except ChatBotError as exc:
                last_error = exc
                break
            except requests.exceptions.RequestException as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    delay = min(self.retry_backoff * (2**attempt), 5.0)
                    logger.warning("第 %d 次请求失败: %s；%.1f 秒后重试", attempt + 1, exc, delay)
                    if delay:
                        time.sleep(delay)
                continue

            self.messages.extend([user_message, {"role": "assistant", "content": content}])
            self.record_chat_history()
            return content

        message = f"对话请求失败: {last_error}"
        logger.error(message)
        if self.raise_on_error:
            raise ChatBotError(message) from last_error
        return None

    def _emit(self, content: str) -> None:
        if content and self.on_token is not None:
            self.on_token(content)

    def handle_stream_response(self, response_chat: requests.Response) -> str:
        content_output = ""
        for line in response_chat.iter_lines():
            if not line:
                continue
            try:
                response_data = json.loads(line.decode("utf-8", errors="replace"))
            except json.JSONDecodeError as exc:
                raise ChatBotError(f"无法解析流式响应: {line[:120]!r}") from exc
            if response_data.get("error"):
                raise ChatBotError(f"模型返回错误: {response_data['error']}")
            content = response_data.get("message", {}).get("content", "")
            self._emit(content)
            content_output += content
        return content_output

    def handle_non_stream_response(self, response_chat: requests.Response) -> str:
        try:
            response_data = response_chat.json()
        except ValueError as exc:
            raise ChatBotError(f"无法解析响应 JSON: {response_chat.text[:200]!r}") from exc
        if response_data.get("error"):
            raise ChatBotError(f"模型返回错误: {response_data['error']}")
        content_output = response_data.get("message", {}).get("content", "")
        self._emit(content_output)
        return content_output

    def start_new_chat(self) -> None:
        self.messages = self.load_initial_messages()
        logger.info("新聊天会话已开始。")


__all__ = ["ChatBot", "ChatBotError"]
