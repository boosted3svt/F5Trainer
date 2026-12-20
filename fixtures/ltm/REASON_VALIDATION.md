# Trainee `show` reason evidence

`show ltm node`, `show ltm pool`, `show ltm pool ... members` and `show ltm virtual` use state-based appliance wording. They must never disclose instructor-only facts such as the correct backend port, wrong monitor protocol, expected Host/URI/body or missing route. Native health and administrative clues remain visible for troubleshooting.

| Condition | Reason policy |
| --- | --- |
| Healthy node | `Node address is available` |
| Node without service checking | `Node address does not have service checking enabled` |
| Healthy member | `Pool member is available` |
| Healthy member, own session disabled | `Pool member is available, user disabled` |
| Member monitor failure | `Pool member has been marked down by a monitor` |
| Own forced offline | `Forced down` (member transcript; node variant needs validation) |
| Member without service checking | `Pool member does not have service checking enabled` |
| Member waiting for a monitor result | `Pool member service checking is enabled, but result is not available yet` |
| Healthy pool / VIP | `The pool is available` / `The virtual server is available` |
| Pool / default-pool VIP with no eligible members | `The children pool member(s) are down` |
| Unknown aggregate, if projected | `The children pool member(s) either don't have service checking enabled, or service check results are not available yet` |
| Node health failure or pending node result | Reason absent pending native reference; remaining status fields still show health |
| Parent-only member failure | Reason absent pending native reference; own failed monitor can still report monitor failure |
| VIP without a default pool | Reason absent pending native reference; availability remains unknown |

Enabled unknown members remain eligible under the owner's accepted rule, so their pool/VIP is available. Administration does not overwrite monitor health. Existing availability/state/session semantics and configuration remain unchanged.

## Sources and limits

The machine-readable [evidence record](reason-evidence-001.json) pins retrieval hashes, repository revisions, quotations and scope. Small excerpts are preserved in [reason-sources](reason-sources). Sources include:

- [F5-hosted certification lab](https://clouddocs.f5.com/training/community/f5cert/html/class4/module5/lab2.html): member monitor-down and pool/VIP child-down reasons.
- [F5 ADC CLI lab](https://f5-agility-labs-adc.readthedocs.io/en/latest/class5/module1/lab1.html): actual BIG-IP 13.x pool/VIP output before and after a backend route repair. The failed output exposes the health symptom, not the missing route.
- [DevCentral administrative-state transcript](https://community.f5.com/t5/technical-forum/down-due-to-failure-vs-administratively-down/td-p/97516): available, user disabled, monitor-down and forced-down member reasons.
- [F5-maintained telemetry example](https://github.com/F5Networks/f5-telemetry-streaming/blob/7f94c559149ba28c83db35fc8aa35b01894d10f3/examples/output/system_poller/output.json): shared device statusReason cross-check; not a TMSH point-build transcript.
- Independent node CLI transcripts and an indexed F5 support title supplement those examples; their narrower provenance is recorded explicitly.

These sources do **not** establish every TMOS 17.x point-build variant. Real monitors may report monitor-specific errors and timestamp suffixes. Those are legitimate clues, but this implementation does not fabricate them or replace them with omniscient modeled diagnoses. Exact node failure, parent-only, pending and no-pool variants remain validation work. Formatting alignment is outside this policy.

Detailed `environment-monitors` and `network-probes` facts remain intact for instructor use. Old persisted illustrative Reason overrides are ignored on projection. Legacy `Simulator:` monitor errors are omitted from rendered trainee logs without changing archived events; this does not claim new native syslog message fidelity or remove existing SIM-VIP/SIM-STATE provenance labels.
