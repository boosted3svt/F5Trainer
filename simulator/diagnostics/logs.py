"""Syslog rendering backed by pinned parser/sample evidence, never host log files."""
from datetime import datetime, timedelta
from simulator.engine.state import ObjectKey
from simulator.engine.snapshot import snapshot

# Synthetic epoch/PIDs keep checkpoints deterministic. Message provenance is
# tracked separately from the generated trainee log.
EPOCH = datetime(2026,1,1)


def hostname(view):
    config = view.runtime().facts.get("ha")
    if config:
        return config["devices"][0 if view.appliance=="appliance" else 1]
    return "bigip-sim"


def line(view,event,severity,process,code,message):
    stamp = EPOCH + timedelta(seconds=event["clock"])
    date = stamp.strftime("%b") + f" {stamp.day:2d} " + stamp.strftime("%H:%M:%S")
    return f"{date} {hostname(view)} {severity} {process}[0]: {code}: {message}"


def qualify_member(pool,member):
    return member if member.startswith("/") else pool.rsplit("/",1)[0] + "/" + member


def monitor_line(view,event):
    kind = event["kind"]
    before,after = event["previous"],event["current"]
    status = after.get("Monitor Status")
    if status not in ("up","down") or status == before.get("Monitor Status"):
        return None
    node = kind == "ltm.node"
    code = ("01070728:5" if status=="up" else "01070640:5") if node else ("01070727:5" if status=="up" else "01070638:5")
    monitor = event.get("monitor") or "unknown"
    monitor = monitor if monitor.startswith("/") or monitor=="unknown" else "/Common/"+monitor
    if node:
        subject = f"Node {event['object']} address {event.get('address') or 'unknown'}"
    else:
        subject = f"Pool {event['object']} member {qualify_member(event['object'],event['member'])}"
    details = f"{monitor}: {status}"
    if status == "down":
        reason = event.get("reason", "Simulator health failure")
        if not reason.startswith("Simulator:"):
            # Older checkpoints can contain omniscient backend/topology prose.
            # Keep their raw evidence in storage, but not in trainee log output.
            details += "; last error: " + reason.replace("\n"," ").replace("\r"," ")
    message = f"{subject} monitor status {status}. [ {details} ]"
    previous = before.get("Monitor Status")
    if previous in ("up","down"):
        duration = max(0,event["clock"]-event.get("previous_since",event["clock"]))
        message += f" [ was {previous} for {duration//3600}hrs:{duration//60%60}mins:{duration%60}sec ]"
    return line(view,event,"notice","mcpd",code,message)


def render_ltm(view):
    view = snapshot(view)
    events = view.runtime().facts.get("ltm-log",{}).get(view.appliance,[])
    result = []
    for event in events:
        if event["event"] != "status-transition":
            continue
        kind = event["kind"]
        before,after = event["previous"],event["current"]
        if kind in ("ltm.node","ltm.pool-member"):
            rendered = monitor_line(view,event)
            if rendered:
                result.append(rendered)
                continue
        old,new = before.get("Availability"),after.get("Availability")
        if kind == "ltm.pool" and old != new and new in ("available","unavailable","offline"):
            available = new == "available"
            message = (f"Pool {event['object']} now has available members" if available else
                       f"No members available for pool {event['object']}")
            result.append(line(view,event,"notice" if available else "err","tmm",
                               "01010221:5" if available else "01010028:3",message))
        elif kind == "ltm.virtual" and old != new:
            # A verbatim release-matched VIP message could not be verified.
            # Keep it in syslog shape with an explicit simulator identifier.
            result.append(line(view,event,"notice","simulator","SIM-VIP",
                               f"Virtual {event['object']} availability changed from {old} to {new}."))
        elif before != after:
            target = event["object"] + (" member "+event["member"] if event["member"] else "")
            message = f"{kind} {target} state {after.get('State','unknown')}, availability {new}"
            result.append(line(view,event,"notice","simulator","SIM-STATE",message))
    return "\n".join(result)
