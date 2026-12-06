"""Command-line interface for wei-data-shu."""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import shlex
import subprocess
import sys
import unicodedata
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from wei_data_shu import __version__
from wei_data_shu.utils import generate_password, search_colors
from wei_data_shu.utils.textio import bom_tolerant_encoding, read_text

_DATABASE_HINT = "缺少 database 依赖，请先安装: pip install 'wei-data-shu[database]'"
_DB_PASSWORD_ENV = "WEI_DATA_SHU_DB_PASSWORD"
_MAIL_PASSWORD_ENV = "WEI_DATA_SHU_MAIL_PASSWORD"

_EPILOG = """\
常用示例:
  wei-data-shu --help                       查看全部命令
  wei-data-shu help plot                    查看某个命令的完整帮助
  wei-data-shu date --days 1 --format %Y%m%d
  wei-data-shu convert report.md -o report.docx
  wei-data-shu data info sales.csv
  wei-data-shu data describe sales.csv
  wei-data-shu report sales.csv -o report.html --describe --chart 月份:销售额
  wei-data-shu plot sales.csv -k bar -x 月份 -y 销量 -o chart.png
  wei-data-shu mail send --host smtp.qq.com --user me@qq.com --to boss@corp.com \\
      --subject 日报 --body-file report.html --html
"""


def _ensure_utf8_stdout() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")


