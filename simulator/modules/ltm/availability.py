"""Derived member administration. Monitor observations remain separate inputs."""
from copy import deepcopy


def member_status(properties, observed):
    result = deepcopy(observed)
    status = result.setdefault("Status", {})
    if "session" in properties:
        status["Session Status"] = ("disabled" if properties["session"] == "user-disabled"
                                    else "enabled")
    if properties.get("state") == "user-down":
        status["Availability"] = "offline"
        status["State"] = "disabled"
        status.pop("Reason", None)  # Exact appliance wording requires release evidence.
    elif properties.get("session") == "user-disabled":
        status["State"] = "disabled"
        status.pop("Reason", None)
    elif properties.get("session") == "user-enabled" or properties.get("state") == "user-up":
        status["State"] = "enabled"
    return result

