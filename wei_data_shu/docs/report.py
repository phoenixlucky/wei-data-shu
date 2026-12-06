"""轻量报表模板：在 :class:`~wei_data_shu.docs.model.Document` 之上提供常用排版。

目标是让「读数据 → 统计 → 出图 → 成文」这条链一行接一行写下来，不必手工拼节点：

.. code-block:: python

    from wei_data_shu.analysis import describe, plot_line
    from wei_data_shu.docs import Report

    report = (
        Report("月度销售报告", subtitle="数据截至 2026-12-03")
        .add_metrics({"销售额": 12580, "订单数": 320})
        .add_section("趋势", text="环比 +12%", chart=plot_line(df, x="月份", y="销售额"), caption="销售额趋势")
        .add_table(describe(df).reset_index(), title="描述统计")
        .add_note("数据来源：业务库")
    )
    report.save("report.html")     # .md / .docx / .pptx / .html 按后缀自动分派

导出 HTML 时注入内置排版样式（纸张白底、居中卡片、表格描边、打印样式），
也可以传 ``css=`` 覆盖；Word / PPT 仍走统一的 ``Document`` 后端。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .html import render_html_page
from .model import Document, Node, PathLike, save_document

_HTML_SUFFIXES = {".html", ".htm"}

#: 报告 HTML 的默认样式（纯排版，无外部资源；打印时自动去掉背景与阴影）
DEFAULT_CSS = """\
body { margin: 0; background: #f5f6f8; color: #1f2328;
       font-family: system-ui, -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; }
body > div { max-width: 960px; margin: 32px auto; padding: 32px 40px; background: #fff;
             border-radius: 8px; box-shadow: 0 1px 3px rgba(0, 0, 0, .08); }
h1, h2, h3 { line-height: 1.3; }
table { border-collapse: collapse; margin: 12px 0; font-size: 14px; }
th, td { border: 1px solid #d0d7de; padding: 6px 10px; text-align: left; }
th { background: #f0f3f6; }
img { max-width: 100%; height: auto; }
blockquote { margin: 12px 0; padding: 8px 12px; border-left: 3px solid #d0d7de; color: #57606a; }
pre { background: #f6f8fa; padding: 12px; overflow-x: auto; border-radius: 6px; }
@media print {
  body { background: #fff; }
  body > div { margin: 0; padding: 0; box-shadow: none; max-width: none; }
}
"""


def _metric_text(value: Any) -> str:
    """指标值转文本：整数化浮点、None 空串，其余 ``str()``。"""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class Report:
    """报表构造器：链式追加指标、分节、图表、表格与备注，最后保存为文档。"""

    def __init__(self, title: str, subtitle: str | None = None, *, css: str | None = None) -> None:
        self.title = title
        self.css = DEFAULT_CSS if css is None else css
        self.document = Document(title=title).add_heading(title, 1)
        if subtitle:
            self.document.add_paragraph(subtitle)

    # ------------------------------------------------------------------ 构建
    def add(self, node: Node) -> "Report":
        """逃生口：直接追加任意 :class:`Document` 节点。"""
        self.document.add(node)
        return self

    def add_metrics(self, metrics: Mapping[str, Any], title: str | None = None) -> "Report":
        """追加「指标 / 数值」两列表，用于放关键数字。"""
        if title:
            self.document.add_heading(title, 2)
        rows = [["指标", "数值"]] + [[str(name), _metric_text(value)] for name, value in metrics.items()]
        self.document.add_table(rows)
        return self

    def add_section(
        self,
        title: str,
        text: str | None = None,
        chart: Any = None,
        caption: str | None = None,
        level: int = 2,
    ) -> "Report":
        """追加一节：标题 + 可选正文 + 可选图表（任何带 ``savefig`` 的对象）。"""
        self.document.add_heading(title, level)
        if text:
            self.document.add_paragraph(text)
        if chart is not None:
            self.document.add_figure(chart, caption)
        return self

    def add_table(self, data: Any, title: str | None = None, level: int = 3) -> "Report":
        """追加表格（DataFrame、二维列表或 ``describe()`` 的结果均可）。"""
        if title:
            self.document.add_heading(title, level)
        self.document.add_table(data)
        return self

    def add_bullets(self, items: Iterable[str], title: str | None = None) -> "Report":
        if title:
            self.document.add_heading(title, 2)
        self.document.add_bullets([str(item) for item in items])
        return self

    def add_note(self, text: str) -> "Report":
        """脚注 / 数据口径说明，渲染为引用块。"""
        self.document.add_quote(text)
        return self

    def add_page_break(self) -> "Report":
        self.document.add_page_break()
        return self

    # ------------------------------------------------------------------ 输出
    def to_document(self) -> Document:
        return self.document

    def to_markdown(self) -> str:
        return self.document.to_markdown()

    def to_html(self) -> str:
        """返回注入报告样式的完整 HTML 页面。"""
        return render_html_page(self.document, css=self.css)

    def save(self, path: PathLike) -> Path:
        """按扩展名保存：``.html`` 注入报告样式，其余走 ``Document`` 后端。"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.suffix.lower() in _HTML_SUFFIXES:
            target.write_text(self.to_html(), encoding="utf-8")
            return target
        return save_document(self.document, target)


__all__ = ["DEFAULT_CSS", "Report"]