def _emit(text: str) -> None:
    """输出文本并保证以换行结尾，避免与 shell 提示符粘连。"""
    print(text, end="" if text.endswith("\n") else "\n")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wei-data-shu",
        description="wei-data-shu 命令行工具：办公文档、数据清理、邮件与数据库的日常小活。",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", title="命令", metavar="<command>")

    help_parser = subparsers.add_parser(
        "help",
        help="查看总帮助或某个命令的帮助",
        description="不带参数时打印总帮助；给出命令名时打印该命令的完整帮助。",
    )
    help_parser.add_argument("topic", nargs="?", metavar="command", help="要查看帮助的命令，例如 plot")
    help_parser.add_argument("subtopic", nargs="?", metavar="subcommand", help="命令下的子命令，例如 excel info")

    password_parser = subparsers.add_parser(
        "password",
        help="生成易读的安全密码",
        description="生成去除易混淆字符（iIl1o0O）的随机密码。",
    )
    password_parser.add_argument("-l", "--length", type=int, default=13, help="Password length")
    password_parser.add_argument("-c", "--count", type=int, default=1, help="Number of passwords to generate")

    colors_parser = subparsers.add_parser(
        "colors",
        help="查看或搜索调色板",
        description="按 HEX、英文名或中文名检索内置调色板。",
    )
    colors_parser.add_argument("query", nargs="?", help="Search by hex, English name, or Chinese name")

    date_parser = subparsers.add_parser(
        "date",
        help="打印相对今天偏移 N 天的日期",
        description="按指定 strftime 格式输出日期，默认今天。",
    )
    date_parser.add_argument("-d", "--days", type=int, default=0, help="Days to subtract from today (default 0)")
    date_parser.add_argument("-f", "--format", default="%Y-%m-%d", help="strftime format (default %%Y-%%m-%%d)")

    excel_parser = subparsers.add_parser(
        "excel",
        help="检查 Excel 工作簿",
        description="查看工作簿中的工作表与行数（需要 openpyxl）。",
    )
    excel_sub = excel_parser.add_subparsers(dest="excel_command", required=True, title="子命令", metavar="<subcommand>")
    info_parser = excel_sub.add_parser("info", help="列出工作簿的工作表与行数", description="列出每个工作表的行数。")
    info_parser.add_argument("file", help="Path to the .xlsx file")

    convert_parser = subparsers.add_parser(
        "convert",
        help="文档格式互转（源：md / docx / pptx / xlsx）",
        description="经统一 Document 模型在 md / docx / pptx 之间互转，xlsx 只作来源。",
    )
    convert_parser.add_argument("source", help="Source document (.md / .markdown / .docx / .pptx / .xlsx / .xlsm)")
    convert_parser.add_argument(
        "-o", "--output", required=True, help="Target document path (.md / .docx / .pptx / .html)"
    )
    convert_parser.add_argument("--no-overwrite", action="store_true", help="Fail when the target already exists")

    md_parser = subparsers.add_parser(
        "md",
        help="把文档打印为 Markdown",
        description="读取 md / docx / pptx / xlsx 并输出 Markdown。",
    )
    md_parser.add_argument("file", help="Document path (.md / .markdown / .docx / .pptx / .xlsx / .xlsm)")
    md_parser.add_argument("-o", "--output", help="Write Markdown to a file instead of stdout")

    files_parser = subparsers.add_parser(
        "files",
        help="定位最近创建的文件夹",
        description="按创建时间比较目录下的子文件夹。",
    )
    files_sub = files_parser.add_subparsers(dest="files_command", required=True, title="子命令", metavar="<subcommand>")
    latest_parser = files_sub.add_parser(
        "latest", help="打印最近创建的子文件夹", description="按创建时间取最新的子文件夹。"
    )
    latest_parser.add_argument("directory", help="Directory whose subfolders are compared")

    md2html_parser = subparsers.add_parser(
        "md2html",
        help="把文档渲染为 HTML",
        description="输出完整 HTML 页面；--fragment 只输出片段。",
    )
    md2html_parser.add_argument("file", help="Document path (.md / .markdown / .docx / .pptx / .xlsx / .xlsm)")
    md2html_parser.add_argument("-o", "--output", help="Write HTML to a file instead of stdout")
    md2html_parser.add_argument(
        "--fragment", action="store_true", help="Emit a bare HTML fragment instead of a full page"
    )
    md2html_parser.add_argument("--title", action="store_true", help="Also render the document title as a heading")

    text_parser = subparsers.add_parser(
        "text",
        help="文本去重与重新编号",
        description="清理编号文本：去重、重排编号或转成 SQL IN 列表。",
    )
    text_sub = text_parser.add_subparsers(dest="text_command", required=True, title="子命令", metavar="<subcommand>")
    clean_parser = text_sub.add_parser("clean", help="去重并重新编号编号行", description="按 --mode 清洗编号文本。")
    clean_parser.add_argument("file", help="Path to a plain-text file")
    clean_parser.add_argument(
        "-m",
        "--mode",
        choices=["renumber", "original", "sql"],
        default="renumber",
        help=(
            "renumber: 重新编号并去重，同内容不同编号也算重复（默认）；"
            "original: 保留原编号，仅整行完全相同才去重；"
            "sql: 转为 SQL IN 列表"
        ),
    )
    clean_parser.add_argument("-o", "--output", help="Write the result to a file instead of stdout")
    clean_parser.add_argument("--encoding", default="utf-8", help="Input encoding (default utf-8)")

    table_parser = subparsers.add_parser(
        "table",
        help="Markdown 表格与 CSV/TSV 互转",
        description="在 Markdown 表格与 CSV/TSV 之间转换。",
    )
    table_parser.add_argument("file", help="Source file (.md / .markdown / .csv / .tsv)")
    table_parser.add_argument("-o", "--output", help="Write the result to a file instead of stdout")
    table_parser.add_argument("-i", "--index", type=int, default=0, help="Which Markdown table to take (default 0)")
    table_parser.add_argument("--delimiter", help="CSV delimiter (default: ',' for .csv, tab for .tsv)")
    table_parser.add_argument("--encoding", default="utf-8", help="File encoding (default utf-8)")

    data_parser = subparsers.add_parser(
        "data",
        help="检查数据文件",
        description="读取 CSV / JSON / Excel 并输出行列数与列概况（需要 [analysis]）。",
    )
    data_sub = data_parser.add_subparsers(dest="data_command", required=True, title="子命令", metavar="<subcommand>")
    data_info_parser = data_sub.add_parser(
        "info", help="打印行列数、逐列缺失与前几行", description="快速了解数据文件的结构与缺失情况。"
    )
    data_info_parser.add_argument("file", help="Data file (.csv / .tsv / .txt / .json / .xlsx)")
    data_info_parser.add_argument("-n", "--head", type=int, default=5, help="Rows to preview, 0 to skip (default 5)")

    data_describe_parser = data_sub.add_parser(
        "describe",
        help="打印数值列的描述统计",
        description="输出数量 / 均值 / 标准差 / 分位 / 偏度 / 峰度 / 缺失率（需要 [analysis]）。",
    )
    data_describe_parser.add_argument("file", help="Data file (.csv / .tsv / .txt / .json / .xlsx)")
    data_describe_parser.add_argument(
        "-c", "--columns", help="Comma separated columns to describe (default: all numeric columns)"
    )

    data_export_parser = data_sub.add_parser(
        "export",
        help="把数据文件转存为 CSV / JSON / Excel",
        description="按输出扩展名选择格式：.csv / .tsv / .json / .xlsx（需要 [analysis]）。",
    )
    data_export_parser.add_argument("file", help="Data file (.csv / .tsv / .txt / .json / .xlsx)")
    data_export_parser.add_argument("-o", "--output", required=True, help="Output path (.csv / .tsv / .json / .xlsx)")

    data_fetch_parser = data_sub.add_parser(
        "fetch",
        help="从 URL 拉取数据并存成文件",
        description="下载 http(s) 数据接口 / 文件，按 --format 或 URL / Content-Type 解析后转存（需要 [analysis]）。",
    )
    data_fetch_parser.add_argument("url", help="Data URL (http / https)")
    data_fetch_parser.add_argument("-o", "--output", required=True, help="Output path (.csv / .tsv / .json / .xlsx)")
    data_fetch_parser.add_argument(
        "--format",
        choices=["json", "csv", "tsv", "xlsx"],
        help="Source format (default: infer from URL suffix or Content-Type)",
    )
    data_fetch_parser.add_argument(
        "-t", "--timeout", type=float, default=10.0, help="Request timeout in seconds (default 10)"
    )

    plot_parser = subparsers.add_parser(
        "plot",
        help="把数据画成图片",
        description="按 -k 选择折线 / 柱状 / 直方 / 箱线 / 散点 / 饼图 / 热力图（需要 [analysis]）。",
    )
    plot_parser.add_argument("file", help="Data file (.csv / .tsv / .txt / .json / .xlsx)")
    plot_parser.add_argument("-o", "--output", required=True, help="Output image path (for example chart.png)")
    plot_parser.add_argument(
        "-k",
        "--kind",
        choices=["line", "bar", "hist", "box", "scatter", "pie", "heatmap"],
        default="line",
        help="Chart type (default line)",
    )
    plot_parser.add_argument("-x", "--x", help="Column for the x axis / grouping / category")
    plot_parser.add_argument("-y", "--y", help="Column(s) for the y axis / values; comma separated for several")
    plot_parser.add_argument("-t", "--title", help="Chart title")
    plot_parser.add_argument("--horizontal", action="store_true", help="Draw bar charts horizontally")

    report_parser = subparsers.add_parser(
        "report",
        help="从数据文件一键生成报告",
        description="读数据 → 统计 → 图表 → 文档，一次产出 .html / .docx / .pptx / .md（需要 [analysis]）。",
    )
    report_parser.add_argument("file", help="Data file (.csv / .tsv / .txt / .json / .xlsx)")
    report_parser.add_argument("-o", "--output", required=True, help="Report path (.html / .docx / .pptx / .md)")
    report_parser.add_argument("-t", "--title", default="数据分析报告", help="Report title (default 数据分析报告)")
    report_parser.add_argument("--describe", action="store_true", help="Append a descriptive statistics table")
    report_parser.add_argument(
        "--chart",
        action="append",
        metavar="X:Y[:KIND]",
        help="Append a chart (repeatable); KIND: line (default) / bar / hist / box / scatter / pie / heatmap",
    )
    report_parser.add_argument(
        "--table",
        type=int,
        nargs="?",
        const=10,
        default=0,
        metavar="ROWS",
        help="Append the first ROWS rows (default 10 when the flag is given)",
    )
    report_parser.add_argument("--note", help="Footer note (data source, caveats)")
    report_parser.add_argument("--mail", action="store_true", help="Send the generated report by email")
    report_parser.add_argument("--mail-to", action="append", help="Recipient (repeatable)")
    report_parser.add_argument(
        "--mail-to-file", action="append", help="Recipient list file (.csv / .tsv / .txt / .json)"
    )
    report_parser.add_argument("--mail-cc", action="append", help="Cc recipient (repeatable)")
    report_parser.add_argument("--mail-host", help="SMTP host")
    report_parser.add_argument("--mail-port", type=int, default=465, help="SMTP SSL port (default 465)")
    report_parser.add_argument("--mail-user", help="Sender account")
    report_parser.add_argument("--mail-password", help=f"Sender password (or set {_MAIL_PASSWORD_ENV})")
    report_parser.add_argument("--mail-subject", help="Subject (default: title + date)")

    mail_parser = subparsers.add_parser(
        "mail",
        help="通过 SMTP/SSL 发送邮件",
        description="发送纯文本或 HTML 邮件，可抄送、密送与带附件。",
    )
    mail_sub = mail_parser.add_subparsers(dest="mail_command", required=True, title="子命令", metavar="<subcommand>")
    mail_send_parser = mail_sub.add_parser("send", help="发送纯文本或 HTML 邮件", description="组装并发送一封邮件。")
    mail_send_parser.add_argument("--host", required=True, help="SMTP host")
    mail_send_parser.add_argument("--port", type=int, default=465, help="SMTP SSL port (default 465)")
    mail_send_parser.add_argument("--user", required=True, help="Sender account, used as the From address")
    mail_send_parser.add_argument("--password", help=f"Sender password (or set {_MAIL_PASSWORD_ENV})")
    mail_send_parser.add_argument("-t", "--to", action="append", help="Recipient (repeatable)")
    mail_send_parser.add_argument("--to-file", action="append", help="Recipient list file (.csv / .tsv / .txt / .json)")
    mail_send_parser.add_argument("--cc", action="append", help="Cc recipient (repeatable)")
    mail_send_parser.add_argument("--bcc", action="append", help="Bcc recipient (repeatable)")
    mail_send_parser.add_argument("-s", "--subject", required=True, help="Subject line")
    mail_send_parser.add_argument("-b", "--body", help="Inline body text")
    mail_send_parser.add_argument("--body-file", help="Read the body from a file")
    mail_send_parser.add_argument("--html", action="store_true", help="Send the body as HTML")
    mail_send_parser.add_argument("-a", "--attach", action="append", help="Attachment path (repeatable)")
    mail_send_parser.add_argument("--dry-run", action="store_true", help="Compose and validate without sending")
    mail_send_parser.add_argument("--timeout", type=float, default=30.0, help="SMTP timeout in seconds (default 30)")
    mail_send_parser.add_argument("--retries", type=int, default=2, help="Retries on transient failure (default 2)")
    mail_send_parser.add_argument("--encoding", default="utf-8", help="Encoding for --body-file (default utf-8)")

    mail_bulk_parser = mail_sub.add_parser(
        "bulk",
        help="按名单逐人发送（支持 {{变量}}）",
        description="每个收件人单独一封，标题 / 正文可用 {{name}} 等名单字段（需要 [analysis] 无关，核心包即可）。",
    )
    mail_bulk_parser.add_argument("--host", required=True, help="SMTP host")
    mail_bulk_parser.add_argument("--port", type=int, default=465, help="SMTP SSL port (default 465)")
    mail_bulk_parser.add_argument("--user", required=True, help="Sender account")
    mail_bulk_parser.add_argument("--password", help=f"Sender password (or set {_MAIL_PASSWORD_ENV})")
    mail_bulk_parser.add_argument("-f", "--to-file", required=True, help="Recipient file (.csv / .tsv / .txt / .json)")
    mail_bulk_parser.add_argument("-s", "--subject", required=True, help="Subject template, e.g. '{{name}} 的日报'")
    mail_bulk_parser.add_argument("-b", "--body", help="Inline plain-text body template")
    mail_bulk_parser.add_argument("--body-file", help="Plain-text body template file")
    mail_bulk_parser.add_argument("--html-file", help="HTML body template file")
    mail_bulk_parser.add_argument("--delay", type=float, default=0.0, help="Seconds to wait between emails")
    mail_bulk_parser.add_argument("--stop-on-error", action="store_true", help="Stop at the first failure")
    mail_bulk_parser.add_argument("--dry-run", action="store_true", help="Render and list recipients without sending")
    mail_bulk_parser.add_argument("--encoding", default="utf-8", help="Encoding for template files (default utf-8)")

    schedule_parser = subparsers.add_parser(
        "schedule",
        help="生成定时任务命令（cron / schtasks）",
        description="把一条命令转成 crontab 或 Windows 计划任务写法；本库不内置守护进程，调度交给系统。",
    )
    schedule_parser.add_argument("pipeline", nargs=argparse.REMAINDER, help="要定时执行的命令，写在 -- 之后")
    schedule_parser.add_argument("--daily", metavar="HH:MM", help="每天执行的时间点，例如 08:30")
    schedule_parser.add_argument("--cron", metavar="EXPR", help="直接使用 5 段 cron 表达式（仅 Linux / macOS）")
    schedule_parser.add_argument("--name", default="wei-data-shu", help="Windows 计划任务名称")
    schedule_parser.add_argument("--cwd", help="执行目录（默认当前目录）")

    db_parser = subparsers.add_parser(
        "db",
        help="执行 MySQL 查询",
        description="连接 MySQL 执行一条查询并格式化输出。",
    )
    db_sub = db_parser.add_subparsers(dest="db_command", required=True, title="子命令", metavar="<subcommand>")
    db_query_parser = db_sub.add_parser(
        "query", help="执行一条查询并打印结果", description="结果可按 table / csv / json 输出。"
    )
    db_query_parser.add_argument("--sql", required=True, help="SQL statement to run")
    db_query_parser.add_argument("--host", default="127.0.0.1", help="MySQL host (default 127.0.0.1)")
    db_query_parser.add_argument("--port", type=int, default=3306, help="MySQL port (default 3306)")
    db_query_parser.add_argument("--user", required=True, help="MySQL user")
    db_query_parser.add_argument("--password", help=f"MySQL password (or set {_DB_PASSWORD_ENV})")
    db_query_parser.add_argument("--database", required=True, help="Database name")
    db_query_parser.add_argument(
        "-f",
        "--format",
        choices=["table", "csv", "json"],
        default="table",
        help="Output format (default table)",
    )

    return parser


