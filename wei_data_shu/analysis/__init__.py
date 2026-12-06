"""Analysis domain exports (data loading, cleaning, statistics, export, visualization)."""

from importlib import import_module

from .._api import make_dir, make_getattr

__all__ = [
    "read_csv",
    "read_json",
    "read_excel",
    "read_any",
    "read_url",
    "write_csv",
    "write_json",
    "write_excel",
    "write_any",
    "DataCleaner",
    "describe",
    "correlation",
    "pivot",
    "sample",
    "t_test",
    "chi_square",
    "anova",
    "normality_test",
    "plot_line",
    "plot_bar",
    "plot_hist",
    "plot_box",
    "plot_scatter",
    "plot_pie",
    "plot_corr_heatmap",
    "figure_bytes",
    "setup_chinese_font",
    "resolve_font_path",
]

_EXPORTS = {
    "read_csv": ("wei_data_shu.analysis.io", "read_csv"),
    "read_json": ("wei_data_shu.analysis.io", "read_json"),
    "read_excel": ("wei_data_shu.analysis.io", "read_excel"),
    "read_any": ("wei_data_shu.analysis.io", "read_any"),
    "read_url": ("wei_data_shu.analysis.io", "read_url"),
    "write_csv": ("wei_data_shu.analysis.export", "write_csv"),
    "write_json": ("wei_data_shu.analysis.export", "write_json"),
    "write_excel": ("wei_data_shu.analysis.export", "write_excel"),
    "write_any": ("wei_data_shu.analysis.export", "write_any"),
    "DataCleaner": ("wei_data_shu.analysis.cleaning", "DataCleaner"),
    "describe": ("wei_data_shu.analysis.stats", "describe"),
    "correlation": ("wei_data_shu.analysis.stats", "correlation"),
    "pivot": ("wei_data_shu.analysis.stats", "pivot"),
    "sample": ("wei_data_shu.analysis.stats", "sample"),
    "t_test": ("wei_data_shu.analysis.hypothesis", "t_test"),
    "chi_square": ("wei_data_shu.analysis.hypothesis", "chi_square"),
    "anova": ("wei_data_shu.analysis.hypothesis", "anova"),
    "normality_test": ("wei_data_shu.analysis.hypothesis", "normality_test"),
    "plot_line": ("wei_data_shu.analysis.charts", "plot_line"),
    "plot_bar": ("wei_data_shu.analysis.charts", "plot_bar"),
    "plot_hist": ("wei_data_shu.analysis.charts", "plot_hist"),
    "plot_box": ("wei_data_shu.analysis.charts", "plot_box"),
    "plot_scatter": ("wei_data_shu.analysis.charts", "plot_scatter"),
    "plot_pie": ("wei_data_shu.analysis.charts", "plot_pie"),
    "plot_corr_heatmap": ("wei_data_shu.analysis.charts", "plot_corr_heatmap"),
    "figure_bytes": ("wei_data_shu.analysis.charts", "figure_bytes"),
    "setup_chinese_font": ("wei_data_shu.analysis.charts", "setup_chinese_font"),
    "resolve_font_path": ("wei_data_shu.analysis.charts", "resolve_font_path"),
}

__getattr__ = make_getattr(__name__, _EXPORTS)
__dir__ = make_dir(__name__, _EXPORTS, extra=["__all__"])
