"""Declarative backend services shared by synthetic HTTP requests and monitors."""
from copy import deepcopy
import json
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from simulator.engine.state import StateError, Property
from simulator.modules.ltm.objects import key_for


def initialize(edit, document):
    if not isinstance(document,dict) or set(document) != {"servers"} or not isinstance(document["servers"],list):
        raise StateError("environment requires a servers list")
    servers = deepcopy(document["servers"])
    endpoints, names = set(), set()
    for server in servers:
        required = {"name","address","port","protocol","hostnames","routes"}
        if not isinstance(server,dict) or not required <= server.keys() <= required | {"reachable","tls_trusted"}:
            raise StateError("server requires name, address, port, protocol, hostnames and routes")
        if not isinstance(server["name"],str) or not server["name"] or server["name"] in names:
            raise StateError("server names must be unique nonempty strings")
        names.add(server["name"])
        server["address"] = str(IPv4Address(server["address"]))
        if type(server["port"]) is not int or not 1 <= server["port"] <= 65535:
            raise StateError("server listening port must be from 1 to 65535")
        endpoint = (server["address"],server["port"])
        if endpoint in endpoints:
            raise StateError("server listening endpoints must be unique")
        endpoints.add(endpoint)
        if server["protocol"] not in ("http","https"):
            raise StateError("server protocol must be http or https")
        hosts, routes = server["hostnames"], server["routes"]
        if not isinstance(hosts,list) or not hosts or any(not isinstance(h,str) or not h or any(c.isspace() for c in h) for h in hosts):
            raise StateError("server requires a nonempty hostname list; use * for any Host header")
        if not isinstance(routes,dict) or not routes or any(not isinstance(p,str) or not p.startswith("/") or any(c in p for c in "\r\n") or not isinstance(b,str) for p,b in routes.items()):
            raise StateError("server routes must map absolute URIs to response strings")
        for field in ("reachable","tls_trusted"):
            server.setdefault(field,True)
            if type(server[field]) is not bool:
                raise StateError("server reachability and TLS trust must be boolean")
    state = edit.runtime()
    state.facts.setdefault("environment",{})[edit.appliance] = {"version":1,"servers":servers}
    edit.set_runtime(state)


def servers(view):
    return view.runtime().facts.get("environment",{}).get(view.appliance,{}).get("servers")


def canonical_host(value):
    return value.strip().split(":",1)[0].lower().rstrip(".")


def resolve_address(view, host, scope):
    inventory = servers(view) or []
    addresses = {s["address"] for s in inventory if canonical_host(host) in [canonical_host(h) for h in s["hostnames"]] or s["name"] == host}
    for key, props in view.records().items():
        if key.scope == scope and key.kind == "ltm.node" and key.name == host:
            addresses.add(props["address"].value)
    if len(addresses) == 1:
        return addresses.pop()
    return host


def response(view, address, port, protocol, host, uri, insecure=True):
    inventory = servers(view)
    if inventory is None:
        return None
    candidates = [s for s in inventory if s["address"] == address]
    if not candidates or not any(s["reachable"] for s in candidates):
        return {"error":"Simulator: server is unreachable"}
    listener = next((s for s in candidates if s["port"] == port),None)
    if listener is None:
        return {"error":"Simulator: connection refused at the configured destination port"}
    if listener["protocol"] != protocol:
        return {"error":"Simulator: protocol does not match the listening service"}
    if protocol == "https" and not insecure and not listener["tls_trusted"]:
        return {"error":"Simulator: TLS certificate verification failed"}
    allowed = "*" in listener["hostnames"] or canonical_host(host) in [canonical_host(h) for h in listener["hostnames"]]
    found = allowed and uri in listener["routes"]
    return {"status":200 if found else 404,"body":listener["routes"][uri] if found else "Not Found",
            "host":host,"uri":uri}


def node_reachable(view, address):
    inventory = servers(view)
    if inventory is None:
        return None
    candidates = [s for s in inventory if s["address"] == address]
    return any(s["reachable"] for s in candidates) if candidates else False


def monitor_key(view, name, scope):
    keys = [key_for("ltm.monitor."+protocol,name,scope) for protocol in ("http","https")]
    existing = [key for key in keys if key in set(view.keys())]
    if len(existing) != 1:
        raise StateError("monitor reference is missing or ambiguous")
    return existing[0]


def decode_text(value):
    try:
        return json.loads('"'+value+'"')
    except (ValueError,TypeError):
        pass
    return value.replace("\\r","\r").replace("\\n","\n").replace('\\"','"')


def monitor_response(view, pool, member):
    props = view.get(pool)
    monitor = props.get("monitor",Property("none")).value
    if monitor in ("none",None):
        return None
    if monitor in ("http","/Common/http"):
        # Legacy built-in monitor sampling uses the existing bounded training policy;
        # custom monitor fields are explicit and authoritative.
        protocol, send, recv, interval, timeout = "http","GET /\r\n","",5,16
    else:
        key = monitor_key(view,monitor,pool.scope)
        config = view.get(key)
        protocol = key.kind.rsplit(".",1)[1]
        send, recv = decode_text(config["send"].value),decode_text(config["recv"].value)
        interval, timeout = int(config["interval"].value),int(config["timeout"].value)
    first,*headers = send.replace("\r\n","\n").split("\n")
    parts = first.split()
    if len(parts) < 2 or parts[0] not in ("GET","HEAD"):
        return False,"Unsupported or malformed monitor request",interval,timeout
    host = ""
    for line in headers:
        name,sep,value = line.partition(":")
        if sep and name.lower() == "host":
            host = value.strip()
    config = props["members"].value[member]
    result = response(view,config["address"],int(member.rsplit(":",1)[1]),protocol,host,parts[1])
    if result is None:
        return None
    if result.get("error"):
        return False,result["error"],interval,timeout
    status = result["status"]
    from simulator.diagnostics.curl import response_headers
    wire = response_headers(result) + "\r\n" + (result["body"] if parts[0] == "GET" else "")
    passed = recv in wire
    reason = f"HTTP response {status}" if not passed else "Receive string matched"
    if not passed and status == 200:
        reason = "Receive string not found in response"
    return passed,reason,interval,timeout


