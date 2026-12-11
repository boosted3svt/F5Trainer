"""Translate explicit wizard inputs into the same validated scenario format."""
import json
import re
from ipaddress import IPv4Address

from simulator.engine.state import StateError


def object_name(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",value):
        raise StateError("Object names require up to 64 letters, digits, periods, underscores or hyphens.")
    return value


def integer(value,label,minimum,maximum):
    if type(value) is int:
        number = value
    elif isinstance(value,str) and value.isascii() and value.isdigit():
        number = int(value)
    else:
        raise StateError(label + " must be a whole number.")
    if not minimum <= number <= maximum:
        raise StateError(f"{label} must be from {minimum} to {maximum}.")
    return number


def port(value):
    return integer(value,"Port",1,65535)


def build(draft):
    if not isinstance(draft,dict):
        raise StateError("Builder draft must be an object.")
    name = object_name(draft["name"])
    if "." in name:
        raise StateError("Scenario names use letters, digits, underscores and hyphens.")
    vip = object_name(draft["vip_name"])
    pool = object_name(draft["pool_name"])
    monitor = object_name("MON-" + vip)
    protocol = draft["monitor_protocol"]
    frontend = draft["vip_protocol"]
    if protocol not in ("http","https") or frontend not in ("http","https"):
        raise StateError("Choose HTTP or HTTPS for the VIP and monitor.")
    ip = str(IPv4Address(draft["vip_ip"]))
    interval = integer(draft["interval"],"Monitor interval",1,3600)
    timeout = integer(draft["timeout"],"Monitor timeout",1,86400)
    host,uri,recv = draft["monitor_host"].strip(),draft["monitor_uri"],draft["receive"]
    if any(c in host for c in "\r\n") or not uri.startswith("/") or any(c.isspace() for c in uri):
        raise StateError("Monitor Host must be one line and its URI must be an absolute request path.")
    if not isinstance(recv,str) or not recv:
        raise StateError("Supply a monitor receive string.")
    if draft["lb_mode"] not in ("round-robin","least-connections-member"):
        raise StateError("Choose a supported load balancing mode.")
    servers = draft["servers"]
    if not isinstance(servers,list) or not 1 <= len(servers) <= 50:
        raise StateError("Configure from 1 to 50 backend servers.")
    commands, members, environment, live = [],[],[],[]
    nodes = set()
    def quote(value):
        return json.dumps(value,ensure_ascii=False)
    for server in servers:
        node = object_name(server["node"])
        if node in nodes:
            raise StateError("Member node names must be unique.")
        nodes.add(node)
        address = str(IPv4Address(server["address"]))
        member_address = str(IPv4Address(server.get("member_address") or address))
        listening = port(server["port"])
        member_port = port(server["member_port"])
        hosts = [value.strip() for value in server["hostnames"].split(",") if value.strip()]
        routes = server["routes"]
        environment.append({"name":node,"address":address,"port":listening,
                            "protocol":server["protocol"],"hostnames":hosts,
                            "routes":routes,"tls_trusted":server.get("tls_trusted",True),
                            "reachable":True})
        commands.append(f"create ltm node {node} address {member_address}")
        member = f"{node}:{member_port}"
        members.append(member)
        problem = server.get("problem","healthy")
        if problem in ("disabled","offline"):
            fields = "session user-disabled" + (" state user-down" if problem=="offline" else "")
            commands.append(f"modify ltm node {node} {fields}")
        elif problem in ("node-down","node-flap","member-down","member-flap"):
            values = {"action":"failure","kind":"node" if problem.startswith("node") else "member",
                      "behavior":"flap" if problem.endswith("flap") else "down",
                      "down":integer(server.get("down",5),"Down duration",1,3600),"up":integer(server.get("up",10),"Healthy duration",1,3600)}
            values.update({"node":node} if values["kind"]=="node" else {"pool":pool,"member":member})
            live.append(values)
        elif problem != "healthy":
            raise StateError("Choose a supported starting problem.")
    send = f"GET {uri} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n"
    commands.extend([
        f"create ltm monitor {protocol} {monitor} defaults-from {protocol} interval {interval} timeout {timeout} send {quote(send)} recv {quote(recv)}",
        f"create ltm pool {pool} load-balancing-mode {draft['lb_mode']} monitor {monitor} members add {{ {' '.join(members)} }}"])
    profiles = ["tcp","http"]
    if frontend == "https":
        profiles.append("clientssl")
    if protocol == "https":
        profiles.append("serverssl")
    commands.append(f"create ltm virtual {vip} destination {ip}:{port(draft['vip_port'])} profiles add {{ {' '.join(profiles)} }} pool {pool} source-address-translation {{ type automap }}")
    rate = integer(draft.get("rate",0),"Traffic rate",0,1000)
    if rate:
        live.append({"action":"traffic","virtual":vip,"rate":rate})
    return {"version":2,"id":name,"description":str(draft.get("description","")),
            "seed":42,"commands":commands,"environment":{"servers":environment},
            "live":live,"objectives":[]}


def render(field,select):
    def text(label,key,value="",kind="text"):
        return field(label,key,kind,value,True).replace(' name="',' data-field="')
    def choose(label,key,values):
        return select(label,key,values).replace(' name="',' data-field="')
    steps = [
        '<h2>Exercise</h2>' + text("Scenario name","name","web-troubleshooting") +
        text("Trainee instructions","description","Investigate and repair the web application."),
        '<h2>Underlying servers</h2><p>Define what actually exists behind the simulated appliance.</p>'
        '<div id="builder-servers"></div><button type="button" id="add-server">Add server</button>',
        '<h2>Virtual server and pool</h2><div class="columns">' +
        text("VIP name","vip_name","training_vip") + text("VIP destination IP","vip_ip","198.51.100.100") +
        text("VIP destination port","vip_port","80","number") +
        choose("VIP protocol","vip_protocol",[("http","HTTP"),("https","HTTPS")]) +
        text("Pool name","pool_name","POOL-training_vip") +
        choose("Load balancing","lb_mode",[("round-robin","Round robin"),("least-connections-member","Least connections member")]) + '</div>',
        '<h2>Pool members and starting problems</h2><p>Member configuration can intentionally differ from the underlying listener. Correcting it restores health through monitor evaluation.</p><div id="builder-members"></div>',
        '<h2>Health monitor</h2><div class="columns">' +
        choose("Monitor protocol","monitor_protocol",[("http","HTTP"),("https","HTTPS")]) +
        text("Host header","monitor_host","example.com") + text("Request URI","monitor_uri","/health") +
        text("Receive string","receive","healthy") +
        text("Interval (seconds)","interval","5","number") +
        text("Timeout (seconds)","timeout","16","number") +
        text("Starting VIP requests per second","rate","0","number") + '</div>',
        '<h2>Review</h2><p>Verify the listeners, configured members and monitor before saving.</p><div id="builder-review"></div>'
    ]
    content = '<input type="hidden" name="draft" id="builder-draft"><div id="scenario-builder">'
    content += '<p id="builder-progress" role="status"></p>'
    content += "".join(f'<section class="builder-step" data-step="{i}">{body}</section>' for i,body in enumerate(steps))
    content += '<p role="status" id="builder-error"></p><div class="row"><button type="button" id="builder-back">Back</button><button type="button" id="builder-next">Next</button></div></div>'
    return content
