"""SimPy process-interaction discrete-event simulator for the faculty campus.

Implements SPEC.md Sections 1 and 2 using the custom Park-Miller LCG (sim.rng.LCG):
    - Operating hours: 07:30 to 18:00 (t = 0.0 to 630.0 minutes)
    - Piecewise-constant NHPP entrance arrivals lambda(t)
    - 1200 student campus capacity (arrivals when full are blocked/rejected)
    - 80 teachers with truncated normal sojourn N(5h, 1.5h), min 1h
    - 6 scheduled 1h30 sessions (08:00-09:30 ... 16:20-17:50)
    - 12 student groups (G01..G12) deterministically assigned across
      4 amphitheaters (200 seats), 12 classrooms (40 seats), and 3 labs (30 PCs)
    - 30-minute Discrete-Time Markov Chain P over {C, L, B, F, O}
    - SimPy resources: cafeteria (c=3), printer (c=1, K=10), labs (3x30),
      library (80 seats), classrooms, amphitheaters
    - RoomFSM and LabComputerFSM tracking
    - Classroom CO2 ODE updated per minute from live room occupancy
    - Flow conservation invariant: accepted_arrivals == departures + present
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import simpy

from sim.fsm import LabComputerFSM, LabComputerState, RoomFSM, RoomState
from sim.rng import LCG

# Markov states: Classroom/Amphi, Lab, Library, Cafeteria, Outdoor
MARKOV_STATES: Tuple[str, ...] = ("C", "L", "B", "F", "O")

# SPEC.md Section 3 transition matrix P
DEFAULT_MARKOV_MATRIX: Dict[str, List[float]] = {
    "C": [0.60, 0.10, 0.10, 0.10, 0.10],
    "L": [0.20, 0.50, 0.10, 0.10, 0.10],
    "B": [0.30, 0.10, 0.40, 0.10, 0.10],
    "F": [0.40, 0.10, 0.10, 0.30, 0.10],
    "O": [0.40, 0.10, 0.15, 0.15, 0.20],
}

# SPEC.md Section 2 NHPP arrival rates lambda(t) in students/min relative to 07:30 (t=0)
DEFAULT_ARRIVAL_INTERVALS: Tuple[Tuple[float, float, float], ...] = (
    (0.0, 30.0, 15.0),    # 07:30-08:00
    (30.0, 120.0, 3.0),   # 08:00-09:30
    (120.0, 230.0, 4.0),  # 09:30-11:20
    (230.0, 330.0, 3.0),  # 11:20-13:00
    (330.0, 430.0, 5.0),  # 13:00-14:40
    (430.0, 630.0, 1.0),  # 14:40-18:00
)

# SPEC.md Section 1 timetable: six 90-minute sessions relative to 07:30 (t=0)
DEFAULT_SESSION_WINDOWS: Tuple[Tuple[float, float], ...] = (
    (30.0, 120.0),   # S0: 08:00-09:30
    (130.0, 220.0),  # S1: 09:40-11:10
    (230.0, 320.0),  # S2: 11:20-12:50
    (330.0, 420.0),  # S3: 13:00-14:30
    (430.0, 520.0),  # S4: 14:40-16:10
    (530.0, 620.0),  # S5: 16:20-17:50
)


@dataclass(frozen=True)
class ScheduledSession:
    """Single timetable assignment for a student group."""

    session_idx: int
    group_idx: int
    room_id: str
    start_min: float
    end_min: float
    teacher_idx: int


@dataclass
class SimConfig:
    """Configuration parameters for a FacultySimulation run."""

    seed: int = 42
    scenario_name: str = "baseline"
    sim_duration_min: float = 630.0  # 07:30 to 18:00

    # Population & capacities (SPEC.md Section 2)
    student_capacity: int = 1200
    num_teachers: int = 80
    arrival_scale: float = 1.0

    # Rooms
    num_amphitheaters: int = 4
    amphi_capacity: int = 200
    num_classrooms: int = 12
    classroom_capacity: int = 40
    num_labs: int = 3
    lab_computers: int = 30
    closed_labs: Tuple[str, ...] = ()
    library_capacity: int = 80

    # Cafeteria (c=3, Exp(mean=1.2 min))
    cafeteria_counters: int = 3
    cafeteria_noon_extra_counters: int = 0
    cafeteria_noon_start: float = 240.0  # 11:30
    cafeteria_noon_end: float = 360.0    # 13:30
    cafeteria_service_mean: float = 1.2

    # Printing service (c=1, lambda=0.4/min, Exp(mean=2.0 min), K=10)
    printer_counters: int = 1
    printer_capacity_k: int = 10
    printer_arrival_rate: float = 0.4
    printer_service_mean: float = 2.0

    # Free-access labs
    free_lab_session_mean: float = 45.0

    # Timetable shift (Scenario 4)
    half_shifted_timetable: bool = False
    timetable_shift_min: float = 30.0

    # Classroom CO2 ODE parameters (SPEC.md Section 2 & 3)
    co2_volume_m3: float = 200.0
    co2_gen_m3_per_h: float = 0.018
    co2_outdoor_ppm: float = 420.0
    ventilation_q_default: float = 400.0
    ventilation_q_class_override: Optional[float] = None  # Used in Scenario 5

    # Trace recording controls
    record_keyframes: bool = True
    record_snapshots: bool = True
    use_default_timetable: bool = True
    enable_teachers: bool = True
    enable_printer_stream: bool = True

    # Optional deterministic arrivals for small-scale verification (list of (time, stay_min, room_id))
    deterministic_arrivals: Optional[List[Tuple[float, float, str]]] = None


def build_timetable(config: SimConfig) -> Dict[int, List[ScheduledSession]]:
    """Build deterministic conflict-free timetable for 12 student groups (G01..G12).

    Group Assignment Rule (documented for SPEC & report):
        - Groups G01..G06 (Cohort A) use AMPHI_1, AMPHI_2, CLASS_01..CLASS_06, LAB_1, LAB_2.
        - Groups G07..G12 (Cohort B) use AMPHI_3, AMPHI_4, CLASS_07..CLASS_12, LAB_3.
        - Cohort separation guarantees zero room collisions when Cohort B is shifted
          by +30 minutes in Scenario #4.
    """
    if not config.use_default_timetable:
        return {}

    # Mapping: (session_idx, group_idx) -> room_id
    # Cohort A: groups 0..5, Cohort B: groups 6..11
    assignments: Dict[Tuple[int, int], str] = {
        # S0: 08:00-09:30
        (0, 0): "AMPHI_1", (0, 1): "AMPHI_1",
        (0, 2): "AMPHI_2", (0, 3): "AMPHI_2",
        (0, 4): "CLASS_05", (0, 5): "CLASS_06",
        (0, 6): "AMPHI_3", (0, 7): "AMPHI_3",
        (0, 8): "AMPHI_4", (0, 9): "AMPHI_4",
        (0, 10): "CLASS_11", (0, 11): "CLASS_12",
        # S1: 09:40-11:10
        (1, 0): "CLASS_01", (1, 1): "CLASS_02",
        (1, 2): "CLASS_03", (1, 3): "CLASS_04",
        (1, 4): "AMPHI_1", (1, 5): "AMPHI_1",
        (1, 6): "CLASS_07", (1, 7): "CLASS_08",
        (1, 8): "CLASS_09", (1, 9): "CLASS_10",
        (1, 10): "AMPHI_3", (1, 11): "AMPHI_3",
        # S2: 11:20-12:50 (staggered lunch for G04-G06 & G10-G12)
        (2, 0): "AMPHI_2", (2, 1): "AMPHI_2",
        (2, 2): "LAB_1",
        (2, 6): "AMPHI_4", (2, 7): "AMPHI_4",
        (2, 8): "LAB_3",
        # S3: 13:00-14:30 (staggered lunch for G01-G03 & G07-G09)
        (3, 3): "AMPHI_1", (3, 4): "AMPHI_1",
        (3, 5): "CLASS_06",
        (3, 9): "AMPHI_3", (3, 10): "AMPHI_3",
        (3, 11): "CLASS_12",
        # S4: 14:40-16:10
        (4, 0): "CLASS_01", (4, 1): "CLASS_02",
        (4, 2): "AMPHI_2", (4, 3): "AMPHI_2",
        (4, 4): "LAB_2",
        (4, 6): "CLASS_07", (4, 7): "CLASS_08",
        (4, 8): "AMPHI_4", (4, 9): "AMPHI_4",
        (4, 10): "CLASS_11", (4, 11): "CLASS_12",
        # S5: 16:20-17:50
        (5, 2): "CLASS_03", (5, 3): "CLASS_04",
        (5, 4): "AMPHI_1", (5, 5): "AMPHI_1",
        (5, 8): "CLASS_09", (5, 9): "CLASS_10",
        (5, 10): "AMPHI_3", (5, 11): "AMPHI_3",
    }

    closed_set = set(config.closed_labs)
    per_group: Dict[int, List[ScheduledSession]] = {g: [] for g in range(12)}
    teacher_counter = 0
    # Deduplicate (session, room) so shared lectures share one teacher
    room_teacher_map: Dict[Tuple[int, str], int] = {}

    for (s_idx, g_idx), room_id in sorted(assignments.items()):
        if room_id in closed_set:
            continue
        base_start, base_end = DEFAULT_SESSION_WINDOWS[s_idx]
        shift = (
            config.timetable_shift_min
            if (config.half_shifted_timetable and g_idx >= 6)
            else 0.0
        )
        start_min = base_start + shift
        end_min = min(config.sim_duration_min - 5.0, base_end + shift)
        if end_min <= start_min:
            continue

        rt_key = (s_idx, room_id)
        if rt_key not in room_teacher_map:
            room_teacher_map[rt_key] = teacher_counter % max(1, config.num_teachers)
            teacher_counter += 1

        per_group[g_idx].append(
            ScheduledSession(
                session_idx=s_idx,
                group_idx=g_idx,
                room_id=room_id,
                start_min=start_min,
                end_min=end_min,
                teacher_idx=room_teacher_map[rt_key],
            )
        )
    return per_group


@dataclass
class RoomEntity:
    """Simulated room entity tracking capacity, occupancy, FSM, and CO2."""

    room_id: str
    room_type: str  # "amphi", "classroom", "lab", "library", "cafeteria", "printer", "outdoor"
    capacity: int
    fsm: Optional[RoomFSM]
    co2_ppm: float = 420.0
    occupants: int = 0
    student_occupants: int = 0
    teacher_occupants: int = 0
    seat_occupancy: List[bool] = field(default_factory=list)
    scheduled_active: bool = False
    is_closed: bool = False
    occupied_time_integral: float = 0.0
    last_update_t: float = 0.0
    computers: List[LabComputerFSM] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.capacity > 0 and not self.seat_occupancy:
            self.seat_occupancy = [False] * self.capacity

    def add_occupant(
        self,
        preferred_seat: Optional[int] = None,
        is_teacher: bool = False,
    ) -> Optional[int]:
        """Increment occupancy and return an assigned seat index (or -1 for front podium/desk)."""
        self.occupants += 1
        if is_teacher:
            self.teacher_occupants += 1
            if self.room_type in ("amphi", "classroom", "lab"):
                return -1
        else:
            self.student_occupants += 1
        if self.capacity <= 0:
            return None
        if preferred_seat is not None and 0 <= preferred_seat < self.capacity:
            if not self.seat_occupancy[preferred_seat]:
                self.seat_occupancy[preferred_seat] = True
                return preferred_seat
        for idx, taken in enumerate(self.seat_occupancy):
            if not taken:
                self.seat_occupancy[idx] = True
                return idx
        return None

    def remove_occupant(
        self,
        seat_idx: Optional[int] = None,
        is_teacher: bool = False,
    ) -> None:
        """Decrement occupancy and free seat index."""
        self.occupants = max(0, self.occupants - 1)
        if is_teacher:
            self.teacher_occupants = max(0, self.teacher_occupants - 1)
        else:
            self.student_occupants = max(0, self.student_occupants - 1)
        if seat_idx is not None and 0 <= seat_idx < len(self.seat_occupancy):
            self.seat_occupancy[seat_idx] = False


@dataclass
class SimulationResult:
    """Aggregated statistics and optional trace data from a simulation run."""

    config: SimConfig
    arrivals_attempted: int
    arrivals_accepted: int
    arrivals_early_morning: int  # 07:30-09:30 for Phase 3/4 NHPP validation
    departures: int
    present_end: int
    entrance_rejections: int
    printer_arrivals: int
    printer_rejections: int
    lab_attempts: int
    lab_rejections: int
    cafeteria_served: int
    cafeteria_waits: List[float]
    cafeteria_noon_waits: List[float]
    printer_waits: List[float]
    printer_system_times: List[float]
    lab_session_durations: List[float]
    student_sojourns: List[float]
    teacher_sojourns: List[float]
    cafeteria_utilization: float
    printer_utilization: float
    lab_utilization: float
    classroom_utilization: float
    amphi_utilization: float
    library_utilization: float
    mean_occupancy_total: float
    peak_occupancy_total: int
    max_co2_ppm: float
    mean_peak_co2_ppm: float
    snapshots: List[Dict[str, Any]]
    agent_keyframes: Dict[str, Dict[str, Any]]
    fsm_transitions_count: int


class FacultySimulation:
    """SimPy process-interaction simulation of the entire faculty."""

    def __init__(self, config: SimConfig) -> None:
        self.config = config
        self.rng = LCG(seed=config.seed)
        self.env = simpy.Environment()

        # Rooms registry
        self.rooms: Dict[str, RoomEntity] = {}
        self._init_rooms()

        # Timetable
        self.timetable = build_timetable(config)
        self._unique_sessions = self._collect_unique_sessions()

        # SimPy resources for queues
        max_caf_counters = config.cafeteria_counters + config.cafeteria_noon_extra_counters
        self.cafeteria_res = simpy.PriorityResource(self.env, capacity=max_caf_counters)
        self._noon_blocker_reqs: List[Any] = []
        self.printer_res = simpy.Resource(self.env, capacity=config.printer_counters)

        # Active student & teacher tracking
        self.free_student_slots: List[int] = list(range(config.student_capacity))
        self.present_students: Dict[int, Dict[str, Any]] = {}  # slot -> info
        self.present_teachers: int = 0
        self.teacher_states: Dict[int, Dict[str, Any]] = {}
        self._unscheduled_teacher_ranks: Dict[int, int] = {}
        sched_teachers = {s.teacher_idx for s in self._unique_sessions}
        rank = 0
        for tid in range(config.num_teachers):
            if tid not in sched_teachers:
                self._unscheduled_teacher_ranks[tid] = rank
                rank += 1

        # Counters
        self.arrivals_attempted = 0
        self.arrivals_accepted = 0
        self.arrivals_early_morning = 0
        self.departures = 0
        self.entrance_rejections = 0
        self.printer_arrivals = 0
        self.printer_rejections = 0
        self.lab_attempts = 0
        self.lab_rejections = 0
        self.cafeteria_served = 0

        self.cafeteria_waits: List[float] = []
        self.cafeteria_noon_waits: List[float] = []
        self.printer_waits: List[float] = []
        self.printer_system_times: List[float] = []
        self.lab_session_durations: List[float] = []
        self.student_sojourns: List[float] = []
        self.teacher_sojourns: List[float] = []

        # Resource busy time accumulators
        self.cafeteria_busy_time = 0.0
        self.printer_busy_time = 0.0
        self.lab_busy_time = 0.0

        # Trace data
        self.snapshots: List[Dict[str, Any]] = []
        self.agent_keyframes: Dict[str, Dict[str, Any]] = {}
        self._next_agent_uid = 0

    def _init_rooms(self) -> None:
        """Instantiate all rooms and lab computer FSMs."""
        closed = set(self.config.closed_labs)
        for i in range(1, self.config.num_amphitheaters + 1):
            rid = f"AMPHI_{i}"
            self.rooms[rid] = RoomEntity(
                room_id=rid,
                room_type="amphi",
                capacity=self.config.amphi_capacity,
                fsm=RoomFSM(rid, RoomState.FREE),
            )
        for i in range(1, self.config.num_classrooms + 1):
            rid = f"CLASS_{i:02d}"
            self.rooms[rid] = RoomEntity(
                room_id=rid,
                room_type="classroom",
                capacity=self.config.classroom_capacity,
                fsm=RoomFSM(rid, RoomState.FREE),
            )
        for i in range(1, self.config.num_labs + 1):
            rid = f"LAB_{i}"
            is_closed = rid in closed
            init_room_state = RoomState.OUT_OF_SERVICE if is_closed else RoomState.FREE
            init_pc_state = (
                LabComputerState.MAINTENANCE if is_closed else LabComputerState.AVAILABLE
            )
            pcs = [
                LabComputerFSM(f"{rid}_PC{j:02d}", initial_state=init_pc_state)
                for j in range(1, self.config.lab_computers + 1)
            ]
            self.rooms[rid] = RoomEntity(
                room_id=rid,
                room_type="lab",
                capacity=0 if is_closed else self.config.lab_computers,
                fsm=RoomFSM(rid, init_room_state),
                is_closed=is_closed,
                computers=pcs,
            )
        self.rooms["LIBRARY"] = RoomEntity(
            room_id="LIBRARY",
            room_type="library",
            capacity=self.config.library_capacity,
            fsm=None,
        )
        self.rooms["CAFETERIA"] = RoomEntity(
            room_id="CAFETERIA",
            room_type="cafeteria",
            capacity=160,
            fsm=None,
        )
        self.rooms["PRINTER"] = RoomEntity(
            room_id="PRINTER",
            room_type="printer",
            capacity=self.config.printer_capacity_k,
            fsm=None,
        )
        self.rooms["OUTDOOR"] = RoomEntity(
            room_id="OUTDOOR",
            room_type="outdoor",
            capacity=0,  # unbounded
            fsm=None,
        )

    def _collect_unique_sessions(self) -> List[ScheduledSession]:
        """Deduplicate scheduled sessions by (session_idx, room_id)."""
        seen: Dict[Tuple[int, str], ScheduledSession] = {}
        for sessions in self.timetable.values():
            for sess in sessions:
                key = (sess.session_idx, sess.room_id)
                if key not in seen:
                    seen[key] = sess
        return sorted(seen.values(), key=lambda s: (s.start_min, s.room_id))

    def _record_keyframe(
        self,
        agent_key: str,
        role: str,
        slot: int,
        loc: str,
        room_id: str,
        seat: Optional[int],
    ) -> None:
        """Append a keyframe only when location/room/state changes."""
        if not self.config.record_keyframes:
            return
        entry = self.agent_keyframes.get(agent_key)
        kf = {
            "t": round(self.env.now, 2),
            "loc": loc,
            "room": room_id,
            "seat": seat,
        }
        if entry is None:
            self.agent_keyframes[agent_key] = {
                "role": role,
                "slot": slot,
                "keyframes": [kf],
            }
        else:
            last = entry["keyframes"][-1]
            if last["loc"] != loc or last["room"] != room_id or last["seat"] != seat:
                entry["keyframes"].append(kf)

    def _move_agent(
        self,
        agent_key: str,
        role: str,
        slot: int,
        from_room: Optional[str],
        from_seat: Optional[int],
        to_loc: str,
        to_room: str,
    ) -> Tuple[str, Optional[int]]:
        """Update room occupancies and emit location-change keyframe."""
        is_teacher = role == "teacher"
        if from_room is not None and from_room in self.rooms:
            self.rooms[from_room].remove_occupant(from_seat, is_teacher=is_teacher)
        new_seat: Optional[int] = None
        if to_room in self.rooms:
            new_seat = self.rooms[to_room].add_occupant(is_teacher=is_teacher)
        self._record_keyframe(agent_key, role, slot, to_loc, to_room, new_seat)

        if not is_teacher:
            if (
                to_room in self.rooms
                and self.rooms[to_room].room_type in ("amphi", "classroom")
                and self.env.now < self.config.sim_duration_min - 0.1
            ):
                self._ensure_room_teacher(to_room)
            if from_room is not None and from_room in self.rooms and from_room != to_room:
                self._release_room_supervisor_if_empty(from_room)

        return to_room, new_seat

    def _move_teacher_to(
        self,
        t_idx: int,
        to_loc: str,
        to_room: str,
        mode: str,
    ) -> None:
        """Synchronously relocate an on-campus teacher and update teacher_states."""
        st = self.teacher_states[t_idx]
        new_room, new_seat = self._move_agent(
            st["key"],
            "teacher",
            t_idx,
            st["room"],
            st["seat"],
            to_loc,
            to_room,
        )
        st["room"] = new_room
        st["seat"] = new_seat
        st["mode"] = mode

    def _find_available_teacher(
        self,
        now: float,
        exclude_idx: Optional[int] = None,
    ) -> Optional[int]:
        """Select an idle on-campus teacher to supervise an occupied/active room."""
        candidates = [
            (tid, st)
            for tid, st in self.teacher_states.items()
            if tid != exclude_idx and st["on_campus"] and st["mode"] == "resting"
        ]
        if not candidates:
            return None
        # Prefer teachers with no imminent scheduled class
        relaxed = [tid for tid, st in candidates if st["next_sched_start"] > now + 20.0]
        if relaxed:
            return relaxed[0]
        return candidates[0][0]

    def _ensure_room_teacher(self, room_id: str) -> None:
        """Guarantee every active or occupied classroom/amphitheater/scheduled-lab has a teacher."""
        if not self.config.enable_teachers or room_id not in self.rooms:
            return
        rm = self.rooms[room_id]
        if rm.is_closed:
            return
        needs_teacher = (
            rm.room_type in ("amphi", "classroom")
            and (rm.student_occupants > 0 or rm.scheduled_active)
        ) or (rm.room_type == "lab" and rm.scheduled_active)
        if not needs_teacher or rm.teacher_occupants > 0:
            return

        tid = self._find_available_teacher(self.env.now)
        if tid is None:
            return
        loc_code = "L" if rm.room_type == "lab" else "C"
        self._move_teacher_to(tid, loc_code, room_id, mode="supervising")
        ev = self.teacher_states[tid].get("wakeup")
        if ev is not None and not ev.triggered:
            ev.succeed("supervise")

    def _release_room_supervisor_if_empty(self, room_id: str) -> None:
        """Return any ad-hoc supervising teacher to resting once a room empties and is unscheduled."""
        if room_id not in self.rooms:
            return
        rm = self.rooms[room_id]
        if rm.room_type not in ("amphi", "classroom"):
            return
        if rm.student_occupants > 0 or rm.scheduled_active or rm.teacher_occupants == 0:
            return
        for tid, st in list(self.teacher_states.items()):
            if st["on_campus"] and st["mode"] == "supervising" and st["room"] == room_id:
                rest_loc = "LIBRARY" if tid % 2 == 0 else "OUTDOOR"
                loc_code = "B" if rest_loc == "LIBRARY" else "O"
                self._move_teacher_to(tid, loc_code, rest_loc, mode="resting")
                ev = st.get("wakeup")
                if ev is not None and not ev.triggered:
                    ev.succeed("release")

    def _room_lifecycle_process(self, sess: ScheduledSession) -> Any:
        """Drive RoomFSM transitions (FREE -> RESERVED -> OCCUPIED -> CLEANING -> FREE)."""
        room = self.rooms[sess.room_id]
        if room.is_closed or room.fsm is None:
            return

        reserve_t = max(0.0, sess.start_min - 5.0)
        if reserve_t > self.env.now:
            yield self.env.timeout(reserve_t - self.env.now)

        if room.fsm.can_trigger("reserve"):
            room.fsm.trigger("reserve", self.env.now)

        if sess.start_min > self.env.now:
            yield self.env.timeout(sess.start_min - self.env.now)

        room.scheduled_active = True
        self._ensure_room_teacher(sess.room_id)
        if room.fsm.can_trigger("session_start"):
            room.fsm.trigger("session_start", self.env.now)
        elif room.fsm.can_trigger("occupy"):
            room.fsm.trigger("occupy", self.env.now)

        # If scheduled lab, mark computers in use by scheduled class
        if room.room_type == "lab":
            for pc in room.computers:
                if pc.state == LabComputerState.AVAILABLE:
                    pc.trigger("allocate", self.env.now)

        if sess.end_min > self.env.now:
            yield self.env.timeout(sess.end_min - self.env.now)

        room.scheduled_active = False
        self._release_room_supervisor_if_empty(sess.room_id)
        if room.room_type == "lab":
            for pc in room.computers:
                if pc.state == LabComputerState.IN_USE:
                    pc.trigger("release", self.env.now)

        if room.fsm.can_trigger("session_end"):
            room.fsm.trigger("session_end", self.env.now)

        clean_dur = min(5.0, max(0.0, self.config.sim_duration_min - self.env.now))
        if clean_dur > 0:
            yield self.env.timeout(clean_dur)
        if room.fsm.can_trigger("cleaning_done"):
            room.fsm.trigger("cleaning_done", self.env.now)

    def _cafeteria_capacity_controller(self) -> Any:
        """Hold extra noon counter slots closed outside [11:30, 13:30]."""
        extra = self.config.cafeteria_noon_extra_counters
        if extra <= 0:
            return
        # Acquire `extra` high-priority (priority=0) holds until noon start
        holds = []
        for _ in range(extra):
            req = self.cafeteria_res.request(priority=0)
            yield req
            holds.append(req)

        if self.config.cafeteria_noon_start > self.env.now:
            yield self.env.timeout(self.config.cafeteria_noon_start - self.env.now)

        for req in holds:
            self.cafeteria_res.release(req)

        if self.config.cafeteria_noon_end > self.env.now:
            yield self.env.timeout(self.config.cafeteria_noon_end - self.env.now)

        for _ in range(extra):
            req = self.cafeteria_res.request(priority=0)
            yield req
            self._noon_blocker_reqs.append(req)

    def _nhpp_arrival_process(self) -> Any:
        """Generate student arrivals from piecewise-constant lambda(t) via thinning."""
        if self.config.deterministic_arrivals is not None:
            for arr_t, stay_min, room_id in sorted(self.config.deterministic_arrivals):
                if arr_t > self.env.now:
                    yield self.env.timeout(arr_t - self.env.now)
                self._handle_student_arrival(
                    forced_stay=stay_min, forced_room=room_id
                )
            return

        intervals = DEFAULT_ARRIVAL_INTERVALS
        max_rate = max(r for _, _, r in intervals) * self.config.arrival_scale
        if max_rate <= 0:
            return

        t = 0.0
        while t < self.config.sim_duration_min:
            dt = self.rng.exponential(max_rate)
            t += dt
            if t >= self.config.sim_duration_min:
                break
            yield self.env.timeout(dt)
            cur_rate = self._lambda_at(t) * self.config.arrival_scale
            if self.rng.random() <= (cur_rate / max_rate):
                self._handle_student_arrival()

    def _lambda_at(self, t: float) -> float:
        """Return baseline entrance arrival rate lambda(t) at minute t."""
        for a, b, rate in DEFAULT_ARRIVAL_INTERVALS:
            if a <= t < b:
                return rate
        return 0.0

    def _handle_student_arrival(
        self,
        forced_stay: Optional[float] = None,
        forced_room: Optional[str] = None,
    ) -> None:
        """Admit an arriving student or reject if campus is at capacity (1200)."""
        self.arrivals_attempted += 1
        if self.env.now <= 120.0:  # 07:30-09:30 window
            self.arrivals_early_morning += 1

        if not self.free_student_slots:
            self.entrance_rejections += 1
            return

        slot = self.free_student_slots.pop(0)
        self.arrivals_accepted += 1
        uid = self._next_agent_uid
        self._next_agent_uid += 1
        agent_key = f"S{uid:04d}"
        self.env.process(
            self._student_process(
                agent_key=agent_key,
                slot=slot,
                forced_stay=forced_stay,
                forced_room=forced_room,
            )
        )

    def _student_process(
        self,
        agent_key: str,
        slot: int,
        forced_stay: Optional[float] = None,
        forced_room: Optional[str] = None,
    ) -> Any:
        """SimPy process for a student's full stay from arrival to departure."""
        arrival_t = self.env.now
        group_idx = slot % 12

        # Deterministic hand-trace path when forced_stay & forced_room are supplied
        if forced_stay is not None and forced_room is not None:
            cur_room, cur_seat = self._move_agent(
                agent_key, "student", slot, None, None, "C", forced_room
            )
            self.present_students[slot] = {"key": agent_key, "loc": "C"}
            yield self.env.timeout(forced_stay)
            self._move_agent(
                agent_key, "student", slot, cur_room, cur_seat, "EXIT", "OFF_CAMPUS"
            )
            self.present_students.pop(slot, None)
            self.free_student_slots.append(slot)
            self.departures += 1
            self.student_sojourns.append(self.env.now - arrival_t)
            return

        # Approved Change #1: Student leaves after last attended session, with random min stay
        group_sessions = self.timetable.get(group_idx, [])
        upcoming = [s for s in group_sessions if s.end_min > arrival_t + 10.0]
        if upcoming:
            n_attend = self.rng.randint(1, min(3, len(upcoming)))
            attended_sessions = upcoming[:n_attend]
            last_end = attended_sessions[-1].end_min + self.rng.uniform(2.0, 12.0)
        else:
            attended_sessions = []
            last_end = arrival_t

        min_stay = self.rng.uniform(90.0, 180.0)
        departure_t = min(
            self.config.sim_duration_min,
            max(last_end, arrival_t + min_stay),
        )

        # Initial state at arrival: Outdoor (SPEC.md pi(0) = (0,0,0,0,1))
        state = "O"
        cur_room: Optional[str] = None
        cur_seat: Optional[int] = None
        cur_room, cur_seat = self._move_agent(
            agent_key, "student", slot, None, None, "O", "OUTDOOR"
        )
        self.present_students[slot] = {"key": agent_key, "loc": state}

        sched_idx = 0
        while self.env.now < departure_t - 0.5:
            now = self.env.now

            # Advance past any missed sessions
            while sched_idx < len(attended_sessions) and attended_sessions[sched_idx].end_min <= now + 1.0:
                sched_idx += 1

            next_sess = attended_sessions[sched_idx] if sched_idx < len(attended_sessions) else None

            # Check if currently inside or starting an attended session
            if next_sess is not None and next_sess.start_min <= now + 2.0 and now < next_sess.end_min:
                target_room = next_sess.room_id
                rm = self.rooms[target_room]
                if not rm.is_closed and (rm.capacity == 0 or rm.student_occupants < rm.capacity):
                    state = "C" if rm.room_type != "lab" else "L"
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, state, target_room
                    )
                    self.present_students[slot]["loc"] = state
                    dur = min(next_sess.end_min, departure_t) - self.env.now
                    if dur > 0:
                        yield self.env.timeout(dur)
                    sched_idx += 1
                    continue

            # Otherwise, follow the 30-min Markov chain P until next session or departure
            next_stop = departure_t
            if next_sess is not None and next_sess.start_min > now:
                next_stop = min(next_stop, next_sess.start_min)

            step_dur = min(30.0, next_stop - now)
            if step_dur <= 0.25:
                if next_stop > now:
                    yield self.env.timeout(next_stop - now)
                continue

            next_state = self.rng.discrete(DEFAULT_MARKOV_MATRIX[state], MARKOV_STATES)

            if next_state == "F":
                # Move to cafeteria first so agent visibly joins the queue
                cur_room, cur_seat = self._move_agent(
                    agent_key, "student", slot, cur_room, cur_seat, "F", "CAFETERIA"
                )
                self.present_students[slot]["loc"] = "F"
                arr_q = self.env.now
                with self.cafeteria_res.request(priority=1) as req:
                    yield req
                    wait = self.env.now - arr_q
                    self.cafeteria_waits.append(wait)
                    if self.config.cafeteria_noon_start <= arr_q < self.config.cafeteria_noon_end:
                        self.cafeteria_noon_waits.append(wait)
                    svc = self.rng.exponential(1.0 / self.config.cafeteria_service_mean)
                    svc = min(svc, max(0.0, departure_t - self.env.now))
                    self.cafeteria_busy_time += svc
                    self.cafeteria_served += 1
                    if svc > 0:
                        yield self.env.timeout(svc)
                state = "F"
                rem = min(next_stop, departure_t) - self.env.now
                if rem > 0.2:
                    yield self.env.timeout(min(rem, max(0.0, step_dur - svc)))

            elif next_state == "L":
                # Free-access computer lab visit
                self.lab_attempts += 1
                chosen_lab, chosen_pc = self._try_acquire_free_lab_pc()
                if chosen_lab is not None and chosen_pc is not None:
                    state = "L"
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, "L", chosen_lab.room_id
                    )
                    self.present_students[slot]["loc"] = "L"
                    sess_len = self.rng.exponential(1.0 / self.config.free_lab_session_mean)
                    actual_dur = min(sess_len, next_stop - self.env.now, departure_t - self.env.now)
                    actual_dur = max(0.5, actual_dur)
                    self.lab_session_durations.append(actual_dur)
                    self.lab_busy_time += actual_dur
                    yield self.env.timeout(actual_dur)
                    if chosen_pc.state == LabComputerState.IN_USE:
                        chosen_pc.trigger("release", self.env.now)
                else:
                    # Lab saturated -> fallback to Library or Outdoor
                    self.lab_rejections += 1
                    fallback = "B" if self.rooms["LIBRARY"].occupants < self.rooms["LIBRARY"].capacity else "O"
                    fb_room = "LIBRARY" if fallback == "B" else "OUTDOOR"
                    state = fallback
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, state, fb_room
                    )
                    self.present_students[slot]["loc"] = state
                    yield self.env.timeout(step_dur)

            elif next_state == "B":
                lib = self.rooms["LIBRARY"]
                if lib.occupants < lib.capacity:
                    state = "B"
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, "B", "LIBRARY"
                    )
                else:
                    state = "O"
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, "O", "OUTDOOR"
                    )
                self.present_students[slot]["loc"] = state
                yield self.env.timeout(step_dur)

            elif next_state == "C":
                # Free study in an available non-occupied classroom
                study_room = self._pick_free_study_room(group_idx)
                if study_room is not None:
                    state = "C"
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, "C", study_room
                    )
                else:
                    state = "O"
                    cur_room, cur_seat = self._move_agent(
                        agent_key, "student", slot, cur_room, cur_seat, "O", "OUTDOOR"
                    )
                self.present_students[slot]["loc"] = state
                yield self.env.timeout(step_dur)

            else:
                state = "O"
                cur_room, cur_seat = self._move_agent(
                    agent_key, "student", slot, cur_room, cur_seat, "O", "OUTDOOR"
                )
                self.present_students[slot]["loc"] = state
                yield self.env.timeout(step_dur)

        # Departure
        self._move_agent(
            agent_key, "student", slot, cur_room, cur_seat, "EXIT", "OFF_CAMPUS"
        )
        self.present_students.pop(slot, None)
        self.free_student_slots.append(slot)
        self.departures += 1
        self.student_sojourns.append(self.env.now - arrival_t)

    def _try_acquire_free_lab_pc(self) -> Tuple[Optional[RoomEntity], Optional[LabComputerFSM]]:
        """Find an open, non-scheduled lab with an AVAILABLE computer FSM."""
        candidates = [
            rm for rm in self.rooms.values()
            if rm.room_type == "lab" and not rm.is_closed and not rm.scheduled_active
        ]
        # Prefer least-occupied lab
        candidates.sort(key=lambda r: r.occupants)
        for rm in candidates:
            for pc in rm.computers:
                if pc.state == LabComputerState.AVAILABLE:
                    pc.trigger("allocate", self.env.now)
                    return rm, pc
        return None, None

    def _pick_free_study_room(self, group_idx: int) -> Optional[str]:
        """Pick an open classroom with available capacity for self-study."""
        classrooms = [
            rm for rm in self.rooms.values()
            if rm.room_type == "classroom"
            and not rm.scheduled_active
            and rm.student_occupants < rm.capacity
            and rm.fsm is not None
            and rm.fsm.state in (RoomState.FREE, RoomState.OCCUPIED)
        ]
        if not classrooms:
            return None
        # Bias toward student's cohort wing
        preferred = [
            rm for rm in classrooms
            if (group_idx < 6 and int(rm.room_id.split("_")[1]) <= 6)
            or (group_idx >= 6 and int(rm.room_id.split("_")[1]) > 6)
        ]
        pool = preferred if preferred else classrooms
        return self.rng.choice(pool).room_id

    def _teacher_process(self, teacher_idx: int) -> Any:
        """SimPy process for a teacher using truncated normal sojourn N(5h, 1.5h) >= 1h.

        Teachers cover their scheduled timetable classes at the front desk/podium and
        supervise any unscheduled occupied classrooms/amphitheaters from the active pool.
        """
        my_sessions = sorted(
            [s for s in self._unique_sessions if s.teacher_idx == teacher_idx],
            key=lambda s: s.start_min,
        )
        sojourn_min = self.rng.truncated_normal(mu=5.0, sigma=1.5, min_val=1.0) * 60.0
        if my_sessions:
            arr_t = max(0.0, my_sessions[0].start_min - self.rng.uniform(5.0, 25.0))
        else:
            rank = self._unscheduled_teacher_ranks.get(teacher_idx, 0)
            if rank < 16:
                arr_t = 0.0
            elif rank < 27:
                arr_t = self.rng.uniform(60.0, 210.0)
            else:
                arr_t = self.rng.uniform(260.0, 380.0)

        agent_key = f"T{teacher_idx:03d}"
        st: Dict[str, Any] = {
            "key": agent_key,
            "on_campus": False,
            "mode": "unarrived",
            "room": None,
            "seat": None,
            "next_sched_start": my_sessions[0].start_min if my_sessions else float("inf"),
            "wakeup": None,
        }
        self.teacher_states[teacher_idx] = st

        if arr_t > 0:
            yield self.env.timeout(arr_t)

        dep_t = min(self.config.sim_duration_min, arr_t + sojourn_min)
        if my_sessions:
            dep_t = min(self.config.sim_duration_min, max(dep_t, my_sessions[-1].end_min + 5.0))

        self.present_teachers += 1
        st["on_campus"] = True
        self._move_teacher_to(teacher_idx, "B", "LIBRARY", mode="resting")

        # Immediately assist any early-arriving occupied room if needed
        for rm in self.rooms.values():
            if rm.room_type in ("amphi", "classroom") and (rm.student_occupants > 0 or rm.scheduled_active) and rm.teacher_occupants == 0:
                self._ensure_room_teacher(rm.room_id)
                break

        def wait_until(target_t: float) -> Any:
            while self.env.now < target_t - 1e-4:
                ev = self.env.event()
                st["wakeup"] = ev
                dt = target_t - self.env.now
                yield self.env.timeout(dt) | ev
                st["wakeup"] = None

        for idx, sess in enumerate(my_sessions):
            if sess.start_min >= dep_t:
                break
            st["next_sched_start"] = sess.start_min
            prep_t = max(self.env.now, sess.start_min - 3.0)
            if prep_t > self.env.now:
                if st["mode"] == "resting":
                    rest_loc = self.rng.choice(["LIBRARY", "OUTDOOR", "CAFETERIA"])
                    loc_code = {"LIBRARY": "B", "OUTDOOR": "O", "CAFETERIA": "F"}[rest_loc]
                    self._move_teacher_to(teacher_idx, loc_code, rest_loc, mode="resting")
                yield from wait_until(prep_t)

            # Release any other ad-hoc supervised room cleanly with handoff
            old_room = st["room"]
            if st["mode"] == "supervising" and old_room is not None and old_room != sess.room_id:
                self._move_teacher_to(teacher_idx, "B", "LIBRARY", mode="resting")
                self._ensure_room_teacher(old_room)

            # Enter teaching room at front desk/podium (seat=-1) and stay through active session
            loc_code = "L" if self.rooms[sess.room_id].room_type == "lab" else "C"
            self._move_teacher_to(teacher_idx, loc_code, sess.room_id, mode="scheduled")

            # Dismiss any temporary ad-hoc supervisor now that the scheduled teacher arrived
            for other_tid, ost in list(self.teacher_states.items()):
                if (
                    other_tid != teacher_idx
                    and ost["on_campus"]
                    and ost["mode"] == "supervising"
                    and ost["room"] == sess.room_id
                ):
                    self._move_teacher_to(other_tid, "B", "LIBRARY", mode="resting")
                    ev = ost.get("wakeup")
                    if ev is not None and not ev.triggered:
                        ev.succeed("handoff")

            st["next_sched_start"] = (
                my_sessions[idx + 1].start_min if idx + 1 < len(my_sessions) else float("inf")
            )
            dur = max(0.0, min(sess.end_min, dep_t) - self.env.now)
            if dur > 0:
                yield self.env.timeout(dur)

            # After scheduled session ends, stay if room still has students, else rest
            rm_after = self.rooms[sess.room_id]
            if rm_after.room_type in ("amphi", "classroom") and rm_after.student_occupants > 0:
                st["mode"] = "supervising"
            else:
                st["mode"] = "resting"

        st["next_sched_start"] = float("inf")
        if dep_t > self.env.now:
            if st["mode"] == "resting":
                rest_loc = self.rng.choice(["LIBRARY", "OUTDOOR"])
                loc_code = "B" if rest_loc == "LIBRARY" else "O"
                self._move_teacher_to(teacher_idx, loc_code, rest_loc, mode="resting")
            yield from wait_until(dep_t)

        # Before departing, hand off any supervised occupied room; extend if needed until closing
        while (
            st["mode"] == "supervising"
            and st["room"] in self.rooms
            and (self.rooms[st["room"]].student_occupants > 0 or self.rooms[st["room"]].scheduled_active)
            and self.env.now < self.config.sim_duration_min - 0.1
        ):
            sup_room = st["room"]
            repl = self._find_available_teacher(self.env.now, exclude_idx=teacher_idx)
            if repl is not None:
                self._move_teacher_to(teacher_idx, "B", "LIBRARY", mode="resting")
                self._ensure_room_teacher(sup_room)
                break
            # Temporarily stay to supervise until room empties or closing
            yield from wait_until(min(self.config.sim_duration_min, self.env.now + 5.0))

        st["on_campus"] = False
        self._move_teacher_to(teacher_idx, "EXIT", "OFF_CAMPUS", mode="departed")
        self.present_teachers -= 1
        self.teacher_sojourns.append(self.env.now - arr_t)

    def _printer_arrival_process(self) -> Any:
        """Poisson arrival process for print jobs (SPEC.md: 0.4 jobs/min, K=10)."""
        rate = self.config.printer_arrival_rate * self.config.arrival_scale
        if rate <= 0:
            return
        while True:
            ia = self.rng.exponential(rate)
            if self.env.now + ia >= self.config.sim_duration_min:
                break
            yield self.env.timeout(ia)
            self.env.process(self._printer_job_process())

    def _printer_job_process(self) -> Any:
        """Process a single print job in the M/M/1/K=10 printing service."""
        self.printer_arrivals += 1
        in_system = self.printer_res.count + len(self.printer_res.queue)
        if in_system >= self.config.printer_capacity_k:
            self.printer_rejections += 1
            return

        arr_t = self.env.now
        printer_room = self.rooms["PRINTER"]
        seat = printer_room.add_occupant()
        with self.printer_res.request() as req:
            yield req
            wait = self.env.now - arr_t
            self.printer_waits.append(wait)
            svc = self.rng.exponential(1.0 / self.config.printer_service_mean)
            svc = min(svc, max(0.05, self.config.sim_duration_min - self.env.now))
            self.printer_busy_time += svc
            yield self.env.timeout(svc)
        printer_room.remove_occupant(seat)
        self.printer_system_times.append(self.env.now - arr_t)

    def _monitor_and_co2_process(self) -> Any:
        """Per-minute observer updating room CO2 ODEs and recording snapshots."""
        dt_h = 1.0 / 60.0
        V = self.config.co2_volume_m3
        G = self.config.co2_gen_m3_per_h
        c_out = self.config.co2_outdoor_ppm

        max_minute = int(self.config.sim_duration_min)
        for minute in range(max_minute + 1):
            if self.config.enable_teachers and minute < max_minute:
                for rm in self.rooms.values():
                    if (
                        (rm.room_type in ("amphi", "classroom") and (rm.student_occupants > 0 or rm.scheduled_active))
                        or (rm.room_type == "lab" and rm.scheduled_active)
                    ) and rm.teacher_occupants == 0:
                        self._ensure_room_teacher(rm.room_id)

            # Update room CO2 and occupancy time integrals
            for rm in self.rooms.values():
                if rm.room_type == "classroom":
                    q = (
                        self.config.ventilation_q_class_override
                        if (
                            self.config.ventilation_q_class_override is not None
                            and (rm.scheduled_active or rm.occupants > 0)
                        )
                        else self.config.ventilation_q_default
                    )
                    # Exact step over 1 minute for constant n and Q
                    n_occ = rm.occupants
                    steady_c = c_out + (n_occ * G * 1e6) / q
                    decay = math.exp(-(q / V) * dt_h)
                    rm.co2_ppm = steady_c + (rm.co2_ppm - steady_c) * decay

            if self.config.record_snapshots:
                caf_queue = sum(1 for r in self.cafeteria_res.queue if getattr(r, "priority", 1) >= 1)
                caf_busy = max(0, self.cafeteria_res.count - self._active_noon_blockers(minute))
                room_snap = {}
                for rid, rm in self.rooms.items():
                    util = min(1.0, rm.student_occupants / rm.capacity) if rm.capacity > 0 else 0.0
                    room_snap[rid] = {
                        "count": rm.occupants,
                        "students": rm.student_occupants,
                        "teachers": rm.teacher_occupants,
                        "capacity": rm.capacity,
                        "util": round(util, 4),
                        "state": rm.fsm.state.value if rm.fsm else "ACTIVE",
                        "co2": round(rm.co2_ppm, 1) if rm.room_type == "classroom" else None,
                    }
                self.snapshots.append(
                    {
                        "t": minute,
                        "rooms": room_snap,
                        "queues": {
                            "cafeteria_len": caf_queue,
                            "cafeteria_busy": caf_busy,
                            "printer_len": len(self.printer_res.queue),
                            "printer_busy": self.printer_res.count,
                        },
                        "totals": {
                            "students_present": len(self.present_students),
                            "teachers_present": self.present_teachers,
                            "arrivals_accepted": self.arrivals_accepted,
                            "departures": self.departures,
                            "entrance_rejections": self.entrance_rejections,
                            "printer_rejections": self.printer_rejections,
                            "lab_rejections": self.lab_rejections,
                        },
                    }
                )

            if minute < max_minute:
                yield self.env.timeout(1.0)

    def _active_noon_blockers(self, t_min: float) -> int:
        """Number of extra cafeteria counter slots currently held blocked."""
        extra = self.config.cafeteria_noon_extra_counters
        if extra <= 0:
            return 0
        if self.config.cafeteria_noon_start <= t_min < self.config.cafeteria_noon_end:
            return 0
        return extra

    def run(self) -> SimulationResult:
        """Execute the SimPy simulation until sim_duration_min and return metrics."""
        # Schedule room lifecycle FSM processes
        for sess in self._unique_sessions:
            self.env.process(self._room_lifecycle_process(sess))

        # Cafeteria extra noon counter controller
        if self.config.cafeteria_noon_extra_counters > 0:
            self.env.process(self._cafeteria_capacity_controller())

        # Entrance NHPP process
        self.env.process(self._nhpp_arrival_process())

        # Teachers
        if self.config.enable_teachers:
            for t_idx in range(self.config.num_teachers):
                self.env.process(self._teacher_process(t_idx))

        # Printer Poisson stream
        if self.config.enable_printer_stream:
            self.env.process(self._printer_arrival_process())

        # Per-minute monitor & CO2 ODE
        self.env.process(self._monitor_and_co2_process())

        self.env.run(until=self.config.sim_duration_min + 0.5)

        # Compute summary metrics
        dur = self.config.sim_duration_min
        # Effective average cafeteria counters over the day
        noon_span = max(0.0, self.config.cafeteria_noon_end - self.config.cafeteria_noon_start)
        eff_caf_counters = (
            self.config.cafeteria_counters
            + self.config.cafeteria_noon_extra_counters * (noon_span / dur)
        )
        caf_util = self.cafeteria_busy_time / (eff_caf_counters * dur) if dur > 0 else 0.0
        printer_util = (
            self.printer_busy_time / (self.config.printer_counters * dur) if dur > 0 else 0.0
        )

        open_labs = [rm for rm in self.rooms.values() if rm.room_type == "lab" and not rm.is_closed]
        total_lab_pcs = sum(rm.capacity for rm in open_labs)
        lab_util = self.lab_busy_time / (total_lab_pcs * dur) if total_lab_pcs > 0 else 0.0

        # Room type utilization & CO2 from snapshots
        class_utils, amphi_utils, lib_utils, stud_totals, co2_vals = [], [], [], [], []
        peak_co2_per_room: Dict[str, float] = {}
        for snap in self.snapshots:
            stud_totals.append(snap["totals"]["students_present"])
            for rid, rinfo in snap["rooms"].items():
                rm = self.rooms[rid]
                if rm.room_type == "classroom":
                    class_utils.append(rinfo["util"])
                    if rinfo["co2"] is not None:
                        co2_vals.append(rinfo["co2"])
                        peak_co2_per_room[rid] = max(peak_co2_per_room.get(rid, 0.0), rinfo["co2"])
                elif rm.room_type == "amphi":
                    amphi_utils.append(rinfo["util"])
                elif rm.room_type == "library":
                    lib_utils.append(rinfo["util"])

        fsm_count = sum(len(rm.fsm.history) for rm in self.rooms.values() if rm.fsm is not None)

        return SimulationResult(
            config=self.config,
            arrivals_attempted=self.arrivals_attempted,
            arrivals_accepted=self.arrivals_accepted,
            arrivals_early_morning=self.arrivals_early_morning,
            departures=self.departures,
            present_end=len(self.present_students),
            entrance_rejections=self.entrance_rejections,
            printer_arrivals=self.printer_arrivals,
            printer_rejections=self.printer_rejections,
            lab_attempts=self.lab_attempts,
            lab_rejections=self.lab_rejections,
            cafeteria_served=self.cafeteria_served,
            cafeteria_waits=self.cafeteria_waits,
            cafeteria_noon_waits=self.cafeteria_noon_waits,
            printer_waits=self.printer_waits,
            printer_system_times=self.printer_system_times,
            lab_session_durations=self.lab_session_durations,
            student_sojourns=self.student_sojourns,
            teacher_sojourns=self.teacher_sojourns,
            cafeteria_utilization=caf_util,
            printer_utilization=printer_util,
            lab_utilization=lab_util,
            classroom_utilization=sum(class_utils) / len(class_utils) if class_utils else 0.0,
            amphi_utilization=sum(amphi_utils) / len(amphi_utils) if amphi_utils else 0.0,
            library_utilization=sum(lib_utils) / len(lib_utils) if lib_utils else 0.0,
            mean_occupancy_total=sum(stud_totals) / len(stud_totals) if stud_totals else 0.0,
            peak_occupancy_total=max(stud_totals) if stud_totals else 0,
            max_co2_ppm=max(co2_vals) if co2_vals else self.config.co2_outdoor_ppm,
            mean_peak_co2_ppm=(
                sum(peak_co2_per_room.values()) / len(peak_co2_per_room)
                if peak_co2_per_room
                else self.config.co2_outdoor_ppm
            ),
            snapshots=self.snapshots,
            agent_keyframes=self.agent_keyframes,
            fsm_transitions_count=fsm_count,
        )


def run_single(config: Optional[SimConfig] = None) -> SimulationResult:
    """Convenience runner for one replication."""
    sim = FacultySimulation(config or SimConfig())
    return sim.run()


if __name__ == "__main__":
    res = run_single(SimConfig(seed=42))
    print(
        f"Baseline run (seed=42): attempted={res.arrivals_attempted}, "
        f"accepted={res.arrivals_accepted}, rejected={res.entrance_rejections}, "
        f"departures={res.departures}, present_end={res.present_end}"
    )
    print(
        f"  Flow check (accepted == departures + present_end): "
        f"{res.arrivals_accepted == res.departures + res.present_end}"
    )
    print(
        f"  Peak occupancy={res.peak_occupancy_total}, mean={res.mean_occupancy_total:.1f}, "
        f"max CO2={res.max_co2_ppm:.1f} ppm, FSM transitions={res.fsm_transitions_count}"
    )
