"""Exporters share one small interface (see base.Exporter). Register new ones here."""

from app.exporters.base import Exporter, ExportFile, ExportNotFoundError
from app.exporters.csv_history import HistoryCsvExporter
from app.exporters.plan_package import MealPlanExporter, TrainingPlanExporter

EXPORTERS: dict[str, Exporter] = {
    e.name: e for e in (TrainingPlanExporter(), MealPlanExporter(), HistoryCsvExporter())
}

__all__ = ["EXPORTERS", "ExportFile", "ExportNotFoundError", "Exporter"]
