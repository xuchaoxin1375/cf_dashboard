# -*- coding: utf-8 -*-
"""任务领域包：模型、上下文、管理器、执行器与契约。"""

from __future__ import annotations

from .contracts import JobSubmit, validate_job_params
from .manager import JobManager
from .models import (
    MAX_LOGS,
    MAX_RESULTS,
    Job,
    anomalies_csv_text,
    failures_csv_text,
)
from .runner import run_operation_job

__all__ = [
    "Job",
    "JobManager",
    "JobSubmit",
    "MAX_LOGS",
    "MAX_RESULTS",
    "anomalies_csv_text",
    "failures_csv_text",
    "run_operation_job",
    "validate_job_params",
]
