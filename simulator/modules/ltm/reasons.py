"""State-based appliance wording, never instructor diagnoses or backend facts.

Evidence and unverified node/parent variants are recorded in
fixtures/ltm/reason-evidence-001.json. Missing evidence leaves Reason absent.
"""

CHILDREN_DOWN = "The children pool member(s) are down"
CHILDREN_UNKNOWN = ("The children pool member(s) either don't have service checking enabled, "
                    "or service check results are not available yet")
MEMBER_FAILED = "Pool member has been marked down by a monitor"


def apply_reason(kind, properties, data, *, monitor=None):
    status = data["Status"]
    # Do not trust persisted illustrative output or old simulator explanations.
    status.pop("Reason", None)
    availability = status["Availability"]
    reason = None
    if kind in ("pool", "virtual"):
        if availability == "available":
            reason = "The pool is available" if kind == "pool" else "The virtual server is available"
        elif availability == "unknown":
            reason = CHILDREN_UNKNOWN
        else:
            reason = CHILDREN_DOWN
    elif properties.get("state") == "user-down":
        reason = "Forced down"
    elif "(parent)" in status.get("Session Status", ""):
        # Native parent-only wording depends on node/monitor state. The existing
        # State/Session/Monitor fields convey it without an invented explanation.
        if kind == "member" and status.get("Monitor Status") == "down":
            reason = MEMBER_FAILED
    elif availability == "available":
        reason = "Node address is available" if kind == "node" else "Pool member is available"
        if kind == "member" and properties.get("session") == "user-disabled":
            reason += ", user disabled"
    elif availability == "unknown":
        if monitor not in (None, "none", "/Common/none"):
            if kind == "member":
                reason = "Pool member service checking is enabled, but result is not available yet"
        else:
            reason = ("Node address does not have service checking enabled" if kind == "node" else
                      "Pool member does not have service checking enabled")
    elif kind == "member":
        reason = MEMBER_FAILED
    # Node monitor failures can carry monitor-specific diagnostics. Exact 17.x
    # text has not been established; never substitute the modeled root cause.
    if reason is not None:
        status["Reason"] = reason
    return data
