"""Timing helpers."""

from __future__ import annotations

import functools
import inspect
import logging
import time
from typing import Any, Callable, TypeVar, cast

F = TypeVar("F", bound=Callable[..., Any])

logger = logging.getLogger(__name__)


def _record_elapsed(wrapper: Any, target: Callable[..., Any], start: float, log_level: int) -> None:
    elapsed = time.perf_counter() - start
    setattr(wrapper, "last_elapsed", elapsed)
    logger.log(log_level, "Total time running %s: %.2f seconds", target.__name__, elapsed)


def fn_timer(func: F | None = None, *, log_level: int = logging.INFO) -> F:
    """装饰器：记录函数耗时，并保持被装饰函数的返回值不变。

    耗时写入 ``logging``（默认 ``INFO``），同时挂在包装函数的 ``last_elapsed`` 属性上，
    需要时可直接读取，不必再解包返回值：

    .. code-block:: python

        @fn_timer
        def build_report():
            return "done"

        result = build_report()          # 仍是 "done"
        build_report.last_elapsed        # 0.50（秒）

    同步与 ``async def`` 函数都支持；也可写成 ``@fn_timer(log_level=logging.DEBUG)``。
    """

    def decorate(target: F) -> F:
        if inspect.iscoroutinefunction(target):

            @functools.wraps(target)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                start = time.perf_counter()
                try:
                    return await target(*args, **kwargs)
                finally:
                    _record_elapsed(async_wrapper, target, start, log_level)

            return cast(F, async_wrapper)

        @functools.wraps(target)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                return target(*args, **kwargs)
            finally:
                _record_elapsed(sync_wrapper, target, start, log_level)

        return cast(F, sync_wrapper)

    if func is None:
        return cast(F, decorate)
    return decorate(func)


__all__ = ["fn_timer"]
