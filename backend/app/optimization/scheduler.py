from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from ortools.sat.python import cp_model

from app.utils.time_utils import format_slot, intervals_overlap, normalize_equipment


PRIORITY_WEIGHTS = {
    1: 10000,  # Critical
    2: 5000,   # High
    3: 2500,   # Medium
    4: 1200,   # Low
}


@dataclass
class VenueInput:
    id: int
    venue_code: str
    name: str
    capacity: int
    operating_cost: float
    equipment: List[str]
    failed_equipment: List[str] = field(default_factory=list)
    is_available: bool = True

    @property
    def usable_equipment(self) -> Set[str]:
        return normalize_equipment(self.equipment) - normalize_equipment(self.failed_equipment)


@dataclass
class SpeakerInput:
    id: int
    speaker_code: str
    name: str
    expertise: str
    fee: float = 0.0
    is_available: bool = True
    is_backup: bool = False


@dataclass
class VolunteerInput:
    id: int
    volunteer_code: str
    name: str
    skills: List[str]
    availability_days: List[int]
    shift_start_minute: int
    shift_end_minute: int
    is_available: bool = True
    max_hours: float = 10.0


@dataclass
class EventInput:
    id: int
    event_code: str
    name: str
    category: str
    priority: int
    priority_label: str
    expected_attendees: int
    required_venue_capacity: int
    duration_minutes: int
    preferred_day: int
    preferred_start_minute: int
    min_volunteers: int
    required_equipment: List[str]
    required_skills: List[str]
    requires_speaker: bool
    speaker_expertise: Optional[str]
    preferred_speaker_id: Optional[int]
    operating_cost: float
    equipment_cost: float
    # Existing state (for preservation & immutability)
    status: str = "Planned"
    is_locked_completed: bool = False
    prev_venue_id: Optional[int] = None
    prev_day: Optional[int] = None
    prev_start_minute: Optional[int] = None
    prev_end_minute: Optional[int] = None
    prev_speaker_id: Optional[int] = None
    prev_volunteer_ids: List[int] = field(default_factory=list)


@dataclass
class ScheduledEventResult:
    event_id: int
    event_code: str
    event_name: str
    scheduled: bool
    status: str  # Completed, Scheduled, Moved, Cancelled
    venue_id: Optional[int] = None
    venue_code: Optional[str] = None
    venue_name: Optional[str] = None
    speaker_id: Optional[int] = None
    speaker_name: Optional[str] = None
    day: Optional[int] = None
    start_minute: Optional[int] = None
    end_minute: Optional[int] = None
    volunteer_ids: List[int] = field(default_factory=list)
    volunteer_codes: List[str] = field(default_factory=list)
    operating_cost: float = 0.0
    venue_cost: float = 0.0
    equipment_cost: float = 0.0
    speaker_cost: float = 0.0
    total_cost: float = 0.0
    change_type: str = "unchanged"
    reason: str = ""
    was_locked_completed: bool = False


@dataclass
class OptimizationResult:
    solver_status: str
    solver_time_ms: int
    available_budget: float
    total_spending: float
    remaining_funds: float
    assignments: List[ScheduledEventResult]
    events_scheduled: int
    events_completed: int
    events_moved: int
    events_cancelled: int
    unassigned_volunteer_ids: List[int]
    verification_report: dict
    rejected_venue_notes: List[str] = field(default_factory=list)


def _bucketize(day: int, start: int, end: int, step: int = 30) -> List[Tuple[int, int]]:
    return [(day, t) for t in range(start, end, step)]


def _speaker_compatible(event: EventInput, speaker: SpeakerInput) -> bool:
    if not speaker.is_available:
        return False
    if event.preferred_speaker_id == speaker.id:
        return True
    if not event.speaker_expertise:
        return True
    ev_exp = event.speaker_expertise.strip().lower()
    sp_exp = speaker.expertise.strip().lower()
    if ev_exp in sp_exp or sp_exp in ev_exp:
        return True
    # Allow keyword overlap
    ev_words = {w for w in ev_exp.replace("/", " ").replace("-", " ").split() if len(w) > 2}
    sp_words = {w for w in sp_exp.replace("/", " ").replace("-", " ").split() if len(w) > 2}
    if ev_words and (ev_words & sp_words):
        return True
    return False


