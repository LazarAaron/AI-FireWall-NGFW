export const STAGE1_FIELDS = [
  { key: 'source_port', label: 'Source Port', min: 0, max: 65535, isPort: true, help: 'Client source port (0–65535).' },
  { key: 'destination_port', label: 'Destination Port', min: 0, max: 65535, isPort: true, help: 'Target service port (0–65535).' },
  { key: 'nat_source_port', label: 'NAT Source Port', min: 0, max: 65535, isPort: true, advanced: true, help: 'Translated NAT source port (0 if dropped/untranslated).' },
  { key: 'nat_destination_port', label: 'NAT Destination Port', min: 0, max: 65535, isPort: true, advanced: true, help: 'Translated NAT destination port (0 if dropped/untranslated).' },
  { key: 'bytes', label: 'Total Bytes', min: 0, help: 'Total bytes transferred in flow.' },
  { key: 'bytes_sent', label: 'Bytes Sent', min: 0, help: 'Outbound bytes from initiator.' },
  { key: 'bytes_received', label: 'Bytes Received', min: 0, help: 'Inbound bytes returned.' },
  { key: 'packets', label: 'Total Packets', min: 0, help: 'Total packet count in session.' },
  { key: 'pkts_sent', label: 'Packets Sent', min: 0, help: 'Outbound packet count.' },
  { key: 'pkts_received', label: 'Packets Received', min: 0, help: 'Inbound packet count.' },
  { key: 'elapsed_time_sec', label: 'Elapsed Time (sec)', min: 0, help: 'Flow duration in whole seconds.' },
];

export const STAGE1_ILLUSTRATIVE_DEFAULT = {
  source_port: '57346',
  destination_port: '53',
  nat_source_port: '18432',
  nat_destination_port: '53',
  bytes: '210',
  bytes_sent: '110',
  bytes_received: '100',
  packets: '2',
  pkts_sent: '1',
  pkts_received: '1',
  elapsed_time_sec: '29',
  src_ip: '',
};

