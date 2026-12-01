"""AF-01..AF-08 反取证检测规则。"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


@dataclass
class Finding:
    event_ids: list[int]
    explanation: str
    evidence_id: int | None = None


class Rule:
    rule_id = ""
    name = ""
    severity = "warning"

    def check(self, events, now: datetime) -> list[Finding]:
        raise NotImplementedError


def _by_entity(events):
    groups = defaultdict(list)
    for e in events:
        groups[e.entity_value].append(e)
    return groups


class AF01TimestampInversion(Rule):
    rule_id, name, severity = "AF-01", "时间戳倒挂（修改早于创建）", "high"

    def check(self, events, now):
        findings = []
        for entity, group in _by_entity(events).items():
            created = [e for e in group if e.event_type == "file_created"]
            modified = [e for e in group if e.event_type == "file_modified"]
            for c in created:
                for m in modified:
                    if m.timestamp < c.timestamp:
                        findings.append(Finding(
                            [c.id, m.id],
                            f"AF-01 {entity}: 修改时间早于创建时间",
                            c.evidence_id,
                        ))
        return findings


class AF02Timestomping(Rule):
    rule_id, name, severity = "AF-02", "timestomping（创建/修改完全同秒）", "high"

    def check(self, events, now):
        findings = []
        for entity, group in _by_entity(events).items():
            created = [e for e in group if e.event_type == "file_created"]
            modified = [e for e in group if e.event_type == "file_modified"]
            for c in created:
                for m in modified:
                    if c.timestamp == m.timestamp and c.timestamp.microsecond == 0:
                        findings.append(Finding(
                            [c.id, m.id],
                            f"AF-02 {entity}: 创建与修改时间戳完全相同且秒以下为零",
                            c.evidence_id,
                        ))
        return findings


class AF03TimezoneContradiction(Rule):
    rule_id, name, severity = "AF-03", "同源时区矛盾", "medium"

    def check(self, events, now):
        by_tool = defaultdict(set)
        ids = defaultdict(list)
        for e in events:
            by_tool[e.source_tool].add(e.source_timezone)
            ids[e.source_tool].append(e.id)
        return [
            Finding(ids[tool], f"AF-03 {tool}: 混合时区 {sorted(tzs)}", None)
            for tool, tzs in by_tool.items() if len(tzs) >= 2
        ]


class AF04FutureTimestamp(Rule):
    rule_id, name, severity = "AF-04", "未来时间戳（超出时钟漂移容忍）", "medium"

    def check(self, events, now):
        limit = now + timedelta(minutes=5)
        return [
            Finding([e.id], f"AF-04 {e.entity_value}: 时间戳晚于 now+5min", e.evidence_id)
            for e in events if e.timestamp > limit
        ]


class AF05EpochZero(Rule):
    rule_id, name, severity = "AF-05", "epoch 零值时间戳", "medium"

    def check(self, events, now):
        return [
            Finding([e.id], f"AF-05 {e.entity_value}: 时间戳为 epoch 零值", e.evidence_id)
            for e in events if e.timestamp.year == 1970
        ]


class AF06LogGap(Rule):
    rule_id, name, severity = "AF-06", "同源日志跳变超过 30 天", "low"

    def check(self, events, now):
        findings = []
        by_tool = defaultdict(list)
        for e in events:
            by_tool[e.source_tool].append(e)
        for tool, group in by_tool.items():
            group.sort(key=lambda x: (x.timestamp, x.id))
            for prev, cur in zip(group, group[1:]):
                if cur.timestamp - prev.timestamp > timedelta(days=30):
                    findings.append(Finding(
                        [prev.id, cur.id],
                        f"AF-06 {tool}: 相邻事件时间跳变超过 30 天",
                        prev.evidence_id,
                    ))
        return findings


class AF07ClonedSecond(Rule):
    rule_id, name, severity = "AF-07", "同秒批量克隆时间戳", "high"

    def check(self, events, now):
        buckets = defaultdict(list)
        for e in events:
            buckets[e.timestamp.replace(microsecond=0)].append(e)
        findings = []
        for ts, group in buckets.items():
            evidences = {e.evidence_id for e in group}
            if len(group) >= 50 and len(evidences) >= 2:
                findings.append(Finding(
                    [e.id for e in group],
                    f"AF-07 {ts.isoformat()}: 同一秒 {len(group)} 条且跨 {len(evidences)} 个证据",
                    None,
                ))
        return findings


class AF08SequenceReversal(Rule):
    rule_id, name, severity = "AF-08", "序号递增但时间戳递减", "medium"

    def check(self, events, now):
        ordered = sorted(events, key=lambda e: e.id)
        reversals = []
        for prev, cur in zip(ordered, ordered[1:]):
            if cur.timestamp < prev.timestamp:
                reversals.append((prev, cur))
        if len(reversals) >= 3:
            ids = [e.id for pair in reversals for e in pair]
            return [Finding(ids, f"AF-08: 序号递增但时间戳递减 {len(reversals)} 次", None)]
        return []


RULES: list[Rule] = [
    AF01TimestampInversion(),
    AF02Timestomping(),
    AF03TimezoneContradiction(),
    AF04FutureTimestamp(),
    AF05EpochZero(),
    AF06LogGap(),
    AF07ClonedSecond(),
    AF08SequenceReversal(),
]
