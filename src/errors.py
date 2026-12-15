"""业务异常：services / repositories 抛出，UI 层负责转成页面提示。"""

from __future__ import annotations


class BookingError(Exception):
    """所有业务异常的基类。"""

    message = "操作失败，请稍后重试。"

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        self.detail = message or self.message


class ValidationError(BookingError):
    message = "填写的信息不合法。"


class NotFoundError(BookingError):
    message = "未找到对应的数据。"


class SoldOutError(BookingError):
    message = "该票档已售罄或库存不足。"


class PurchaseLimitError(BookingError):
    message = "超过单笔限购数量。"


class OrderStateError(BookingError):
    message = "当前订单状态不允许该操作。"


class IdempotencyConflictError(BookingError):
    message = "请求重复，已返回原订单。"
