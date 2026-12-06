"""Core workbook manager."""

from __future__ import annotations

import io
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Union

from ._deps import require_excel_deps
from ._helpers import _apply_styles, _auto_range, create_workbook

if TYPE_CHECKING:
    import pandas as pd
    from openpyxl import Workbook
    from openpyxl.worksheet.worksheet import Worksheet


_MACRO_ENABLED_SUFFIXES = {".xlsm", ".xltm"}


def load_workbook(*args: Any, **kwargs: Any) -> Any:
    """延迟导入 openpyxl 的 ``load_workbook``。

    保留模块级名字是为了让测试可以替换 ``wei_data_shu.excel.manager.load_workbook``，
    同时避免 ``import wei_data_shu.excel`` 时就把 openpyxl 载入内存。
    """
    from openpyxl import load_workbook as _load_workbook

    return _load_workbook(*args, **kwargs)


class ExcelManager:
    #: ``print_setup(paper_size=...)`` 支持的纸张（名称 -> Worksheet 常量名）
    _PAPER_SIZES = {
        "A3": "PAPERSIZE_A3",
        "A4": "PAPERSIZE_A4",
        "A5": "PAPERSIZE_A5",
        "LEGAL": "PAPERSIZE_LEGAL",
        "LETTER": "PAPERSIZE_LETTER",
    }
    #: 页面边距字段
    _MARGIN_NAMES = {"left", "right", "top", "bottom", "header", "footer"}

    def __init__(self, file_path: Union[str, Path, None], default_sheet: str = "sheet1"):
        if file_path is None:
            raise ValueError("file_path 不能为 None")
        self.file_path = Path(file_path)
        self._keep_vba = self.file_path.suffix.lower() in _MACRO_ENABLED_SUFFIXES
        self._workbook: Optional[Workbook] = None
        if not self.file_path.parent.exists():
            raise FileNotFoundError(f"目录不存在: {self.file_path.parent}")
        require_excel_deps("openpyxl")
        try:
            if not self.file_path.exists():
                create_workbook(str(self.file_path), default_sheet)
            self._workbook = load_workbook(str(self.file_path), keep_vba=self._keep_vba)
        except Exception as exc:
            raise IOError(f"加载工作簿失败: {exc}") from exc

    def __enter__(self) -> "ExcelManager":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is None:
            self.save()
        self.close()

    @property
    def workbook(self) -> Workbook:
        if self._workbook is None:
            raise RuntimeError("工作簿已关闭")
        return self._workbook

    @property
    def sheet_names(self) -> List[str]:
        return self.workbook.sheetnames

    @property
    def macro_enabled(self) -> bool:
        """Whether VBA content is preserved when this workbook is saved."""

        return self._keep_vba

    def _resolve_sheet_name(self, sheet_name: str) -> Optional[str]:
        """把名字解析为工作簿中真实的工作表名。

        工作表名在 Excel 中不区分大小写（``sheet1`` 与 ``Sheet1`` 指同一张表），
        因此先精确匹配，再退回大小写不敏感匹配；都不匹配时返回 ``None``。
        """
        if sheet_name in self.workbook.sheetnames:
            return sheet_name
        folded = sheet_name.casefold()
        for existing in self.workbook.sheetnames:
            if existing.casefold() == folded:
                return existing
        return None

    def _ensure_sheet(self, sheet_name: str) -> Worksheet:
        resolved = self._resolve_sheet_name(sheet_name)
        if resolved is not None:
            return self.workbook[resolved]
        # 直接用 create_sheet 的返回值：openpyxl 在名称需要规整时会自行改名
        # （例如与现有表仅大小写不同），若之后按名字索引就会 KeyError。
        return self.workbook.create_sheet(title=sheet_name)

    def create_sheet(self, sheet_name: str, index: Optional[int] = None) -> Worksheet:
        existing = self._resolve_sheet_name(sheet_name)
        if existing is not None:
            if existing == sheet_name:
                raise ValueError(f"工作表 '{sheet_name}' 已存在")
            raise ValueError(f"工作表 '{existing}' 已存在（工作表名不区分大小写，'{sheet_name}' 与它冲突）")
        return self.workbook.create_sheet(title=sheet_name, index=index)

    def delete_sheet(self, sheet_name: str) -> None:
        resolved = self._resolve_sheet_name(sheet_name)
        if resolved is None:
            raise ValueError(f"工作表 '{sheet_name}' 不存在")
        if len(self.workbook.sheetnames) == 1:
            raise ValueError("不能删除唯一的工作表")
        self.workbook.remove(self.workbook[resolved])

    def write_sheet(
        self,
        sheet_name: str,
        data: Sequence[Sequence],
        start_row: int = 1,
        start_col: int = 1,
        end_row: Optional[int] = None,
        end_col: Optional[int] = None,
        apply_styles: bool = True,
        header_row: bool = True,
    ) -> None:
        if len(data) == 0:
            raise ValueError("数据不能为空")
        if end_row is None:
            end_row = start_row + len(data) - 1
        if end_col is None:
            max_cols = max(len(row) for row in data) if len(data) else 0
            end_col = start_col + max_cols - 1

        worksheet = self._ensure_sheet(sheet_name)
        for i, row_data in enumerate(data):
            row_idx = start_row + i
            for j, value in enumerate(row_data):
                worksheet.cell(row=row_idx, column=start_col + j, value=value)

        if apply_styles:
            _apply_styles(worksheet, start_row, start_col, end_row, end_col, header_row)

    def read_sheet(
        self,
        sheet_name: str,
        start_row: int = 1,
        start_col: int = 1,
        end_row: Optional[int] = None,
        end_col: Optional[int] = None,
    ) -> List[List[Any]]:
        resolved = self._resolve_sheet_name(sheet_name)
        if resolved is None:
            raise ValueError(f"工作表 '{sheet_name}' 不存在")
        worksheet = self.workbook[resolved]
        if end_row is None:
            end_row = worksheet.max_row
        if end_col is None:
            end_col = worksheet.max_column

        data = []
        for row in range(start_row, end_row + 1):
            row_data = []
            for col in range(start_col, end_col + 1):
                row_data.append(worksheet.cell(row=row, column=col).value)
            data.append(row_data)
        return data

    def fast_write(
        self,
        sheet_name: str,
        data: Sequence[Sequence],
        start_row: int = 1,
        start_col: int = 1,
        use_explicit_range: bool = False,
        end_row: int = 0,
        end_col: int = 0,
        header_row: bool = True,
    ) -> None:
        actual_end_row, actual_end_col = _auto_range(
            start_row, start_col, data, 1 if use_explicit_range else 0, end_row, end_col
        )
        self.write_sheet(
            sheet_name,
            data,
            start_row,
            start_col,
            actual_end_row,
            actual_end_col,
            apply_styles=True,
            header_row=header_row,
        )

    def write_dataframe(
        self,
        sheet_name: str,
        df: pd.DataFrame,
        start_row: int = 1,
        start_col: int = 1,
        include_header: bool = True,
        index: bool = False,
    ) -> None:
        data = []
        if include_header:
            headers = list(df.columns)
            if index:
                headers = [df.index.name or ""] + headers
            data.append(headers)
        for idx, row in df.iterrows():
            row_data = list(row)
            if index:
                row_data = [idx] + row_data
            data.append(row_data)
        self.write_sheet(sheet_name, data, start_row, start_col, apply_styles=True, header_row=include_header)

    def read_dataframe(self, sheet_name: str, start_row: int = 1, header_row: int = 1) -> pd.DataFrame:
        """把工作表的 ``header_row`` 行作为表头读成 DataFrame。

        ``start_row`` 是读取起点，``header_row`` 是表头所在的绝对行号；表头之前的
        行会作为数据保留，便于处理带标题行的报表。
        """
        import pandas as pd

        data = self.read_sheet(sheet_name, start_row=start_row)
        if len(data) == 0:
            return pd.DataFrame()
        offset = header_row - start_row
        if offset < 0 or offset >= len(data):
            raise ValueError(f"header_row={header_row} 不在读取范围 [{start_row}, {start_row + len(data) - 1}] 内")
        headers = [str(h) for h in data[offset]]
        rows = data[:offset] + data[offset + 1 :]
        return pd.DataFrame(rows, columns=headers)

    def get_sheet_info(self, sheet_name: str) -> Dict[str, Any]:
        resolved = self._resolve_sheet_name(sheet_name)
        if resolved is None:
            raise ValueError(f"工作表 '{sheet_name}' 不存在")
        worksheet = self.workbook[resolved]
        return {
            "name": resolved,
            "max_row": worksheet.max_row,
            "max_column": worksheet.max_column,
            "dimensions": worksheet.dimensions,
            "index": self.workbook.sheetnames.index(resolved),
        }

    def copy_sheet(self, source_name: str, target_name: str) -> Worksheet:
        source_resolved = self._resolve_sheet_name(source_name)
        if source_resolved is None:
            raise ValueError(f"源工作表 '{source_name}' 不存在")
        if self._resolve_sheet_name(target_name) is not None:
            raise ValueError(f"目标工作表 '{target_name}' 已存在")
        copied = self.workbook.copy_worksheet(self.workbook[source_resolved])
        copied.title = target_name
        return copied

    def _sheet(self, sheet_name: str) -> Worksheet:
        resolved = self._resolve_sheet_name(sheet_name)
        if resolved is None:
            raise ValueError(f"工作表 '{sheet_name}' 不存在")
        return self.workbook[resolved]

    def add_image(
        self,
        sheet_name: str,
        image: Union[str, Path, bytes],
        anchor: str = "A1",
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> None:
        """把本地图片或图片字节插入工作表（需要 Pillow，随 openpyxl 图片支持一起安装）。

        ``image`` 传路径时按文件读取，传 ``bytes`` 时从内存插入（例如
        ``figure_bytes(fig)`` 的结果）。``anchor`` 是左上角单元格，``width`` / ``height``
        以像素为单位，省略时保持原尺寸。
        """
        from openpyxl.drawing.image import Image as XLImage

        worksheet = self._sheet(sheet_name)
        picture = XLImage(str(image) if isinstance(image, (str, Path)) else io.BytesIO(image))
        if width is not None:
            picture.width = width
        if height is not None:
            picture.height = height
        worksheet.add_image(picture, anchor)

    def add_chart(
        self,
        sheet_name: str,
        chart_type: str = "bar",
        data_range: str = "",
        *,
        titles_from_data: bool = True,
        title: Optional[str] = None,
        anchor: str = "E2",
        categories_range: Optional[str] = None,
    ) -> None:
        """插入原生 Excel 图表（可编辑、跟随数据），类型支持 ``bar`` / ``line`` / ``pie``。

        ``data_range`` 与 ``categories_range`` 使用工作表内的 A1 区域表示，例如
        ``"B2:B10"``；``titles_from_data=True`` 时首行/首列作为系列名。
        """
        from openpyxl.chart import BarChart, LineChart, PieChart, Reference
        from openpyxl.utils.cell import range_boundaries

        worksheet = self._sheet(sheet_name)
        charts = {"bar": BarChart, "line": LineChart, "pie": PieChart}
        if chart_type not in charts:
            raise ValueError(f"不支持的图表类型: {chart_type!r}, 可选: {tuple(charts)}")
        if not data_range:
            raise ValueError("data_range 不能为空，例如 'B2:B10'")

        chart = charts[chart_type]()
        chart.add_data(
            Reference(worksheet, *range_boundaries(data_range)),
            titles_from_data=titles_from_data,
        )
        if categories_range:
            chart.set_categories(Reference(worksheet, *range_boundaries(categories_range)))
        if title:
            chart.title = title
        worksheet.add_chart(chart, anchor)

    # ------------------------------------------------------------ 报表排版
    def freeze_panes(self, sheet_name: str, rows: int = 1, cols: int = 0) -> None:
        """冻结前 ``rows`` 行与前 ``cols`` 列；``rows=0, cols=0`` 表示取消冻结。"""
        if rows < 0 or cols < 0:
            raise ValueError("rows / cols 不能为负数")
        from openpyxl.utils import get_column_letter

        worksheet = self._sheet(sheet_name)
        worksheet.freeze_panes = f"{get_column_letter(cols + 1)}{rows + 1}"

    def auto_filter(self, sheet_name: str, cell_range: Optional[str] = None) -> None:
        """开启自动筛选；``cell_range`` 省略时覆盖当前数据范围（例如 ``"A1:C100"``）。"""
        worksheet = self._sheet(sheet_name)
        worksheet.auto_filter.ref = cell_range or worksheet.dimensions

    def remove_auto_filter(self, sheet_name: str) -> None:
        """关闭自动筛选。"""
        self._sheet(sheet_name).auto_filter.ref = None

    def conditional_formatting(
        self,
        sheet_name: str,
        cell_range: str,
        kind: str = "color_scale",
        *,
        value: Any = None,
        fill: str = "FFC7CE",
        font_color: str = "9C0006",
        data_bar_color: str = "638EC6",
        rank: int = 10,
    ) -> None:
        """给区域加条件格式。

        支持的 ``kind``：

        - ``color_scale``：三色阶（红-黄-绿）
        - ``data_bar``：数据条
        - ``greater_than`` / ``less_than`` / ``equal``：与 ``value`` 比较，命中单元格染 ``fill``／``font_color``
        - ``duplicate``：重复值
        - ``top`` / ``bottom``：前 / 后 ``rank`` 名
        """
        from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule, Rule
        from openpyxl.styles import Font, PatternFill

        worksheet = self._sheet(sheet_name)
        if not cell_range:
            raise ValueError("cell_range 不能为空，例如 'C2:C100'")

        if kind == "color_scale":
            rule = ColorScaleRule(
                start_type="min",
                start_color="F8696B",
                mid_type="percentile",
                mid_value=50,
                mid_color="FFEB84",
                end_type="max",
                end_color="63BE7B",
            )
        elif kind == "data_bar":
            rule = DataBarRule(start_type="min", end_type="max", color=data_bar_color)
        elif kind in {"greater_than", "less_than", "equal"}:
            if value is None:
                raise ValueError(f"{kind} 需要同时指定 value")
            operator = {"greater_than": "greaterThan", "less_than": "lessThan", "equal": "equal"}[kind]
            rule = CellIsRule(
                operator=operator,
                formula=[str(value)],
                fill=PatternFill(start_color=fill, end_color=fill, fill_type="solid"),
                font=Font(color=font_color),
            )
        elif kind == "duplicate":
            rule = Rule(type="duplicateValues")
        elif kind in {"top", "bottom"}:
            if rank <= 0:
                raise ValueError("rank 必须大于 0")
            rule = Rule(type="top10" if kind == "top" else "bottom10", rank=rank)
        else:
            raise ValueError(f"不支持的条件格式: {kind!r}")

        worksheet.conditional_formatting.add(cell_range, rule)

    def print_setup(
        self,
        sheet_name: str,
        *,
        orientation: str = "landscape",
        paper_size: str = "A4",
        fit_width: int = 1,
        fit_height: int = 0,
        repeat_rows: Optional[str] = None,
        margins: Optional[Dict[str, float]] = None,
    ) -> None:
        """设置打印：纸张、横 / 纵向、按页宽缩放、重复标题行与页边距。

        ``repeat_rows`` 用 Excel 的写法，例如 ``"1:1"``（每页重复第 1 行）；
        ``margins`` 可传 ``{"left": 0.5, "right": 0.5, ...}``（单位英寸）。
        """
        from openpyxl.worksheet.properties import PageSetupProperties

        worksheet = self._sheet(sheet_name)
        if orientation not in {"portrait", "landscape"}:
            raise ValueError(f"不支持的纸张方向: {orientation!r}, 可选: ('portrait', 'landscape')")
        attribute = self._PAPER_SIZES.get(paper_size.upper())
        if attribute is None:
            raise ValueError(f"不支持的纸张: {paper_size!r}, 可选: {tuple(self._PAPER_SIZES)}")

        worksheet.page_setup.orientation = orientation
        worksheet.page_setup.paperSize = getattr(worksheet, attribute)
        worksheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        worksheet.page_setup.fitToWidth = fit_width
        worksheet.page_setup.fitToHeight = fit_height
        if repeat_rows:
            worksheet.print_title_rows = repeat_rows
        for name, margin in (margins or {}).items():
            if name not in self._MARGIN_NAMES:
                raise ValueError(f"不支持的页边距字段: {name!r}, 可选: {tuple(sorted(self._MARGIN_NAMES))}")
            setattr(worksheet.page_margins, name, margin)

    def save(self, file_path: Optional[Union[str, Path]] = None) -> None:
        save_path = file_path or self.file_path
        save_path = Path(save_path)
        if self._keep_vba and save_path.suffix.lower() not in _MACRO_ENABLED_SUFFIXES:
            raise ValueError("含 VBA 的工作簿必须保存为 .xlsm 或 .xltm，避免宏被移除")
        try:
            save_path.parent.mkdir(parents=True, exist_ok=True)
            self.workbook.save(save_path)
        except Exception as exc:
            raise IOError(f"保存工作簿失败: {exc}") from exc

    def close(self) -> None:
        if self._workbook:
            try:
                self._workbook.close()
            except Exception:
                pass
            finally:
                self._workbook = None

    @classmethod
    def create(
        cls,
        file_path: Union[str, Path],
        default_sheet: str = "sheet1",
        overwrite: bool = False,
    ) -> "ExcelManager":
        path = Path(file_path)
        if path.exists() and not overwrite:
            raise FileExistsError(f"文件已存在: {path}")
        if path.exists():
            path.unlink()
        return cls(file_path, default_sheet)

    @classmethod
    def quick(cls, file_path: Union[str, Path], default_sheet: str = "sheet1") -> "ExcelManager":
        return cls(file_path, default_sheet)


eExcel = ExcelManager

__all__ = ["ExcelManager", "eExcel"]
