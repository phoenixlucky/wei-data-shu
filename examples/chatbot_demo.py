"""对接本地 Ollama 的对话示例。

前置条件:
1. 本地已安装并启动 Ollama（默认 http://localhost:11434）
2. 已拉取模型: ollama pull llama3.2
"""

from wei_data_shu.ai import ChatBot


def main() -> None:
    bot = ChatBot(
        api_url="http://localhost:11434/api/chat",
        model="llama3.2",
        messages_file="messages.toml",
        history_file="chat_history.toml",
        timeout=60.0,  # 单次请求超时（秒）
        retries=1,  # 连接失败 / 5xx 时重试一次
        on_token=print,  # 流式片段回调；不传则库内不打印
    )
    reply = bot.send_message("用一句话介绍你自己", stream=True)
    print("\n回复:", reply)


if __name__ == "__main__":
    main()
