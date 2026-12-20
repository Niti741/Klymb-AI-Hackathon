from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)  # admin, organizer, viewer
    description = Column(String(255), nullable=True)
    permissions = Column(JSON, nullable=False, default=list)

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    phone = Column(String(40), nullable=True)
    organization = Column(String(150), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    preferences = Column(JSON, nullable=False, default=dict)
    hashed_password = Column(String(255), nullable=False)
    must_change_password = Column(Boolean, default=False, nullable=False)
    needs_onboarding = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    role = relationship("Role", back_populates="users")
    audit_logs = relationship("AuditLog", back_populates="actor")
    ai_credential = relationship("UserAICredential", back_populates="user", uselist=False, cascade="all, delete-orphan")


class Festival(Base):
    __tablename__ = "festivals"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(150), nullable=False)
    tagline = Column(String(255), nullable=True)
    festival_date = Column(String(40), nullable=True)
    currency = Column(String(10), nullable=False, default="INR")
    event_categories = Column(JSON, nullable=False, default=list)
    is_demo = Column(Boolean, default=False, nullable=False, index=True)
    owner_user_id = Column(Integer, nullable=True, index=True)
    status = Column(String(40), nullable=False, default="Planning")  # Planning, Live, Crisis Mode, Completed
    total_attendees = Column(Integer, nullable=False, default=5000)
    initial_budget = Column(Float, nullable=False, default=500000.0)
    revised_budget = Column(Float, nullable=False, default=500000.0)
    days = Column(Integer, nullable=False, default=2)
    day_start_minute = Column(Integer, nullable=False, default=540)   # 09:00
    day_end_minute = Column(Integer, nullable=False, default=1200)    # 20:00
    slot_step_minutes = Column(Integer, nullable=False, default=30)
    current_revision_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("initial_budget >= 0", name="ck_festival_initial_budget_nonneg"),
        CheckConstraint("revised_budget >= 0", name="ck_festival_revised_budget_nonneg"),
    )

    venues = relationship("Venue", back_populates="festival", cascade="all, delete-orphan")
    speakers = relationship("Speaker", back_populates="festival", cascade="all, delete-orphan")
    volunteers = relationship("Volunteer", back_populates="festival", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="festival", cascade="all, delete-orphan")
    sponsors = relationship("Sponsor", back_populates="festival", cascade="all, delete-orphan")
    transactions = relationship("BudgetTransaction", back_populates="festival", cascade="all, delete-orphan")
    disruptions = relationship("Disruption", back_populates="festival", cascade="all, delete-orphan")
    revisions = relationship("ScheduleRevision", back_populates="festival", cascade="all, delete-orphan")


class Venue(Base):
    __tablename__ = "venues"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    venue_code = Column(String(20), nullable=False, index=True)  # e.g., VEN-01
    name = Column(String(120), nullable=False)
    capacity = Column(Integer, nullable=False)
    location = Column(String(150), nullable=False)
    equipment = Column(JSON, nullable=False, default=list)
    failed_equipment = Column(JSON, nullable=False, default=list)
    operating_cost = Column(Float, nullable=False, default=0.0)
    status = Column(String(30), nullable=False, default="Available")  # Available, Occupied, Closed, Reserved
    is_available = Column(Boolean, default=True, nullable=False)
    notes = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("festival_id", "venue_code", name="uq_venue_code_per_fest"),
        CheckConstraint("capacity > 0", name="ck_venue_capacity_pos"),
        CheckConstraint("operating_cost >= 0", name="ck_venue_cost_nonneg"),
    )

    festival = relationship("Festival", back_populates="venues")
    assignments = relationship("EventAssignment", back_populates="venue")