def _explain_infeasibility(
    event: EventInput,
    venues: List[VenueInput],
    speakers: List[SpeakerInput],
    volunteers: List[VolunteerInput],
    available_budget: float,
    remaining_budget: float,
    extra_reason: Optional[str] = None,
) -> str:
    if extra_reason:
        return extra_reason

    reasons: List[str] = []
    req_eq = normalize_equipment(event.required_equipment)
    open_venues = [v for v in venues if v.is_available]
    if not open_venues:
        reasons.append("No venues are currently available.")
    else:
        cap_ok = [v for v in open_venues if v.capacity >= event.required_venue_capacity]
        if not cap_ok:
            max_cap = max(v.capacity for v in open_venues)
            reasons.append(
                f"No open venue meets required capacity of {event.required_venue_capacity} (max open capacity is {max_cap})."
            )
        else:
            eq_ok = [v for v in cap_ok if req_eq.issubset(v.usable_equipment)]
            if not eq_ok:
                reasons.append(
                    f"Capacity-eligible venues lack required equipment: {', '.join(sorted(req_eq))}."
                )
            else:
                min_cost = min(event.operating_cost + event.equipment_cost + v.operating_cost for v in eq_ok)
                if min_cost > remaining_budget + 1e-6:
                    reasons.append(
                        f"Budget constraint exceeded: minimum cost ₹{min_cost:,.0f} exceeds remaining available budget ₹{remaining_budget:,.0f} (total budget ₹{available_budget:,.0f})."
                    )

    if event.requires_speaker:
        sp_ok = [s for s in speakers if _speaker_compatible(event, s)]
        if not sp_ok:
            reasons.append(
                f"No available speaker matches expertise '{event.speaker_expertise or 'Required'}'."
            )

    avail_vols = [v for v in volunteers if v.is_available]
    if len(avail_vols) < event.min_volunteers:
        reasons.append(
            f"Insufficient available volunteers ({len(avail_vols)} available, {event.min_volunteers} required)."
        )

    if not reasons:
        reasons.append(
            "All compatible venue/time/speaker/volunteer slots are occupied by higher-priority events or excluded by the revised budget limit."
        )
    return " ".join(reasons)


def _solve_volunteer_assignment(
    scheduled_items: List[Tuple[EventInput, VenueInput, Optional[SpeakerInput], int, int, int]],
    locked_events: List[EventInput],
    volunteers: List[VolunteerInput],
    max_time_seconds: float = 5.0,
) -> Tuple[bool, Dict[int, List[int]], Optional[int]]:
    """
    Phase 2 CP-SAT solver for volunteer shifts.
    Returns (success, event_id -> [volunteer_ids], problematic_event_id_if_failed).
    """
    vol_map = {v.id: v for v in volunteers}
    assigned: Dict[int, List[int]] = {}
    locked_buckets_by_vol: Dict[int, Set[Tuple[int, int]]] = {v.id: set() for v in volunteers}
    locked_minutes_by_vol: Dict[int, int] = {v.id: 0 for v in volunteers}

    # Keep locked completed events untouched
    for ev in locked_events:
        if ev.prev_day is not None and ev.prev_start_minute is not None and ev.prev_end_minute is not None:
            v_ids = [vid for vid in ev.prev_volunteer_ids if vid in vol_map]
            assigned[ev.id] = v_ids
            bks = _bucketize(ev.prev_day, ev.prev_start_minute, ev.prev_end_minute)
            for vid in v_ids:
                locked_buckets_by_vol[vid].update(bks)
                locked_minutes_by_vol[vid] += (ev.prev_end_minute - ev.prev_start_minute)

    active_items = [item for item in scheduled_items if item[0].min_volunteers > 0]
    for item in scheduled_items:
        if item[0].min_volunteers == 0:
            assigned[item[0].id] = []

    if not active_items:
        return True, assigned, None

    model = cp_model.CpModel()
    z: Dict[Tuple[int, int], cp_model.IntVar] = {}
    vol_bucket_vars: Dict[Tuple[int, int, int], List[cp_model.IntVar]] = {}
    vol_duration_terms: Dict[int, List] = {v.id: [] for v in volunteers}
    vol_load_vars: Dict[int, List[cp_model.IntVar]] = {v.id: [] for v in volunteers}
    obj_terms = []

    # Check quick per-event eligibility
    for ev, venue, sp, day, start, end in active_items:
        ev_buckets = _bucketize(day, start, end)
        eligible_vols = []
        ev_skills = normalize_equipment(ev.required_skills)
        prev_set = set(ev.prev_volunteer_ids)

        for vol in volunteers:
            if not vol.is_available:
                continue
            if day not in (vol.availability_days or [1, 2]):
                continue
            if start < vol.shift_start_minute or end > vol.shift_end_minute:
                continue
            if any(b in locked_buckets_by_vol[vol.id] for b in ev_buckets):
                continue
            if (locked_minutes_by_vol[vol.id] + (end - start)) > int(vol.max_hours * 60):
                continue

            var = model.NewBoolVar(f"z_e{ev.id}_v{vol.id}")
            z[(ev.id, vol.id)] = var
            eligible_vols.append(var)
            vol_load_vars[vol.id].append(var)
            vol_duration_terms[vol.id].append((end - start) * var)

            for b_day, b_t in ev_buckets:
                vol_bucket_vars.setdefault((vol.id, b_day, b_t), []).append(var)

            # Objective weights: skill match + assignment continuity
            v_skills = normalize_equipment(vol.skills)
            skill_overlap = len(ev_skills & v_skills) if ev_skills else 0
            bonus = skill_overlap * 40 + (15 if vol.id in prev_set else 0)
            if bonus:
                obj_terms.append(bonus * var)

        if len(eligible_vols) < ev.min_volunteers:
            return False, {}, ev.id
        model.Add(sum(eligible_vols) == ev.min_volunteers)

    # No overlapping shifts
    for vars_at_t in vol_bucket_vars.values():
        if len(vars_at_t) > 1:
            model.Add(sum(vars_at_t) <= 1)

    # Max hours per volunteer
    for vol in volunteers:
        if vol_duration_terms[vol.id]:
            remaining_mins = max(0, int(vol.max_hours * 60) - locked_minutes_by_vol[vol.id])
            model.Add(sum(vol_duration_terms[vol.id]) <= remaining_mins)

    # Workload balance: penalize peak assignments per volunteer
    max_load = model.NewIntVar(0, len(active_items) + 5, "max_vol_load")
    for vol in volunteers:
        if vol_load_vars[vol.id]:
            model.Add(sum(vol_load_vars[vol.id]) <= max_load)
    obj_terms.append(-120 * max_load)

    model.Maximize(sum(obj_terms))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(1.0, max_time_seconds)
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Identify lowest priority scheduled event to relax if needed
        lowest = sorted(active_items, key=lambda it: (-it[0].priority, -it[0].min_volunteers))[0][0]
        return False, {}, lowest.id

    for ev, _, _, _, _, _ in active_items:
        assigned[ev.id] = [
            vol.id for vol in volunteers
            if (ev.id, vol.id) in z and solver.Value(z[(ev.id, vol.id)]) == 1
        ]
    return True, assigned, None


