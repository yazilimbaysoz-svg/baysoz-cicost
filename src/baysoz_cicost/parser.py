"""Safe workflow discovery and normalization.

Untrusted YAML is parsed with a hardened ``SafeLoader`` subclass that rejects
duplicate mapping keys, limits aliases and enforces a per-file size ceiling.

Baysöz Labs <baysozlabs@proton.me>
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import itertools
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .config import Config
from .errors import ParseError
from .heuristics import estimate_step_seconds
from .model import Job, MatrixInstance, Step, Trigger, Workflow

MAX_WORKFLOW_BYTES = 2_000_000
MAX_YAML_DECORATIONS = 5000
MATRIX_HARD_CAP = 4096
_WORKFLOW_SUFFIXES = (".yml", ".yaml")


class GithubActionsLoader(yaml.SafeLoader):
    """SafeLoader tuned for GitHub Actions YAML 1.2-style booleans."""

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
        if not isinstance(node, yaml.MappingNode):
            raise ParseError("workflow mapping node is malformed")
        mapping: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in mapping:
                line = key_node.start_mark.line + 1
                raise ParseError(f"duplicate mapping key {key!r} at line {line}")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


GithubActionsLoader.yaml_implicit_resolvers = {
    key: [
        (tag, regexp)
        for tag, regexp in resolvers
        if tag != "tag:yaml.org,2002:bool" or key in "tTfF"
    ]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


@dataclass(frozen=True, slots=True)
class MatrixExpansion:
    combinations: tuple[dict[str, str], ...]
    opaque: bool
    note: str | None
    size: int


def _stringify(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, (int, float, str)):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return str(value)


def _short(text: str, limit: int = 80) -> str:
    cleaned = "".join(
        character
        for character in text
        if character in "\n\t" or character.isprintable()
    )
    compact = " ".join(cleaned.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."


def _string_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, (str, int, float, bool)):
        return (_stringify(value),)
    if isinstance(value, list):
        return tuple(_stringify(item) for item in value)
    return ()


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "off", "")
    if isinstance(value, (int, float)):
        return value != 0
    return False


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _axis_values(value: Any) -> list[str] | None:
    if isinstance(value, list):
        if not value:
            return []
        values: list[str] = []
        for item in value:
            if isinstance(item, (dict, list)):
                return None
            if isinstance(item, str) and "${{" in item:
                return None
            values.append(_stringify(item))
        return values
    if isinstance(value, (dict, list)):
        return None
    if isinstance(value, str) and "${{" in value:
        return None
    return [_stringify(value)]


def _apply_include(
    combinations: list[dict[str, str]],
    raw_include: Any,
    axis_keys: set[str],
) -> list[dict[str, str]] | None:
    if raw_include is None:
        return combinations
    if not isinstance(raw_include, list) or not all(
        isinstance(item, dict) for item in raw_include
    ):
        return None
    if not axis_keys:
        return [
            {str(key): _stringify(value) for key, value in entry.items()}
            for entry in raw_include
        ] or [{}]
    for entry in raw_include:
        include = {str(key): _stringify(value) for key, value in entry.items()}
        matched = [
            combo
            for combo in combinations
            if all(
                combo.get(key) == value
                for key, value in include.items()
                if key in axis_keys
            )
        ]
        if matched:
            for combo in matched:
                combo.update(include)
        else:
            combinations.append(dict(include))
    return combinations


def _apply_exclude(
    combinations: list[dict[str, str]],
    raw_exclude: Any,
) -> list[dict[str, str]] | None:
    if raw_exclude is None:
        return combinations
    if not isinstance(raw_exclude, list) or not all(
        isinstance(item, dict) for item in raw_exclude
    ):
        return None
    for entry in raw_exclude:
        exclude = {str(key): _stringify(value) for key, value in entry.items()}
        combinations = [
            combo
            for combo in combinations
            if not all(combo.get(key) == value for key, value in exclude.items())
        ]
    return combinations


def expand_matrix(raw: Any, hard_cap: int = MATRIX_HARD_CAP) -> MatrixExpansion:
    """Expand a static strategy.matrix block conservatively."""

    if raw is None:
        return MatrixExpansion(({},), False, None, 1)
    if not isinstance(raw, dict):
        return MatrixExpansion(({},), True, "matrix is not a mapping", 1)

    axes: dict[str, list[str]] = {}
    for key, value in raw.items():
        if key in ("include", "exclude"):
            continue
        if not isinstance(key, str):
            return MatrixExpansion(({},), True, "matrix axis name is not a string", 1)
        values = _axis_values(value)
        if values is None:
            return MatrixExpansion(
                ({},), True, f"matrix axis {key!r} is dynamic or non-scalar", 1
            )
        if not values:
            return MatrixExpansion((), False, f"matrix axis {key!r} is empty", 0)
        axes[key] = values

    size = math.prod(len(values) for values in axes.values())
    if size > hard_cap:
        return MatrixExpansion(
            ({},),
            True,
            f"matrix expands to {size} combinations (safety cap {hard_cap})",
            size,
        )

    combinations = [
        dict(zip(axes.keys(), combo, strict=True))
        for combo in itertools.product(*axes.values())
    ]
    if not combinations:
        combinations = [{}]

    included = _apply_include(combinations, raw.get("include"), set(axes))
    if included is None:
        return MatrixExpansion(
            tuple(combinations), True, "matrix.include is not a list of mappings", len(
                combinations
            )
        )
    excluded = _apply_exclude(included, raw.get("exclude"))
    if excluded is None:
        return MatrixExpansion(
            tuple(included), True, "matrix.exclude is not a list of mappings", len(
                included
            )
        )
    if not excluded:
        return MatrixExpansion((), False, "matrix resolved to zero combinations", 0)
    return MatrixExpansion(tuple(excluded), False, None, len(excluded))


def _resolve_runner(raw: Any, combination: dict[str, str]) -> str:
    if isinstance(raw, list):
        parts = [_resolve_runner(item, combination) for item in raw]
        return ",".join(part for part in parts if part) or "unknown"
    if isinstance(raw, str):
        text = raw
        for key, value in combination.items():
            text = text.replace(f"${{{{ matrix.{key} }}}}", value)
            text = text.replace(f"${{{{matrix.{key}}}}}", value)
            text = text.replace(f'${{{{ matrix["{key}"] }}}}', value)
            text = text.replace(f"${{{{ matrix['{key}'] }}}}", value)
        return text.strip() or "unknown"
    if raw is None:
        return "unknown"
    return _stringify(raw)


def _parse_trigger(event: str, raw: Any) -> Trigger:
    if event == "schedule":
        entries = raw if isinstance(raw, list) else [raw]
        crons: list[str] = []
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("cron"), str):
                crons.append(entry["cron"])
        return Trigger(event="schedule", cron=tuple(crons))
    if not isinstance(raw, dict):
        return Trigger(event=event)
    return Trigger(
        event=event,
        branches=_string_tuple(raw.get("branches")),
        branches_ignore=_string_tuple(raw.get("branches-ignore")),
        paths=_string_tuple(raw.get("paths")),
        paths_ignore=_string_tuple(raw.get("paths-ignore")),
        types=_string_tuple(raw.get("types")),
    )


def _parse_triggers(raw: Any) -> tuple[Trigger, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        return (_parse_trigger(raw, None),)
    if isinstance(raw, list):
        return tuple(
            _parse_trigger(str(item), None)
            for item in raw
            if isinstance(item, (str, int, float, bool))
        )
    if isinstance(raw, dict):
        return tuple(
            _parse_trigger(str(event), config)
            for event, config in raw.items()
        )
    return ()


def _normalize_steps(raw: Any, config: Config) -> tuple[Step, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ParseError("job steps must be a list")
    steps: list[Step] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ParseError(f"step {index} must be a mapping")
        uses = item.get("uses") if isinstance(item.get("uses"), str) else None
        run = item.get("run") if isinstance(item.get("run"), str) else None
        raw_name = item.get("name")
        if isinstance(raw_name, str) and raw_name.strip():
            name = _short(raw_name)
        elif uses:
            name = _short(uses)
        elif run:
            name = _short(run)
        else:
            name = f"step {index + 1}"
        with_raw = item.get("with") if isinstance(item.get("with"), dict) else {}
        with_pairs = tuple(
            (str(key), _stringify(value)) for key, value in with_raw.items()
        )
        raw_if = item.get("if")
        if raw_if is None or isinstance(raw_if, str):
            if_ = raw_if
        else:
            if_ = _stringify(raw_if)
        steps.append(
            Step(
                index=index,
                name=name,
                uses=uses,
                run=run,
                with_=with_pairs,
                if_=if_,
                continue_on_error=_truthy(item.get("continue-on-error", False)),
                timeout_minutes=_number(item.get("timeout-minutes")),
                duration_seconds=estimate_step_seconds(uses, run, config),
            )
        )
    return tuple(steps)


def _normalize_job(
    job_id: str,
    raw: Any,
    config: Config,
) -> Job:
    if not isinstance(raw, dict):
        raise ParseError(f"job {job_id!r} must be a mapping")
    strategy = raw.get("strategy") if isinstance(raw.get("strategy"), dict) else {}
    expansion = expand_matrix(strategy.get("matrix"))
    steps = _normalize_steps(raw.get("steps"), config)
    setup = config.budget.job_setup_seconds
    step_seconds = sum(step.duration_seconds for step in steps)
    instances: list[MatrixInstance] = []
    for combination in expansion.combinations:
        label = _resolve_runner(raw.get("runs-on"), combination)
        rate = config.resolve_runner(label)
        wall_seconds = setup + step_seconds
        raw_minutes = math.ceil(wall_seconds / 60.0) if wall_seconds > 0 else 0.0
        instances.append(
            MatrixInstance(
                axes=tuple(combination.items()),
                runner_label=label,
                runner_class=rate.runner_class,
                wall_seconds=round(wall_seconds, 6),
                raw_minutes=float(raw_minutes),
                billed_minutes=round(raw_minutes * rate.multiplier, 6),
                cost_usd=round(raw_minutes * rate.usd_per_minute, 6),
            )
        )
    needs_raw = raw.get("needs")
    if isinstance(needs_raw, str):
        needs = (needs_raw,)
    elif isinstance(needs_raw, list):
        needs = tuple(_stringify(item) for item in needs_raw)
    else:
        needs = ()
    raw_if = raw.get("if")
    if_ = raw_if if isinstance(raw_if, str) else (
        _stringify(raw_if) if raw_if is not None else None
    )
    max_parallel = raw.get("max-parallel")
    return Job(
        id=job_id,
        name=_short(raw.get("name")) if isinstance(raw.get("name"), str) else job_id,
        runs_on_raw=raw.get("runs-on"),
        needs=needs,
        if_=if_,
        timeout_minutes=_number(raw.get("timeout-minutes")),
        fail_fast=(
            _truthy(strategy.get("fail-fast"))
            if "fail-fast" in strategy
            else True
        ),
        max_parallel=int(max_parallel) if isinstance(max_parallel, int) else None,
        matrix_size=expansion.size,
        matrix_opaque=expansion.opaque,
        matrix_note=expansion.note,
        steps=steps,
        instances=tuple(instances),
        raw=raw,
    )


def normalize_workflow(data: Any, display_path: str, config: Config) -> Workflow:
    """Convert parsed YAML into the normalized workflow model."""

    if not isinstance(data, dict):
        raise ParseError("workflow root must be a mapping")
    if "jobs" not in data:
        raise ParseError("workflow has no jobs block")
    jobs_raw = data.get("jobs")
    if not isinstance(jobs_raw, dict):
        raise ParseError("workflow jobs must be a mapping")
    jobs: dict[str, Job] = {}
    for job_id, raw_job in jobs_raw.items():
        if not isinstance(job_id, str):
            raise ParseError("job identifiers must be strings")
        jobs[job_id] = _normalize_job(job_id, raw_job, config)
    concurrency_raw = data.get("concurrency")
    if isinstance(concurrency_raw, str):
        concurrency: dict[str, Any] | None = {"group": concurrency_raw}
    elif isinstance(concurrency_raw, dict):
        concurrency = dict(concurrency_raw)
    else:
        concurrency = None
    env_raw = data.get("env")
    env = dict(env_raw) if isinstance(env_raw, dict) else {}
    raw_name = data.get("name")
    name = _short(raw_name) if isinstance(raw_name, str) and raw_name.strip() else (
        Path(display_path).stem
    )
    return Workflow(
        path=display_path,
        name=name,
        triggers=_parse_triggers(data.get("on")),
        concurrency=concurrency,
        permissions=data.get("permissions"),
        env=env,
        jobs=jobs,
        raw=data,
    )


def load_workflow_file(path: Path, display_path: str, config: Config) -> Workflow:
    """Read, harden and normalize a single workflow file."""

    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise ParseError(f"cannot read {display_path}: {exc}") from exc
    if len(raw_bytes) > MAX_WORKFLOW_BYTES:
        raise ParseError(
            f"{display_path} exceeds the {MAX_WORKFLOW_BYTES}-byte safety limit"
        )
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(f"{display_path} is not valid UTF-8") from exc
    if text.count("*") + text.count("&") > MAX_YAML_DECORATIONS:
        raise ParseError(f"{display_path} contains too many YAML anchors or aliases")
    loader = GithubActionsLoader(text)
    try:
        data = loader.get_single_data()
    except ParseError:
        raise
    except yaml.YAMLError as exc:
        raise ParseError(f"{display_path} is not valid YAML: {exc}") from exc
    except RecursionError as exc:
        raise ParseError(f"{display_path} YAML nesting is too deep") from exc
    finally:
        loader.dispose()
    if data is None:
        raise ParseError(f"{display_path} is empty")
    return normalize_workflow(data, display_path, config)


def discover_workflow_files(path: Path) -> tuple[list[Path], Path]:
    """Resolve workflow files and the base directory for display paths."""

    try:
        resolved = path.resolve()
    except OSError as exc:
        raise ParseError(f"cannot resolve path {path}: {exc}") from exc
    if resolved.is_file():
        return [resolved], resolved.parent
    if not resolved.is_dir():
        raise ParseError(f"path does not exist or is not a file/directory: {path}")
    workflows_dir = resolved / ".github" / "workflows"
    base = workflows_dir if workflows_dir.is_dir() else resolved
    files: list[Path] = []
    for suffix in _WORKFLOW_SUFFIXES:
        for candidate in sorted(base.glob(f"*{suffix}")):
            if not candidate.is_file():
                continue
            try:
                target = candidate.resolve()
            except OSError:
                continue
            if not target.is_relative_to(base.resolve()):
                continue
            files.append(target)
    return files, base
