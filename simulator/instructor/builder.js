const builder = document.getElementById("scenario-builder");
if (builder) {
    const form = builder.closest("form");
    const get = key => form.querySelector('[data-field="'+key+'"]');
    const steps = [...builder.querySelectorAll(".builder-step")];
    for(const [key,min,max] of [["vip_port",1,65535],["interval",1,3600],["timeout",1,86400],["rate",0,1000]]){
        const field=get(key);field.min=min;field.max=max;field.step=1;
    }
    let current = 0;
    let rows = [];

    function input(label,key,value,type="text") {
        const box=document.createElement("label");
        box.textContent=label;
        const field=document.createElement("input");
        field.type=type;field.value=value;field.dataset.key=key;field.required=true;
        if(type==="number"){field.min=1;field.max=65535}
        box.append(field);
        return box;
    }
    function select(label,key,values,value) {
        const box=document.createElement("label");box.textContent=label;
        const field=document.createElement("select");field.dataset.key=key;
        for(const [key,text] of values)field.add(new Option(text,key));
        field.value=value;box.append(field);return box;
    }
    function value(root,key) {return root.querySelector('[data-key="'+key+'"]').value}
    function rowData(row) {
        const routes={};
        row.server.querySelectorAll(".builder-route").forEach(route=>{routes[value(route,"uri")]=value(route,"body")});
        return {node:value(row.server,"node"),address:value(row.server,"address"),port:Number(value(row.server,"port")),
                protocol:value(row.server,"protocol"),hostnames:value(row.server,"hostnames"),routes,
                tls_trusted:row.server.querySelector('[data-key="tls_trusted"]').checked,
                member_address:value(row.member,"member_address"),member_port:Number(value(row.member,"member_port")),
                problem:value(row.member,"problem"),down:Number(value(row.member,"down")),up:Number(value(row.member,"up"))};
    }
    function addRoute(root,uri="/health",body="healthy"){
        const row=document.createElement("div");row.className="builder-route columns";
        row.append(input("Hosted URI","uri",uri),input("GET response body","body",body));
        const remove=document.createElement("button");remove.type="button";remove.textContent="Remove URI";
        remove.onclick=()=>{if(root.querySelectorAll(".builder-route").length>1)row.remove()};
        row.append(remove);root.append(row);
    }
    function addServer(data={}) {
        const number=rows.length+1;
        const address=data.address||"192.0.2."+(9+number);
        const node=data.node||"NODE-"+(get("vip_name").value||"training_vip")+"-"+String(number).padStart(2,"0");
        const server=document.createElement("article");server.className="card builder-server";
        server.append(input("Node / server name","node",node),input("Server IP","address",address),
                      input("Listening port","port",data.port||80,"number"),
                      select("Listening protocol","protocol",[["http","HTTP"],["https","HTTPS"]],data.protocol||"http"),
                      input("Hostnames (comma separated, or * for any Host)","hostnames",data.hostnames||"example.com"));
        const trust=document.createElement("label");
        const checkbox=document.createElement("input");checkbox.type="checkbox";checkbox.dataset.key="tls_trusted";checkbox.checked=data.tls_trusted!==false;
        trust.append(checkbox,document.createTextNode(" TLS certificate is trusted"));server.append(trust);
        const routeRoot=document.createElement("div");
        for(const [uri,body] of Object.entries(data.routes||{"/health":"healthy"}))addRoute(routeRoot,uri,body);
        server.append(routeRoot);
        const updateTrust=()=>{trust.hidden=value(server,"protocol")!=="https"};
        server.querySelector('[data-key="protocol"]').onchange=updateTrust;updateTrust();
        const add=document.createElement("button");add.type="button";add.textContent="Add URI";add.onclick=()=>addRoute(routeRoot);server.append(add);
        const member=document.createElement("article");member.className="card builder-member";
        const heading=document.createElement("h3");heading.textContent=node;member.append(heading);
        member.append(input("Configured member IP","member_address",data.member_address||address),
                      input("Configured member port","member_port",data.member_port||data.port||80,"number"),
                      select("Starting problem","problem",[["healthy","Healthy / configuration only"],["node-down","Node unreachable"],["node-flap","Node cycles down / healthy"],["member-down","Member service failure"],["member-flap","Member service cycles"],["disabled","Node administratively disabled"],["offline","Node forced offline"]],data.problem||"healthy"));
        const cycle=document.createElement("div");cycle.className="columns";
        cycle.append(input("Down duration (seconds)","down",data.down||5,"number"),input("Healthy duration (seconds)","up",data.up||10,"number"));member.append(cycle);cycle.querySelectorAll("input").forEach(field=>{field.max=3600});
        for(const key of ["member_address","member_port"]){
            member.querySelector('[data-key="'+key+'"]').oninput=event=>{event.target.dataset.edited="true"};
        }
        for(const [source,target] of [["address","member_address"],["port","member_port"]]){
            server.querySelector('[data-key="'+source+'"]').oninput=()=>{
                const field=member.querySelector('[data-key="'+target+'"]');
                if(!field.dataset.edited)field.value=value(server,source);
            };
        }
        server.querySelector('[data-key="node"]').addEventListener("input",event=>{event.target.dataset.edited="true"});
        const updateCycle=()=>{cycle.hidden=!value(member,"problem").endsWith("flap")};
        member.querySelector('[data-key="problem"]').onchange=updateCycle;updateCycle();
        server.querySelector('[data-key="node"]').oninput=()=>{heading.textContent=value(server,"node")};
        const remove=document.createElement("button");remove.type="button";remove.textContent="Remove server";
        const row={server,member};remove.onclick=()=>{if(rows.length>1){rows=rows.filter(item=>item!==row);server.remove();member.remove()}};
        server.append(remove);
        document.getElementById("builder-servers").append(server);
        document.getElementById("builder-members").append(member);
        rows.push(row);
    }
    function draft(){
        const doc={};
        form.querySelectorAll("[data-field]").forEach(field=>{doc[field.dataset.field]=field.value});
        doc.servers=rows.map(rowData);
        return doc;
    }
    function review(){
        const doc=draft();const root=document.getElementById("builder-review");root.replaceChildren();
        const summary=document.createElement("p");summary.textContent=doc.vip_name+" ("+doc.vip_ip+":"+doc.vip_port+") → "+doc.pool_name+" → "+doc.servers.length+" members";root.append(summary);
        for(const server of doc.servers){
            const card=document.createElement("article");card.className="inset";
            card.textContent=server.node+" · listener "+server.protocol+"://"+server.address+":"+server.port+
                " · configured "+server.member_address+":"+server.member_port+" · "+server.problem;
            root.append(card);
        }
        const monitor=document.createElement("p");monitor.textContent="Monitor "+doc.monitor_protocol.toUpperCase()+" · Host "+doc.monitor_host+" · URI "+doc.monitor_uri+" · receive "+doc.receive;root.append(monitor);
        document.getElementById("builder-draft").value=JSON.stringify(doc);
    }
    function show(){
        steps.forEach((step,index)=>{
            step.hidden=index!==current;
            step.querySelectorAll("input,select,button").forEach(field=>{field.disabled=index!==current});
        });
        document.getElementById("builder-back").disabled=current===0;
        document.getElementById("builder-next").hidden=current===steps.length-1;
        document.getElementById("builder-progress").textContent="Step "+(current+1)+" of "+steps.length;
        form.querySelector("footer").hidden=current!==steps.length-1;
        if(current===steps.length-1)review();
    }
    document.getElementById("add-server").onclick=()=>{addServer();show()};
    document.getElementById("builder-back").onclick=()=>{current--;show()};
    document.getElementById("builder-next").onclick=()=>{
        const invalid=[...steps[current].querySelectorAll("input,select")].find(field=>!field.checkValidity());
        if(invalid){invalid.reportValidity();return}
        if(current===1&&rows.length){
            const first=rowData(rows[0]);
            const hints={monitor_host:first.hostnames.split(",")[0].trim(),monitor_uri:Object.keys(first.routes)[0],receive:Object.values(first.routes)[0]||"200 OK",monitor_protocol:first.protocol};
            for(const [key,val] of Object.entries(hints))if(!get(key).dataset.edited)get(key).value=val;
        }
        document.getElementById("builder-error").textContent="";
        if(current===1){
            for(const row of rows){
                const uris=[...row.server.querySelectorAll('[data-key="uri"]')].map(input=>input.value);
                if(new Set(uris).size!==uris.length){
                    document.getElementById("builder-error").textContent="Each server URI must be unique.";return;
                }
            }
        }
        current++;show();
    };
    for(const key of ["monitor_host","monitor_uri","receive","monitor_protocol"])get(key).oninput=event=>{event.target.dataset.edited="true"};
    get("vip_name").oninput=()=>{
        if(!get("pool_name").dataset.edited)get("pool_name").value="POOL-"+get("vip_name").value;
        rows.forEach((row,index)=>{
            const field=row.server.querySelector('[data-key="node"]');
            if(!field.dataset.edited){field.value="NODE-"+get("vip_name").value+"-"+String(index+1).padStart(2,"0");row.member.querySelector("h3").textContent=field.value}
        });
    };
    get("pool_name").oninput=()=>{get("pool_name").dataset.edited="true"};
    form.addEventListener("submit",()=>review());
    const submitted=document.getElementById("submitted");
    let saved=null;
    if(submitted){try{saved=JSON.parse(JSON.parse(submitted.dataset.values).draft)}catch{}}
    if(saved){
        for(const [key,val] of Object.entries(saved))if(key!=="servers"&&get(key))get(key).value=val;
        saved.servers.forEach(addServer);
        current=steps.length-1;
    } else addServer();
    show();
}
