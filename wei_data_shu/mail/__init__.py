"""Mail domain exports."""

from importlib import import_module

from .._api import make_dir, make_getattr

__all__ = [
    "DailyEmailReport",
    "MailError",
    "read_recipient_records",
    "read_recipients",
    "render_template",
]

_EXPORTS = {
    "DailyEmailReport": ("wei_data_shu.mail.report", "DailyEmailReport"),
    "MailError": ("wei_data_shu.mail.report", "MailError"),
    "render_template": ("wei_data_shu.mail.report", "render_template"),
    "read_recipient_records": ("wei_data_shu.mail.recipients", "read_recipient_records"),
    "read_recipients": ("wei_data_shu.mail.recipients", "read_recipients"),
}

__getattr__ = make_getattr(__name__, _EXPORTS)
__dir__ = make_dir(__name__, _EXPORTS, extra=["__all__"])
