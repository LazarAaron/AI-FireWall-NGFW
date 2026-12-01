"""
Mitigation Playbook Mapper, Safe iptables Recommendation Builder, and
Deterministic Incident Brief Generator (Phase 2b).

Implements Sections 5.2 and 5.4 of SPEC.md without any external LLM APIs
and without ever executing OS or firewall commands. All generated iptables
strings are text-only recommendations requiring administrator review.
"""

import ipaddress
import re
from typing import Any


ALLOWED_PROTOCOLS = {"tcp", "udp", "icmp", "icmpv6", "sctp"}
SAFE_PROTOCOL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]*$")

# Normalize minor singular/plural differences (e.g., SPEC 'Backdoors' vs UNSW 'Backdoor')
LABEL_ALIASES = {
    "backdoors": "Backdoor",
    "backdoor": "Backdoor",
    "dos": "DoS",
    "worms": "Worms",
    "exploits": "Exploits",
    "shellcode": "Shellcode",
    "reconnaissance": "Reconnaissance",
    "analysis": "Analysis",
    "fuzzers": "Fuzzers",
    "generic": "Generic",
    "normal": "Normal",
    "allow": "allow",
    "deny": "deny",
    "drop": "drop",
    "reset-both": "reset-both",
}

# Category-specific behavioral descriptions for distinct incident briefs
CATEGORY_DESCRIPTIONS = {
    "DoS": "high-rate denial-of-service traffic that may exhaust bandwidth or connection tables",
    "Worms": "rapid lateral propagation behavior characteristic of self-replicating worm activity",
    "Exploits": "active payload exploitation targeting a service or application vulnerability",
    "Backdoor": "unauthorized persistent access or command-and-control channel behavior",
    "Shellcode": "suspected shellcode delivery or remote code execution payload patterns",
    "Reconnaissance": "network reconnaissance, port sweeping, or service enumeration probes",
    "Analysis": "traffic analysis, OS fingerprinting, or active probing behavior",
    "Fuzzers": "malformed or randomized protocol inputs indicative of fuzzing",
    "Generic": "automated cipher or signature-probing bursts matching generic attack patterns",
    "Zero-Day Anomaly": "a suspected behavioral anomaly flagged by the unsupervised IsolationForest guard on otherwise permitted traffic (not a confirmed zero-day exploit)",
    "deny": "policy-violating traffic flagged for active rejection",
    "drop": "unwanted or unauthorized traffic flagged for silent packet discard",
    "reset-both": "high-risk session activity flagged for bidirectional TCP connection termination",
    "Normal": "benign baseline network traffic with no attack indicators",
    "allow": "standard permitted traffic consistent with normal firewall baselines",
}


def clamp_threat_score(threat_score: int | float) -> int:
    """Clamp threat score into valid 0-100 integer range."""
    try:
        numeric = int(round(float(threat_score)))
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, numeric))


def normalize_tier(threat_score: int, tier: str | None = None) -> str:
    """Return consistent severity tier for a clamped 0-100 threat score."""
    if tier in ("Critical", "Medium", "Low"):
        return tier
    if threat_score >= 85:
        return "Critical"
    if threat_score >= 50:
        return "Medium"
    return "Low"


def normalize_label(label: str) -> str:
    """Normalize attack or policy label while preserving display casing."""
    cleaned = str(label).strip()
    return LABEL_ALIASES.get(cleaned.lower(), cleaned)


def validate_source_ip(src_ip: str | None) -> tuple[str, bool, int | None]:
    """
    Validate source IP using Python's ipaddress module.

    Returns (ip_or_placeholder, is_known_valid_ip, ip_version).
    Raises ValueError if a non-empty string is not a valid IPv4/IPv6 address.
    """
    if src_ip is None or not str(src_ip).strip():
        return "<SRC_IP>", False, None
    cleaned = str(src_ip).strip()
    ip_obj = ipaddress.ip_address(cleaned)
    return str(ip_obj), True, ip_obj.version


def validate_destination_port(port: int | None) -> int | None:
    """
    Validate destination port in 0-65535.
    Returns None when port is missing or 0 (cannot be used in --dport matching).
    Raises ValueError for out-of-range or non-integer values.
    """
    if port is None:
        return None
    if isinstance(port, bool) or not isinstance(port, int):
        raise ValueError(f"Destination port must be an integer, got {type(port).__name__}.")
    if port < 0 or port > 65535:
        raise ValueError(f"Destination port must be within 0-65535, got {port}.")
    if port == 0:
        return None
    return port