def verify_schedule(
    results: List[ScheduledEventResult],
    events: List[EventInput],
    venues: List[VenueInput],
    speakers: List[SpeakerInput],
    volunteers: List[VolunteerInput],
    available_budget: float,
) -> dict:
    """Independently audits all 10 hard scheduling constraints."""
    ev_map = {e.id: e for e in events}
    v_map = {v.id: v for v in venues}
    sp_map = {s.id: s for s in speakers}
    vol_map = {vl.id: vl for vl in volunteers}

    violations: List[dict] = []
    venue_occ: Dict[Tuple[int, int, int], str] = {}
    speaker_occ: Dict[Tuple[int, int, int], str] = {}
    vol_occ: Dict[Tuple[int, int, int], str] = {}

    total_spending = 0.0

    for r in results:
        ev = ev_map[r.event_id]

        # Completed-event immutability check
        if ev.is_locked_completed:
            if not r.scheduled or r.venue_id != ev.prev_venue_id or r.day != ev.prev_day or r.start_minute != ev.prev_start_minute:
                violations.append({
                    "type": "completed_event_modified",
                    "event_code": ev.event_code,
                    "detail": f"Locked completed event {ev.event_code} was modified.",
                })

        if not r.scheduled:
            continue

        total_spending += r.total_cost
        if ev.is_locked_completed:
            # Skip availability checks for already-finished historical events
            if r.venue_id is not None and r.day is not None and r.start_minute is not None and r.end_minute is not None:
                for b_day, b_t in _bucketize(r.day, r.start_minute, r.end_minute):
                    venue_occ[(r.venue_id, b_day, b_t)] = r.event_code
                for vid in r.volunteer_ids:
                    vol_occ[(vid, b_day, b_t)] = r.event_code
                if r.speaker_id is not None:
                    speaker_occ[(r.speaker_id, b_day, b_t)] = r.event_code
            continue

        # Venue checks
        venue = v_map.get(r.venue_id)
        if not venue:
            violations.append({"type": "missing_venue", "event_code": ev.event_code, "detail": "Assigned venue not found."})
            continue
        if not venue.is_available:
            violations.append({"type": "venue_closed", "event_code": ev.event_code, "detail": f"Venue {venue.venue_code} is closed."})
        if venue.capacity < ev.required_venue_capacity:
            violations.append({
                "type": "venue_capacity",
                "event_code": ev.event_code,
                "detail": f"Venue {venue.venue_code} capacity {venue.capacity} < required {ev.required_venue_capacity}.",
            })

        req_eq = normalize_equipment(ev.required_equipment)
        missing_eq = req_eq - venue.usable_equipment
        if missing_eq:
            violations.append({
                "type": "missing_equipment",
                "event_code": ev.event_code,
                "detail": f"Venue {venue.venue_code} missing equipment: {', '.join(sorted(missing_eq))}.",
            })

        # Duration check
        if r.start_minute is None or r.end_minute is None or (r.end_minute - r.start_minute) != ev.duration_minutes:
            violations.append({"type": "duration_mismatch", "event_code": ev.event_code, "detail": "Assigned duration does not match event duration."})

        # Venue overlap
        if r.day is not None and r.start_minute is not None and r.end_minute is not None:
            for b_day, b_t in _bucketize(r.day, r.start_minute, r.end_minute):
                key = (venue.id, b_day, b_t)
                if key in venue_occ:
                    violations.append({
                        "type": "venue_overlap",
                        "event_code": ev.event_code,
                        "detail": f"Venue {venue.venue_code} overlaps with {venue_occ[key]} on Day {b_day}.",
                    })
                venue_occ[key] = ev.event_code

        # Speaker checks
        if ev.requires_speaker:
            if r.speaker_id is None:
                violations.append({"type": "missing_speaker", "event_code": ev.event_code, "detail": "Event requires a speaker but none assigned."})
            else:
                sp = sp_map.get(r.speaker_id)
                if not sp or not sp.is_available:
                    violations.append({"type": "speaker_unavailable", "event_code": ev.event_code, "detail": "Assigned speaker is unavailable."})
                elif r.day is not None and r.start_minute is not None and r.end_minute is not None:
                    for b_day, b_t in _bucketize(r.day, r.start_minute, r.end_minute):
                        skey = (sp.id, b_day, b_t)
                        if skey in speaker_occ:
                            violations.append({
                                "type": "speaker_overlap",
                                "event_code": ev.event_code,
                                "detail": f"Speaker {sp.name} overlaps with {speaker_occ[skey]}.",
                            })
                        speaker_occ[skey] = ev.event_code

        # Volunteer checks
        if len(set(r.volunteer_ids)) < ev.min_volunteers:
            violations.append({
                "type": "insufficient_staffing",
                "event_code": ev.event_code,
                "detail": f"Only {len(set(r.volunteer_ids))} volunteers assigned; {ev.min_volunteers} required.",
            })
        for vid in r.volunteer_ids:
            vol = vol_map.get(vid)
            if not vol or not vol.is_available:
                violations.append({
                    "type": "volunteer_unavailable",
                    "event_code": ev.event_code,
                    "detail": f"Volunteer ID {vid} is unavailable.",
                })
            elif r.day is not None and r.start_minute is not None and r.end_minute is not None:
                if r.start_minute < vol.shift_start_minute or r.end_minute > vol.shift_end_minute:
                    violations.append({
                        "type": "volunteer_shift_window",
                        "event_code": ev.event_code,
                        "detail": f"Volunteer {vol.volunteer_code} outside shift window.",
                    })
                for b_day, b_t in _bucketize(r.day, r.start_minute, r.end_minute):
                    vkey = (vol.id, b_day, b_t)
                    if vkey in vol_occ:
                        violations.append({
                            "type": "volunteer_overlap",
                            "event_code": ev.event_code,
                            "detail": f"Volunteer {vol.volunteer_code} overlaps with {vol_occ[vkey]}.",
                        })
                    vol_occ[vkey] = ev.event_code

    # Budget check
    if total_spending > available_budget + 0.01:
        violations.append({
            "type": "budget_exceeded",
            "event_code": "FESTIVAL",
            "detail": f"Total spending ₹{total_spending:,.2f} exceeds available budget ₹{available_budget:,.2f}.",
        })

    return {
        "is_feasible": len(violations) == 0,
        "hard_violations": len(violations),
        "violations": violations,
        "verified_total_spending": round(total_spending, 2),
        "verified_available_budget": round(available_budget, 2),
        "verified_remaining_funds": round(available_budget - total_spending, 2),
        "checks_passed": [
            check for check, vtype in [
                ("no_venue_overlap", "venue_overlap"),
                ("no_volunteer_overlap", "volunteer_overlap"),
                ("sufficient_staffing", "insufficient_staffing"),
                ("venue_capacity", "venue_capacity"),
                ("duration_respected", "duration_mismatch"),
                ("equipment_matched", "missing_equipment"),
                ("speaker_available", "speaker_unavailable"),
                ("budget_respected", "budget_exceeded"),
                ("completed_immutable", "completed_event_modified"),
            ] if not any(v["type"] == vtype for v in violations)
        ],
    }