class Speaker(Base):
    __tablename__ = "speakers"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    speaker_code = Column(String(20), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    expertise = Column(String(120), nullable=False)
    organization = Column(String(120), nullable=True)
    is_available = Column(Boolean, default=True, nullable=False)
    is_backup = Column(Boolean, default=False, nullable=False)
    fee = Column(Float, nullable=False, default=0.0)

    __table_args__ = (
        UniqueConstraint("festival_id", "speaker_code", name="uq_speaker_code_per_fest"),
    )

    festival = relationship("Festival", back_populates="speakers")


class Volunteer(Base):
    __tablename__ = "volunteers"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    volunteer_code = Column(String(20), nullable=False, index=True)  # VOL-01
    name = Column(String(120), nullable=False)
    email = Column(String(150), nullable=True)
    phone = Column(String(40), nullable=True)
    department = Column(String(80), nullable=True, default="Operations")
    responsibilities = Column(Text, nullable=True)
    account_status = Column(String(30), nullable=False, default="No Account")  # No Account, Active, Deactivated, Invited
    skills = Column(JSON, nullable=False, default=list)
    availability_days = Column(JSON, nullable=False, default=list)  # [1, 2]
    shift_start_minute = Column(Integer, nullable=False, default=540)
    shift_end_minute = Column(Integer, nullable=False, default=1200)
    is_available = Column(Boolean, default=True, nullable=False)
    max_hours = Column(Float, nullable=False, default=10.0)
    assignment_status = Column(String(30), nullable=False, default="Unassigned")  # Assigned, Unassigned, Unavailable

    __table_args__ = (
        UniqueConstraint("festival_id", "volunteer_code", name="uq_vol_code_per_fest"),
    )

    festival = relationship("Festival", back_populates="volunteers")
    shifts = relationship("VolunteerShift", back_populates="volunteer", cascade="all, delete-orphan")


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    event_code = Column(String(20), nullable=False, index=True)  # EVT-01
    name = Column(String(150), nullable=False)
    category = Column(String(60), nullable=False, index=True)
    description = Column(Text, nullable=True)
    priority = Column(Integer, nullable=False, default=3)  # 1=Critical, 2=High, 3=Medium, 4=Low (stored as weight-friendly or label)
    priority_label = Column(String(20), nullable=False, default="Medium")  # Critical, High, Medium, Low
    expected_attendees = Column(Integer, nullable=False)
    required_venue_capacity = Column(Integer, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    preferred_day = Column(Integer, nullable=False, default=1)
    preferred_start_minute = Column(Integer, nullable=False, default=540)
    min_volunteers = Column(Integer, nullable=False, default=1)
    required_equipment = Column(JSON, nullable=False, default=list)
    required_skills = Column(JSON, nullable=False, default=list)
    requires_speaker = Column(Boolean, default=False, nullable=False)
    speaker_expertise = Column(String(120), nullable=True)
    preferred_speaker_id = Column(Integer, ForeignKey("speakers.id", ondelete="SET NULL"), nullable=True)
    assigned_speaker_id = Column(Integer, ForeignKey("speakers.id", ondelete="SET NULL"), nullable=True)
    operating_cost = Column(Float, nullable=False, default=0.0)
    equipment_cost = Column(Float, nullable=False, default=0.0)
    # Scheduled / live fields
    status = Column(String(30), nullable=False, default="Planned", index=True)
    # Planned, Scheduled, In Progress, Completed, Moved, Cancelled, At Risk
    scheduled_day = Column(Integer, nullable=True)
    start_minute = Column(Integer, nullable=True)
    end_minute = Column(Integer, nullable=True)
    assigned_venue_id = Column(Integer, ForeignKey("venues.id", ondelete="SET NULL"), nullable=True)
    is_locked_completed = Column(Boolean, default=False, nullable=False)
    status_reason = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("festival_id", "event_code", name="uq_event_code_per_fest"),
        CheckConstraint("duration_minutes > 0", name="ck_event_duration_pos"),
        CheckConstraint("operating_cost >= 0", name="ck_event_cost_nonneg"),
        CheckConstraint("min_volunteers >= 0", name="ck_event_min_vol_nonneg"),
        Index("ix_events_fest_status", "festival_id", "status"),
    )

    festival = relationship("Festival", back_populates="events")
    assignments = relationship("EventAssignment", back_populates="event", cascade="all, delete-orphan")
    volunteer_shifts = relationship("VolunteerShift", back_populates="event", cascade="all, delete-orphan")


class VolunteerShift(Base):
    __tablename__ = "volunteer_shifts"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_id = Column(Integer, ForeignKey("schedule_revisions.id", ondelete="SET NULL"), nullable=True, index=True)
    day = Column(Integer, nullable=False)
    start_minute = Column(Integer, nullable=False)
    end_minute = Column(Integer, nullable=False)
    role_note = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    __table_args__ = (
        Index("ix_vol_shifts_active", "volunteer_id", "day", "is_active"),
    )

    volunteer = relationship("Volunteer", back_populates="shifts")
    event = relationship("Event", back_populates="volunteer_shifts")


class EventAssignment(Base):
    __tablename__ = "event_assignments"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True)
    speaker_id = Column(Integer, ForeignKey("speakers.id", ondelete="SET NULL"), nullable=True)
    revision_id = Column(Integer, ForeignKey("schedule_revisions.id", ondelete="SET NULL"), nullable=True, index=True)
    day = Column(Integer, nullable=True)
    start_minute = Column(Integer, nullable=True)
    end_minute = Column(Integer, nullable=True)
    total_cost = Column(Float, nullable=False, default=0.0)
    volunteer_ids = Column(JSON, nullable=False, default=list)
    status = Column(String(30), nullable=False, default="Scheduled")
    change_reason = Column(Text, nullable=True)
    is_current = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    event = relationship("Event", back_populates="assignments")
    venue = relationship("Venue", back_populates="assignments")


