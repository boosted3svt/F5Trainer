"""LTM display templates based on illustrative TMOS 17.x references."""

PROFILE = "ltm-tmos17-illustrative"

STATUS_FIELDS = (
    "Availability", "State", "Reason", "Monitor", "Monitor Status", "Session Status",
    "Minimum Active Members", "Current Active Members", "Available Members", "Total Members",
    "Total Requests", "Current Sessions", "Pool Name", "IP Address", "Port",
)

TRAFFIC_FIELDS = (
    "Bits In", "Bits Out", "Packets In", "Packets Out", "Current Connections",
    "Maximum Connections", "Total Connections", "Total Requests", "Current Sessions",
)


MONITOR_FIELDS = (
    ("defaults-from", "Defaults From"),
    ("interval", "Interval"),
    ("recv", "Receive String"),
    ("send", "Send String"),
    ("timeout", "Timeout"),
)


def render_config(view):
    body = "\n".join(f"    {name} {value}" for name, value in view.fields)
    return f"ltm {view.resource.kind} {view.name} {{\n{body}\n}}"


def render_block(view):
    rule = "-" * 68
    lines = [rule, view.title, rule]
    for heading, fields in view.sections:
        order = STATUS_FIELDS if heading == "Status" else TRAFFIC_FIELDS
        values = dict(fields)
        labels = (*order, *(label for label in values if label not in order))
        lines.append(heading)
        lines.extend(f"  {label} : {values[label]}" for label in labels if label in values)
        lines.append("")
    for child in view.children:
        lines.extend("  | " + line if line else "  |" for line in render_block(child).splitlines())
        lines.append("")
    return "\n".join(lines).rstrip()


def render_monitor(view):
    values = dict(view.fields)
    lines = [f"Ltm::Monitor::HTTPS {view.name}"]
    lines.extend(f"  {label} : {values[key]}" for key, label in MONITOR_FIELDS if key in values)
    return "\n".join(lines)
