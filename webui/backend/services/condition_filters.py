# -*- coding: utf-8 -*-
"""条件筛选通用模型：字段/操作符/值解析、规范化与匹配。

与前端 `components/table/filter-condition-model.ts` 保持同一语义：
文本字段支持 contains / equals / startsWith / endsWith，枚举字段固定 equals；
单条条件归一为 match=all；空值忽略、重复条件去重、最多 5 条。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .records import RECORD_TYPES

MAX_CONDITIONS = 5
MAX_VALUE_LENGTH = 500

TEXT_OPERATORS = frozenset({"contains", "equals", "startsWith", "endsWith"})


@dataclass(frozen=True)
class Condition:
    field: str
    operator: str
    value: str


@dataclass(frozen=True)
class ConditionQuery:
    match: str
    conditions: tuple[Condition, ...]


@dataclass(frozen=True)
class ConditionSpec:
    text_fields: frozenset[str]
    enum_fields: Mapping[str, frozenset[str]]


RECORD_FILTER_SPEC = ConditionSpec(
    text_fields=frozenset({"name", "content", "comment"}),
    enum_fields={
        "type": frozenset(RECORD_TYPES),
        "proxied": frozenset({"proxied", "dnsonly"}),
    },
)

ZONE_FILTER_SPEC = ConditionSpec(
    text_fields=frozenset({"name", "account", "id", "nameservers"}),
    enum_fields={
        "status": frozenset(
            {"active", "pending", "moved", "initializing", "deactivated", "deleted"}
        )
    },
)


def parse_condition_query(
    raw_conditions: Sequence[str] | None,
    match: str | None,
    spec: ConditionSpec,
) -> ConditionQuery:
    """解析重复的 `condition=field:operator:value` 与 match；非法输入抛 ValueError。"""
    match_value = (match or "all").strip().lower()
    if match_value not in {"all", "any"}:
        raise ValueError("match 仅支持 all 或 any")
    raw_items = [
        str(item).strip() for item in (raw_conditions or []) if str(item).strip()
    ]
    if len(raw_items) > MAX_CONDITIONS:
        raise ValueError(f"最多 {MAX_CONDITIONS} 条筛选条件")
    conditions: list[Condition] = []
    seen: set[tuple[str, str, str]] = set()
    for raw in raw_items:
        parts = raw.split(":", 2)
        if len(parts) != 3:
            raise ValueError(f"筛选条件格式应为 field:operator:value: {raw}")
        field = parts[0].strip()
        operator = parts[1].strip()
        value = parts[2].strip()
        if not field or field not in spec.text_fields | set(spec.enum_fields):
            raise ValueError(f"不支持的筛选字段: {field or '(空)'}")
        if field in spec.enum_fields:
            if operator != "equals":
                raise ValueError(f"筛选字段 {field} 仅支持 equals")
            allowed = spec.enum_fields[field]
            if allowed and value not in allowed:
                raise ValueError(f"筛选字段 {field} 不支持的值: {value}")
        else:
            if operator not in TEXT_OPERATORS:
                raise ValueError(f"筛选字段 {field} 不支持的操作符: {operator}")
        if not value:
            raise ValueError(f"筛选条件缺少值: {raw}")
        if len(value) > MAX_VALUE_LENGTH:
            raise ValueError(f"筛选值过长: {field}")
        key = (field, operator, value)
        if key in seen:
            continue
        seen.add(key)
        conditions.append(Condition(field=field, operator=operator, value=value))
    if len(conditions) <= 1:
        match_value = "all"
    return ConditionQuery(match=match_value, conditions=tuple(conditions))


def matches_condition(raw_value: Any, condition: Condition) -> bool:
    value = str(raw_value or "").strip().lower()
    target = condition.value.strip().lower()
    if condition.operator == "contains":
        return target in value
    if condition.operator == "equals":
        return value == target
    if condition.operator == "startsWith":
        return value.startswith(target)
    if condition.operator == "endsWith":
        return value.endswith(target)
    return False


def matches_condition_query(
    values: Mapping[str, Any], query: ConditionQuery
) -> bool:
    if not query.conditions:
        return True
    results = [
        matches_condition(values.get(condition.field, ""), condition)
        for condition in query.conditions
    ]
    return all(results) if query.match == "all" else any(results)


def record_condition_values(record: Mapping[str, Any]) -> dict[str, str]:
    return {
        "name": str(record.get("name") or ""),
        "type": str(record.get("type") or ""),
        "content": str(record.get("content") or ""),
        "proxied": "proxied" if bool(record.get("proxied", False)) else "dnsonly",
        "comment": str(record.get("comment") or ""),
    }


def zone_condition_values(
    item: Mapping[str, Any], *, account: str = ""
) -> dict[str, str]:
    nameservers = item.get("name_servers")
    if nameservers is None:
        nameservers = item.get("nameservers")
    if isinstance(nameservers, str):
        nameserver_text = nameservers
    else:
        nameserver_text = " ".join(
            str(server) for server in (nameservers or []) if str(server)
        )
    return {
        "name": str(item.get("name") or ""),
        "account": str(item.get("account") or account),
        "status": str(item.get("status") or ""),
        "id": str(item.get("id") or item.get("zone_id") or ""),
        "nameservers": nameserver_text,
    }