def optimize_schedule(
    events: List[EventInput],
    venues: List[VenueInput],
    speakers: List[SpeakerInput],
    volunteers: List[VolunteerInput],
    available_budget: float,
    days: int = 2,
    day_start_minute: int = 540,
    day_end_minute: int = 1200,
    slot_step_minutes: int = 60,
    max_time_seconds: float = 12.0,
    forced_cancelled_event_ids: Optional[Set[int]] = None,
    prefer_existing_assignments: bool = True,
) -> OptimizationResult:
    """
    Runs Google OR-Tools CP-SAT two-phase coupled optimization:
    Phase 1: Joint event selection + venue + time slot + speaker assignment under budget & capacity.
    Phase 2: Exact conflict-free volunteer shift assignment with workload balance.
    Loops if Phase 2 detects a staffing impossibility so only 100% feasible schedules are returned.
    """
    t0 = time.perf_counter()
    forced_cancelled = set(forced_cancelled_event_ids or set())
    venue_map = {v.id: v for v in venues}
    speaker_map = {s.id: s for s in speakers}
    vol_map = {v.id: v for v in volunteers}
    rejected_notes: List[str] = []

    locked_events = [e for e in events if e.is_locked_completed]
    active_events = [e for e in events if not e.is_locked_completed]

    # Calculate locked cost & occupied buckets
    locked_cost = 0.0
    locked_venue_buckets: Set[Tuple[int, int, int]] = set()
    locked_speaker_buckets: Set[Tuple[int, int, int]] = set()
    locked_vol_count_by_bucket: Dict[Tuple[int, int], int] = {}

    for ev in locked_events:
        v_cost = venue_map[ev.prev_venue_id].operating_cost if ev.prev_venue_id in venue_map else 0.0
        sp_cost = speaker_map[ev.prev_speaker_id].fee if ev.prev_speaker_id in speaker_map else 0.0
        locked_cost += ev.operating_cost + ev.equipment_cost + v_cost + sp_cost
        if ev.prev_day is not None and ev.prev_start_minute is not None and ev.prev_end_minute is not None:
            bks = _bucketize(ev.prev_day, ev.prev_start_minute, ev.prev_end_minute)
            for b_day, b_t in bks:
                if ev.prev_venue_id is not None:
                    locked_venue_buckets.add((ev.prev_venue_id, b_day, b_t))
                if ev.prev_speaker_id is not None:
                    locked_speaker_buckets.add((ev.prev_speaker_id, b_day, b_t))
                locked_vol_count_by_bucket[(b_day, b_t)] = (
                    locked_vol_count_by_bucket.get((b_day, b_t), 0) + len(ev.prev_volunteer_ids)
                )

    budget_int = max(0, int(math.floor(available_budget - locked_cost + 1e-6)))

    # Precompute available volunteer ceiling per atomic 30-min bucket
    avail_vol_by_bucket: Dict[Tuple[int, int], int] = {}
    for d in range(1, days + 1):
        for t in range(day_start_minute, day_end_minute, 30):
            cnt = sum(
                1 for vl in volunteers
                if vl.is_available
                and d in (vl.availability_days or [1, 2])
                and vl.shift_start_minute <= t
                and vl.shift_end_minute >= t + 30
            )
            avail_vol_by_bucket[(d, t)] = max(0, cnt - locked_vol_count_by_bucket.get((d, t), 0))

    # Build candidate reasons for rejected venues (for transparency / exact demo case)
    for ev in active_events:
        if ev.prev_venue_id and ev.prev_venue_id in venue_map and not venue_map[ev.prev_venue_id].is_available:
            closed_v = venue_map[ev.prev_venue_id]
            for v in venues:
                if v.is_available and v.capacity < ev.required_venue_capacity:
                    rejected_notes.append(
                        f"For {ev.event_code} ({ev.name}): Rejected {v.venue_code} ({v.name}, cap {v.capacity}) — below required capacity {ev.required_venue_capacity} after {closed_v.venue_code} closed."
                    )

    excluded_by_staffing: Set[int] = set()
    final_status = "OPTIMAL"
    scheduled_items: List[Tuple[EventInput, VenueInput, Optional[SpeakerInput], int, int, int]] = []
    vol_assignments: Dict[int, List[int]] = {}
    staffing_fail_reasons: Dict[int, str] = {}

    # Iterative coupling loop (usually finishes on iteration 1)
    for attempt in range(max(3, len(active_events) + 1)):
        model = cp_model.CpModel()
        # x[(ev_id, venue_id, day, start)] -> BoolVar
        x: Dict[Tuple[int, int, int, int], cp_model.IntVar] = {}
        ev_options: Dict[int, List[cp_model.IntVar]] = {}
        ev_sched_var: Dict[int, cp_model.IntVar] = {}
        # speaker y[(ev_id, sp_id)] -> BoolVar
        y: Dict[Tuple[int, int], cp_model.IntVar] = {}
        ev_sp_options: Dict[int, List[cp_model.IntVar]] = {}
        venue_bucket_terms: Dict[Tuple[int, int, int], List[cp_model.IntVar]] = {}
        vol_bucket_terms: Dict[Tuple[int, int], List] = {}
        budget_terms = []
        obj_terms = []

        # Map (ev_id, day, start) -> BoolVar sum across venues for speaker overlap
        ev_slot_active: Dict[Tuple[int, int, int], cp_model.IntVar] = {}
        slot_vars_by_ev: Dict[int, Dict[Tuple[int, int], List[cp_model.IntVar]]] = {}

        for ev in active_events:
            if ev.id in forced_cancelled or ev.id in excluded_by_staffing:
                continue

            req_eq = normalize_equipment(ev.required_equipment)
            compatible_venues = [
                v for v in venues
                if v.is_available
                and v.capacity >= ev.required_venue_capacity
                and req_eq.issubset(v.usable_equipment)
            ]
            if not compatible_venues:
                continue

            compatible_speakers: List[SpeakerInput] = []
            if ev.requires_speaker:
                compatible_speakers = [s for s in speakers if _speaker_compatible(ev, s)]
                if not compatible_speakers:
                    continue

            # Candidate start times: preferred + previous + regular grid
            candidate_starts: Dict[int, Set[int]] = {}
            for d in range(1, days + 1):
                starts = set()
                for s in range(day_start_minute, day_end_minute - ev.duration_minutes + 1, slot_step_minutes):
                    starts.add(s)
                if ev.preferred_day == d and day_start_minute <= ev.preferred_start_minute <= day_end_minute - ev.duration_minutes:
                    starts.add(ev.preferred_start_minute)
                if ev.prev_day == d and ev.prev_start_minute is not None and day_start_minute <= ev.prev_start_minute <= day_end_minute - ev.duration_minutes:
                    starts.add(ev.prev_start_minute)
                candidate_starts[d] = starts

            opts_for_ev: List[cp_model.IntVar] = []
            slot_vars_by_ev[ev.id] = {}
            base_w = PRIORITY_WEIGHTS.get(ev.priority, 2000) + 150

            # Precompute speaker fee minimum for quick pruning
            min_sp_fee = min((s.fee for s in compatible_speakers), default=0.0)

            for v in compatible_venues:
                base_cost = ev.operating_cost + ev.equipment_cost + v.operating_cost
                if int(math.ceil(base_cost + min_sp_fee)) > budget_int:
                    continue
                for d in range(1, days + 1):
                    for s in sorted(candidate_starts[d]):
                        e_end = s + ev.duration_minutes
                        bks = _bucketize(d, s, e_end)
                        # Locked venue conflict
                        if any((v.id, bd, bt) in locked_venue_buckets for bd, bt in bks):
                            continue
                        # Volunteer capacity ceiling check
                        if ev.min_volunteers > 0 and any(avail_vol_by_bucket.get((bd, bt), 0) < ev.min_volunteers for bd, bt in bks):
                            continue

                        var = model.NewBoolVar(f"x_e{ev.id}_v{v.id}_d{d}_s{s}")
                        x[(ev.id, v.id, d, s)] = var
                        opts_for_ev.append(var)
                        slot_vars_by_ev[ev.id].setdefault((d, s), []).append(var)

                        for bd, bt in bks:
                            venue_bucket_terms.setdefault((v.id, bd, bt), []).append(var)
                            if ev.min_volunteers > 0:
                                vol_bucket_terms.setdefault((bd, bt), []).append(ev.min_volunteers * var)

                        cost_int = int(math.ceil(base_cost))
                        budget_terms.append(cost_int * var)

                        # Objective value
                        val = base_w
                        if prefer_existing_assignments:
                            if ev.prev_venue_id == v.id:
                                val += 220
                            if ev.prev_day == d and ev.prev_start_minute == s:
                                val += 180
                        if ev.preferred_day == d and ev.preferred_start_minute == s:
                            val += 60
                        # Slight venue fit preference (don't waste 1000-seat hall on 50-person event)
                        waste = max(0, v.capacity - ev.required_venue_capacity)
                        val -= min(80, waste // 15)
                        # Small cost efficiency tie-breaker
                        val -= min(120, cost_int // 600)
                        obj_terms.append(val * var)

            if not opts_for_ev:
                continue

            ev_options[ev.id] = opts_for_ev
            sched_v = model.NewBoolVar(f"sched_e{ev.id}")
            ev_sched_var[ev.id] = sched_v
            model.Add(sum(opts_for_ev) == sched_v)

            # Speaker vars
            if ev.requires_speaker:
                sp_vars = []
                for sp in compatible_speakers:
                    sv = model.NewBoolVar(f"y_e{ev.id}_sp{sp.id}")
                    y[(ev.id, sp.id)] = sv
                    sp_vars.append(sv)
                    if sp.fee > 0:
                        budget_terms.append(int(math.ceil(sp.fee)) * sv)
                    if sp.id == ev.prev_speaker_id:
                        obj_terms.append(90 * sv)
                    elif sp.id == ev.preferred_speaker_id:
                        obj_terms.append(50 * sv)
                    elif not sp.is_backup:
                        obj_terms.append(20 * sv)
                ev_sp_options[ev.id] = sp_vars
                model.Add(sum(sp_vars) == sched_v)

                # Create slot active indicator for speaker overlap prevention
                for (d, s), vlist in slot_vars_by_ev[ev.id].items():
                    sa = model.NewBoolVar(f"sa_e{ev.id}_d{d}_s{s}")
                    model.Add(sum(vlist) == sa)
                    ev_slot_active[(ev.id, d, s)] = sa

        # Constraint: No venue overlap
        for vlist in venue_bucket_terms.values():
            if len(vlist) > 1:
                model.Add(sum(vlist) <= 1)

        # Constraint: Global volunteer bucket cap
        for (bd, bt), terms in vol_bucket_terms.items():
            cap = avail_vol_by_bucket.get((bd, bt), 0)
            model.Add(sum(terms) <= cap)

        # Constraint: Hard budget cap
        if budget_terms:
            model.Add(sum(budget_terms) <= budget_int)

        # Constraint: Speaker exclusivity across overlapping events
        speaker_bucket_terms: Dict[Tuple[int, int, int], List[cp_model.IntVar]] = {}
        for ev in active_events:
            if not ev.requires_speaker or ev.id not in ev_sp_options:
                continue
            for sp in speakers:
                if (ev.id, sp.id) not in y:
                    continue
                sp_var = y[(ev.id, sp.id)]
                for (d, s) in slot_vars_by_ev[ev.id].keys():
                    sa = ev_slot_active[(ev.id, d, s)]
                    bks = _bucketize(d, s, s + ev.duration_minutes)
                    # Check locked speaker conflict
                    if any((sp.id, bd, bt) in locked_speaker_buckets for bd, bt in bks):
                        model.Add(sp_var + sa <= 1)
                        continue
                    pair = model.NewBoolVar(f"sp_b_e{ev.id}_sp{sp.id}_d{d}_s{s}")
                    model.AddBoolAnd([sp_var, sa]).OnlyEnforceIf(pair)
                    model.AddBoolOr([sp_var.Not(), sa.Not()]).OnlyEnforceIf(pair.Not())
                    for bd, bt in bks:
                        speaker_bucket_terms.setdefault((sp.id, bd, bt), []).append(pair)

        for plist in speaker_bucket_terms.values():
            if len(plist) > 1:
                model.Add(sum(plist) <= 1)

        if obj_terms:
            model.Maximize(sum(obj_terms))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(2.0, max_time_seconds)
        solver.parameters.num_search_workers = 4
        status = solver.Solve(model)
        final_status = solver.StatusName(status)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            # Infeasible Phase 1 (should only happen if locked cost already exceeds budget)
            scheduled_items = []
            vol_assignments = {}
            break

        # Extract Phase 1 solution
        candidate_items: List[Tuple[EventInput, VenueInput, Optional[SpeakerInput], int, int, int]] = []
        for ev in active_events:
            chosen = None
            for (eid, vid, d, s), var in x.items():
                if eid == ev.id and solver.Value(var) == 1:
                    chosen = (vid, d, s)
                    break
            if chosen is None:
                continue
            vid, d, s = chosen
            chosen_sp = None
            if ev.requires_speaker:
                for sp in speakers:
                    if (ev.id, sp.id) in y and solver.Value(y[(ev.id, sp.id)]) == 1:
                        chosen_sp = sp
                        break
            candidate_items.append((ev, venue_map[vid], chosen_sp, d, s, s + ev.duration_minutes))

        # Run Phase 2 Volunteer Solver
        ok, vol_map_res, failing_ev_id = _solve_volunteer_assignment(
            candidate_items, locked_events, volunteers, max_time_seconds=5.0
        )
        if ok:
            scheduled_items = candidate_items
            vol_assignments = vol_map_res
            break

        # Tighten by excluding the unstaffable event and re-solving
        if failing_ev_id is not None and failing_ev_id not in excluded_by_staffing:
            excluded_by_staffing.add(failing_ev_id)
            staffing_fail_reasons[failing_ev_id] = (
                "Could not assign conflict-free qualified volunteers within shift windows and max hours."
            )
        else:
            break

    # Build final ScheduledEventResult list
    sched_by_ev: Dict[int, Tuple[EventInput, VenueInput, Optional[SpeakerInput], int, int, int]] = {
        it[0].id: it for it in scheduled_items
    }
    remaining_budget_after_sched = max(
        0.0,
        available_budget - locked_cost - sum(
            it[0].operating_cost + it[0].equipment_cost + it[1].operating_cost + (it[2].fee if it[2] else 0.0)
            for it in scheduled_items
        ),
    )

    results: List[ScheduledEventResult] = []
    assigned_vol_ids: Set[int] = set()
    events_moved = 0
    events_cancelled = 0
    events_completed = 0
    events_scheduled = 0

    for ev in events:
        if ev.is_locked_completed:
            v = venue_map.get(ev.prev_venue_id) if ev.prev_venue_id else None
            sp = speaker_map.get(ev.prev_speaker_id) if ev.prev_speaker_id else None
            v_ids = [vid for vid in ev.prev_volunteer_ids if vid in vol_map]
            assigned_vol_ids.update(v_ids)
            total_c = ev.operating_cost + ev.equipment_cost + (v.operating_cost if v else 0.0) + (sp.fee if sp else 0.0)
            events_completed += 1
            results.append(ScheduledEventResult(
                event_id=ev.id,
                event_code=ev.event_code,
                event_name=ev.name,
                scheduled=True,
                status="Completed",
                venue_id=v.id if v else None,
                venue_code=v.venue_code if v else None,
                venue_name=v.name if v else None,
                speaker_id=sp.id if sp else None,
                speaker_name=sp.name if sp else None,
                day=ev.prev_day,
                start_minute=ev.prev_start_minute,
                end_minute=ev.prev_end_minute,
                volunteer_ids=v_ids,
                volunteer_codes=[vol_map[vid].volunteer_code for vid in v_ids],
                operating_cost=ev.operating_cost,
                venue_cost=v.operating_cost if v else 0.0,
                equipment_cost=ev.equipment_cost,
                speaker_cost=sp.fee if sp else 0.0,
                total_cost=round(total_c, 2),
                change_type="completed_locked",
                reason="Completed event is frozen and preserved unchanged.",
                was_locked_completed=True,
            ))
            continue

        if ev.id in sched_by_ev:
            _, v, sp, day, start, end = sched_by_ev[ev.id]
            v_ids = vol_assignments.get(ev.id, [])
            assigned_vol_ids.update(v_ids)
            total_c = ev.operating_cost + ev.equipment_cost + v.operating_cost + (sp.fee if sp else 0.0)

            moved_venue = ev.prev_venue_id is not None and ev.prev_venue_id != v.id
            moved_time = ev.prev_day is not None and (ev.prev_day != day or ev.prev_start_minute != start)
            changed_speaker = ev.requires_speaker and ev.prev_speaker_id is not None and (sp is None or ev.prev_speaker_id != sp.id)

            if ev.prev_venue_id is None and ev.status == "Planned":
                change_type = "initial"
                ev_status = "Scheduled"
                reason = f"Scheduled at {v.name} ({v.venue_code}, cap {v.capacity}) for {format_slot(day, start, end)} with {len(v_ids)} volunteers."
            elif moved_venue or moved_time:
                change_type = "moved"
                ev_status = "Moved"
                events_moved += 1
                parts = []
                if moved_venue:
                    old_v = venue_map.get(ev.prev_venue_id)
                    parts.append(f"venue changed from {old_v.name if old_v else 'previous'} to {v.name} (cap {v.capacity})")
                if moved_time:
                    parts.append(f"time shifted from {format_slot(ev.prev_day, ev.prev_start_minute, ev.prev_end_minute)} to {format_slot(day, start, end)}")
                if changed_speaker and sp:
                    parts.append(f"speaker replaced with {sp.name}")
                reason = "Rescheduled: " + "; ".join(parts) + "."
            elif changed_speaker and sp:
                change_type = "reassigned_speaker"
                ev_status = "Moved"
                events_moved += 1
                old_sp = speaker_map.get(ev.prev_speaker_id)
                reason = f"Speaker reassigned from {old_sp.name if old_sp else 'cancelled speaker'} to backup {sp.name}; venue and time preserved."
            elif ev.status == "Cancelled":
                change_type = "restored"
                ev_status = "Scheduled"
                reason = f"Restored at {v.name} for {format_slot(day, start, end)}."
            else:
                change_type = "unchanged"
                ev_status = "Scheduled"
                reason = f"Kept at {v.name} for {format_slot(day, start, end)}."

            events_scheduled += 1
            results.append(ScheduledEventResult(
                event_id=ev.id,
                event_code=ev.event_code,
                event_name=ev.name,
                scheduled=True,
                status=ev_status,
                venue_id=v.id,
                venue_code=v.venue_code,
                venue_name=v.name,
                speaker_id=sp.id if sp else None,
                speaker_name=sp.name if sp else None,
                day=day,
                start_minute=start,
                end_minute=end,
                volunteer_ids=v_ids,
                volunteer_codes=[vol_map[vid].volunteer_code for vid in v_ids],
                operating_cost=ev.operating_cost,
                venue_cost=v.operating_cost,
                equipment_cost=ev.equipment_cost,
                speaker_cost=sp.fee if sp else 0.0,
                total_cost=round(total_c, 2),
                change_type=change_type,
                reason=reason,
                was_locked_completed=False,
            ))
        else:
            events_cancelled += 1
            extra = staffing_fail_reasons.get(ev.id)
            if ev.id in forced_cancelled:
                extra = "Cancelled by disruption or organizer constraint."
            reason = _explain_infeasibility(
                ev, venues, speakers, volunteers, available_budget, remaining_budget_after_sched, extra
            )
            results.append(ScheduledEventResult(
                event_id=ev.id,
                event_code=ev.event_code,
                event_name=ev.name,
                scheduled=False,
                status="Cancelled",
                operating_cost=ev.operating_cost,
                equipment_cost=ev.equipment_cost,
                total_cost=0.0,
                change_type="cancelled",
                reason=f"Cancelled: {reason}",
                was_locked_completed=False,
            ))

    verification = verify_schedule(results, events, venues, speakers, volunteers, available_budget)
    total_spending = verification["verified_total_spending"]
    remaining_funds = round(available_budget - total_spending, 2)
    unassigned_ids = [vl.id for vl in volunteers if vl.is_available and vl.id not in assigned_vol_ids]

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return OptimizationResult(
        solver_status=final_status,
        solver_time_ms=elapsed_ms,
        available_budget=round(available_budget, 2),
        total_spending=total_spending,
        remaining_funds=remaining_funds,
        assignments=results,
        events_scheduled=events_scheduled,
        events_completed=events_completed,
        events_moved=events_moved,
        events_cancelled=events_cancelled,
        unassigned_volunteer_ids=unassigned_ids,
        verification_report=verification,
        rejected_venue_notes=rejected_notes,
    )

