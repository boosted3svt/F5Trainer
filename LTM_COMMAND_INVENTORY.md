# LTM command and reference inventory

The executable command registry is authoritative for supported syntax. Its full command/value-position inventory is generated in [COMPLETION_COVERAGE.json](COMPLETION_COVERAGE.json) with `python -m simulator.cli.completion_audit`. Current counts: 104 registered command routes and 366 keyword/value/schema positions across all modules.

The reference catalog below contains all **139 resource paths extracted from the 22 LTM modules** in F5Networks/f5-common-python at [3050df0079c2426af99b9a1b8f93d0b512468ff4](https://github.com/F5Networks/f5-common-python/tree/3050df0079c2426af99b9a1b8f93d0b512468ff4/f5/bigip/tm/ltm). Resource-kind paths are hierarchy evidence. They do not establish every TMSH verb/property or complete TMOS 17.x coverage. Per-source hashes and extraction scope are packaged in simulator/reference/ltm.json. No runtime network access is needed.

The owner requested reference-only resources in Tab menus. They are labeled **reference only — not implemented; verb/version requires validation**. No handlers or fabricated option grammars are registered for them. At an unsupported leaf, Tab displays a non-inserting explanation instead of inventing properties. Existing supported descriptors continue to supply executable options and live object references.

F5 CloudDocs v17 links redirected to its general landing page, latest links returned HTTP 503, and the attempted TechDocs 17 reference page returned 404. These retrieval failures were not treated as reference evidence. Consequently a claim that this is ALL TMOS 17.x commands or ALL unsupported properties would be unsupported. Broader release-specific reference coverage remains an explicit evidence gap; the maintained SDK inventory is retained as a useful, sourced discovery baseline.

| Resource path | Implemented verbs (partial properties) | Reference source module |
| --- | --- | --- |
| ltm auth crldp-server | Reference only; not implemented | auth.py |
| ltm auth kerberos-delegation | Reference only; not implemented | auth.py |
| ltm auth ldap | Reference only; not implemented | auth.py |
| ltm auth ocsp-responder | Reference only; not implemented | auth.py |
| ltm auth profile | Reference only; not implemented | auth.py |
| ltm auth radius | Reference only; not implemented | auth.py |
| ltm auth radius-server | Reference only; not implemented | auth.py |
| ltm auth ssl-cc-ldap | Reference only; not implemented | auth.py |
| ltm auth ssl-crldp | Reference only; not implemented | auth.py |
| ltm auth ssl-ocsp | Reference only; not implemented | auth.py |
| ltm auth tacacs | Reference only; not implemented | auth.py |
| ltm cipher group | Reference only; not implemented | cipher.py |
| ltm cipher rule | Reference only; not implemented | cipher.py |
| ltm data-group external | Reference only; not implemented | data_group.py |
| ltm data-group internal | create, delete, list, modify | data_group.py |
| ltm default-node-monitor | Reference only; not implemented | default_node_monitor.py |
| ltm dns nameserver | Reference only; not implemented | dns.py |
| ltm ifile | Reference only; not implemented | ifile.py |
| ltm lsn-log-profile | Reference only; not implemented | lsn_pools.py |
| ltm lsn-pool | Reference only; not implemented | lsn_pools.py |
| ltm monitor diameter | Reference only; not implemented | monitor.py |
| ltm monitor dns | Reference only; not implemented | monitor.py |
| ltm monitor external | Reference only; not implemented | monitor.py |
| ltm monitor firepass | Reference only; not implemented | monitor.py |
| ltm monitor ftp | Reference only; not implemented | monitor.py |
| ltm monitor gateway-icmp | Reference only; not implemented | monitor.py |
| ltm monitor http | Reference only; not implemented | monitor.py |
| ltm monitor https | create, delete, list, modify, show | monitor.py |
| ltm monitor icmp | Reference only; not implemented | monitor.py |
| ltm monitor imap | Reference only; not implemented | monitor.py |
| ltm monitor inband | Reference only; not implemented | monitor.py |
| ltm monitor ldap | Reference only; not implemented | monitor.py |
| ltm monitor module-score | Reference only; not implemented | monitor.py |
| ltm monitor mqtt | Reference only; not implemented | monitor.py |
| ltm monitor mssql | Reference only; not implemented | monitor.py |
| ltm monitor mysql | Reference only; not implemented | monitor.py |
| ltm monitor nntp | Reference only; not implemented | monitor.py |
| ltm monitor none | Reference only; not implemented | monitor.py |
| ltm monitor oracle | Reference only; not implemented | monitor.py |
| ltm monitor pop3 | Reference only; not implemented | monitor.py |
| ltm monitor postgresql | Reference only; not implemented | monitor.py |
| ltm monitor radius | Reference only; not implemented | monitor.py |
| ltm monitor radius-accounting | Reference only; not implemented | monitor.py |
| ltm monitor real-server | Reference only; not implemented | monitor.py |
| ltm monitor rpc | Reference only; not implemented | monitor.py |
| ltm monitor sasp | Reference only; not implemented | monitor.py |
| ltm monitor scripted | Reference only; not implemented | monitor.py |
| ltm monitor sip | Reference only; not implemented | monitor.py |
| ltm monitor smb | Reference only; not implemented | monitor.py |
| ltm monitor smtp | Reference only; not implemented | monitor.py |
| ltm monitor snmp-dca | Reference only; not implemented | monitor.py |
| ltm monitor snmp-dca-base | Reference only; not implemented | monitor.py |
| ltm monitor soap | Reference only; not implemented | monitor.py |
| ltm monitor tcp | Reference only; not implemented | monitor.py |
| ltm monitor tcp-echo | Reference only; not implemented | monitor.py |
| ltm monitor tcp-half-open | Reference only; not implemented | monitor.py |
| ltm monitor udp | Reference only; not implemented | monitor.py |
| ltm monitor virtual-location | Reference only; not implemented | monitor.py |
| ltm monitor wap | Reference only; not implemented | monitor.py |
| ltm monitor wmi | Reference only; not implemented | monitor.py |
| ltm nat | Reference only; not implemented | nat.py |
| ltm node | create, delete, list, modify, reset-stats, show | node.py |
| ltm persistence cookie | create, delete, list, modify | persistence.py |
| ltm persistence dest-addr | Reference only; not implemented | persistence.py |
| ltm persistence global-settings | Reference only; not implemented | persistence.py |
| ltm persistence hash | Reference only; not implemented | persistence.py |
| ltm persistence msrdp | Reference only; not implemented | persistence.py |
| ltm persistence sip | Reference only; not implemented | persistence.py |
| ltm persistence source-addr | Reference only; not implemented | persistence.py |
| ltm persistence ssl | Reference only; not implemented | persistence.py |
| ltm persistence universal | Reference only; not implemented | persistence.py |
| ltm policy | Reference only; not implemented | policy.py |
| ltm pool | create, delete, list, modify, reset-stats, show | pool.py |
| ltm profile analytics | Reference only; not implemented | profile.py |
| ltm profile analytics alerts | Reference only; not implemented | profile.py |
| ltm profile analytics traffic-capture | Reference only; not implemented | profile.py |
| ltm profile certificate-authority | Reference only; not implemented | profile.py |
| ltm profile classification | Reference only; not implemented | profile.py |
| ltm profile client-ldap | Reference only; not implemented | profile.py |
| ltm profile client-ssl | create, delete, list, modify | profile.py |
| ltm profile dhcpv4 | Reference only; not implemented | profile.py |
| ltm profile dhcpv6 | Reference only; not implemented | profile.py |
| ltm profile diameter | Reference only; not implemented | profile.py |
| ltm profile dns | Reference only; not implemented | profile.py |
| ltm profile dns-logging | Reference only; not implemented | profile.py |
| ltm profile fasthttp | Reference only; not implemented | profile.py |
| ltm profile fastl4 | Reference only; not implemented | profile.py |
| ltm profile fix | Reference only; not implemented | profile.py |
| ltm profile ftp | Reference only; not implemented | profile.py |
| ltm profile gtp | Reference only; not implemented | profile.py |
| ltm profile html | Reference only; not implemented | profile.py |
| ltm profile http | create, delete, list, modify | profile.py |
| ltm profile http-compression | Reference only; not implemented | profile.py |
| ltm profile http2 | Reference only; not implemented | profile.py |
| ltm profile icap | Reference only; not implemented | profile.py |
| ltm profile iiop | Reference only; not implemented | profile.py |
| ltm profile ipother | Reference only; not implemented | profile.py |
| ltm profile ipsecalg | Reference only; not implemented | profile.py |
| ltm profile mblb | Reference only; not implemented | profile.py |
| ltm profile mssql | Reference only; not implemented | profile.py |
| ltm profile netflow | Reference only; not implemented | profile.py |
| ltm profile ntlm | Reference only; not implemented | profile.py |
| ltm profile ocsp-stapling-params | Reference only; not implemented | profile.py |
| ltm profile one-connect | Reference only; not implemented | profile.py |
| ltm profile pcp | Reference only; not implemented | profile.py |
| ltm profile pptp | Reference only; not implemented | profile.py |
| ltm profile qoe | Reference only; not implemented | profile.py |
| ltm profile radius | Reference only; not implemented | profile.py |
| ltm profile request-adapt | Reference only; not implemented | profile.py |
| ltm profile request-log | Reference only; not implemented | profile.py |
| ltm profile response-adapt | Reference only; not implemented | profile.py |
| ltm profile rewrite | Reference only; not implemented | profile.py |
| ltm profile rewrite uri-rules | Reference only; not implemented | profile.py |
| ltm profile rtsp | Reference only; not implemented | profile.py |
| ltm profile sctp | Reference only; not implemented | profile.py |
| ltm profile server-ldap | Reference only; not implemented | profile.py |
| ltm profile server-ssl | Reference only; not implemented | profile.py |
| ltm profile sip | Reference only; not implemented | profile.py |
| ltm profile smtp | Reference only; not implemented | profile.py |
| ltm profile smtps | Reference only; not implemented | profile.py |
| ltm profile socks | Reference only; not implemented | profile.py |
| ltm profile spdy | Reference only; not implemented | profile.py |
| ltm profile statistics | Reference only; not implemented | profile.py |
| ltm profile stream | Reference only; not implemented | profile.py |
| ltm profile tcp | create, delete, list, modify | profile.py |
| ltm profile tftp | Reference only; not implemented | profile.py |
| ltm profile udp | create, delete, list, modify | profile.py |
| ltm profile web-acceleration | Reference only; not implemented | profile.py |
| ltm profile web-security | Reference only; not implemented | profile.py |
| ltm profile websecurity | Reference only; not implemented | profile.py |
| ltm profile websocket | Reference only; not implemented | profile.py |
| ltm profile xml | Reference only; not implemented | profile.py |
| ltm rule | create, delete, list, modify | rule.py |
| ltm snat | create, delete, list, modify | snat.py |
| ltm snat-translation | Reference only; not implemented | snat_translation.py |
| ltm snatpool | create, delete, list, modify | snatpool.py |
| ltm traffic-class | Reference only; not implemented | traffic_class.py |
| ltm virtual | create, delete, list, modify, reset-stats, show | virtual.py |
| ltm virtual-address | delete, list | virtual_address.py |

Finite choices, supported references, collection actions, blocks, enum values and display flags are completed from operation schemas. Names are read from the live selected appliance, qualifying other partitions/folders. Arbitrary text, addresses, numbers, record names and stored iRule source receive value hints rather than fabricated suggestions. Unknown/mismatching references are not invented.