def sample(edit, initial=False):
    if servers(edit) is None:
        return
    state = edit.runtime()
    outcomes = state.facts.setdefault("environment-monitors",{}).setdefault(edit.appliance,{})
    current_pools = {}
    for pool in edit.keys():
        if pool.kind != "ltm.pool":
            continue
        current_pools[pool.pack()] = {}
        for member in edit.get(pool)["members"].value:
            result = monitor_response(edit,pool,member)
            if result is None:
                continue
            passed,reason,interval,timeout = result
            previous = outcomes.get(pool.pack(),{}).get(member,{})
            # Check each interval, and expire an ongoing failure at its deadline.
            row = dict(previous)
            if not row or state.clock >= row["next"]:
                row["next"] = state.clock + interval
                row["reason"] = reason
                if passed:
                    row.update(healthy=True,since=None)
                else:
                    if row.get("since") is None:
                        row["since"] = state.clock - timeout if initial else state.clock
                    row.setdefault("healthy",False if initial else None)
            if row.get("since") is not None and state.clock - row["since"] >= timeout:
                row["healthy"] = False
            current_pools[pool.pack()][member] = row
    state.facts["environment-monitors"][edit.appliance] = current_pools
    edit.set_runtime(state,changed=[])


def curl_response(view, request, scope):
    if servers(view) is None:
        return None
    from simulator.modules.ltm.runtime import _health, observations
    from simulator.modules.net.runtime import enabled, reachability
    parsed = urlsplit(request.url if "://" in request.url else "http://"+request.url)
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    uri = (parsed.path or "/") + ("?"+parsed.query if parsed.query else "")
    host_header = request.headers.get("host", parsed.netloc)
    address = resolve_address(view,host,scope)
    records = view.records()
    for key,props in records.items():
        if key.kind != "ltm.virtual" or key.scope != scope:
            continue
        vip_ip,vip_port = props["destination"].value.rsplit(":",1)
        if host not in (vip_ip,key.name) or port != int(vip_port):
            continue
        data = observations(view,key)
        if data["Status"]["Availability"] != "available":
            return {"error":"Simulator: virtual server has no eligible pool members"}
        pool = key_for("ltm.pool",props["pool"].value,key.scope)
        members = observations(view,pool)["members"]
        eligible = [name for name,m in members.items() if m["Status"]["Availability"] in ("available", "unknown")
                    and m["Status"].get("State") == "enabled" and m["Status"].get("Session Status")=="enabled"]
        if not eligible:
            return {"error":"Simulator: virtual server has no eligible pool members"}
        member = sorted(eligible)[0]
        backend = view.get(pool)["members"].value[member]
        profiles = [p.rsplit("/",1)[-1] for p in props["profiles"].value]
        protocol = "https" if "serverssl" in profiles else "http"
        if "http" not in profiles:
            protocol = parsed.scheme
        if parsed.scheme == "https" and "clientssl" not in profiles and "http" in profiles:
            return {"error":"Simulator: virtual server is not configured for client TLS"}
        if parsed.scheme == "http" and "clientssl" in profiles:
            return {"error":"Simulator: virtual server requires client TLS"}
        if enabled(view) and reachability(view,backend["address"],pool.scope)["reachable"] is not True:
            return {"error":"Simulator: backend destination is not reachable through the configured topology"}
        return response(view,backend["address"],int(member.rsplit(":",1)[1]),protocol,host_header,uri,
                        insecure=True if "clientssl" in profiles else request.insecure)
    if enabled(view) and reachability(view,address,scope)["reachable"] is not True:
        return {"error":"Simulator: destination is not reachable through the configured topology"}
    for key,props in records.items():
        if key.kind == "ltm.node" and key.scope == scope and props["address"].value == address:
            baseline = view.runtime().facts.get("ltm-observations",{}).get(view.appliance,{}).get(key.pack(),{})
            if _health(view,key,"",baseline) is False:
                return {"error":"Simulator: node is unreachable"}
    for pool,props in records.items():
        if pool.kind != "ltm.pool" or pool.scope != scope:
            continue
        for member,config in props["members"].value.items():
            if config["address"] == address and int(member.rsplit(":",1)[1]) == port:
                manual_health = view.runtime().facts.get("ltm-health",{}).get(view.appliance,{}).get(pool.pack(),{})
                if manual_health.get(member) is False:
                    return {"error":"Simulator: member service is unavailable"}
                faults = view.runtime().facts.get("instructor-live",{}).get("faults",{})
                for fault in faults.values():
                    failed = fault["behavior"]=="down" or (view.runtime().clock-fault["started"]) % (fault["down"]+fault["up"]) < fault["down"]
                    if fault["device"]==view.appliance and fault["active"] and fault["key"]==pool.pack() and fault["member"]==member and failed:
                        return {"error":"Simulator: member service is unavailable"}
    return response(view,address,port,parsed.scheme,host_header,uri,request.insecure)