class Sponsor(Base):
    __tablename__ = "sponsors"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    sponsor_code = Column(String(20), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    tier = Column(String(40), nullable=False, default="Silver")  # Title, Platinum, Gold, Silver
    committed_amount = Column(Float, nullable=False)
    withdrawn_amount = Column(Float, nullable=False, default=0.0)
    status = Column(String(30), nullable=False, default="Active")  # Active, Partially Withdrawn, Withdrawn
    contact_name = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("festival_id", "sponsor_code", name="uq_sponsor_code_per_fest"),
    )

    festival = relationship("Festival", back_populates="sponsors")


class BudgetTransaction(Base):
    __tablename__ = "budget_transactions"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_code = Column(String(30), nullable=False, index=True)
    category = Column(String(60), nullable=False)  # Sponsor Income, Sponsor Withdrawal, Budget Reduction, Event Cost, Venue Cost, Equipment Cost, Adjustment, Other
    description = Column(Text, nullable=False)
    amount = Column(Float, nullable=False)  # positive for inflows/refunds, negative for outflows/withdrawals
    previous_budget = Column(Float, nullable=True)
    new_budget = Column(Float, nullable=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="SET NULL"), nullable=True)
    sponsor_id = Column(Integer, ForeignKey("sponsors.id", ondelete="SET NULL"), nullable=True)
    disruption_id = Column(Integer, ForeignKey("disruptions.id", ondelete="SET NULL"), nullable=True)
    recorded_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    festival = relationship("Festival", back_populates="transactions")


class Disruption(Base):
    __tablename__ = "disruptions"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    update_code = Column(String(30), nullable=False, index=True)  # UPD-001
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    disruption_type = Column(String(50), nullable=False, index=True)
    # speaker_cancellation, venue_closure, sponsor_withdrawal, budget_reduction, volunteer_shortage, equipment_failure, composite
    severity = Column(String(20), nullable=False, default="High")  # Low, Medium, High, Critical
    affected_resources = Column(JSON, nullable=False, default=dict)
    financial_impact = Column(Float, nullable=False, default=0.0)
    processing_status = Column(String(30), nullable=False, default="Pending")  # Pending, Processing, Processed, Failed
    sequence_order = Column(Integer, nullable=False, default=1)
    result_revision_id = Column(Integer, ForeignKey("schedule_revisions.id", ondelete="SET NULL"), nullable=True)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    festival = relationship("Festival", back_populates="disruptions")


class ScheduleRevision(Base):
    __tablename__ = "schedule_revisions"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number = Column(Integer, nullable=False)
    revision_code = Column(String(30), nullable=False, index=True)  # REV-001
    trigger_type = Column(String(50), nullable=False)  # initial_schedule, disruption, manual_reoptimize, demo_case, simulation_apply, reset
    trigger_description = Column(Text, nullable=False)
    parent_revision_id = Column(Integer, ForeignKey("schedule_revisions.id", ondelete="SET NULL"), nullable=True)
    solver_status = Column(String(40), nullable=False, default="OPTIMAL")
    solver_time_ms = Column(Integer, nullable=False, default=0)
    available_budget = Column(Float, nullable=False, default=0.0)
    total_spending = Column(Float, nullable=False, default=0.0)
    remaining_funds = Column(Float, nullable=False, default=0.0)
    events_scheduled = Column(Integer, nullable=False, default=0)
    events_completed = Column(Integer, nullable=False, default=0)
    events_moved = Column(Integer, nullable=False, default=0)
    events_cancelled = Column(Integer, nullable=False, default=0)
    events_at_risk = Column(Integer, nullable=False, default=0)
    unassigned_volunteers = Column(Integer, nullable=False, default=0)
    hard_violations = Column(Integer, nullable=False, default=0)
    score_total = Column(Float, nullable=False, default=0.0)
    changes_summary = Column(JSON, nullable=False, default=list)
    verification_report = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("festival_id", "revision_number", name="uq_rev_num_per_fest"),
    )

    festival = relationship("Festival", back_populates="revisions")
    snapshots = relationship("ScheduleSnapshot", back_populates="revision", cascade="all, delete-orphan")
    ai_explanations = relationship("AIExplanation", back_populates="revision", cascade="all, delete-orphan")


