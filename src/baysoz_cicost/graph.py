"""Job dependency graph, cycle detection and critical-path estimation.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass

from .model import Job


@dataclass(frozen=True, slots=True)
class GraphReport:
    order: tuple[str, ...]
    cycles: tuple[str, ...]
    unknown_needs: tuple[tuple[str, str], ...]
    critical_path_seconds: float
    parallelism: float


def analyze_graph(jobs: dict[str, Job]) -> GraphReport:
    """Return a deterministic DAG report for a workflow's jobs."""

    known = set(jobs)
    unknown: list[tuple[str, str]] = []
    indegree = {job_id: 0 for job_id in jobs}
    adjacency: dict[str, list[str]] = {job_id: [] for job_id in jobs}
    for job_id, job in jobs.items():
        for need in job.needs:
            if need in known:
                adjacency[need].append(job_id)
                indegree[job_id] += 1
            else:
                unknown.append((job_id, need))

    ready = [job_id for job_id, degree in indegree.items() if degree == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        current = heapq.heappop(ready)
        order.append(current)
        for successor in sorted(adjacency[current]):
            indegree[successor] -= 1
            if indegree[successor] == 0:
                heapq.heappush(ready, successor)

    cycles = tuple(sorted(known - set(order)))
    finish: dict[str, float] = {}
    for job_id in order:
        job = jobs[job_id]
        earliest = 0.0
        for need in job.needs:
            if need in finish:
                earliest = max(earliest, finish[need])
        finish[job_id] = earliest + job.wall_seconds

    critical = round(max(finish.values(), default=0.0), 6)
    raw_minutes = sum(job.raw_minutes for job in jobs.values())
    parallelism = round(raw_minutes / (critical / 60.0), 4) if critical > 0 else 0.0
    return GraphReport(
        order=tuple(order),
        cycles=cycles,
        unknown_needs=tuple(sorted(unknown)),
        critical_path_seconds=critical,
        parallelism=parallelism,
    )
