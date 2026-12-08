"""Finite State Machines (FSMs) for teaching rooms and lab computers.

Implements SPEC.md Section 1 FSM requirements:
    - RoomFSM: FREE, RESERVED, OCCUPIED, CLEANING, OUT_OF_SERVICE
    - LabComputerFSM: AVAILABLE, IN_USE, MAINTENANCE, OFFLINE
Each transition validates allowed source states, updates the current state,
and appends a timestamped transition record for verification and tracing.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple


class RoomState(str, Enum):
    """Lifecycle states of a teaching room (amphitheater, classroom, or lab)."""

    FREE = "FREE"
    RESERVED = "RESERVED"
    OCCUPIED = "OCCUPIED"
    CLEANING = "CLEANING"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"


class LabComputerState(str, Enum):
    """Lifecycle states of an individual laboratory computer."""

    AVAILABLE = "AVAILABLE"
    IN_USE = "IN_USE"
    MAINTENANCE = "MAINTENANCE"
    OFFLINE = "OFFLINE"


@dataclass(frozen=True)
class FSMTransition:
    """Immutable audit entry recording a state transition."""

    time: float
    entity_id: str
    from_state: str
    to_state: str
    event: str


_ROOM_TRANSITIONS: Dict[Tuple[RoomState, str], RoomState] = {
    (RoomState.FREE, "reserve"): RoomState.RESERVED,
    (RoomState.FREE, "occupy"): RoomState.OCCUPIED,
    (RoomState.FREE, "fault"): RoomState.OUT_OF_SERVICE,
    (RoomState.FREE, "close"): RoomState.OUT_OF_SERVICE,
    (RoomState.RESERVED, "session_start"): RoomState.OCCUPIED,
    (RoomState.RESERVED, "cancel"): RoomState.FREE,
    (RoomState.RESERVED, "fault"): RoomState.OUT_OF_SERVICE,
    (RoomState.OCCUPIED, "session_end"): RoomState.CLEANING,
    (RoomState.OCCUPIED, "vacate"): RoomState.FREE,
    (RoomState.OCCUPIED, "fault"): RoomState.OUT_OF_SERVICE,
    (RoomState.CLEANING, "cleaning_done"): RoomState.FREE,
    (RoomState.CLEANING, "fault"): RoomState.OUT_OF_SERVICE,
    (RoomState.OUT_OF_SERVICE, "repair"): RoomState.FREE,
}


_COMPUTER_TRANSITIONS: Dict[Tuple[LabComputerState, str], LabComputerState] = {
    (LabComputerState.AVAILABLE, "allocate"): LabComputerState.IN_USE,
    (LabComputerState.AVAILABLE, "maintain"): LabComputerState.MAINTENANCE,
    (LabComputerState.AVAILABLE, "power_off"): LabComputerState.OFFLINE,
    (LabComputerState.IN_USE, "release"): LabComputerState.AVAILABLE,
    (LabComputerState.IN_USE, "fail"): LabComputerState.MAINTENANCE,
    (LabComputerState.IN_USE, "power_off"): LabComputerState.OFFLINE,
    (LabComputerState.MAINTENANCE, "repair"): LabComputerState.AVAILABLE,
    (LabComputerState.MAINTENANCE, "power_off"): LabComputerState.OFFLINE,
    (LabComputerState.OFFLINE, "power_on"): LabComputerState.AVAILABLE,
    (LabComputerState.OFFLINE, "maintain"): LabComputerState.MAINTENANCE,
}


class RoomFSM:
    """Finite state machine governing a single teaching room."""

    def __init__(
        self,
        room_id: str,
        initial_state: RoomState = RoomState.FREE,
        record_history: bool = True,
    ) -> None:
        self.room_id: str = room_id
        self.state: RoomState = initial_state
        self.record_history: bool = record_history
        self.history: List[FSMTransition] = []

    def can_trigger(self, event: str) -> bool:
        """Return True if the event is valid from the current state."""
        return (self.state, event) in _ROOM_TRANSITIONS

    def trigger(self, event: str, time: float) -> RoomState:
        """Execute a state transition for the given event at simulation time."""
        key = (self.state, event)
        if key not in _ROOM_TRANSITIONS:
            raise ValueError(
                f"Invalid RoomFSM transition for {self.room_id}: "
                f"state={self.state.value}, event={event!r} at t={time:.2f}"
            )
        prev = self.state
        nxt = _ROOM_TRANSITIONS[key]
        self.state = nxt
        if self.record_history:
            self.history.append(
                FSMTransition(
                    time=time,
                    entity_id=self.room_id,
                    from_state=prev.value,
                    to_state=nxt.value,
                    event=event,
                )
            )
        return nxt

    @staticmethod
    def allowed_events(state: RoomState) -> Set[str]:
        """Return all valid event names from a given RoomState."""
        return {ev for (st, ev) in _ROOM_TRANSITIONS if st == state}


class LabComputerFSM:
    """Finite state machine governing a single computer in a lab."""

    def __init__(
        self,
        computer_id: str,
        initial_state: LabComputerState = LabComputerState.AVAILABLE,
        record_history: bool = False,
    ) -> None:
        self.computer_id: str = computer_id
        self.state: LabComputerState = initial_state
        self.record_history: bool = record_history
        self.history: List[FSMTransition] = []

    def can_trigger(self, event: str) -> bool:
        """Return True if the event is valid from the current state."""
        return (self.state, event) in _COMPUTER_TRANSITIONS

    def trigger(self, event: str, time: float) -> LabComputerState:
        """Execute a state transition for the given event at simulation time."""
        key = (self.state, event)
        if key not in _COMPUTER_TRANSITIONS:
            raise ValueError(
                f"Invalid LabComputerFSM transition for {self.computer_id}: "
                f"state={self.state.value}, event={event!r} at t={time:.2f}"
            )
        prev = self.state
        nxt = _COMPUTER_TRANSITIONS[key]
        self.state = nxt
        if self.record_history:
            self.history.append(
                FSMTransition(
                    time=time,
                    entity_id=self.computer_id,
                    from_state=prev.value,
                    to_state=nxt.value,
                    event=event,
                )
            )
        return nxt

    @staticmethod
    def allowed_events(state: LabComputerState) -> Set[str]:
        """Return all valid event names from a given LabComputerState."""
        return {ev for (st, ev) in _COMPUTER_TRANSITIONS if st == state}
