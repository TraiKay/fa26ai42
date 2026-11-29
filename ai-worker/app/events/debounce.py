"""Timestamp-driven condition debounce candidate derived from the old engine."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ConditionState:
    """State for one track/rule condition."""

    first_seen_at: float
    last_seen_at: float
    confirmed: bool = False


class DebounceManager:
    """Confirm conditions that remain present for a configured duration."""

    def __init__(self, minimum_seconds: float) -> None:
        if minimum_seconds < 0:
            raise ValueError("minimum_seconds cannot be negative")
        self.minimum_seconds = minimum_seconds
        self._states: dict[tuple[str, str], ConditionState] = {}

    def observe(self, track_id: str, rule_key: str, observed_at: float) -> bool:
        """Record presence and return whether the condition is confirmed."""

        key = (track_id, rule_key)
        state = self._states.get(key)
        if state is None:
            state = ConditionState(first_seen_at=observed_at, last_seen_at=observed_at)
            self._states[key] = state
        elif observed_at < state.last_seen_at:
            raise ValueError("observed_at must be monotonic for a condition")
        else:
            state.last_seen_at = observed_at
        state.confirmed = state.confirmed or observed_at - state.first_seen_at >= self.minimum_seconds
        return state.confirmed

    def clear(self, track_id: str, rule_key: str) -> None:
        """Forget one condition when the caller's grace logic decides it ended."""

        self._states.pop((track_id, rule_key), None)

    def is_confirmed(self, track_id: str, rule_key: str) -> bool:
        """Return current confirmation state without mutating it."""

        state = self._states.get((track_id, rule_key))
        return bool(state and state.confirmed)

    def retain_tracks(self, active_track_ids: set[str]) -> None:
        """Drop state owned by tracks that are no longer active."""

        self._states = {
            key: state for key, state in self._states.items() if key[0] in active_track_ids
        }

    def reset(self) -> None:
        """Clear all candidate conditions."""

        self._states.clear()
