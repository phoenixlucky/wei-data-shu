"""Mail reporting utilities.

发送走 SMTP/SSL，支持纯文本 / HTML（可同时给出两版作为 ``multipart/alternative``）、
抄送（Cc）与密送（Bcc）、附件（整路径或「目录 + 文件名」两种写法），并在网络抖动
时按指数退避重试。正文与附件在组装阶段即校验，避免发出半成品邮件。
"""

from __future__ import annotations

import datetime
import logging
import re
import smtplib
import ssl
import time
from collections.abc import Mapping
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Sequence

logger = logging.getLogger(__name__)

_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")


def render_template(template: str, values: Mapping[str, Any]) -> str:
    """把 ``{{变量}}`` 替换为 ``values`` 中的值；缺失变量替换为空串。"""
    return _PLACEHOLDER_RE.sub(lambda match: str(values.get(match.group(1), "")), template)


class MailError(RuntimeError):
    """Raised when an email operation fails."""


class DailyEmailReport:
    """SMTP/SSL email reporter with plain-text / HTML body, Cc/Bcc and attachments."""

    def __init__(
        self,
        email_host: str,
        email_port: int,
        email_username: str,
        email_password: str,
        *,
        timeout: float = 30.0,
        retries: int = 2,
        retry_backoff: float = 2.0,
    ) -> None:
        self.email_host = email_host
        self.email_port = email_port
        self.email_username = email_username
        self.email_password = email_password
        self.timeout = timeout
        self.retries = max(0, retries)
        self.retry_backoff = max(0.0, retry_backoff)
        self.receivers: list[str] = []
        self.cc: list[str] = []
        self.bcc: list[str] = []
        self.msg = MIMEMultipart()

    # ---------------------------------------------------------------- 收件人
    def add_receiver(self, receiver_email: str) -> None:
        self.receivers.append(receiver_email)

    def add_cc(self, cc_email: str) -> None:
        """添加抄送地址（会出现在邮件头 ``Cc``）。"""
        self.cc.append(cc_email)

    def add_bcc(self, bcc_email: str) -> None:
        """添加密送地址：只用于投递，不写入邮件头。"""
        self.bcc.append(bcc_email)

    def add_receivers_from_file(self, path: str | Path, column: str = "email") -> None:
        """从 CSV / TSV / TXT / JSON 名单文件批量添加收件人（自动去重）。"""
        from .recipients import read_recipients

        for address in read_recipients(path, column):
            self.add_receiver(address)

    # ---------------------------------------------------------------- 组装
    def _attachment_paths(
        self,
        file_paths: Sequence[str | Path] | None,
        file_names: Sequence[str] | None,
    ) -> list[Path]:
        """把附件参数统一成路径列表。

        - 同时给 ``file_paths`` 与 ``file_names``：沿用旧语义，按「目录 + 文件名」拼；
        - 只给 ``file_paths``：直接当作完整路径。
        """
        if not file_paths:
            if file_names:
                raise ValueError("提供 file_names 时必须同时提供 file_paths")
            return []
        if file_names is not None:
            if len(file_paths) != len(file_names):
                raise ValueError("file_paths 与 file_names 长度必须一致")
            return [Path(directory) / name for directory, name in zip(file_paths, file_names)]
        return [Path(item) for item in file_paths]

    def set_email_content(
        self,
        subject: str,
        body: str,
        file_paths: Sequence[str | Path] | None = None,
        file_names: Sequence[str] | None = None,
        is_html: bool = False,
        html_body: str | None = None,
    ) -> None:
        """组装邮件正文与附件。

        ``html_body`` 与 ``body`` 同时给出时，两版正文一起放进 ``multipart/alternative``，
        邮件客户端会自行选择可渲染的版本；只给 ``body`` 时按 ``is_html`` 决定类型。
        """
        if body is None:
            raise ValueError("邮件正文不能为空")

        attachments = self._attachment_paths(file_paths, file_names)
        for path in attachments:
            if not path.is_file():
                raise FileNotFoundError(f"附件不存在: {path}")

        message = MIMEMultipart()
        message["From"] = self.email_username
        message["To"] = ", ".join(self.receivers)
        if self.cc:
            message["Cc"] = ", ".join(self.cc)
        message["Subject"] = subject

        if html_body is not None:
            alternative = MIMEMultipart("alternative")
            alternative.attach(MIMEText(body, "plain", "utf-8"))
            alternative.attach(MIMEText(html_body, "html", "utf-8"))
            message.attach(alternative)
        elif is_html:
            message.attach(MIMEText(body, "html", "utf-8"))
        else:
            message.attach(MIMEText(body, "plain", "utf-8"))

        for path in attachments:
            with path.open("rb") as handle:
                attachment = MIMEApplication(handle.read())
            attachment.add_header(
                "Content-Disposition",
                "attachment",
                filename=("utf-8", "", path.name),
            )
            message.attach(attachment)

        self.msg = message

    # ---------------------------------------------------------------- 发送
    def send_email(self, *, timeout: float | None = None, retries: int | None = None) -> None:
        """发送已组装的邮件；失败按指数退避重试，最终抛 :class:`MailError`。"""
        if not self.receivers:
            raise MailError("没有收件人，请先调用 add_receiver()")

        recipients = [*self.receivers, *self.cc, *self.bcc]
        attempts = (self.retries if retries is None else max(0, retries)) + 1
        timeout = self.timeout if timeout is None else timeout
        context = ssl.create_default_context()
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                with smtplib.SMTP_SSL(self.email_host, self.email_port, context=context, timeout=timeout) as server:
                    server.login(self.email_username, self.email_password)
                    server.sendmail(self.email_username, recipients, self.msg.as_string())
                logger.info("邮件发送成功（收件人: %s）", ", ".join(recipients))
                return
            except (smtplib.SMTPException, OSError) as err:
                last_error = err
                if attempt + 1 < attempts:
                    delay = self.retry_backoff * (2**attempt)
                    logger.warning("第 %d 次发送失败: %s；%.1f 秒后重试", attempt + 1, err, delay)
                    if delay:
                        time.sleep(delay)
                else:
                    logger.error("邮件发送失败（已重试 %d 次）: %s", attempts - 1, err)

        raise MailError(f"邮件发送失败: {last_error}") from last_error

    def send_daily_report(
        self,
        title: str,
        text: str | None = None,
        is_html: bool = False,
        html_content: str | None = None,
    ) -> None:
        """发送带当天日期的日报邮件。"""
        subject = f"{title} - {datetime.date.today()}"
        body: str
        if html_content is not None:
            body = html_content
            is_html = True
        elif text is not None:
            body = text
        else:
            raise ValueError("send_daily_report 需要 text 或 html_content 之一")
        self.set_email_content(subject, body, is_html=is_html)
        self.send_email()

    def send_bulk(
        self,
        records: Sequence[Mapping[str, Any]],
        subject: str,
        body: str,
        *,
        html_body: str | None = None,
        email_field: str = "email",
        delay: float = 0.0,
        stop_on_error: bool = False,
    ) -> dict[str, list[Any]]:
        """按记录逐人发送：每条记录单独一封，标题 / 正文可用 ``{{变量}}``。

        返回 ``{"sent": [邮箱...], "failed": [{"email": ..., "error": ...}]}``；
        默认单封失败不影响后续发送，``stop_on_error=True`` 则首错即停。
        发送期间会临时替换收件人，结束后恢复原状态。
        """
        sent: list[str] = []
        failed: list[dict[str, str]] = []
        original = (list(self.receivers), list(self.cc), list(self.bcc), self.msg)
        try:
            for record in records:
                address = str(record.get(email_field) or record.get("email") or "").strip()
                if not address:
                    failed.append({"email": "", "error": "缺少邮箱字段"})
                    if stop_on_error:
                        break
                    continue
                self.receivers = [address]
                self.cc = []
                self.bcc = []
                try:
                    self.set_email_content(
                        render_template(subject, record),
                        render_template(body, record),
                        html_body=render_template(html_body, record) if html_body is not None else None,
                    )
                    self.send_email()
                except (MailError, ValueError, OSError) as exc:
                    failed.append({"email": address, "error": str(exc)})
                    if stop_on_error:
                        break
                else:
                    sent.append(address)
                if delay:
                    time.sleep(delay)
        finally:
            self.receivers, self.cc, self.bcc, self.msg = original
        return {"sent": sent, "failed": failed}


__all__ = ["DailyEmailReport", "MailError", "render_template"]
