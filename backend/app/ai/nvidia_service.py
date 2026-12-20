from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import httpx
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.security.crypto import decrypt_secret, mask_api_key

logger = logging.getLogger("festrescue.ai")

CURATED_FALLBACK_MODELS = [
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-bolt-e4b",
    "nvidia/nemotron-3-ultra-550b-a55b",
    "qwen/qwen4-35b-a3b",
    "z-ai/glm-5.3-flash",
    "minimaxai/minimax-m3.1-flash",
]


class CrisisClassificationOutput(BaseModel):
    disruption_type: str = Field(...)
    severity: str = Field(default="High")
    summary: str
    affected_keywords: List[str] = Field(default_factory=list)
    estimated_financial_impact: float = Field(default=0.0, ge=0.0)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class RevisionExplanationOutput(BaseModel):
    summary: str
    detailed_explanation: str
    financial_summary: str
    risk_assessment: str = Field(default="Medium")
    recommendations: List[str] = Field(default_factory=list)


class AIQAResponse(BaseModel):
    answer: str
    source: str
    model_name: Optional[str] = None
    ai_available: bool
    connection_status: str = "not_configured"
    caveat: str = "Hard scheduling constraints and budget caps are strictly enforced by Google OR-Tools CP-SAT, not the LLM."


VALID_DISRUPTION_TYPES = {
    "speaker_cancellation",
    "venue_closure",
    "sponsor_withdrawal",
    "budget_reduction",
    "volunteer_shortage",
    "equipment_failure",
    "composite",
}
VALID_SEVERITIES = {"Low", "Medium", "High", "Critical"}
VALID_RISKS = {"Low", "Medium", "High", "Critical"}


def _extract_json_object(text: str) -> Optional[dict]:
    """Extracts the first valid JSON object from LLM text, stripping code fences or think blocks."""
    cleaned = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL | re.IGNORECASE).strip()
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL).strip()
    for candidate in (fenced, cleaned):
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            return None
    return None


def _classify_httpx_error(exc: Exception) -> tuple[str, str]:
    """Maps network/HTTP errors into clean V2 connection states without leaking secrets."""
    if isinstance(exc, httpx.TimeoutException):
        return "timeout", "AI request timed out. Falling back to deterministic engine."
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return "auth_failed", f"NVIDIA API authentication failed (HTTP {code}). Check your API key."
        if code == 429:
            return "rate_limited", "NVIDIA API rate limit reached (HTTP 429). Please retry shortly."
        if code in (404, 410):
            return "service_unavailable", f"Selected model is unavailable or retired (HTTP {code}). Select an active model in Settings."
        return "service_unavailable", f"NVIDIA API returned HTTP {code}. Using deterministic fallback."
    return "service_unavailable", "Unable to reach NVIDIA API service. Using deterministic fallback."


