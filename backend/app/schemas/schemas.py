from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class EventCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    category: str = Field(..., min_length=2, max_length=60)
    description: Optional[str] = ""
    priority_label: str = Field(default="Medium")
    expected_attendees: int = Field(..., gt=0, le=10000)
    required_venue_capacity: Optional[int] = Field(default=None, gt=0)
    duration_minutes: int = Field(..., ge=30, le=360)
    preferred_day: int = Field(default=1, ge=1, le=5)
    preferred_start_minute: int = Field(default=540, ge=540, le=1170)
    min_volunteers: int = Field(default=1, ge=0, le=25)
    required_equipment: List[str] = Field(default_factory=list)
    required_skills: List[str] = Field(default_factory=list)
    requires_speaker: bool = False
    speaker_expertise: Optional[str] = None
    operating_cost: float = Field(default=5000.0, ge=0)
    equipment_cost: float = Field(default=0.0, ge=0)


class EventUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    category: Optional[str] = None
    priority_label: Optional[str] = None
    expected_attendees: Optional[int] = Field(default=None, gt=0)
    required_venue_capacity: Optional[int] = Field(default=None, gt=0)
    duration_minutes: Optional[int] = Field(default=None, ge=30, le=360)
    min_volunteers: Optional[int] = Field(default=None, ge=0)
    required_equipment: Optional[List[str]] = None
    operating_cost: Optional[float] = Field(default=None, ge=0)
    equipment_cost: Optional[float] = Field(default=None, ge=0)
    cost_change_reason: Optional[str] = None


class VenueStatusUpdate(BaseModel):
    is_available: bool
    reason: Optional[str] = "Manual organizer update"


class VolunteerAvailabilityUpdate(BaseModel):
    is_available: bool
    reason: Optional[str] = "Manual organizer update"


class BudgetAdjustRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=60)
    description: str = Field(..., min_length=3, max_length=500)
    amount: float = Field(..., description="Negative for reduction/expense, positive for addition/refund.")


class EventCostAdjustRequest(BaseModel):
    operating_cost: Optional[float] = Field(default=None, ge=0)
    equipment_cost: Optional[float] = Field(default=None, ge=0)
    reason: str = Field(..., min_length=3, max_length=300)


class DisruptionSubmitRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=5, max_length=1000)
    disruption_type: str = Field(
        ...,
        description="speaker_cancellation, venue_closure, sponsor_withdrawal, budget_reduction, volunteer_shortage, equipment_failure, composite",
    )
    severity: str = Field(default="High")
    affected_resources: Dict[str, Any] = Field(default_factory=dict)
    financial_impact: float = Field(default=0.0, ge=0.0)


class SimulationRunRequest(BaseModel):
    scenario_type: str = Field(
        ...,
        description="venue_closure, volunteer_shortage, budget_reduction, speaker_cancellation, sponsor_withdrawal",
    )
    params: Dict[str, Any] = Field(default_factory=dict)


class SimulationApplyRequest(BaseModel):
    scenario_type: str
    params: Dict[str, Any] = Field(default_factory=dict)
    confirm: bool = Field(default=False, description="Must be true to apply a simulated scenario to the live schedule.")


class AIClassifyRequest(BaseModel):
    description: str = Field(..., min_length=5, max_length=1000)


class AIQARequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


class FestivalSettingsUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    tagline: Optional[str] = None
    total_attendees: Optional[int] = Field(default=None, gt=0)

