import random

from django.test import SimpleTestCase

from ai import ml
from ai.forecasting import HOLDOUT_DAYS, ML_MODEL, forecast, wape, weekly


def company(products=12, days=90, seed=3):
    """Synthetic company: weekday rhythm, noise, and a demand step-up in the last 5 weeks for half the products."""
    rng = random.Random(seed)
    series = {}
    for pid in range(1, products + 1):
        level = rng.uniform(2, 20)
        weekday = [1.3, 1.2, 1.1, 1.0, 1.2, 0.6, 0.6]
        jump = 1.8 if pid % 2 else 1.0
        series[pid] = [
            max(0.0, round(level * weekday[d % 7] * (jump if d >= days - 35 else 1.0) * rng.uniform(0.7, 1.3)))
            for d in range(days)
        ]
    return series


class FakeModel:
    def __init__(self, values):
        self.values = values

    def predict(self, history, horizon, start_weekday):
        return list(self.values[:horizon])


class GlobalModelTests(SimpleTestCase):
    """Gradient boosting trained on all products of a company (ai/ml.py)."""

    def setUp(self):
        ml._cache.clear()

    def test_training_never_sees_the_holdout(self):
        history = [1.0] * 62 + [1000.0] * 28
        _, y = ml.training_rows([history], cutoff=62)
        self.assertTrue(y)
        self.assertLess(max(y), 2)  # targets only from days before the cutoff

    def test_features_are_scale_free(self):
        small = [float((d % 7) + 1) for d in range(60)]
        large = [q * 100 for q in small]
        self.assertEqual(ml.features(small, 60, 1)[0], ml.features(large, 60, 1)[0])
        self.assertEqual(ml.features([0.0] * 60, 60, 1), (None, 0.0))

    def test_trained_model_forecasts_sensibly(self):
        series = company()
        models = ml.company_models(series, 90)
        self.assertTrue(models.available)
        self.assertEqual(models.final.products, 12)
        self.assertAlmostEqual(sum(models.final.importance.values()), 1.0, places=3)
        history = series[1]
        daily = models.final.predict(history, 28, 0)
        self.assertEqual(len(daily), 28)
        self.assertTrue(all(value >= 0 for value in daily))
        # Backtest accuracy on the holdout is reasonable for regular demand.
        scores = [
            wape(weekly(h[-HOLDOUT_DAYS:]), weekly(models.backtest.predict(h[:-HOLDOUT_DAYS], HOLDOUT_DAYS, 0)))
            for h in series.values()
        ]
        self.assertLess(sum(scores) / len(scores), 0.3)

    def test_follows_a_recent_rise(self):
        """After a step up, the forecast is above the old level (it reads the last weeks, not only the average)."""
        series = company(products=16)
        models = ml.company_models(series, 90)
        rising = series[1]  # odd ids rise by 80 % over the last 35 days
        old_level = sum(rising[:55]) / 55
        self.assertGreater(sum(models.final.predict(rising, 28, 0)) / 28, old_level * 1.2)

    def test_too_few_products_means_no_model(self):
        models = ml.company_models({1: [3.0] * 90, 2: [4.0] * 90}, 90)
        self.assertFalse(models.available)
        fc = forecast([3.0] * 90, 28, 0, ml=models)
        self.assertIsNone(fc.scores[ML_MODEL])
        self.assertNotEqual(fc.model, ML_MODEL)

    def test_same_data_trains_once(self):
        series = company()
        self.assertIs(ml.company_models(series, 90), ml.company_models(dict(series), 90))


class SelectionTests(SimpleTestCase):
    """The ML model only wins a product when it is more accurate on the same holdout."""

    def models(self, backtest_values):
        return ml.CompanyModels(backtest=FakeModel(backtest_values), final=FakeModel([7.0] * 90))

    def test_ml_selected_when_most_accurate(self):
        history = [float(5 + (d % 7)) for d in range(90)]
        fc = forecast(history, 28, 0, ml=self.models(history[-28:]))  # perfect on the holdout
        self.assertEqual(fc.model, ML_MODEL)
        self.assertEqual(fc.scores[ML_MODEL], 0)
        self.assertEqual(fc.daily, [7.0] * 28)  # the final model forecasts

    def test_ml_not_selected_when_worse(self):
        history = [float(5 + (d % 7)) for d in range(90)]
        fc = forecast(history, 28, 0, ml=self.models([0.0] * 28))
        self.assertNotEqual(fc.model, ML_MODEL)
        self.assertEqual(fc.scores[ML_MODEL], 1.0)