def validate_protocol(proto: str | None) -> str | None:
    """
    Validate protocol against safe iptables -p whitelist.
    Valid non-L4 IANA names (e.g. 'aes-sp3-d', 'a/n', 'ax.25') return None cleanly.
    Raises ValueError on unsafe/injection characters.
    """
    if proto is None or not str(proto).strip():
        return None
    cleaned = str(proto).strip().lower()
    if cleaned in ("-", "unknown", "any"):
        return None
    if not SAFE_PROTOCOL_NAME_RE.match(cleaned):
        raise ValueError(f"Invalid protocol string: {proto!r}")
    if cleaned in ALLOWED_PROTOCOLS:
        return cleaned
    return None


def build_iptables_rule(
    recommended_action: str,
    src_ip: str | None = None,
    destination_port: int | None = None,
    proto: str | None = None,
) -> str:
    """
    Build a TEXT-ONLY Linux iptables/ip6tables recommendation.
    Never executes any command. Marks templates clearly when parameters are missing.
    """
    ip_str, has_valid_ip, ip_version = validate_source_ip(src_ip)
    valid_port = validate_destination_port(destination_port)
    valid_proto = validate_protocol(proto)

    tool = "ip6tables" if ip_version == 6 else "iptables"
    notice = "# RECOMMENDATION ONLY (not executed; requires administrator review): "

    if recommended_action == "allow":
        return f"{notice}No block rule required; traffic matches normal baseline."

    if recommended_action in ("quarantine (admin review)", "review (model disagreement)"):
        return (
            f"{notice}# TEMPLATE (manual investigation required before blocking): "
            f"Inspect host {ip_str} logs and apply temporary host isolation if confirmed."
        )

    if recommended_action == "reset-both":
        # --reject-with tcp-reset is only valid for TCP in iptables
        if valid_proto == "tcp":
            cmd = f"{tool} -A INPUT -p tcp -s {ip_str} -j REJECT --reject-with tcp-reset"
            if not has_valid_ip:
                return f"{notice}# TEMPLATE (missing source IP): {cmd}"
            return f"{notice}{cmd}"
        if valid_proto is not None:
            cmd = f"{tool} -A INPUT -p {valid_proto} -s {ip_str} -j DROP"
            note = " (tcp-reset is TCP-only; using DROP for non-TCP protocol)"
            prefix = "# TEMPLATE (missing source IP): " if not has_valid_ip else ""
            return f"{notice}{prefix}{cmd}{note}"
        return (
            f"{notice}# TEMPLATE (missing protocol='tcp'"
            f"{' and source IP' if not has_valid_ip else ''}): "
            f"{tool} -A INPUT -p tcp -s {ip_str} -j REJECT --reject-with tcp-reset"
        )

    if recommended_action == "drop (stealth)":
        # Port-specific stealth DROP requires validated protocol (tcp/udp) and port 1-65535
        if has_valid_ip and valid_proto in ("tcp", "udp") and valid_port is not None:
            return (
                f"{notice}{tool} -A INPUT -s {ip_str} -p {valid_proto} "
                f"--dport {valid_port} -j DROP"
            )
        missing_parts = []
        if not has_valid_ip:
            missing_parts.append("source IP")
        if valid_proto not in ("tcp", "udp"):
            missing_parts.append("tcp/udp protocol")
        if valid_port is None:
            missing_parts.append("destination port 1-65535")
        proto_token = valid_proto if valid_proto in ("tcp", "udp") else "<PROTO>"
        port_token = str(valid_port) if valid_port is not None else "<DPORT>"
        return (
            f"{notice}# TEMPLATE (missing {', '.join(missing_parts)}): "
            f"{tool} -A INPUT -s {ip_str} -p {proto_token} --dport {port_token} -j DROP"
        )

    if recommended_action == "drop":
        cmd = f"{tool} -A INPUT -s {ip_str} -j DROP"
        if not has_valid_ip:
            return f"{notice}# TEMPLATE (missing source IP): {cmd} (plus rate-limit review)"
        return f"{notice}{cmd} (consider connection rate-limiting rather than single-rule block)"

    if recommended_action in ("deny (cooldown)", "deny"):
        cmd = f"{tool} -A INPUT -s {ip_str} -j REJECT"
        if not has_valid_ip:
            return f"{notice}# TEMPLATE (missing source IP): {cmd} (apply temporary cooldown)"
        return f"{notice}{cmd} (apply temporary cooldown and review host)"

    return f"{notice}# TEMPLATE (manual review required for action '{recommended_action}'): {tool} -A INPUT -s {ip_str} -j DROP"