export const STAGE2_GROUPS = [
  {
    id: 'protocol',
    title: 'Protocol & Connection Details',
    fields: [
      { key: 'proto', label: 'Protocol (proto)', type: 'text', help: 'Lowercase protocol name (e.g., tcp, udp, arp, ospf).' },
      { key: 'service', label: 'Service (service)', type: 'text', help: 'Application service (e.g., http, dns, ftp, unknown).' },
      { key: 'state', label: 'Connection State (state)', type: 'text', help: 'Connection state code (e.g., fin, int, con, req).' },
      { key: 'dur', label: 'Duration (dur)', type: 'float', min: 0, help: 'Record total duration in seconds.' },
      { key: 'rate', label: 'Packet Rate (rate)', type: 'float', min: 0, help: 'Packets per second.' },
    ],
  },
  {
    id: 'packets',
    title: 'Packet & Byte Statistics',
    fields: [
      { key: 'spkts', label: 'Source Packets (spkts)', type: 'int', min: 0, help: 'Source-to-destination packet count.' },
      { key: 'dpkts', label: 'Dest Packets (dpkts)', type: 'int', min: 0, help: 'Destination-to-source packet count.' },
      { key: 'sbytes', label: 'Source Bytes (sbytes)', type: 'int', min: 0, help: 'Source-to-destination byte count.' },
      { key: 'dbytes', label: 'Dest Bytes (dbytes)', type: 'int', min: 0, help: 'Destination-to-source byte count.' },
      { key: 'smean', label: 'Source Mean Pkt Size (smean)', type: 'float', min: 0, help: 'Mean packet size transmitted by source.' },
      { key: 'dmean', label: 'Dest Mean Pkt Size (dmean)', type: 'float', min: 0, help: 'Mean packet size transmitted by destination.' },
      { key: 'sload', label: 'Source Load (sload)', type: 'float', min: 0, advanced: true, help: 'Source bits per second.' },
      { key: 'dload', label: 'Dest Load (dload)', type: 'float', min: 0, advanced: true, help: 'Destination bits per second.' },
      { key: 'sloss', label: 'Source Retrans/Loss (sloss)', type: 'int', min: 0, advanced: true, help: 'Source packets retransmitted or dropped.' },
      { key: 'dloss', label: 'Dest Retrans/Loss (dloss)', type: 'int', min: 0, advanced: true, help: 'Destination packets retransmitted or dropped.' },
    ],
  },
  {
    id: 'timing',
    title: 'Timing & Transport Features',
    advancedGroup: true,
    fields: [
      { key: 'sttl', label: 'Source TTL (sttl)', type: 'int', min: 0, help: 'Source-to-destination time to live.' },
      { key: 'dttl', label: 'Dest TTL (dttl)', type: 'int', min: 0, help: 'Destination-to-source time to live.' },
      { key: 'sinpkt', label: 'Source Inter-Pkt (sinpkt)', type: 'float', min: 0, help: 'Source inter-packet arrival time (ms).' },
      { key: 'dinpkt', label: 'Dest Inter-Pkt (dinpkt)', type: 'float', min: 0, help: 'Destination inter-packet arrival time (ms).' },
      { key: 'sjit', label: 'Source Jitter (sjit)', type: 'float', min: 0, help: 'Source jitter (ms).' },
      { key: 'djit', label: 'Dest Jitter (djit)', type: 'float', min: 0, help: 'Destination jitter (ms).' },
      { key: 'swin', label: 'Source TCP Window (swin)', type: 'int', min: 0, help: 'Source TCP window advertisement.' },
      { key: 'dwin', label: 'Dest TCP Window (dwin)', type: 'int', min: 0, help: 'Destination TCP window advertisement.' },
      { key: 'stcpb', label: 'Source TCP Base Seq (stcpb)', type: 'int', min: 0, excludedFromV2: true, help: 'Excluded from v2 inference; kept for 42-feature API validation.' },
      { key: 'dtcpb', label: 'Dest TCP Base Seq (dtcpb)', type: 'int', min: 0, excludedFromV2: true, help: 'Excluded from v2 inference; kept for 42-feature API validation.' },
      { key: 'tcprtt', label: 'TCP RTT (tcprtt)', type: 'float', min: 0, help: 'TCP setup round-trip time.' },
      { key: 'synack', label: 'SYN-ACK Time (synack)', type: 'float', min: 0, help: 'Time between SYN and SYN-ACK.' },
      { key: 'ackdat', label: 'ACK-DATA Time (ackdat)', type: 'float', min: 0, help: 'Time between SYN-ACK and ACK.' },
    ],
  },
  {
    id: 'stateful',
    title: 'Stateful Connection & Application Counters',
    advancedGroup: true,
    fields: [
      { key: 'trans_depth', label: 'HTTP Trans Depth (trans_depth)', type: 'int', min: 0, help: 'Pipelined HTTP transaction depth.' },
      { key: 'response_body_len', label: 'HTTP Body Len (response_body_len)', type: 'int', min: 0, help: 'Uncompressed HTTP response body bytes.' },
      { key: 'ct_srv_src', label: 'ct_srv_src', type: 'int', min: 0, help: 'Connections with same service & src IP in last 100.' },
      { key: 'ct_state_ttl', label: 'ct_state_ttl', type: 'int', min: 0, help: 'Connections for state/TTL combination.' },
      { key: 'ct_dst_ltm', label: 'ct_dst_ltm', type: 'int', min: 0, help: 'Connections to same destination IP in last 100.' },
      { key: 'ct_src_dport_ltm', label: 'ct_src_dport_ltm', type: 'int', min: 0, help: 'Connections with same src IP & dst port.' },
      { key: 'ct_dst_sport_ltm', label: 'ct_dst_sport_ltm', type: 'int', min: 0, help: 'Connections with same dst IP & src port.' },
      { key: 'ct_dst_src_ltm', label: 'ct_dst_src_ltm', type: 'int', min: 0, help: 'Connections between same src & dst IPs.' },
      { key: 'is_ftp_login', label: 'is_ftp_login', type: 'int', min: 0, help: '1 if FTP session authenticated, else 0.' },
      { key: 'ct_ftp_cmd', label: 'ct_ftp_cmd', type: 'int', min: 0, help: 'Count of FTP commands in session.' },
      { key: 'ct_flw_http_mthd', label: 'ct_flw_http_mthd', type: 'int', min: 0, help: 'Count of HTTP methods in flow.' },
      { key: 'ct_src_ltm', label: 'ct_src_ltm', type: 'int', min: 0, help: 'Connections from same src IP in last 100.' },
      { key: 'ct_srv_dst', label: 'ct_srv_dst', type: 'int', min: 0, help: 'Connections with same service & dst IP.' },
      { key: 'is_sm_ips_ports', label: 'is_sm_ips_ports', type: 'int', min: 0, help: '1 if src/dst IP and port match, else 0.' },
    ],
  },
];

// Illustrative safe benchmark defaults matching UNSW-NB15 42-feature schema (DoS-like OSPF profile)
export const STAGE2_ILLUSTRATIVE_DEFAULT = {
  dur: '0.921987',
  proto: 'ospf',
  service: 'unknown',
  state: 'int',
  spkts: '20',
  dpkts: '0',
  sbytes: '1280',
  dbytes: '0',
  rate: '20.607666',
  sttl: '254',
  dttl: '0',
  sload: '10551.125',
  dload: '0',
  sloss: '0',
  dloss: '0',
  sinpkt: '48.525633',
  dinpkt: '0',
  sjit: '52.253805',
  djit: '0',
  swin: '0',
  stcpb: '0',
  dtcpb: '0',
  dwin: '0',
  tcprtt: '0',
  synack: '0',
  ackdat: '0',
  smean: '64',
  dmean: '0',
  trans_depth: '0',
  response_body_len: '0',
  ct_srv_src: '2',
  ct_state_ttl: '2',
  ct_dst_ltm: '2',
  ct_src_dport_ltm: '2',
  ct_dst_sport_ltm: '2',
  ct_dst_src_ltm: '2',
  is_ftp_login: '0',
  ct_ftp_cmd: '0',
  ct_flw_http_mthd: '0',
  ct_src_ltm: '2',
  ct_srv_dst: '2',
  is_sm_ips_ports: '0',
};

