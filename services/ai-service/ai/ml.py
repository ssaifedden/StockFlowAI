"""Machine-learning demand model: one gradient-boosting model trained on every product of a company.

Why "global"? A single product has about 90 days of sales, which is too little to train a model on its
own. Products share patterns (a recent rise, a weekly rhythm, intermittent buying), so one model learns
from all of them at once. Each product's numbers are divided by its own scale (mean daily demand), so a
product selling 2 units a day and one selling 200 can train the same model.

Each training sample is a product on a given day (the "origin"):
  - features: what was known that day (recent averages, variability, share of days without sales,
    days since the last sale, trend) and which week ahead is being predicted (1 to 4);
  - target: mean daily demand during that week, divided by the product's scale.

The prediction for each week is multiplied back by the scale and spread over the days with the
product's weekday profile, like the smoothing model. The model takes part in the same backtest as the
three statistical models (fitted without the last 28 days, scored with WAPE on weekly totals) and is
only chosen for a product when it is more accurate there.

Measured result (``manage.py evaluate_forecasting``, mean weekly WAPE): on the demo company it is the best
model (103.6 % vs 107.5 % for the moving average). On 5 generated companies with 90 days of history the
statistical models are slightly better (35.7 % vs 32.3 % for Croston-SBA); with 180 days it is the best
(38.9 % vs 39.1 %).
Short series with little shared structure favour simple models; the app therefore lets each product keep
the model that is best on its own backtest.
"""
import hashlib
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from statistics import mean, pstdev

from .forecasting import HOLDOUT_DAYS, weekday_profile

NAME = "gradient_boosting"
WEEKS_AHEAD = 4
MIN_ORIGIN = 28  # days of history needed before a day can be used as an origin
MIN_PRODUCTS = 3  # fewer products than this: not enough to learn shared patterns
MIN_SAMPLES = 150
FEATURES = (
    "mean_7d", "mean_14d", "mean_28d", "std_28d", "zero_share_28d",
    "days_since_sale", "trend_7_vs_28", "week_ahead",
)
MODEL_PARAMS = dict(  # small and regularised: a few thousand rows at most
    loss="absolute_error",  # WAPE is an absolute-error measure
    n_estimators=150, learning_rate=0.05, max_depth=3, subsample=0.8, min_samples_leaf=10, random_state=0,
)


SCALE_DAYS = 28  # compared with 56 days in the evaluation: 28 follows level changes better


def _scale(history, t):
    """Typical daily demand known at day t: mean of the last 28 days (0 if nothing sold)."""
    window = history[max(0, t - SCALE_DAYS):t]
    return mean(window) if window else 0.0


def features(history, t, week_ahead):
    """Feature row at origin t (days 0..t-1 are known), divided by the product's scale; None if no scale."""
    scale = _scale(history, t)
    if scale <= 0:
        return None, 0.0
    last = history[:t]
    m7, m14, m28 = mean(last[-7:]), mean(last[-14:]), mean(last[-28:])
    recent28 = last[-28:]
    since = next((i for i, q in enumerate(reversed(last)) if q > 0), len(last))
    row = [
        m7 / scale,
        m14 / scale,
        m28 / scale,
        pstdev(recent28) / scale,
        sum(1 for q in recent28 if q <= 0) / len(recent28),
        min(since, 56) / 56,
        (m7 / m28) if m28 > 0 else 1.0,
        float(week_ahead),
    ]
    return row, scale


def training_rows(series, cutoff):
    """Samples whose target weeks end on or before ``cutoff`` (no peeking into the holdout)."""
    X, y = [], []
    for history in series:
        for week in range(1, WEEKS_AHEAD + 1):
            for t in range(MIN_ORIGIN, cutoff - 7 * week + 1):
                row, scale = features(history, t, week)
                if row is None:
                    continue
                target_days = history[t + 7 * (week - 1):t + 7 * week]
                X.append(row)
                y.append(mean(target_days) / scale)
    return X, y


@dataclass
class TrainedModel:
    estimator: object
    samples: int
    products: int
    importance: dict = field(default_factory=dict)

    def predict(self, history, horizon, start_weekday):
        """Daily forecast for ``horizon`` days after ``history``."""
        t = len(history)
        profile = weekday_profile(history, start_weekday)
        daily = []
        for week in range(1, (horizon + 6) // 7 + 1):
            row, scale = features(history, t, min(week, WEEKS_AHEAD))
            level = 0.0 if row is None else max(0.0, float(self.estimator.predict([row])[0]) * scale)
            for day in range(7 * (week - 1), min(7 * week, horizon)):
                daily.append(level * profile[(start_weekday + t + day) % 7])
        return daily


def train(series, cutoff):
    """Fit on all products up to ``cutoff`` days; None when there is not enough data to learn from."""
    from sklearn.ensemble import GradientBoostingRegressor

    usable = [h for h in series if len(h) >= cutoff and sum(h[:cutoff]) > 0]
    if len(usable) < MIN_PRODUCTS:
        return None
    X, y = training_rows([h[:cutoff] for h in usable], cutoff)
    if len(X) < MIN_SAMPLES:
        return None
    estimator = GradientBoostingRegressor(**MODEL_PARAMS).fit(X, y)
    importance = {name: round(float(value), 4) for name, value in zip(FEATURES, estimator.feature_importances_)}
    return TrainedModel(estimator, samples=len(X), products=len(usable), importance=importance)


@dataclass
class CompanyModels:
    """The model used to score the backtest (trained without the holdout) and the one used to forecast."""
    backtest: TrainedModel | None
    final: TrainedModel | None

    @property
    def available(self):
        return self.backtest is not None and self.final is not None


_cache = OrderedDict()
_lock = threading.Lock()
CACHE_SIZE = 16


def company_models(series_by_product, days):
    """Train (or reuse) both models for one company's series. Cached on the exact data, so a page
    that asks for the plan and then a product's forecast trains once."""
    series = [list(map(float, series_by_product[pid])) for pid in sorted(series_by_product)]
    key = hashlib.sha256(repr((days, series)).encode()).hexdigest()
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    models = CompanyModels(
        backtest=train(series, days - HOLDOUT_DAYS) if days - HOLDOUT_DAYS >= MIN_ORIGIN + 7 else None,
        final=train(series, days),
    )
    with _lock:
        _cache[key] = models
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return models