def recommend_mitigation(
    prediction: dict[str, Any],
    src_ip: str | None = None,
    destination_port: int | None = None,
    proto: str | None = None,
) -> dict[str, Any]:
    """
    Map Stage 1 or Stage 2 prediction outputs to a structured mitigation recommendation.

    Separates predicted ML label, recommended security action, severity, reason,
    model disagreement flag, and text-only iptables recommendation.
    """
    threat_score = clamp_threat_score(prediction.get("threat_score", 0))
    severity = normalize_tier(threat_score, prediction.get("tier"))

    # Detect whether input comes from Stage 2 ('attack_family') or Stage 1 ('predicted_action')
    if "attack_family" in prediction:
        is_attack = bool(prediction.get("is_attack", False))
        predicted_label = normalize_label(str(prediction["attack_family"]))
        model_disagreement = (is_attack and predicted_label == "Normal") or (
            not is_attack and predicted_label != "Normal"
        )

        if model_disagreement:
            recommended_action = "review (model disagreement)"
            reason = (
                f"Recommended for administrator review: binary detector (is_attack={is_attack}) "
                f"disagrees with multiclass label '{predicted_label}'. No action has been enforced."
            )
            rule_key = "review (model disagreement)"
        elif predicted_label in ("DoS", "Worms"):
            recommended_action = "drop"
            reason = (
                f"Recommended silent DROP for {predicted_label} to curb flooding/propagation "
                f"without sending ICMP/TCP replies. Not yet enforced."
            )
            rule_key = "drop"
        elif predicted_label in ("Exploits", "Backdoor", "Shellcode"):
            recommended_action = "reset-both"
            reason = (
                f"Recommended active TCP reset/termination for {predicted_label} to sever "
                f"suspected exploitation or C2 sessions. Not yet enforced."
            )
            rule_key = "reset-both"
        elif predicted_label in ("Reconnaissance", "Analysis"):
            recommended_action = "drop"
            reason = (
                f"Recommended stealth DROP for {predicted_label} to conceal open/closed port "
                f"states from probes. Not yet enforced."
            )
            rule_key = "drop (stealth)"
        elif predicted_label in ("Fuzzers", "Generic"):
            recommended_action = "deny (cooldown)"
            reason = (
                f"Recommended explicit REJECT with temporary cooldown for {predicted_label}. "
                f"Not yet enforced."
            )
            rule_key = "deny (cooldown)"
        elif predicted_label == "Normal" and not is_attack:
            if threat_score >= 50:
                recommended_action = "quarantine (admin review)"
                reason = (
                    f"Elevated threat score ({threat_score}/100) on Normal classification; "
                    f"recommended for administrator review. Not yet enforced."
                )
                rule_key = "quarantine (admin review)"
            else:
                recommended_action = "allow"
                reason = "Consistent Normal classification within low-risk threshold; permit recommended."
                rule_key = "allow"
        else:
            recommended_action = "quarantine (admin review)"
            reason = f"Unrecognized attack label '{predicted_label}'; administrator review recommended."
            rule_key = "quarantine (admin review)"
    else:
        # Stage 1 policy prediction
        raw_action = normalize_label(str(prediction.get("predicted_action", "allow")))
        is_zero_day = bool(prediction.get("is_zero_day_anomaly", False))
        predicted_label = "Zero-Day Anomaly" if is_zero_day else raw_action
        model_disagreement = False

        if is_zero_day:
            recommended_action = "quarantine (admin review)"
            reason = (
                "Stage 1 classifier predicted 'allow', but IsolationForest flagged a behavioral "
                "outlier; recommended for quarantine and administrator review. Not yet enforced."
            )
            rule_key = "quarantine (admin review)"
        elif raw_action == "reset-both":
            recommended_action = "reset-both"
            reason = "Stage 1 policy engine recommended TCP session termination (reset-both). Not yet enforced."
            rule_key = "reset-both"
        elif raw_action == "drop":
            recommended_action = "drop"
            reason = "Stage 1 policy engine recommended silent packet DROP. Not yet enforced."
            rule_key = "drop (stealth)" if destination_port else "drop"
        elif raw_action == "deny":
            recommended_action = "deny (cooldown)"
            reason = "Stage 1 policy engine recommended explicit REJECT (deny) with cooldown. Not yet enforced."
            rule_key = "deny (cooldown)"
        elif raw_action == "allow" and threat_score >= 50:
            recommended_action = "quarantine (admin review)"
            reason = (
                f"Stage 1 predicted 'allow' with elevated threat score ({threat_score}/100); "
                f"recommended for administrator review. Not yet enforced."
            )
            rule_key = "quarantine (admin review)"
        else:
            recommended_action = "allow"
            reason = "Stage 1 policy engine permitted flow within normal baseline."
            rule_key = "allow"

    iptables_rule = build_iptables_rule(
        recommended_action=rule_key,
        src_ip=src_ip,
        destination_port=destination_port,
        proto=proto,
    )

    return {
        "predicted_label": predicted_label,
        "recommended_action": recommended_action,
        "severity": severity,
        "threat_score": threat_score,
        "reason": reason,
        "model_disagreement": model_disagreement,
        "iptables_rule": iptables_rule,
    }


