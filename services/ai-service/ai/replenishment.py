"""Replenishment proposal for one product: reorder point, order-up-to level and risk.

    safety stock   SS  = 1.645 · σ(daily demand) · √L          (95 % service level)
    reorder point  ROP = max(d · L + SS, minimum stock)
    order-up-to    S   = max(d · (L + R) + SS, minimum stock + d · R)
    position           = on hand + on order
    suggestion         = ceil(S − position) when position ≤ ROP, else 0

d = forecast daily demand, L = supplier lead time (days), R = review period (days).
The person approving the proposal sees each of these numbers.
"""
from dataclasses import dataclass, field
from math import ceil

from .forecasting import safety_stock

RISK_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "NO_DEMAND": 3}


@dataclass
class Plan:
    safety_stock: float
    reorder_point: float
    order_up_to: float
    suggested_quantity: int
    days_of_stock: float | None
    risk: str
    reasons: list = field(default_factory=list)


def plan(*, on_hand, on_order, minimum_stock, daily_demand, daily_sd, lead_time_days, review_days, lead_time_assumed):
    position = on_hand + on_order
    reasons = []
    if daily_demand <= 0:
        rop = minimum_stock
        target = minimum_stock
        ss = 0.0
    else:
        ss = safety_stock(daily_sd, lead_time_days)
        rop = max(daily_demand * lead_time_days + ss, minimum_stock)
        target = max(daily_demand * (lead_time_days + review_days) + ss, minimum_stock + daily_demand * review_days)

    suggested = ceil(round(target - position, 6)) if position <= rop and target > position else 0
    days = on_hand / daily_demand if daily_demand > 0 else None

    if daily_demand > 0 and position < daily_demand * lead_time_days:
        risk = "HIGH"
        reasons.append("STOCKOUT_BEFORE_DELIVERY")
    elif position <= rop and (daily_demand > 0 or on_hand < minimum_stock):
        risk = "MEDIUM"
    elif daily_demand <= 0:
        risk = "NO_DEMAND"
        reasons.append("NO_RECENT_DEMAND")
    else:
        risk = "LOW"

    if daily_demand > 0 and position <= rop:
        reasons.append("BELOW_REORDER_POINT")
    if on_hand < minimum_stock:
        reasons.append("BELOW_MINIMUM")
    if lead_time_assumed and suggested > 0:
        reasons.append("LEAD_TIME_ASSUMED")

    return Plan(
        safety_stock=ss,
        reorder_point=rop,
        order_up_to=target,
        suggested_quantity=max(0, suggested),
        days_of_stock=days,
        risk=risk,
        reasons=reasons,
    )


def sort_key(item):
    days = item["days_of_stock"]
    return (RISK_ORDER[item["risk"]], days if days is not None else float("inf"), item["product_name"])