def _run_password(args: argparse.Namespace) -> int:
    if args.count <= 0:
        raise ValueError("count must be greater than 0")
    for _ in range(args.count):
        print(generate_password(args.length))
    return 0


def _run_colors(args: argparse.Namespace) -> int:
    results = search_colors(args.query)
    if not results:
        print(f'No colors matched "{args.query}".')
        return 1

    for record in results:
        index = record["index"]
        color_hex = record["hex"]
        name = record["name"]
        name_zh = record["name_zh"]
        print(f"{index:>2}. {color_hex} | {name} | {name_zh}")
    return 0


def _run_date(args: argparse.Namespace) -> int:
    from wei_data_shu.text import DateFormat

    print(DateFormat(interval_day=args.days, timeclass="date").get_timeparameter(Format=args.format))
    return 0


def _run_excel(args: argparse.Namespace) -> int:
    if args.excel_command != "info":
        return 1
    try:
        from wei_data_shu._deps import require_deps

        require_deps("openpyxl", extra="excel")
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1

    from openpyxl import load_workbook

    try:
        workbook = load_workbook(args.file, read_only=True, data_only=True)
    except (OSError, ValueError) as exc:
        print(f"读取失败: {exc}")
        return 1
    try:
        for sheet_name in workbook.sheetnames:
            print(f"{sheet_name}\t{workbook[sheet_name].max_row} 行")
    finally:
        workbook.close()
    return 0


