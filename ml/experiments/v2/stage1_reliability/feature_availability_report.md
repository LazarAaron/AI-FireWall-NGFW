# Stage 1 UCI Feature Availability Audit

| Feature | Availability Category | Operational Meaning |
| --- | --- | --- |
| `source_port` | `A_pre_decision` | Originating client port; known on first packet before firewall decision. |
| `destination_port` | `A_pre_decision` | Target service port; known on first packet before firewall decision. |
| `bytes_sent` | `B_flow_observation` | Outbound bytes transmitted by client during flow observation. |
| `pkts_sent` | `B_flow_observation` | Outbound packets sent by client during flow observation. |
| `elapsed_time_sec` | `B_flow_observation` | Session duration; known only during/after flow observation. |
| `bytes` | `B_flow_observation` | Bidirectional byte total (equals bytes_sent if inbound is blocked). |
| `packets` | `B_flow_observation` | Bidirectional packet total (equals pkts_sent if inbound is blocked). |
| `Bytes_Per_Packet` | `B_flow_observation` | bytes / (packets + 1e-6); flow packet density. |
| `Packets_Per_Sec` | `B_flow_observation` | packets / (elapsed_time_sec + 1e-3); flow burst velocity. |
| `nat_source_port` | `C_action_dependent` | Post-NAT source port; 0 in 99.9% deny / 100% drop (firewall outcome). |
| `nat_destination_port` | `C_action_dependent` | Post-NAT destination port; 0 when blocked before NAT. |
| `NAT_Mismatch` | `C_action_dependent` | Derived from nat_destination_port == 0 or != destination_port. |
| `bytes_received` | `C_action_dependent` | Inbound reply bytes; 0 when firewall drops/denies before handshake. |
| `pkts_received` | `C_action_dependent` | Inbound reply packets; 0 when firewall blocks session. |
| `Byte_Ratio` | `C_action_dependent` | bytes_sent / (bytes_received + 1); directly inflated when bytes_received == 0. |