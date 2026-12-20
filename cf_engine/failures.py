# -*- coding: utf-8 -*-
"""失败分类、失败清单行聚合与任务最终结论。"""

from __future__ import annotations

from collections import Counter
from typing import Any

from .constants import FAILURE_STATUSES
from .models import DNSOperationResult, infer_action_from_status


def classify_failure(error: str) -> tuple[str, bool]:
    """归类失败原因，返回 (原因说明, 是否可重跑)。

    可重跑仅指限流、服务端 5xx 与网络类临时错误；其余（4xx 语义错误、
    81058 重复记录、权限问题）重跑结果不变，必须人工处理后才能继续。
    """
    text = (error or "").lower()
    if "81058" in text or "identical record" in text:
        return "同名记录已存在（需确认是否保留多值）", False
    if "429" in text or "rate limit" in text or "限流" in text:
        return "触发 Cloudflare 限流", True
    for status in (
        "500",
        "502",
        "503",
        "504",
        "520",
        "521",
        "522",
        "523",
        "524",
        "525",
        "526",
        "527",
        "530",
    ):
        if f"http {status}" in text:
            return f"服务端临时错误 {status}", True
    if "网络请求失败" in error or "connection" in text or "timeout" in text:
        return "网络错误", True
    if "中断" in error or "取消" in error:
        return "任务中断或取消", True
    if "http 4" in text:
        return "请求被拒绝（重跑结果不变）", False
    return "需人工处理", False


def failure_row_sample(row: dict[str, Any]) -> str:
    """取失败行中最能定位问题的 account/zone/type/name 片段。"""
    parts = [str(row.get(key) or "") for key in ("account", "zone", "type", "name")]
    return "/".join(part for part in parts if part) or "-"


def failure_rows_for_results(
    account_name: str, results: list["DNSOperationResult"]
) -> list[dict[str, Any]]:
    """提取失败/取消行并补齐账号，供失败清单 CSV 使用。"""
    rows: list[dict[str, Any]] = []
    for item in results:
        if item.status not in FAILURE_STATUSES:
            continue
        if not item.account:
            item.account = account_name
        rows.append(item.to_failure_row(infer_action_from_status(item.status)))
    return rows


def group_failure_causes(
    failure_rows: list[dict[str, Any]],
) -> tuple[Counter[tuple[str, str]], dict[tuple[str, str], list[str]]]:
    """按 (action, 错误摘要) 聚合失败原因，并保留最多 3 条定位样例。

    聚合只用于 Top5 展示；完整明细见失败清单。
    """
    causes: Counter[tuple[str, str]] = Counter()
    samples: dict[tuple[str, str], list[str]] = {}
    for row in failure_rows:
        action = str(row.get("action") or "batch")
        error = str(row.get("error", ""))[:120]
        key = (action, error)
        causes[key] += 1
        bucket = samples.setdefault(key, [])
        if len(bucket) < 3:
            sample = failure_row_sample(row)
            if sample not in bucket:
                bucket.append(sample)
    return causes, samples


def verdict_cause_lines(
    causes: Counter[tuple[str, str]],
    samples: dict[tuple[str, str], list[str]] | None = None,
) -> list[str]:
    """将原因计数器转为 Top5 输出行，标注可重跑性与定位样例。"""
    if not causes:
        return []
    lines = ["主要原因 Top:"]
    for (action, error), count in causes.most_common(5):
        reason, retryable = classify_failure(error)
        hint = "可重跑" if retryable else "重跑无效"
        line = f"- [{action}] x{count}（{hint}：{reason}）: {error}"
        examples = samples.get((action, error)) if samples else None
        if examples:
            line += f"；示例 {', '.join(examples)}"
        lines.append(line)
    return lines


def build_final_verdict(
    success: int,
    failed: int,
    cancelled_accounts: int,
    failure_rows: list[dict[str, Any]],
    interrupted: bool,
) -> tuple[int, list[str]]:
    """构建任务最终结论（退出码与展示行）。

    返回 (exit_code, 输出行)。判定标准：
    - 完美执行：无失败账号、无取消账号、无失败清单行、未被中断；
    - 否则明确给出失败/取消统计、主要原因 Top5 与处理提示。
    """
    error_rows = [
        row for row in failure_rows if str(row.get("status", "")) != "cancelled"
    ]
    cancelled_rows = [
        row for row in failure_rows if str(row.get("status", "")) == "cancelled"
    ]
    lines = ["", "账号汇总:", f"- 成功: {success}", f"- 失败: {failed}"]
    if cancelled_accounts:
        lines.append(f"- 取消账号: {cancelled_accounts}")
    if failure_rows:
        lines.append(
            f"- 未完成条目: {len(failure_rows)}"
            f"（失败 {len(error_rows)}，取消 {len(cancelled_rows)}）"
        )

    causes, samples = group_failure_causes(failure_rows)
    # 只有限流、5xx、网络类错误值得重跑；4xx 与 81058 重跑结果不变。
    retryable_errors = [
        row for row in error_rows if classify_failure(str(row.get("error", "")))[1]
    ]
    deterministic_errors = [
        row for row in error_rows if not classify_failure(str(row.get("error", "")))[1]
    ]

    rerun_hint: list[str] = []
    if retryable_errors or cancelled_rows:
        rerun_hint = ["可重试失败与取消项可通过任务重跑补齐。"]
        if deterministic_errors:
            rerun_hint.append(
                f"注意：另有 {len(deterministic_errors)} 条为确定性错误，"
                "重跑仍会失败，需先人工处理（见上方主要原因）。"
            )
    elif deterministic_errors:
        rerun_hint = [
            (
                f"本次 {len(deterministic_errors)} 条失败均为确定性错误，直接重跑无效；"
                "请按上方主要原因人工修正后再执行。"
            )
        ]

    if retryable_errors or cancelled_rows:
        verdict_tail = "可重试失败与取消项可通过任务重跑补齐，失败清单可在任务详情下载。"
    else:
        verdict_tail = "全部为确定性错误，需人工处理后再执行。"

    if interrupted:
        lines.append(
            "[VERDICT] 任务被中断：未能完美执行，"
            f"成功 {success}，失败 {failed}，取消账号 {cancelled_accounts}，"
            f"未完成条目 {len(failure_rows)}。"
        )
        lines.extend(verdict_cause_lines(causes, samples))
        lines.extend(rerun_hint)
        return 130, lines

    if failed == 0 and cancelled_accounts == 0 and not failure_rows:
        lines.append(
            "[VERDICT] 完美执行："
            f"{success} 个账号全部成功，无失败、无取消、无未完成条目。"
        )
        return 0, lines

    lines.append(
        "[VERDICT] 未完美执行："
        f"成功 {success}，失败 {failed}，取消账号 {cancelled_accounts}，"
        f"未完成条目 {len(failure_rows)}"
        f"（失败 {len(error_rows)}，取消 {len(cancelled_rows)}）。"
        f"{verdict_tail}"
    )
    lines.extend(verdict_cause_lines(causes, samples))
    lines.extend(rerun_hint)
    return 1, lines