def _run_convert(args: argparse.Namespace) -> int:
    try:
        from wei_data_shu.docs import convert

        target = convert(args.source, args.output, overwrite=not args.no_overwrite)
    except (ImportError, ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"转换失败: {exc}")
        return 1
    print(f"已生成: {target}")
    return 0


def _run_md(args: argparse.Namespace) -> int:
    try:
        from wei_data_shu.docs import read_doc

        text = read_doc(args.file).to_markdown()
    except (ImportError, ValueError, FileNotFoundError) as exc:
        print(f"读取失败: {exc}")
        return 1

    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"已生成: {args.output}")
    else:
        _emit(text)
    return 0


def _run_files(args: argparse.Namespace) -> int:
    if args.files_command != "latest":
        return 1

    from wei_data_shu.files import FileManagement

    base = Path(args.directory)
    if not base.is_dir():
        print(f"目录不存在: {base}")
        return 1

    latest = FileManagement().find_latest_folder(base)
    if latest is None:
        print(f"{base} 下没有子目录。")
        return 1

    print(latest)
    return 0


def _run_md2html(args: argparse.Namespace) -> int:
    try:
        from wei_data_shu.docs import read_doc, render_html, render_html_page

        document = read_doc(args.file)
    except ImportError as exc:
        print(f"缺少依赖: {exc}")
        return 1
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"读取失败: {exc}")
        return 1

    if args.fragment:
        text = render_html(document, include_title=args.title)
    else:
        text = render_html_page(document, include_title=args.title)

    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"已生成: {args.output}")
    else:
        _emit(text)
    return 0


