"""Prometheus metrics. Job figures come from the database, so they cover every worker."""

from __future__ import annotations

from prometheus_client import Counter, Histogram
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import func, select

from backend.app.database import transaction
from backend.app.models import AdaptabilityReport, ComplianceReport, Export, Job, Revision

REQUESTS = Counter("aiea_requests_total", "API requests", ["method", "route", "status"])
LATENCY = Histogram("aiea_request_seconds", "API response time", ["route"])


class DatabaseCollector(Collector):
    def collect(self):
        with transaction() as db:
            jobs = db.execute(select(Job.workflow, Job.status, func.count()).group_by(Job.workflow, Job.status)).all()
            gates = db.execute(select(AdaptabilityReport.status, func.count()).group_by(AdaptabilityReport.status)).all()
            models = db.execute(select(ComplianceReport.status, func.count()).group_by(ComplianceReport.status)).all()
            exports = db.execute(select(Export.status, func.count()).group_by(Export.status)).all()
            revisions = db.execute(select(Revision.status, func.count()).group_by(Revision.status)).all()
        out = GaugeMetricFamily("aiea_jobs", "Jobs by workflow and status", labels=["workflow", "status"])
        for workflow, status, n in jobs:
            out.add_metric([workflow, status], n)
        yield out
        for name, text, rows in (
            ("aiea_concept_checks", "Adaptability checks by outcome", gates),
            ("aiea_model_validations", "Model validations by result", models),
            ("aiea_exports", "Exports by status", exports),
            ("aiea_revisions", "Revisions by status", revisions),
        ):
            family = GaugeMetricFamily(name, text, labels=["status"])
            for status, n in rows:
                family.add_metric([status], n)
            yield family