class NvidiaAIService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        credential_source: str = "system",
    ):
        s = get_settings()
        self.api_key = (api_key if api_key is not None else s.nvidia_api_key).strip()
        self.base_url = (base_url if base_url is not None else s.nvidia_base_url).rstrip("/")
        self.model = (model if model is not None else s.nvidia_model).strip()
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else s.nvidia_timeout_seconds
        self.credential_source = credential_source  # "personal", "system", "none"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def status_info(self) -> dict:
        return {
            "configured": self.is_configured,
            "credential_source": self.credential_source if self.is_configured else "none",
            "provider": "NVIDIA NIM",
            "base_url": self.base_url,
            "model": self.model,
            "masked_key": mask_api_key(self.api_key) if self.is_configured else None,
            "mode": "live" if self.is_configured else "deterministic_fallback",
            "connection_status": "configured" if self.is_configured else "not_configured",
            "message": (
                f"AI service configured ({self.credential_source} credential, model {self.model})."
                if self.is_configured
                else "No API key configured. Running with deterministic fallback explanations; OR-Tools optimization remains fully operational."
            ),
        }

    def check_health(self) -> dict:
        """Performs a live authenticated health ping against NVIDIA NIM and returns an explicit connection state."""
        checked_at = datetime.now(timezone.utc).isoformat()
        if not self.is_configured:
            return {
                "status": "not_configured",
                "configured": False,
                "credential_source": "none",
                "provider": "NVIDIA NIM",
                "model": self.model,
                "base_url": self.base_url,
                "masked_key": None,
                "latency_ms": None,
                "checked_at": checked_at,
                "message": "No API key configured. Configure a personal key in Settings → AI Integrations or set the server environment key.",
            }
        import time
        t0 = time.perf_counter()
        try:
            content = self._call_chat_completions(
                "You are a health check responder.",
                "Reply with only OK.",
                temperature=0.0,
                max_tokens=32,
                timeout=min(self.timeout_seconds, 15.0),
            )
            ms = int((time.perf_counter() - t0) * 1000)
            return {
                "status": "connected",
                "configured": True,
                "credential_source": self.credential_source,
                "provider": "NVIDIA NIM",
                "model": self.model,
                "base_url": self.base_url,
                "masked_key": mask_api_key(self.api_key),
                "latency_ms": ms,
                "checked_at": checked_at,
                "message": f"Connected to {self.model} in {ms} ms ({content.strip()[:24]}).",
            }
        except Exception as exc:
            ms = int((time.perf_counter() - t0) * 1000)
            state, msg = _classify_httpx_error(exc)
            return {
                "status": state,
                "configured": True,
                "credential_source": self.credential_source,
                "provider": "NVIDIA NIM",
                "model": self.model,
                "base_url": self.base_url,
                "masked_key": mask_api_key(self.api_key),
                "latency_ms": ms,
                "checked_at": checked_at,
                "message": msg,
            }

    def list_models(self) -> List[str]:
        if not self.is_configured:
            return CURATED_FALLBACK_MODELS
        try:
            with httpx.Client(timeout=10.0) as client:
                r = client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                r.raise_for_status()
                ids = [x["id"] for x in r.json().get("data", []) if isinstance(x, dict) and "id" in x]
                filtered = [
                    i for i in ids
                    if not any(k in i.lower() for k in ("embed", "rerank", "guard", "parse", "ocr", "translate", "reward", "clip", "detector"))
                ]
                # Ensure default verified fast model stays at the top
                preferred = "nvidia/nemotron-3.5-lightning-30b-a3b"
                if preferred in filtered:
                    filtered.remove(preferred)
                    filtered.insert(0, preferred)
                return filtered or CURATED_FALLBACK_MODELS
        except Exception:
            return CURATED_FALLBACK_MODELS

    def _call_chat_completions(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 900,
        timeout: Optional[float] = None,
    ) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        # Disable verbose reasoning tokens on Nemotron reasoning models for fast deterministic JSON/chat output
        if "nemotron" in self.model.lower():
            payload["chat_template_kwargs"] = {"enable_thinking": False}

        with httpx.Client(timeout=timeout or self.timeout_seconds) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code == 400 and "chat_template_kwargs" in payload:
                payload.pop("chat_template_kwargs", None)
                resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices")
            if not choices or not isinstance(choices, list):
                raise ValueError("Invalid NVIDIA NIM response format: missing choices.")
            msg = choices[0].get("message", {}) or {}
            content = msg.get("content") or ""
            cleaned = re.sub(r"<think>.*?</think>", "", str(content), flags=re.DOTALL | re.IGNORECASE).strip()
            if not cleaned:
                raise ValueError("Invalid NVIDIA NIM response format: empty content.")
            return cleaned

    def _fallback_classify(self, description: str) -> dict:
        low = description.lower()
        hits = []
        if any(k in low for k in ("speaker", "keynote", "guest", "judge", "cancelled talk", "flight")):
            hits.append("speaker_cancellation")
        if any(k in low for k in ("venue", "hall", "auditorium", "room", "closed", "shutdown", "flood", "rain", "leak")):
            hits.append("venue_closure")
        if any(k in low for k in ("sponsor", "withdraw", "funding pulled", "backed out")):
            hits.append("sponsor_withdrawal")
        if any(k in low for k in ("budget", "cut", "reduction", "shortfall", "funds", "lakh")):
            hits.append("budget_reduction")
        if any(k in low for k in ("volunteer", "staff", "shortage", "absent", "sick", "crew")):
            hits.append("volunteer_shortage")
        if any(k in low for k in ("equipment", "projector", "mic", "audio", "sound", "stage", "power", "generator")):
            hits.append("equipment_failure")

        dtype = "composite" if len(hits) > 1 or not hits else hits[0]
        amount = 0.0
        lakh_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac)", low)
        if lakh_match:
            amount = float(lakh_match.group(1)) * 100000.0
        else:
            rs_match = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+)", low)
            if rs_match:
                amount = float(rs_match.group(1).replace(",", ""))

        severity = "Critical" if dtype in ("composite", "venue_closure", "sponsor_withdrawal") or amount >= 100000 else "High"
        return {
            "disruption_type": dtype,
            "severity": severity,
            "summary": f"Classified as {dtype.replace('_', ' ')} via deterministic rules.",
            "affected_keywords": hits,
            "estimated_financial_impact": amount,
            "confidence": 0.78 if hits else 0.45,
            "source": "deterministic_fallback",
            "model_name": None,
        }

    def classify_disruption(self, description: str) -> dict:
        if not self.is_configured:
            return self._fallback_classify(description)

        system_prompt = (
            "You are FestRescue AI's incident classifier. Respond ONLY with a valid JSON object matching:\n"
            '{"disruption_type": "speaker_cancellation|venue_closure|sponsor_withdrawal|budget_reduction|volunteer_shortage|equipment_failure|composite", '
            '"severity": "Low|Medium|High|Critical", "summary": "...", "affected_keywords": ["..."], '
            '"estimated_financial_impact": 0, "confidence": 0.9}'
        )
        try:
            raw = self._call_chat_completions(system_prompt, f"Incident report:\n{description}", temperature=0.1, max_tokens=500)
            parsed = _extract_json_object(raw)
            if not parsed:
                raise ValueError("Model response did not contain valid JSON.")
            validated = CrisisClassificationOutput.model_validate(parsed)
            if validated.disruption_type not in VALID_DISRUPTION_TYPES:
                validated.disruption_type = "composite"
            if validated.severity not in VALID_SEVERITIES:
                validated.severity = "High"
            out = validated.model_dump()
            out["source"] = "nvidia_nim"
            out["model_name"] = self.model
            return out
        except (httpx.HTTPError, ValueError, ValidationError, KeyError) as exc:
            logger.warning("NVIDIA NIM classify fallback triggered: %s", type(exc).__name__)
            fb = self._fallback_classify(description)
            fb["fallback_reason"] = _classify_httpx_error(exc)[1] if isinstance(exc, httpx.HTTPError) else f"AI fallback: {type(exc).__name__}"
            return fb

    def _fallback_explain_revision(self, context: Dict[str, Any]) -> dict:
        trigger = context.get("trigger_description", "Schedule update")
        scheduled = context.get("events_scheduled", 0)
        completed = context.get("events_completed", 0)
        moved = context.get("events_moved", 0)
        cancelled = context.get("events_cancelled", 0)
        avail = context.get("available_budget", 0.0)
        spent = context.get("total_spending", 0.0)
        rem = context.get("remaining_funds", 0.0)
        unassigned = context.get("unassigned_volunteers", 0)
        violations = context.get("hard_violations", 0)
        changes = context.get("changes", [])

        risk = "Low"
        if violations > 0 or cancelled >= 5:
            risk = "Critical"
        elif cancelled >= 2 or rem < avail * 0.05:
            risk = "High"
        elif moved >= 3 or cancelled == 1:
            risk = "Medium"

        summary = (
            f"OR-Tools re-optimized the festival schedule in response to: {trigger}. "
            f"{completed} completed event(s) stayed frozen, {scheduled} upcoming event(s) are feasibly scheduled "
            f"({moved} moved/adjusted), and {cancelled} cancelled. Hard violations: {violations}."
        )
        change_lines = [f"- {ch.get('event_code')} ({ch.get('event_name')}): {ch.get('reason')}" for ch in changes[:8]]
        if not change_lines:
            change_lines.append("- No event reassignments were required; existing allocations remain optimal and feasible.")

        detailed = (
            f"Trigger: {trigger}\n\n"
            f"Solver outcome: {context.get('solver_status', 'OPTIMAL')} in {context.get('solver_time_ms', 0)} ms.\n"
            f"Key schedule decisions:\n" + "\n".join(change_lines) + "\n\n"
            f"Resource posture: {unassigned} available volunteer(s) remain in reserve for rapid incident response."
        )
        financial_summary = (
            f"Available budget: ₹{avail:,.0f}. Total committed spending: ₹{spent:,.0f} "
            f"({(spent / max(1.0, avail)) * 100:.1f}% utilized). Remaining reserve: ₹{rem:,.0f}."
        )
        recs = []
        if cancelled > 0:
            recs.append(f"Review the {cancelled} cancelled event(s) for optional low-cost virtual or merged formats.")
        if rem < avail * 0.08:
            recs.append("Maintain spending freeze on discretionary equipment until contingency reserve exceeds 10%.")
        if unassigned >= 5:
            recs.append(f"Deploy up to {min(5, unassigned)} standby volunteers to high-traffic venues as crowd-flow buffer.")
        if moved > 0:
            recs.append(f"Broadcast alerts to attendees and volunteers regarding the {moved} rescheduled/relocated event(s).")
        if not recs:
            recs.append("Schedule is stable and feasible; continue live attendance and budget monitoring.")

        return {
            "summary": summary,
            "detailed_explanation": detailed,
            "financial_summary": financial_summary,
            "risk_assessment": risk,
            "recommendations": recs,
            "source": "deterministic_fallback",
            "model_name": None,
        }

    def explain_revision(self, context: Dict[str, Any]) -> dict:
        if not self.is_configured:
            return self._fallback_explain_revision(context)

        system_prompt = (
            "You are FestRescue AI, an expert college festival operations analyst. "
            "Explain the ALREADY SOLVED OR-Tools CP-SAT schedule revision accurately. "
            "Do NOT invent assignments or contradict the provided numbers. "
            "Respond ONLY with a valid JSON object matching:\n"
            '{"summary": "2 sentences", "detailed_explanation": "...", "financial_summary": "...", '
            '"risk_assessment": "Low|Medium|High|Critical", "recommendations": ["rec 1", "rec 2"]}'
        )
        user_prompt = "Verified schedule revision data:\n" + json.dumps(context, default=str)[:4500]
        try:
            raw = self._call_chat_completions(system_prompt, user_prompt, temperature=0.2, max_tokens=900)
            parsed = _extract_json_object(raw)
            if not parsed:
                raise ValueError("Model output missing valid JSON object.")
            validated = RevisionExplanationOutput.model_validate(parsed)
            if validated.risk_assessment not in VALID_RISKS:
                validated.risk_assessment = "Medium"
            out = validated.model_dump()
            out["source"] = "nvidia_nim"
            out["model_name"] = self.model
            return out
        except (httpx.HTTPError, ValueError, ValidationError, KeyError) as exc:
            logger.warning("NVIDIA NIM explain fallback triggered: %s", type(exc).__name__)
            fb = self._fallback_explain_revision(context)
            fb["fallback_reason"] = _classify_httpx_error(exc)[1] if isinstance(exc, httpx.HTTPError) else f"AI fallback: {type(exc).__name__}"
            return fb

    def answer_question(self, question: str, festival_context: Dict[str, Any], role: str = "organizer") -> dict:
        if not self.is_configured:
            return self._fallback_answer(question, festival_context, role=role, status="not_configured")

        privacy_rule = (
            "You are assisting a VOLUNTEER. NEVER reveal budgets, sponsors, fees, or private organizer details."
            if role == "volunteer"
            else "You are assisting a festival organizer."
        )
        system_prompt = (
            f"You are FestRescue AI Operations Assistant. {privacy_rule} "
            "Answer concisely (2-5 clear sentences or bullet points) using ONLY the verified JSON data below. "
            "Never invent numbers or suggest bypassing hard scheduling constraints."
        )
        user_prompt = (
            f"Verified festival state:\n{json.dumps(festival_context, default=str)[:5500]}\n\n"
            f"Question: {question}"
        )
        try:
            raw = self._call_chat_completions(system_prompt, user_prompt, temperature=0.2, max_tokens=600)
            return AIQAResponse(
                answer=raw.strip(),
                source="nvidia_nim",
                model_name=self.model,
                ai_available=True,
                connection_status="connected",
            ).model_dump()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            state, msg = _classify_httpx_error(exc)
            logger.warning("NVIDIA NIM QA fallback triggered (%s): %s", state, type(exc).__name__)
            fb = self._fallback_answer(question, festival_context, role=role, status=state)
            fb["answer"] = f"({msg}) {fb['answer']}"
            return fb

    def _fallback_answer(self, question: str, ctx: Dict[str, Any], role: str = "organizer", status: str = "not_configured") -> dict:
        q = question.lower()
        if role == "volunteer":
            if any(k in q for k in ("budget", "money", "fund", "sponsor", "cost", "rupee", "fee", "salary")):
                ans = "Financial and sponsor details are restricted to Festival Organizers and Super Admins. I can help you with your assigned events, shift timings, venue locations, or volunteer guidelines."
            elif any(k in q for k in ("shift", "event", "assigned", "venue", "where", "when")):
                shifts = ctx.get("my_shifts", [])
                if shifts:
                    lines = [f"{s['event_code']} ({s['event_name']}) at {s['venue']} — {s['slot']}" for s in shifts[:6]]
                    ans = "Your assigned shifts: " + "; ".join(lines) + "."
                else:
                    ans = "You are currently in the standby reserve pool with no active event shift assignments."
            else:
                ans = f"Hi {ctx.get('volunteer_name', 'Volunteer')}! You have {len(ctx.get('my_shifts', []))} active shift assignment(s). Please report 20 minutes prior to each shift and review the Policies & Guidelines tab."
            return AIQAResponse(answer=ans, source="deterministic_fallback", model_name=None, ai_available=False, connection_status=status).model_dump()

        if any(k in q for k in ("200", "accommodate", "capacity", "more attendees", "add attendees")):
            open_big = ctx.get("venues_capacity_200_plus", [])
            ans = (
                f"{len(open_big)} open venue(s) can accommodate 200+ attendees: "
                + (", ".join(open_big) if open_big else "None currently open.")
                + f" Remaining budget is ₹{ctx.get('remaining_funds', 0):,.0f}; run the Simulation Lab to test adding a new 200-seat event safely."
            )
        elif any(k in q for k in ("closed", "venue closure", "affected")):
            closed = ctx.get("closed_venues", [])
            moved = ctx.get("moved_events_list", [])
            ans = (
                f"Closed venues ({len(closed)}): {', '.join(closed) if closed else 'None'}. "
                f"Moved/affected events ({len(moved)}): {', '.join(moved[:8]) if moved else 'None'}."
            )
        elif any(k in q for k in ("sponsor", "withdraw", "financial")):
            ans = (
                f"Initial budget was ₹{ctx.get('initial_budget', 0):,.0f}; revised available budget is ₹{ctx.get('revised_budget', 0):,.0f}. "
                f"Total committed spending is ₹{ctx.get('total_spending', 0):,.0f}, leaving ₹{ctx.get('remaining_funds', 0):,.0f} remaining. "
                f"Cancelled events: {ctx.get('cancelled_events', 0)}."
            )
        elif any(k in q for k in ("budget", "money", "fund", "spend", "cost", "rupee")):
            ans = (
                f"Available budget is ₹{ctx.get('revised_budget', 0):,.0f} (initial ₹{ctx.get('initial_budget', 0):,.0f}). "
                f"Total committed spending is ₹{ctx.get('total_spending', 0):,.0f}, leaving ₹{ctx.get('remaining_funds', 0):,.0f} remaining."
            )
        elif any(k in q for k in ("volunteer", "staff", "unassigned")):
            uv = ctx.get("unassigned_volunteer_codes", [])
            ans = (
                f"There are {ctx.get('total_volunteers', 0)} volunteers total ({ctx.get('available_volunteers', 0)} available). "
                f"{ctx.get('unassigned_volunteers', 0)} are currently unassigned reserve"
                + (f": {', '.join(uv[:10])}{'...' if len(uv) > 10 else ''}." if uv else ".")
            )
        elif any(k in q for k in ("risk", "cancel", "saved")):
            ans = (
                f"Currently {ctx.get('saved_events', 0)} events are saved/feasible ({ctx.get('completed_events', 0)} completed frozen), "
                f"{ctx.get('moved_events', 0)} moved, and {ctx.get('cancelled_events', 0)} cancelled"
                + (f" ({', '.join(ctx.get('cancelled_events_list', [])[:6])})." if ctx.get("cancelled_events_list") else ".")
            )
        else:
            ans = (
                f"Festival status is '{ctx.get('status', 'Planning')}': {ctx.get('completed_events', 0)} completed (frozen), "
                f"{ctx.get('scheduled_events', 0)} scheduled, {ctx.get('moved_events', 0)} moved, and "
                f"{ctx.get('cancelled_events', 0)} cancelled. Remaining funds: ₹{ctx.get('remaining_funds', 0):,.0f}. "
                f"Evaluation score: {ctx.get('score_total', 0):.1f}/100."
            )
        return AIQAResponse(
            answer=ans,
            source="deterministic_fallback",
            model_name=None,
            ai_available=False,
            connection_status=status,
        ).model_dump()


def get_ai_service(user: Optional[Any] = None, db: Optional[Session] = None) -> NvidiaAIService:
    """Resolves personal encrypted API key for `user` if stored, otherwise falls back to system env key."""
    if user is not None and db is not None:
        from app.models import UserAICredential
        cred = db.query(UserAICredential).filter(UserAICredential.user_id == user.id).first()
        if cred and cred.encrypted_api_key:
            try:
                plain = decrypt_secret(cred.encrypted_api_key)
                return NvidiaAIService(
                    api_key=plain,
                    base_url=cred.base_url,
                    model=cred.model_name,
                    credential_source="personal",
                )
            except ValueError:
                logger.warning("Could not decrypt stored personal AI credential for user_id=%s", user.id)
    s = get_settings()
    return NvidiaAIService(
        api_key=s.nvidia_api_key,
        base_url=s.nvidia_base_url,
        model=s.nvidia_model,
        credential_source="system" if s.ai_configured else "none",
    )
