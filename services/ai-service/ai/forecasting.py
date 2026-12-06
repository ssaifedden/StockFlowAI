"""Daily demand forecasting with small, explainable models.

Three candidates (28-day moving average, weekly exponential smoothing with a
weekday profile, Croston-SBA for intermittent demand) are fitted on the history without its last ``HOLDOUT_DAYS``
days, scored on those days with WAPE (sum of absolute errors / sum of actual
demand; unlike MAPE it works when some periods have no sales) on weekly totals,
the granularity at which purchases are planned (daily WAPE breaks ties), and the
best one is refitted on the full history. Pure Python: the numbers can be checked by hand.
"""
from dataclasses import dataclass, field
from math import sqrt
from statistics import pstdev

HOLDOUT_DAYS = 28  # four weekly buckets
MIN_HISTORY_FOR_BACKTEST = 56  # 4 weeks of training + the holdout
BAND_Z = 1.2816  # 80 % two-sided band under a normal error assumption


def moving_average(history, horizon, start_weekday, window=28):
    """Baseline: mean daily demand over the last four weeks."""
    recent = history[-window:]
    level = sum(recent) / len(recent) if recent else 0.0
    return [level] * horizon


def weekday_profile(history, start_weekday, shrink=0.5):
    """Relative demand per weekday (1.0 = average day), shrunk towards 1 so sparse data does not overfit."""
    totals, counts = [0.0] * 7, [0] * 7
    for offset, quantity in enumerate(history):
        day = (start_weekday + offset) % 7
        totals[day] += quantity
        counts[day] += 1
    overall = sum(history) / len(history) if history else 0.0
    if overall <= 0:
        return [1.0] * 7
    raw = [(totals[d] / counts[d]) / overall if counts[d] else 1.0 for d in range(7)]
    blended = [shrink * value + (1 - shrink) for value in raw]
    scale = sum(blended) / 7
    return [value / scale for value in blended]


def seasonal_ses(history, horizon, start_weekday, alpha=0.3):
    """Exponential smoothing of weekly demand, spread over the days with the weekday profile.

    Smoothing whole weeks keeps the level unbiased for products that sell on a few days only;
    the profile (mean 1.0) only decides which days of the week get the demand.
    """
    if not history:
        return [0.0] * horizon
    profile = weekday_profile(history, start_weekday)
    end = len(history)
    weeks = [sum(history[start:start + 7]) for start in range(end % 7, end, 7)]  # aligned on the last day
    if weeks:
        level = weeks[0]
        for total in weeks[1:]:
            level = alpha * total + (1 - alpha) * level
        level /= 7
    else:
        level = sum(history) / end
    return [max(0.0, level * profile[(start_weekday + end + h) % 7]) for h in range(horizon)]


def croston_sba(history, horizon, start_weekday, alpha=0.1):
    """Croston's method with the Syntetos–Boylan correction, for products that sell on few days."""
    sales_days = [(offset, q) for offset, q in enumerate(history) if q > 0]
    if not sales_days:
        return [0.0] * horizon
    first_offset, size = sales_days[0]
    interval = float(first_offset + 1)
    previous = first_offset
    for offset, quantity in sales_days[1:]:
        size = alpha * quantity + (1 - alpha) * size
        interval = alpha * (offset - previous) + (1 - alpha) * interval
        previous = offset
    rate = (1 - alpha / 2) * size / interval
    return [rate] * horizon


MODELS = {
    "moving_average": moving_average,
    "seasonal_ses": seasonal_ses,
    "croston_sba": croston_sba,
}
BASELINE = "moving_average"


def weekly(values):
    return [sum(values[start:start + 7]) for start in range(0, len(values), 7)]


def wape(actual, predicted):
    total = sum(actual)
    if total <= 0:
        return None
    return sum(abs(a - p) for a, p in zip(actual, predicted)) / total


@dataclass
class Forecast:
    model: str
    daily: list
    lower: list
    upper: list
    scores: dict = field(default_factory=dict)  # model name -> weekly WAPE on the holdout (None if not measurable)
    holdout_days: int = 0

    @property
    def mean_daily(self) -> float:
        return sum(self.daily) / len(self.daily) if self.daily else 0.0

    @property
    def wape(self):
        return self.scores.get(self.model)


ML_MODEL = "gradient_boosting"  # see ml.py; trained on all products of the company at once


def forecast(history, horizon, start_weekday, ml=None):
    """Pick the model with the lowest holdout WAPE (baseline on ties or without enough data).

    ``ml`` is an ``ml.CompanyModels``: when available, the gradient-boosting model competes with the
    statistical ones on exactly the same holdout and metric.
    """
    history = [max(0.0, float(q)) for q in history]
    candidates = dict(MODELS)
    if ml is not None and ml.available:
        candidates[ML_MODEL] = None  # predicted by the trained models below
    scores = {name: None for name in list(MODELS) + [ML_MODEL]}
    selected = BASELINE
    residual_sd = pstdev(history) if len(history) > 1 else 0.0
    holdout = 0

    if len(history) >= MIN_HISTORY_FOR_BACKTEST:
        holdout = HOLDOUT_DAYS
        train, actual = history[:-holdout], history[-holdout:]
        residuals, daily_scores = {}, {}
        for name, model in candidates.items():
            predicted = (
                ml.backtest.predict(train, holdout, start_weekday) if name == ML_MODEL
                else model(train, holdout, start_weekday)
            )
            scores[name] = wape(weekly(actual), weekly(predicted))
            daily_scores[name] = wape(actual, predicted)
            residuals[name] = [a - p for a, p in zip(actual, predicted)]
        measured = {name: score for name, score in scores.items() if score is not None}
        if measured:
            selected = min(
                measured,
                key=lambda name: (round(measured[name], 6), daily_scores[name], name != BASELINE),
            )
        residual_sd = pstdev(residuals[selected]) if holdout > 1 else residual_sd

    daily = (
        ml.final.predict(history, horizon, start_weekday) if selected == ML_MODEL
        else MODELS[selected](history, horizon, start_weekday)
    )
    spread = BAND_Z * residual_sd
    return Forecast(
        model=selected,
        daily=daily,
        lower=[max(0.0, value - spread) for value in daily],
        upper=[value + spread for value in daily],
        scores=scores,
        holdout_days=holdout,
    )


def demand_sd(history, window=56):
    recent = [float(q) for q in history[-window:]]
    return pstdev(recent) if len(recent) > 1 else 0.0


def safety_stock(daily_sd, lead_time_days, z=1.645):
    """z · σ(daily demand) · √(lead time); z = 1.645 for a 95 % cycle service level."""
    return z * daily_sd * sqrt(max(0.0, lead_time_days))