def _run_text(args: argparse.Namespace) -> int:
    if args.text_command != "clean":
        return 1

    from wei_data_shu.text import StringBaba, textCombing

    try:
        text = read_text(args.file, args.encoding)
    except OSError as exc:
        print(f"读取失败: {exc}")
        return 1

    if args.mode == "sql":
        result = StringBaba(text).format_string_sql()
    else:
        # "重排" 先剥离编号再比较，因此同内容不同编号也算重复，随后统一重编号；
        # "原版" 保留原编号，只有整行文本完全相同时才去重。
        combiner = textCombing(global_var1="原版" if args.mode == "original" else "重排")
        result = combiner.format_text(text)

    if args.output:
        Path(args.output).write_text(result + "\n", encoding="utf-8")
        print(f"已生成: {args.output}")
    else:
        _emit(result)
    return 0


def _run_table(args: argparse.Namespace) -> int:
    from wei_data_shu.docs import Table, parse_markdown, render_table

    source = Path(args.file)
    if not source.is_file():
        print(f"文件不存在: {source}")
        return 1

    suffix = source.suffix.lower()
    if suffix in {".md", ".markdown"}:
        try:
            text = read_text(source, args.encoding)
        except OSError as exc:
            print(f"读取失败: {exc}")
            return 1

        tables = [node for node in parse_markdown(text).nodes if isinstance(node, Table)]
        if not tables:
            print("文档中未找到 Markdown 表格。")
            return 1
        if args.index >= len(tables):
            print(f"--index={args.index} 越界，文档中共有 {len(tables)} 个表格。")
            return 1

        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\n").writerows(tables[args.index].normalized())
        result = buffer.getvalue()
    elif suffix in {".csv", ".tsv"}:
        delimiter = args.delimiter or ("\t" if suffix == ".tsv" else ",")
        try:
            with source.open("r", encoding=bom_tolerant_encoding(args.encoding), newline="") as handle:
                rows = [row for row in csv.reader(handle, delimiter=delimiter)]
        except OSError as exc:
            print(f"读取失败: {exc}")
            return 1
        result = render_table(rows) + "\n"
    else:
        print(f"不支持的文件类型: {suffix or '(无扩展名)'}。支持: .md / .markdown / .csv / .tsv")
        return 1

    if args.output:
        Path(args.output).write_text(result, encoding="utf-8")
        print(f"已生成: {args.output}")
    else:
        _emit(result)
    return 0


def _split_columns(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [item.strip() for item in value.split(",") if item.strip()]


def _first_column(value: str | None) -> str | None:
    columns = _split_columns(value)
    return columns[0] if columns else None


def _read_frame(path: str) -> Any:
    """读取数据文件，缺依赖时抛 :class:`ImportError`。"""
    from wei_data_shu.analysis._deps import require_deps

    require_deps("pandas")
    from wei_data_shu.analysis import read_any

    return read_any(path)


def _run_data(args: argparse.Namespace) -> int:
    if args.data_command == "describe":
        return _run_data_describe(args)
    if args.data_command == "export":
        return _run_data_export(args)
    if args.data_command == "fetch":
        return _run_data_fetch(args)
    if args.data_command != "info":
        return 1

    try:
        frame = _read_frame(args.file)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"读取失败: {exc}")
        return 1

    row_count = len(frame)
    print(f"文件: {args.file}")
    print(f"行数: {row_count}  列数: {len(frame.columns)}")

    if len(frame.columns):
        print()
        print("列\t非空\t缺失\t类型")
        for name in frame.columns:
            series = frame[name]
            missing = int(series.isna().sum())
            print(f"{name}\t{row_count - missing}\t{missing}\t{series.dtype}")

    if args.head > 0 and row_count:
        print()
        print(f"前 {min(args.head, row_count)} 行:")
        print(frame.head(args.head).to_string())
    return 0


def _run_data_describe(args: argparse.Namespace) -> int:
    try:
        frame = _read_frame(args.file)
        from wei_data_shu.analysis import describe

        summary = describe(frame, columns=_split_columns(args.columns))
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, KeyError, FileNotFoundError, OSError) as exc:
        print(f"统计失败: {exc}")
        return 1

    print(f"文件: {args.file}")
    print(f"行数: {len(frame)}  列数: {len(frame.columns)}")
    print()
    print(summary.to_string(float_format=lambda value: f"{value:.4f}"))
    return 0


def _run_data_export(args: argparse.Namespace) -> int:
    try:
        frame = _read_frame(args.file)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"读取失败: {exc}")
        return 1

    try:
        from wei_data_shu.analysis import write_any

        target = write_any(frame, args.output)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, OSError) as exc:
        print(f"导出失败: {exc}")
        return 1

    print(f"已生成: {target}")
    return 0


def _run_data_fetch(args: argparse.Namespace) -> int:
    try:
        from wei_data_shu.analysis import read_url, write_any

        frame = read_url(args.url, format=args.format, timeout=args.timeout)
        target = write_any(frame, args.output)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, OSError) as exc:
        print(f"拉取失败: {exc}")
        return 1

    print(f"已生成: {target}")
    return 0


