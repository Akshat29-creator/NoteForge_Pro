"""API endpoints for the NoteForge Pro Rules Engine & Quality Report panel.

User endpoints require `nf_user` session and scope overrides/actions to the caller via PostgreSQL RLS.
Admin defaults endpoint requires `nf_admin` session (metadata-only, zero user content).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.admin.pg_auth_routes import get_pg_admin_context
from backend.auth.pg_auth_routes import require_pg_user
from backend.db.runtime import pg_runtime
from backend.rules.engine import run_rules_engine
from backend.rules.schema import (
    load_rules_catalog,
    resolve_effective_catalog,
    validate_user_override_payload,
)
from backend.rules.store import (
    USER_ACTIONS_KEY,
    USER_OVERRIDES_KEY,
    get_admin_rule_defaults,
    get_user_rule_prefs,
    set_admin_rule_defaults,
    set_user_rule_prefs,
)

user_router = APIRouter(prefix="/api/rules", tags=["rules"])
admin_router = APIRouter(prefix="/rules", tags=["admin-rules"])


class EvaluateRulesRequest(BaseModel):
    markdown: str = ""
    source_text: str = ""
    mode_id: str | None = None
    summary_mode: str = "standard"
    auto_fix: bool = False
    target_min: int | None = None
    target_max: int | None = None
    general_knowledge_pct: float = 0.0
    run_code_sandbox: bool = False


class UserOverridesRequest(BaseModel):
    overrides: dict[str, str] = Field(default_factory=dict)


class FindingActionRequest(BaseModel):
    rule_id: str
    location: str = "document"
    action: str  # "accepted" | "ignored" | "open"


class AdminDefaultsRequest(BaseModel):
    defaults: dict[str, str] = Field(default_factory=dict)


@user_router.get("/catalog")
async def get_rules_catalog(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = ctx["user"]["id"]
    base = load_rules_catalog()
    adm_defs = await get_admin_rule_defaults(sf)
    usr_ov = await get_user_rule_prefs(sf, uid, USER_OVERRIDES_KEY)
    eff = resolve_effective_catalog(base, admin_defaults=adm_defs, user_overrides=usr_ov)
    return {
        "rules": [
            {
                **r.model_dump(),
                "admin_default": adm_defs.get(rid, base[rid].severity),
                "user_overridable": adm_defs.get(rid, base[rid].severity) != "error",
            }
            for rid, r in sorted(eff.items())
        ],
        "user_overrides": usr_ov,
    }


@user_router.post("/evaluate")
async def evaluate_rules(body: EvaluateRulesRequest, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = ctx["user"]["id"]
    adm_defs = await get_admin_rule_defaults(sf)
    usr_ov = await get_user_rule_prefs(sf, uid, USER_OVERRIDES_KEY)
    actions = await get_user_rule_prefs(sf, uid, USER_ACTIONS_KEY)
    target = (body.target_min, body.target_max) if (body.target_min and body.target_max) else None
    rep = run_rules_engine(
        body.markdown,
        stage="validate",
        source_text=body.source_text,
        mode_id=body.mode_id,
        summary_mode=body.summary_mode,
        target_pages=target,
        general_knowledge_pct=body.general_knowledge_pct,
        run_code_sandbox=body.run_code_sandbox,
        auto_fix=body.auto_fix,
        admin_defaults=adm_defs,
        user_overrides=usr_ov,
        finding_statuses=actions,
    )
    return rep.model_dump()


@user_router.put("/overrides")
async def put_user_overrides(body: UserOverridesRequest, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = ctx["user"]["id"]
    base = load_rules_catalog()
    adm_defs = await get_admin_rule_defaults(sf)
    accepted, rejected = validate_user_override_payload(base, body.overrides, admin_defaults=adm_defs)
    if rejected:
        raise HTTPException(status_code=400, detail={"message": "Invalid rule override(s).", "rejected": rejected})
    existing = await get_user_rule_prefs(sf, uid, USER_OVERRIDES_KEY)
    merged = {**existing, **accepted}
    await set_user_rule_prefs(sf, uid, merged, USER_OVERRIDES_KEY)
    return {"saved": merged}


@user_router.post("/finding-action")
async def post_finding_action(body: FindingActionRequest, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    if body.action not in {"accepted", "ignored", "open"}:
        raise HTTPException(status_code=400, detail="Action must be 'accepted', 'ignored', or 'open'.")
    sf = pg_runtime.require_sf()
    uid = ctx["user"]["id"]
    base = load_rules_catalog()
    adm_defs = await get_admin_rule_defaults(sf)
    rule = base.get(body.rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail=f"Unknown rule '{body.rule_id}'.")
    eff_sev = adm_defs.get(body.rule_id, rule.severity)
    if eff_sev == "error" and body.action == "ignored":
        raise HTTPException(status_code=400, detail=f"Rule '{body.rule_id}' is severity 'error' and cannot be ignored.")
    actions = await get_user_rule_prefs(sf, uid, USER_ACTIONS_KEY)
    key = f"{body.rule_id}:{body.location}"
    if body.action == "open":
        actions.pop(key, None)
    else:
        actions[key] = body.action
    await set_user_rule_prefs(sf, uid, actions, USER_ACTIONS_KEY)
    return {"rule_id": body.rule_id, "location": body.location, "status": body.action}


@admin_router.put("/defaults")
async def put_admin_rule_defaults(body: AdminDefaultsRequest, request: Request) -> dict[str, Any]:
    admin_ctx = await get_pg_admin_context(request)
    if admin_ctx is None:
        raise HTTPException(status_code=403, detail="Admin session required.")
    base = load_rules_catalog()
    valid_sev = {"error", "warn", "info"}
    bad = [f"{k}={v}" for k, v in body.defaults.items() if k not in base or v not in valid_sev]
    if bad:
        raise HTTPException(status_code=400, detail=f"Invalid rule default(s): {bad}")
    sf = pg_runtime.require_sf()
    saved = await set_admin_rule_defaults(sf, body.defaults, admin_id=str(admin_ctx["admin"]["id"]))
    return {"defaults": saved}