def _format_shap_drivers(shap_top3: list[dict[str, Any]] | None) -> str:
    """Format up to 3 SHAP drivers accurately using signed attribution direction."""
    if not shap_top3:
        return "Local SHAP feature attributions were not available for this prediction."

    parts = []
    for item in shap_top3[:3]:
        feature = str(item.get("feature", "unknown"))
        try:
            impact = float(item.get("impact", 0.0))
        except (TypeError, ValueError):
            impact = 0.0
        direction = "supporting" if impact >= 0 else "opposing"
        parts.append(f"{feature} (SHAP {impact:+.4f}, {direction} this label)")
    return "Top SHAP attributions: " + "; ".join(parts) + "."


def generate_incident_brief(
    predicted_label: str,
    threat_score: int | float,
    tier: str | None = None,
    shap_top3: list[dict[str, Any]] | None = None,
    flow: dict[str, Any] | None = None,
    is_zero_day_anomaly: bool = False,
    model_disagreement: bool = False,
) -> dict[str, Any]:
    """
    Generate a deterministic 2-sentence incident summary and remediation checklist.
    No external LLM APIs or network calls are used.
    """
    score = clamp_threat_score(threat_score)
    severity = normalize_tier(score, tier)
    norm_label = "Zero-Day Anomaly" if is_zero_day_anomaly else normalize_label(predicted_label)

    description = CATEGORY_DESCRIPTIONS.get(
        norm_label,
        f"network activity classified as '{norm_label}'",
    )

    if model_disagreement:
        sentence1 = (
            f"[{severity} | Score {score}/100] Binary and multiclass models disagreed on this flow "
            f"(label '{norm_label}'), indicating {description} that requires conservative review."
        )
    else:
        sentence1 = (
            f"[{severity} | Score {score}/100] Flow telemetry was flagged as {norm_label}, "
            f"reflecting {description}."
        )

    sentence2 = _format_shap_drivers(shap_top3)
    summary = f"{sentence1} {sentence2}"

    if norm_label in ("Normal", "allow") and not model_disagreement:
        checklist = [
            "Confirm flow aligns with expected baseline traffic.",
            "No immediate blocking action required.",
            "Continue passive monitoring for behavioral drift.",
        ]
    elif norm_label == "Zero-Day Anomaly" or model_disagreement:
        checklist = [
            "Review source/destination ports and byte asymmetry before applying any permanent block.",
            "Inspect endpoint process activity for unauthorized outbound transfers.",
            "Keep flow quarantined in the SOC review queue until verified by an administrator.",
        ]
    else:
        checklist = [
            f"Verify host logs and packet metadata associated with '{norm_label}' before enforcing rules.",
            "Review the recommended iptables syntax and replace any placeholder values (<SRC_IP>, <DPORT>) if needed.",
            "Apply temporary isolation or rate-limiting if malicious activity is confirmed on the endpoint.",
        ]

    return {
        "detected_threat": norm_label,
        "severity": severity,
        "threat_score": score,
        "summary": summary,
        "remediation_checklist": checklist,
    }