def _run_plot(args: argparse.Namespace) -> int:
    try:
        from wei_data_shu.analysis._deps import require_deps

        require_deps("pandas", "matplotlib")
        from wei_data_shu.analysis import (
            plot_bar,
            plot_box,
            plot_corr_heatmap,
            plot_hist,
            plot_line,
            plot_pie,
            plot_scatter,
        )

        frame = _read_frame(args.file)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"读取失败: {exc}")
        return 1

    kind = args.kind
    if kind == "bar" and not args.x:
        print("bar 图需要 --x 指定分组列。")
        return 1
    if kind == "scatter" and not (args.x and args.y):
        print("scatter 图需要 --x 与 --y 指定列。")
        return 1
    if kind == "pie" and not args.x:
        print("pie 图需要 --x 指定分类列。")
        return 1
    if kind == "line" and args.y and not args.x:
        print("line 图使用 --y 时需同时指定 --x，否则会绘制所有列。")
        return 1

    columns = _split_columns(args.y)
    target = args.output
    try:
        if kind == "line":
            plot_line(frame, x=args.x, y=columns, title=args.title, save_path=target)
        elif kind == "bar":
            plot_bar(frame, x=args.x, y=columns, title=args.title, horizontal=args.horizontal, save_path=target)
        elif kind == "hist":
            plot_hist(frame, col=columns, title=args.title, save_path=target)
        elif kind == "box":
            plot_box(frame, cols=columns, title=args.title, save_path=target)
        elif kind == "scatter":
            plot_scatter(frame, x=args.x, y=_first_column(args.y), title=args.title, save_path=target)
        elif kind == "pie":
            plot_pie(frame, col=_first_column(args.x), title=args.title, save_path=target)
        else:
            plot_corr_heatmap(frame, cols=columns, title=args.title, save_path=target)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, KeyError) as exc:
        print(f"绘图失败: {exc}")
        return 1

    print(f"已生成: {target}")
    return 0


_CHART_LABELS = {
    "line": "折线图",
    "bar": "柱状图",
    "hist": "直方图",
    "box": "箱线图",
    "scatter": "散点图",
    "pie": "饼图",
    "heatmap": "相关性热力图",
}


def _parse_chart_spec(spec: str) -> tuple[str | None, str | None, str]:
    """把 ``X:Y[:KIND]`` 解析为 ``(x, y, kind)``，缺省 kind 为 line。"""
    parts = [part.strip() for part in spec.split(":")]
    x = parts[0] if parts[0] else None
    y = parts[1] if len(parts) > 1 and parts[1] else None
    kind = parts[2] if len(parts) > 2 and parts[2] else "line"
    return x, y, kind


def _build_report_chart(kind: str, frame: Any, x: str | None, y: list[str] | None) -> Any:
    """按 CLI 规格构造图表；列缺失或参数不足时抛 ``ValueError``。"""
    from wei_data_shu.analysis import (
        plot_bar,
        plot_box,
        plot_corr_heatmap,
        plot_hist,
        plot_line,
        plot_pie,
        plot_scatter,
    )

    if kind == "line":
        if y and x:
            return plot_line(frame, x=x, y=y)
        if y:
            return plot_line(frame[y])
        if x:
            return plot_line(frame, x=x)
        return plot_line(frame)
    if kind == "bar":
        if not x:
            raise ValueError("bar 需要分组列，写成 X:Y:bar 或 X::bar")
        return plot_bar(frame, x=x, y=y)
    if kind == "hist":
        return plot_hist(frame, col=y)
    if kind == "box":
        return plot_box(frame, cols=y)
    if kind == "scatter":
        if not (x and y):
            raise ValueError("scatter 需要 X:Y 两列")
        return plot_scatter(frame, x=x, y=y[0])
    if kind == "pie":
        if not x:
            raise ValueError("pie 需要分类列，写成 列名::pie")
        return plot_pie(frame, col=x)
    if kind == "heatmap":
        return plot_corr_heatmap(frame, cols=y)
    raise ValueError(f"不支持的图表类型: {kind!r}, 可选: {tuple(_CHART_LABELS)}")


def _chart_section_title(kind: str, x: str | None, y: list[str] | None) -> str:
    label = _CHART_LABELS.get(kind, kind)
    axis = " × ".join(part for part in (x, ", ".join(y) if y else None) if part)
    return f"{label}：{axis}" if axis else label


def _run_report(args: argparse.Namespace) -> int:
    try:
        from wei_data_shu.analysis._deps import require_deps

        require_deps("pandas")
        if args.chart:
            require_deps("matplotlib")
        from wei_data_shu.analysis import describe
        from wei_data_shu.docs import Report

        frame = _read_frame(args.file)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"读取失败: {exc}")
        return 1

    report = Report(args.title, subtitle=f"数据来源：{args.file}")
    try:
        if args.describe:
            report.add_table(describe(frame).reset_index(), title="描述统计")
        for spec in args.chart or []:
            x, y_text, kind = _parse_chart_spec(spec)
            columns = _split_columns(y_text)
            figure = _build_report_chart(kind, frame, x, columns)
            report.add_section(_chart_section_title(kind, x, columns), chart=figure)
        if args.table:
            report.add_table(frame.head(args.table), title=f"前 {min(args.table, len(frame))} 行明细")
        if args.note:
            report.add_note(args.note)
        target = report.save(args.output)
    except ImportError as exc:
        print(f"依赖不可用: {exc}")
        return 1
    except (ValueError, KeyError, OSError) as exc:
        print(f"生成失败: {exc}")
        return 1

    print(f"已生成: {target}")
    if args.mail:
        return _send_report_email(args, target)
    return 0


