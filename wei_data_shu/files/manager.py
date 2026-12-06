"""File management implementation.

所有操作通过 ``logging`` 汇报结果，不向 stdout 打印；删除等破坏性操作失败时
只记录警告并向调用方返回 ``False``，不抛出（保持历史行为）。
"""

from __future__ import annotations

import logging
import re
import shutil
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def _created_at(path: Path) -> float:
    """返回路径的「创建时间」最佳估计（时间戳，单位秒）。

    - macOS / BSD：``st_birthtime`` 就是创建时间；
    - Windows：``st_ctime`` 即创建时间；
    - Linux：POSIX 没有可靠的创建时间，``st_ctime`` 是 inode 变更时间，
      这里退回 ``st_mtime``（最后写入时间），比误用 ctime 更接近用户预期。
    """
    stat = path.stat()
    birth = getattr(stat, "st_birthtime", None)
    if birth is not None:
        return float(birth)
    if sys.platform.startswith("win"):
        return float(stat.st_ctime)
    return float(stat.st_mtime)


class FileManagement:
    def add_prefix(self, filename: str, file_type: str) -> str:
        pattern = r"[\u4e00-\u9fa5]+"
        matches = re.findall(pattern, filename)
        name = matches[0] if matches else Path(filename).stem
        return f"{name}.{file_type}"

    def copy_files(
        self,
        src_dir: str | Path,
        dest_dir: str | Path,
        target_files: list[str],
        rename: bool = False,
        file_type: str = "xls",
    ) -> None:
        src_path = Path(src_dir)
        dest_path = Path(dest_dir)
        dest_path.mkdir(parents=True, exist_ok=True)
        for target_file in target_files:
            source_path = src_path / target_file
            destination_file = self.add_prefix(target_file, file_type) if rename else target_file
            destination_path = dest_path / destination_file
            if source_path.exists():
                shutil.copy2(str(source_path), str(destination_path))
                logger.info("已复制 %s -> %s", source_path, destination_path)
            else:
                logger.warning("源文件 %s 不存在于 %s", target_file, src_path)

    def find_latest_folder(self, base_dir: str | Path) -> Path | None:
        base = Path(base_dir)
        if not base.exists():
            return None
        folders = [item for item in base.iterdir() if item.is_dir()]
        if not folders:
            return None
        return max(folders, key=_created_at)

    def copy_file_simple(self, source_path: str | Path, destination_path: str | Path) -> None:
        src = Path(source_path)
        dst = Path(destination_path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))

    def create_new_folder(self, folder_name: str | Path) -> None:
        Path(folder_name).mkdir(parents=True, exist_ok=True)
        logger.info("文件夹 '%s' 创建成功", folder_name)

    def delete_folder_or_file(self, path: str | Path) -> bool:
        """删除文件或文件夹；成功返回 ``True``，路径不存在或失败返回 ``False``。"""
        target = Path(path)
        try:
            if target.is_file():
                target.unlink()
                logger.info("文件 '%s' 已删除", path)
                return True
            if target.is_dir():
                shutil.rmtree(str(target))
                logger.info("文件夹 '%s' 及其内容已删除", path)
                return True
            logger.warning("路径 '%s' 不存在", path)
            return False
        except OSError as exc:
            logger.warning("删除 '%s' 时出错: %s", path, exc)
            return False


__all__ = ["FileManagement"]
