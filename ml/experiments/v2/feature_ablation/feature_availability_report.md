# UNSW-NB15 42-Feature Availability Audit

| Feature | Category | Rationale |
| --- | --- | --- |
| `dur` | `1_basic_flow` | Flow duration; standard NetFlow/IPFIX field. |
| `proto` | `1_basic_flow` | L3/L4 protocol identifier; standard flow header. |
| `service` | `3_protocol_dpi` | Detected application protocol (http/dns/ftp/ssh); L7/port inspection. |
| `state` | `2_stateful_flow` | Connection state (FIN/CON/REQ/INT); stateful flow tracker. |
| `spkts` | `1_basic_flow` | Source-to-destination packet count; basic flow counter. |
| `dpkts` | `1_basic_flow` | Destination-to-source packet count; basic flow counter. |
| `sbytes` | `1_basic_flow` | Source-to-destination byte count; basic flow counter. |
| `dbytes` | `1_basic_flow` | Destination-to-source byte count; basic flow counter. |
| `rate` | `1_basic_flow` | Packets per second derived from dur and total packets. |
| `sttl` | `4_env_specific` | Source IP TTL; strongly encodes UNSW-NB15 lab topology/OS (31 vs 254). |
| `dttl` | `4_env_specific` | Destination IP TTL; encodes lab hop count/OS. |
| `sload` | `1_basic_flow` | Source bits per second derived from sbytes and dur. |
| `dload` | `1_basic_flow` | Destination bits per second derived from dbytes and dur. |
| `sloss` | `2_stateful_flow` | Source packet retransmissions/loss; stateful TCP tracking. |
| `dloss` | `2_stateful_flow` | Destination packet retransmissions/loss; stateful TCP tracking. |
| `sinpkt` | `1_basic_flow` | Source inter-packet arrival time; flow timing stat. |
| `dinpkt` | `1_basic_flow` | Destination inter-packet arrival time; flow timing stat. |
| `sjit` | `2_stateful_flow` | Source jitter; requires per-packet timing state. |
| `djit` | `2_stateful_flow` | Destination jitter; requires per-packet timing state. |
| `swin` | `2_stateful_flow` | Source TCP advertised window; TCP header state. |
| `stcpb` | `5_unavailable_seq` | Source TCP base sequence number; synthetic/Argus-only, absent in NetFlow. |
| `dtcpb` | `5_unavailable_seq` | Destination TCP base sequence number; absent in standard flow collectors. |
| `dwin` | `2_stateful_flow` | Destination TCP advertised window; TCP header state. |
| `tcprtt` | `2_stateful_flow` | TCP round-trip time (synack + ackdat); stateful handshake. |
| `synack` | `2_stateful_flow` | SYN to SYN-ACK delay; stateful handshake. |
| `ackdat` | `2_stateful_flow` | SYN-ACK to ACK delay; stateful handshake. |
| `smean` | `1_basic_flow` | Mean source packet size (sbytes / spkts). |
| `dmean` | `1_basic_flow` | Mean destination packet size (dbytes / dpkts). |
| `trans_depth` | `3_protocol_dpi` | HTTP pipelined request depth; requires HTTP L7 parser. |
| `response_body_len` | `3_protocol_dpi` | Uncompressed HTTP response body length; requires HTTP parser. |
| `ct_srv_src` | `2_stateful_flow` | Recent connections sharing service and src; sliding window. |
| `ct_state_ttl` | `4_env_specific` | Composite of state and lab-specific sttl/dttl ranges. |
| `ct_dst_ltm` | `2_stateful_flow` | Recent connections to dst IP; sliding window. |
| `ct_src_dport_ltm` | `2_stateful_flow` | Recent connections from src IP to dport; sliding window. |
| `ct_dst_sport_ltm` | `2_stateful_flow` | Recent connections to dst IP from sport; sliding window. |
| `ct_dst_src_ltm` | `2_stateful_flow` | Recent connections between src and dst IP; sliding window. |
| `is_ftp_login` | `3_protocol_dpi` | FTP session login flag; requires FTP L7 inspection. |
| `ct_ftp_cmd` | `3_protocol_dpi` | FTP command count in flow; requires FTP L7 inspection. |
| `ct_flw_http_mthd` | `3_protocol_dpi` | HTTP GET/POST method count; requires HTTP L7 inspection. |
| `ct_src_ltm` | `2_stateful_flow` | Recent connections from src IP; sliding window. |
| `ct_srv_dst` | `2_stateful_flow` | Recent connections sharing service and dst; sliding window. |
| `is_sm_ips_ports` | `2_stateful_flow` | Indicator whether src/dst IPs and ports match. |