def _send_report_email(args: argparse.Namespace, target: Path) -> int:
    """把已生成的报告作为邮件正文（HTML）与附件发出。"""
    from wei_data_shu.mail import DailyEmailReport, MailError

    password = args.mail_password or os.environ.get(_MAIL_PASSWORD_ENV)
    missing = [
        name
        for name, value in (
            ("--mail-host", args.mail_host),
            ("--mail-user", args.mail_user),
            ("--mail-password", password),
        )
        if not value
    ]
    if missing:
        print(f"缺少邮件参数: {', '.join(missing)}（密码也可用环境变量 {_MAIL_PASSWORD_ENV}）")
        return 1

    try:
        mailer = DailyEmailReport(args.mail_host, args.mail_port, args.mail_user, password)
        for address in args.mail_to or []:
            mailer.add_receiver(address)
        for recipients_file in args.mail_to_file or []:
            mailer.add_receivers_from_file(recipients_file)
        for address in args.mail_cc or []:
            mailer.add_cc(address)
    except (OSError, ValueError) as exc:
        print(f"读取收件人失败: {exc}")
        return 1

    if not mailer.receivers:
        print("缺少收件人: 用 --mail-to 或 --mail-to-file 指定。")
        return 1

    subject = args.mail_subject or f"{args.title} - {date.today()}"
    try:
        if target.suffix.lower() in {".html", ".htm"}:
            mailer.set_email_content(
                subject,
                target.read_text(encoding="utf-8"),
                file_paths=[str(target)],
                is_html=True,
            )
        else:
            mailer.set_email_content(subject, "报告已生成，详见附件。", file_paths=[str(target)])
        mailer.send_email()
    except (MailError, ValueError, OSError) as exc:
        print(f"发送失败: {exc}")
        return 1

    print(f"已发送: {subject} -> {', '.join(mailer.receivers)}")
    return 0


def _run_mail(args: argparse.Namespace) -> int:
    if args.mail_command == "bulk":
        return _run_mail_bulk(args)
    if args.mail_command != "send":
        return 1

    password = args.password or os.environ.get(_MAIL_PASSWORD_ENV)
    if not password:
        print(f"缺少密码: 用 --password 传入，或设置环境变量 {_MAIL_PASSWORD_ENV}。")
        return 1

    body = args.body
    if args.body_file:
        try:
            body = read_text(args.body_file, args.encoding)
        except OSError as exc:
            print(f"读取正文失败: {exc}")
            return 1
    if body is None:
        print("缺少正文: 用 --body 或 --body-file 指定。")
        return 1

    from wei_data_shu.mail import DailyEmailReport, MailError

    attachments = [Path(item) for item in args.attach or []]
    report = DailyEmailReport(
        args.host,
        args.port,
        args.user,
        password,
        timeout=args.timeout,
        retries=args.retries,
    )
    for receiver in args.to or []:
        report.add_receiver(receiver)
    for recipients_file in args.to_file or []:
        try:
            report.add_receivers_from_file(recipients_file)
        except (OSError, ValueError) as exc:
            print(f"读取收件人失败: {exc}")
            return 1
    for receiver in args.cc or []:
        report.add_cc(receiver)
    for receiver in args.bcc or []:
        report.add_bcc(receiver)

    if not report.receivers:
        print("缺少收件人: 用 --to 或 --to-file 指定。")
        return 1

    try:
        report.set_email_content(
            args.subject,
            body,
            file_paths=[str(item) for item in attachments],
            is_html=args.html,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"组装邮件失败: {exc}")
        return 1

    recipients = ", ".join([*report.receivers, *report.cc, *report.bcc])
    if args.dry_run:
        print(f"--dry-run: 未发送。主题: {args.subject}；收件人: {recipients}")
        return 0

    try:
        report.send_email()
    except MailError as exc:
        print(f"发送失败: {exc}")
        return 1
    print(f"已发送: {args.subject} -> {recipients}")
    return 0


def _run_mail_bulk(args: argparse.Namespace) -> int:
    password = args.password or os.environ.get(_MAIL_PASSWORD_ENV)
    if not password:
        print(f"缺少密码: 用 --password 传入，或设置环境变量 {_MAIL_PASSWORD_ENV}。")
        return 1

    body = args.body
    if args.body_file:
        try:
            body = read_text(args.body_file, args.encoding)
        except OSError as exc:
            print(f"读取正文失败: {exc}")
            return 1
    if body is None:
        print("缺少正文: 用 --body 或 --body-file 指定。")
        return 1

    html_body = None
    if args.html_file:
        try:
            html_body = read_text(args.html_file, args.encoding)
        except OSError as exc:
            print(f"读取 HTML 模板失败: {exc}")
            return 1

    from wei_data_shu.mail import DailyEmailReport, read_recipient_records, render_template

    try:
        records = read_recipient_records(args.to_file)
    except (OSError, ValueError) as exc:
        print(f"读取收件人失败: {exc}")
        return 1

    if args.dry_run:
        for record in records:
            print(f"--dry-run: {record['email']} | {render_template(args.subject, record)}")
        return 0

    reporter = DailyEmailReport(args.host, args.port, args.user, password)
    summary = reporter.send_bulk(
        records,
        args.subject,
        body,
        html_body=html_body,
        delay=args.delay,
        stop_on_error=args.stop_on_error,
    )
    print(f"已发送 {len(summary['sent'])} 封，失败 {len(summary['failed'])} 封")
    for item in summary["failed"]:
        print(f"  失败: {item['email']}: {item['error']}")
    return 0 if not summary["failed"] else 1


