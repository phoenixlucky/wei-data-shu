"""收件人列表读取：支持 ``.csv`` / ``.tsv`` / ``.txt`` / ``.json``。

用于 ``mail send --to-file`` 与 ``report --mail``：把一份名单文件读成去重后的邮箱列表。

格式约定：

- ``.txt``：一行一个邮箱，空行与 ``#`` 开头的行忽略；
- ``.csv`` / ``.tsv``：首行是表头时按 ``email`` / ``邮箱`` 列取（找不到则取第一列），
  首行已是邮箱时整列都当数据；
- ``.json``：字符串数组，或对象数组（取 ``email`` / ``邮箱`` 字段）。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from ..utils.textio import read_text

_EMAIL_COLUMNS = ("email", "e-mail", "mail", "邮箱", "邮件")
_CSV_SUFFIXES = {".csv", ".tsv"}


def _pick_column(header: list[str], column: str) -> int | None:
    targets = [name for name in (column.strip().lower(), *_EMAIL_COLUMNS) if name]
    lowered = [name.strip().lower() for name in header]
    for target in targets:
        if target in lowered:
            return lowered.index(target)
    return None


def _clean(values: list[object], source: Path) -> list[str]:
    recipients: list[str] = []
    for value in values:
        text = str(value).strip() if value is not None else ""
        if not text or text.startswith("#"):
            continue
        if "@" not in text:
            raise ValueError(f"无效邮箱: {text!r}（来自 {source}）")
        if text not in recipients:
            recipients.append(text)
    if not recipients:
        raise ValueError(f"没有可用的收件人: {source}")
    return recipients


def read_recipients(path: str | Path, column: str = "email") -> list[str]:
    """读取收件人文件并返回去重后的邮箱列表。"""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"收件人文件不存在: {source}")

    suffix = source.suffix.lower()
    if suffix == ".json":
        payload = json.loads(read_text(source))
        if isinstance(payload, dict):
            payload = payload.get("recipients", [])
        if not isinstance(payload, list):
            raise ValueError(f"{source} 应为收件人数组或其 'recipients' 字段")
        values: list[object] = []
        for item in payload:
            if isinstance(item, str):
                values.append(item)
            elif isinstance(item, dict):
                values.append(item.get(column) or item.get("邮箱") or item.get("email"))
            else:
                values.append(item)
        return _clean(values, source)

    if suffix in _CSV_SUFFIXES:
        delimiter = "\t" if suffix == ".tsv" else ","
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = [row for row in csv.reader(handle, delimiter=delimiter) if row]
        if not rows:
            raise ValueError(f"收件人文件为空: {source}")

        has_header = not any("@" in cell for cell in rows[0])
        if has_header:
            index = _pick_column(rows[0], column)
            body = rows[1:]
            index = 0 if index is None else index
        else:
            index, body = 0, rows
        return _clean([row[index] for row in body if len(row) > index], source)

    return _clean([line.strip() for line in read_text(source).splitlines()], source)


def _record_email(record: dict[str, object], column: str) -> str:
    for key in (column, *_EMAIL_COLUMNS):
        value = record.get(key)
        if value:
            return str(value).strip()
    return ""


def read_recipient_records(path: str | Path, column: str = "email") -> list[dict[str, str]]:
    """读取名单为「一条记录一个收件人」的字典列表，供逐人群发模板使用。

    每条记录都保证有 ``email`` 字段；CSV / JSON 里的其它列（如 ``name``）原样保留，
    可在模板里用 ``{{name}}`` 引用。
    """
    source = Path(path)
    records = read_recipient_records_raw(source, column)
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for record in records:
        address = _record_email(record, column)
        if not address:
            raise ValueError(f"缺少邮箱字段: {record!r}（来自 {source}）")
        if "@" not in address:
            raise ValueError(f"无效邮箱: {address!r}（来自 {source}）")
        if address in seen:
            continue
        seen.add(address)
        normalized = {str(key): str(value) for key, value in record.items()}
        normalized["email"] = address
        cleaned.append(normalized)
    if not cleaned:
        raise ValueError(f"没有可用的收件人: {source}")
    return cleaned


def read_recipient_records_raw(source: Path, column: str) -> list[dict[str, object]]:
    suffix = source.suffix.lower()
    if suffix == ".json":
        payload = json.loads(read_text(source))
        if isinstance(payload, dict):
            payload = payload.get("recipients", [])
        if not isinstance(payload, list):
            raise ValueError(f"{source} 应为收件人数组或其 'recipients' 字段")
        records = [item if isinstance(item, dict) else {"email": item} for item in payload]
        return records

    if suffix in _CSV_SUFFIXES:
        delimiter = "\t" if suffix == ".tsv" else ","
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = [row for row in csv.reader(handle, delimiter=delimiter) if row]
        if not rows:
            raise ValueError(f"收件人文件为空: {source}")
        has_header = not any("@" in cell for cell in rows[0])
        if has_header:
            header = [cell.strip() for cell in rows[0]]
            index = _pick_column(header, column)
            email_index = 0 if index is None else index
            records = []
            for row in rows[1:]:
                record: dict[str, object] = {header[i]: (row[i] if i < len(row) else "") for i in range(len(header))}
                record["email"] = row[email_index] if email_index < len(row) else ""
                records.append(record)
            return records
        return [{"email": row[0]} for row in rows]

    return [{"email": line.strip()} for line in read_text(source).splitlines()]


__all__ = ["read_recipient_records", "read_recipients"]
