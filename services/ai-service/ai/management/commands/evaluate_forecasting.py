"""Compare the four forecasting models on the same backtest, for the report and the defence.

    python manage.py evaluate_forecasting                # every company with demand in the database
    python manage.py evaluate_forecasting --synthetic    # generated company with known patterns

For each product with enough history, every model is fitted without the last 28 days and scored with
WAPE on weekly totals (the metric used to choose the model in the app). Lower is better.
"""
import random
from statistics import mean, median

from django.core.management.base import BaseCommand

from ai.forecasting import MIN_HISTORY_FOR_BACKTEST, ML_MODEL, MODELS, forecast
from ai.ml import company_models
from ai.models import DemandEvent


def synthetic_company(products=25, days=90, seed=11):
    """Weekday rhythm, noise, intermittent products, and a demand rise or fall in the last weeks for some."""
    rng = random.Random(seed)
    series = {}
    for pid in range(1, products + 1):
        level = rng.uniform(0.5, 25)
        rhythm = [rng.uniform(0.6, 1.4) for _ in range(7)]
        change = rng.choice((1.0, 1.0, 1.6, 0.6))
        start = days - rng.randint(21, 42)
        intermittent = rng.random() < 0.25
        values = []
        for day in range(days):
            expected = level * rhythm[day % 7] * (change if day >= start else 1.0)
            if intermittent:
                values.append(float(round(expected * 5)) if rng.random() < 0.2 else 0.0)
            else:
                values.append(float(max(0, round(expected * rng.uniform(0.6, 1.4)))))
        series[pid] = values
    return series


class Command(BaseCommand):
    help = "Backtest the four forecasting models on the same holdout and print their accuracy."

    def add_arguments(self, parser):
        parser.add_argument("--synthetic", action="store_true")
        parser.add_argument("--company", type=int)
        parser.add_argument("--days", type=int, default=90, help="history length of generated companies")
        parser.add_argument("--seeds", type=int, default=1, help="number of generated companies to average over")

    def handle(self, *args, synthetic=False, company=None, days=90, seeds=1, **options):
        if synthetic:
            if seeds == 1:
                self.report(f"Generated company (25 products, {days} days)", synthetic_company(days=days), days)
            else:  # one model per generated company, as in the app, then pooled scores
                self.report_many(f"{seeds} generated companies (25 products each, {days} days)",
                                 [synthetic_company(days=days, seed=s) for s in range(11, 11 + seeds)], days)
            return
        from ai.views import _demand_history

        companies = [company] if company else sorted(set(DemandEvent.objects.values_list("company_id", flat=True)))
        for company_id in companies:
            start, days, series = _demand_history(company_id)
            self.report(f"Company {company_id} ({len(series)} products with demand, {days} days)", dict(series), days)

    def report_many(self, title, companies, days):
        names = list(MODELS) + [ML_MODEL]
        scores = {name: [] for name in names}
        wins = {name: 0 for name in names}
        for series in companies:
            models = company_models(series, days)
            for history in series.values():
                if len(history) < MIN_HISTORY_FOR_BACKTEST or sum(history) <= 0:
                    continue
                fc = forecast(history, 28, 0, ml=models)
                if fc.scores.get(fc.model) is None:
                    continue
                wins[fc.model] += 1
                for name in names:
                    if fc.scores.get(name) is not None:
                        scores[name].append(fc.scores[name])
        self.stdout.write(f"\n{title}: {sum(wins.values())} products backtested on the last 28 days")
        self.write_table(names, scores, wins)

    def write_table(self, names, scores, wins):
        self.stdout.write(f"{'model':<20}{'mean WAPE':>11}{'median':>9}{'chosen for':>12}")
        for name in names:
            values = scores[name]
            if values:
                self.stdout.write(f"{name:<20}{mean(values):>10.1%}{median(values):>9.1%}{wins[name]:>12}")
            else:
                self.stdout.write(f"{name:<20}{'n/a':>11}{'n/a':>9}{wins[name]:>12}")

    def report(self, title, series, days):
        models = company_models(series, days)
        names = list(MODELS) + [ML_MODEL]
        scores = {name: [] for name in names}
        wins = {name: 0 for name in names}
        evaluated = 0
        for history in series.values():
            if len(history) < MIN_HISTORY_FOR_BACKTEST or sum(history) <= 0:
                continue
            fc = forecast(history, 28, 0, ml=models)
            if fc.scores.get(fc.model) is None:
                continue
            evaluated += 1
            wins[fc.model] += 1
            for name in names:
                if fc.scores.get(name) is not None:
                    scores[name].append(fc.scores[name])

        self.stdout.write(f"\n{title}: {evaluated} products backtested on the last 28 days")
        if models.available:
            final = models.final
            self.stdout.write(f"Gradient boosting trained on {final.products} products, {final.samples} samples")
        else:
            self.stdout.write("Gradient boosting: not enough data to train")
        self.write_table(names, scores, wins)
        if models.available:
            top = sorted(models.final.importance.items(), key=lambda item: -item[1])[:4]
            self.stdout.write("Most used features: " + ", ".join(f"{name} {value:.0%}" for name, value in top))