class ScheduleSnapshot(Base):
    __tablename__ = "schedule_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    revision_id = Column(Integer, ForeignKey("schedule_revisions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    event_code = Column(String(20), nullable=False)
    event_name = Column(String(150), nullable=False)
    venue_id = Column(Integer, nullable=True)
    venue_code = Column(String(20), nullable=True)
    venue_name = Column(String(120), nullable=True)
    speaker_id = Column(Integer, nullable=True)
    speaker_name = Column(String(120), nullable=True)
    day = Column(Integer, nullable=True)
    start_minute = Column(Integer, nullable=True)
    end_minute = Column(Integer, nullable=True)
    volunteer_ids = Column(JSON, nullable=False, default=list)
    volunteer_codes = Column(JSON, nullable=False, default=list)
    operating_cost = Column(Float, nullable=False, default=0.0)
    venue_cost = Column(Float, nullable=False, default=0.0)
    equipment_cost = Column(Float, nullable=False, default=0.0)
    total_cost = Column(Float, nullable=False, default=0.0)
    status = Column(String(30), nullable=False)
    was_locked_completed = Column(Boolean, default=False, nullable=False)
    change_type = Column(String(30), nullable=False, default="unchanged")  # unchanged, initial, moved, cancelled, reassigned_speaker, restored, completed_locked
    reason = Column(Text, nullable=True)

    revision = relationship("ScheduleRevision", back_populates="snapshots")


class AIExplanation(Base):
    __tablename__ = "ai_explanations"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_id = Column(Integer, ForeignKey("schedule_revisions.id", ondelete="CASCADE"), nullable=True, index=True)
    disruption_id = Column(Integer, ForeignKey("disruptions.id", ondelete="SET NULL"), nullable=True)
    source = Column(String(40), nullable=False, default="deterministic_fallback")  # nvidia_nim, deterministic_fallback
    model_name = Column(String(120), nullable=True)
    prompt_type = Column(String(50), nullable=False, default="revision_explanation")
    summary = Column(Text, nullable=False)
    detailed_explanation = Column(Text, nullable=False)
    recommendations = Column(JSON, nullable=False, default=list)
    financial_summary = Column(Text, nullable=True)
    risk_assessment = Column(String(30), nullable=True)
    raw_validated_payload = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    revision = relationship("ScheduleRevision", back_populates="ai_explanations")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_email = Column(String(255), nullable=False, default="system")
    action = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(50), nullable=True)
    description = Column(Text, nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    actor = relationship("User", back_populates="audit_logs")


class UserAICredential(Base):
    __tablename__ = "user_ai_credentials"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    provider = Column(String(40), nullable=False, default="nvidia_nim")
    base_url = Column(String(255), nullable=False, default="https://integrate.api.nvidia.com/v1")
    model_name = Column(String(150), nullable=False, default="nvidia/nemotron-3.5-lightning-30b-a3b")
    encrypted_api_key = Column(Text, nullable=False)
    masked_key = Column(String(60), nullable=False)
    connection_status = Column(String(40), nullable=False, default="not_tested")  # connected, not_configured, auth_failed, rate_limited, service_unavailable, timeout
    last_connected_at = Column(DateTime(timezone=True), nullable=True)
    last_tested_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="ai_credential")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)  # NULL = broadcast to festival organizers
    audience_role = Column(String(30), nullable=False, default="organizer")  # organizer, volunteer, all
    category = Column(String(50), nullable=False, index=True)
    # venue_closure, speaker_cancellation, budget_change, volunteer_shortage, event_moved, event_cancelled, ai_failure, scheduling_conflict, system
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(20), nullable=False, default="info")  # info, warning, critical, success
    link_path = Column(String(120), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    is_archived = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class FestivalRule(Base):
    __tablename__ = "festival_rules"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(40), nullable=False, index=True)  # attendee, volunteer, organizer, event
    rule_code = Column(String(30), nullable=False)
    title = Column(String(160), nullable=False)
    summary = Column(String(300), nullable=False)
    details = Column(Text, nullable=False)
    tooltip = Column(String(255), nullable=True)
    is_mandatory = Column(Boolean, default=True, nullable=False)
    version = Column(Integer, default=1, nullable=False)
    updated_by = Column(String(120), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("festival_id", "rule_code", name="uq_rule_code_per_fest"),
    )


class RuleAcknowledgement(Base):
    __tablename__ = "rule_acknowledgements"

    id = Column(Integer, primary_key=True, index=True)
    festival_id = Column(Integer, ForeignKey("festivals.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(40), nullable=False, default="volunteer")
    acknowledged_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("festival_id", "user_id", "category", name="uq_rule_ack"),
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


