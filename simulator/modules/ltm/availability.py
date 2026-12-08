"""Derived member administration. Monitor observations remain separate inputs."""
from copy import deepcopy


def member_status(properties, observed):
    result = deepcopy(observed)
    status = result.setdefault("Status", {})
    if "session" in properties:
        status["Session Status"] = {"user-disabled": "disabled",
                                    "user-disabled(parent)": "disabled(parent)"}.get(properties["session"], "enabled")
    if properties.get("state") == "user-down":
        status["Availability"] = "offline"
        status["State"] = "forced-offline"
        status["Reason"] = "Simulator: administratively forced offline"
    elif properties.get("session") in ("user-disabled", "user-disabled(parent)"):
        status["State"] = "disabled"
        status["Reason"] = "Simulator: administratively disabled"
    elif properties.get("session") == "user-enabled" or properties.get("state") == "user-up":
        status["State"] = "enabled"
    if properties.get("session") == "user-disabled(parent)":
        status["Reason"] = properties.get("parent-reason", "Simulator: parent node unavailable or disabled")
    return result