def _cell(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bytes):
        return value.hex()
    return str(value)


def _display_width(text: str) -> int:
    """按终端显示宽度计算（中日韩全角字符占两列）。"""
    return sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in text)


def _print_rows(rows: Sequence[Any], output_format: str) -> None:
    if not rows:
        print("(0 行)")
        return

    first = rows[0]
    if isinstance(first, Mapping):
        header = [str(name) for name in first]
        grid = [[_cell(row.get(name)) for name in first] for row in rows]
    else:
        header = []
        grid = [[_cell(value) for value in row] for row in rows]

    if output_format == "json":
        payload = [dict(row) if isinstance(row, Mapping) else list(row) for row in rows]
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return

    if output_format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerows([header] if header else [])
        writer.writerows(grid)
        print(buffer.getvalue(), end="")
        return

    table = [header] + grid if header else grid
    width = max(len(row) for row in table)
    padded = [list(row) + [""] * (width - len(row)) for row in table]
    widths = [max(_display_width(row[index]) for row in padded) for index in range(width)]
    lines = [
        "  ".join(row[index] + " " * (widths[index] - _display_width(row[index])) for index in range(width)).rstrip()
        for row in padded
    ]
    if header:
        lines.insert(1, "  ".join("-" * width_value for width_value in widths))
    print("\n".join(lines))


def _run_db(args: argparse.Namespace) -> int:
    if args.db_command != "query":
        return 1

    password = args.password or os.environ.get(_DB_PASSWORD_ENV)
    if not password:
        print(f"缺少密码: 用 --password 传入，或设置环境变量 {_DB_PASSWORD_ENV}。")
        return 1

    try:
        from wei_data_shu.database import MySQLDatabase, MySQLDatabaseError
    except ImportError:
        print(_DATABASE_HINT)
        return 1

    config = {
        "host": args.host,
        "port": args.port,
        "user": args.user,
        "password": password,
        "database": args.database,
    }
    try:
        with MySQLDatabase(config) as database:
            rows = database.fetch_query(args.sql, dictionary=True)
    except MySQLDatabaseError as exc:
        print(f"查询失败: {exc}")
        return 1

    _print_rows(rows, args.format)
    return 0


_DAILY_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _run_schedule(args: argparse.Namespace) -> int:
    command = [token for token in args.pipeline if token != "--"]
    if not command:
        print("缺少命令，例如: wei-data-shu schedule --daily 08:30 -- wei-data-shu report sales.csv -o r.html")
        return 1

    daily_time = None
    if args.daily:
        match = _DAILY_RE.match(args.daily)
        if not match:
            print("--daily 格式应为 HH:MM，例如 08:30。")
            return 1
        hour, minute = int(match.group(1)), int(match.group(2))
        cron = f"{minute} {hour} * * *"
        daily_time = f"{hour:02d}:{minute:02d}"
    elif args.cron:
        cron = args.cron.strip()
    else:
        print("请指定 --daily HH:MM 或 --cron '...'。")
        return 1

    cwd = str(Path(args.cwd).resolve()) if args.cwd else str(Path.cwd())
    shell_command = " ".join(shlex.quote(part) for part in command)
    print("# Linux / macOS：crontab -e 追加下面一行")
    print(f"{cron} cd {shlex.quote(cwd)} && {shell_command}")
    print()
    if daily_time:
        windows_command = subprocess.list2cmdline(command)
        print("# Windows：任务计划程序（/F 覆盖同名任务，可重复执行）")
        print(
            f'schtasks /Create /SC DAILY /ST {daily_time} /TN "{args.name}" '
            f'/TR "cmd /c cd /d ""{cwd}"" && {windows_command}" /F'
        )
    else:
        print("# Windows 不支持任意 cron 表达式，请改用 --daily HH:MM")
    return 0


def _run_help(args: argparse.Namespace) -> int:
    """打印总帮助，或某个命令（可到二级子命令）的帮助。"""
    target = [name for name in (args.topic, args.subtopic) if name]
    if not target:
        _build_parser().print_help()
        return 0

    try:
        _build_parser().parse_args([*target, "--help"])
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 0
        if code != 0:
            print(f"未知命令: {' '.join(target)}。用 wei-data-shu --help 查看全部命令。")
            return 1
        return 0
    return 0


_COMMANDS = {
    "help": _run_help,
    "password": _run_password,
    "colors": _run_colors,
    "date": _run_date,
    "excel": _run_excel,
    "convert": _run_convert,
    "md": _run_md,
    "files": _run_files,
    "md2html": _run_md2html,
    "text": _run_text,
    "table": _run_table,
    "data": _run_data,
    "plot": _run_plot,
    "report": _run_report,
    "mail": _run_mail,
    "schedule": _run_schedule,
    "db": _run_db,
}


def main(argv: Sequence[str] | None = None) -> int:
    _ensure_utf8_stdout()
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help / --version 与参数错误都以退出码收尾
        return exc.code if isinstance(exc.code, int) else 0

    handler = _COMMANDS.get(args.command)
    if handler is None:
        parser.print_help()
        return 0
    return handler(args)


__all__ = ["main"]