const IPV4_OR_V6_SIMPLE_RE = /^[0-9a-fA-F:.]+$/;

export function buildStage1Payload(formValues) {
  const errors = {};
  const payload = {};

  for (const field of STAGE1_FIELDS) {
    const raw = String(formValues?.[field.key] ?? '').trim();
    if (raw === '') {
      errors[field.key] = `${field.label} is required.`;
      continue;
    }
    const num = Number(raw);
    if (!Number.isFinite(num) || !Number.isInteger(num) || num < 0) {
      errors[field.key] = `${field.label} must be a non-negative integer.`;
      continue;
    }
    if (field.isPort && num > 65535) {
      errors[field.key] = `${field.label} must be between 0 and 65535.`;
      continue;
    }
    payload[field.key] = num;
  }

  const srcIp = String(formValues?.src_ip ?? '').trim();
  if (srcIp) {
    if (!IPV4_OR_V6_SIMPLE_RE.test(srcIp)) {
      errors.src_ip = 'Optional Source IP must be a valid IPv4 or IPv6 address.';
    } else {
      payload.src_ip = srcIp;
    }
  }

  return { valid: Object.keys(errors).length === 0, errors, payload };
}

export function buildStage2Payload(formValues, optionalSrcIp = '') {
  const errors = {};
  const features = {};

  for (const group of STAGE2_GROUPS) {
    for (const field of group.fields) {
      const raw = String(formValues?.[field.key] ?? '').trim();
      if (raw === '') {
        errors[field.key] = `${field.label} is required.`;
        continue;
      }
      if (field.type === 'text') {
        features[field.key] = raw.toLowerCase();
      } else {
        const num = Number(raw);
        if (!Number.isFinite(num) || num < 0) {
          errors[field.key] = `${field.label} must be a finite number >= 0.`;
          continue;
        }
        if (field.type === 'int' && !Number.isInteger(num)) {
          errors[field.key] = `${field.label} must be a whole integer.`;
          continue;
        }
        features[field.key] = num;
      }
    }
  }

  const payload = { features };
  const cleanedIp = String(optionalSrcIp || '').trim();
  if (cleanedIp) {
    if (!IPV4_OR_V6_SIMPLE_RE.test(cleanedIp)) {
      errors.src_ip = 'Optional Source IP must be a valid IPv4 or IPv6 address.';
    } else {
      payload.src_ip = cleanedIp;
    }
  }

  return { valid: Object.keys(errors).length === 0, errors, payload };
}

export function parseManualJsonInput(rawText, stage) {
  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch {
    return { valid: false, error: 'Invalid JSON syntax. Please check braces, quotes, and commas.' };
  }

  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return { valid: false, error: 'JSON root must be an object mapping feature names to values.' };
  }

  if (stage === 1) {
    const stringified = {};
    for (const field of STAGE1_FIELDS) {
      if (parsed[field.key] === undefined || parsed[field.key] === null) {
        return { valid: false, error: `Missing required Stage 1 field: ${field.key}` };
      }
      stringified[field.key] = String(parsed[field.key]);
    }
    if (parsed.src_ip !== undefined) {
      stringified.src_ip = String(parsed.src_ip);
    }
    const check = buildStage1Payload(stringified);
    if (!check.valid) {
      const firstErr = Object.values(check.errors)[0];
      return { valid: false, error: firstErr };
    }
    return { valid: true, payload: check.payload, formValues: stringified };
  }

  const featureObj =
    parsed.features && typeof parsed.features === 'object' && !Array.isArray(parsed.features)
      ? parsed.features
      : parsed;

  const stringified = {};
  for (const group of STAGE2_GROUPS) {
    for (const field of group.fields) {
      if (featureObj[field.key] === undefined || featureObj[field.key] === null) {
        return { valid: false, error: `Missing required Stage 2 feature: ${field.key}` };
      }
      stringified[field.key] = String(featureObj[field.key]);
    }
  }

  const check = buildStage2Payload(stringified, parsed.src_ip || '');
  if (!check.valid) {
    const firstErr = Object.values(check.errors)[0];
    return { valid: false, error: firstErr };
  }
  return { valid: true, payload: check.payload, formValues: stringified };
}
