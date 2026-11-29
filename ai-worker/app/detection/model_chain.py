"""Fail-closed model candidate selection with explicit readiness."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Generic, TypeVar

from app.config.ai_config import ModelCandidateConfig

LoadedValue = TypeVar("LoadedValue")


class ModelReadiness(str, Enum):
    READY = "ready"
    DISABLED = "disabled"
    MISSING = "missing"
    UNVERIFIED = "unverified"


@dataclass(frozen=True, slots=True)
class ModelCandidateStatus:
    candidate: ModelCandidateConfig
    readiness: ModelReadiness
    resolved_path: Path | None
    reason: str


@dataclass(frozen=True, slots=True)
class LoadedModel(Generic[LoadedValue]):
    candidate: ModelCandidateConfig
    resolved_path: Path
    value: LoadedValue


class ModelChainLoadError(RuntimeError):
    """Raised when no enabled, verified model can be loaded."""


class ModelChain:
    """Resolve model readiness and attempt candidates in configured order."""

    def __init__(
        self,
        candidates: tuple[ModelCandidateConfig, ...],
        project_root: str | Path,
    ) -> None:
        self.candidates = candidates
        self.project_root = Path(project_root).resolve()

    def _resolve_path(self, candidate: ModelCandidateConfig) -> Path | None:
        if candidate.path is None:
            return None
        configured_path = Path(candidate.path)
        if configured_path.is_absolute():
            return configured_path.resolve()
        return (self.project_root / configured_path).resolve()

    def statuses(self) -> list[ModelCandidateStatus]:
        """Return readiness for every candidate without loading model code."""

        statuses: list[ModelCandidateStatus] = []
        for candidate in self.candidates:
            resolved_path = self._resolve_path(candidate)
            if not candidate.enabled:
                readiness = ModelReadiness.DISABLED
                reason = "disabled by configuration"
            elif resolved_path is None or not resolved_path.is_file():
                readiness = ModelReadiness.MISSING
                reason = "weight path is not configured or file is missing"
            elif not candidate.verified:
                readiness = ModelReadiness.UNVERIFIED
                reason = "weight exists but is not marked verified"
            else:
                readiness = ModelReadiness.READY
                reason = "enabled, verified and weight file exists"
            statuses.append(
                ModelCandidateStatus(
                    candidate=candidate,
                    readiness=readiness,
                    resolved_path=resolved_path,
                    reason=reason,
                )
            )
        return statuses

    def load_first_ready(
        self,
        loader: Callable[[str, Path], LoadedValue],
    ) -> LoadedModel[LoadedValue]:
        """Load the first ready candidate, falling through explicit load errors."""

        load_errors: list[str] = []
        for status in self.statuses():
            if status.readiness is not ModelReadiness.READY or status.resolved_path is None:
                continue
            try:
                value = loader(status.candidate.name, status.resolved_path)
            except Exception as error:  # adapter errors are accumulated for a useful fail-closed message
                load_errors.append(f"{status.candidate.name}: {error}")
                continue
            return LoadedModel(
                candidate=status.candidate,
                resolved_path=status.resolved_path,
                value=value,
            )

        readiness = ", ".join(
            f"{status.candidate.name}={status.readiness.value}" for status in self.statuses()
        )
        detail = "; ".join(load_errors) if load_errors else "no ready candidate"
        raise ModelChainLoadError(f"model chain failed ({readiness}): {detail}")
