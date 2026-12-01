"""
Unit tests for backend/mitigation.py (Phase 2b).
"""

import ast
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.mitigation import (
    build_iptables_rule,
    generate_incident_brief,
    recommend_mitigation,
)


class TestMitigationModule(unittest.TestCase):
    def test_01_all_nine_attack_families_mapped(self) -> None:
        expected_actions = {
            "DoS": "drop",
            "Worms": "drop",
            "Exploits": "reset-both",
            "Backdoor": "reset-both",
            "Backdoors": "reset-both",
            "Shellcode": "reset-both",
            "Reconnaissance": "drop",
            "Analysis": "drop",
            "Fuzzers": "deny (cooldown)",
            "Generic": "deny (cooldown)",
        }
        for family, expected_action in expected_actions.items():
            res = recommend_mitigation(
                {
                    "is_attack": True,
                    "attack_family": family,
                    "confidence": 0.9,
                    "threat_score": 90,
                    "tier": "Critical",
                },
                src_ip="203.0.113.10",
                proto="tcp",
            )
            self.assertEqual(res["recommended_action"], expected_action, family)
            self.assertEqual(res["severity"], "Critical")
            self.assertFalse(res["model_disagreement"])
            self.assertIn("RECOMMENDATION ONLY", res["iptables_rule"])

    def test_02_normal_traffic(self) -> None:
        res = recommend_mitigation(
            {
                "is_attack": False,
                "attack_family": "Normal",
                "confidence": 0.95,
                "threat_score": 10,
                "tier": "Low",
            },
            src_ip="10.0.0.15",
        )
        self.assertEqual(res["recommended_action"], "allow")
        self.assertEqual(res["severity"], "Low")
        self.assertIn("No block rule required", res["iptables_rule"])

    def test_03_zero_day_anomaly_flag(self) -> None:
        res = recommend_mitigation(
            {
                "predicted_action": "allow",
                "is_zero_day_anomaly": True,
                "threat_score": 55,
                "tier": "Medium",
            },
            src_ip="192.168.1.50",
        )
        self.assertEqual(res["predicted_label"], "Zero-Day Anomaly")
        self.assertEqual(res["recommended_action"], "quarantine (admin review)")
        self.assertEqual(res["severity"], "Medium")
        self.assertIn("TEMPLATE", res["iptables_rule"])

    def test_04_binary_multiclass_disagreement(self) -> None:
        res = recommend_mitigation(
            {
                "is_attack": True,
                "attack_family": "Normal",
                "confidence": 0.6,
                "threat_score": 60,
                "tier": "Medium",
            },
            src_ip="10.1.1.5",
        )
        self.assertTrue(res["model_disagreement"])
        self.assertEqual(res["recommended_action"], "review (model disagreement)")

    def test_05_valid_ipv4_and_ipv6(self) -> None:
        v4 = build_iptables_rule("drop", src_ip="198.51.100.7")
        self.assertIn("iptables -A INPUT -s 198.51.100.7 -j DROP", v4)

        v6 = build_iptables_rule("drop", src_ip="2001:db8::1")
        self.assertIn("ip6tables -A INPUT -s 2001:db8::1 -j DROP", v6)

    def test_06_missing_source_ip_uses_template_placeholder(self) -> None:
        rule = build_iptables_rule("drop", src_ip=None)
        self.assertIn("<SRC_IP>", rule)
        self.assertIn("TEMPLATE", rule)

    def test_07_invalid_ip_and_injection_rejected(self) -> None:
        for bad_ip in ("999.999.999.999", "1.2.3.4; rm -rf /", "8.8.8.8 && reboot"):
            with self.assertRaises(ValueError):
                build_iptables_rule("drop", src_ip=bad_ip)

    def test_08_valid_and_invalid_ports(self) -> None:
        stealth = build_iptables_rule(
            "drop (stealth)", src_ip="198.51.100.2", destination_port=22, proto="tcp"
        )
        self.assertIn("--dport 22 -j DROP", stealth)

        # Port 0 is valid metadata but must not emit --dport 0
        port_zero = build_iptables_rule(
            "drop (stealth)", src_ip="198.51.100.2", destination_port=0, proto="tcp"
        )
        self.assertIn("TEMPLATE", port_zero)
        self.assertNotIn("--dport 0", port_zero)

        for bad_port in (-1, 65536):
            with self.assertRaises(ValueError):
                build_iptables_rule("drop (stealth)", src_ip="198.51.100.2", destination_port=bad_port)

    def test_09_protocol_specific_behavior(self) -> None:
        tcp_reset = build_iptables_rule("reset-both", src_ip="198.51.100.9", proto="tcp")
        self.assertIn("--reject-with tcp-reset", tcp_reset)

        udp_reset = build_iptables_rule("reset-both", src_ip="198.51.100.9", proto="udp")
        self.assertNotIn("--reject-with tcp-reset", udp_reset)
        self.assertIn("-p udp", udp_reset)

        # Valid non-L4 UNSW-NB15 protocol names (hyphen/slash/dot) must not crash
        for iana_proto in ("aes-sp3-d", "a/n", "ax.25", "ipv6-frag"):
            rule = build_iptables_rule("reset-both", src_ip="198.51.100.9", proto=iana_proto)
            self.assertIn("TEMPLATE", rule)

        with self.assertRaises(ValueError):
            build_iptables_rule("reset-both", src_ip="198.51.100.9", proto="tcp; ls")

    def test_10_missing_shap_and_out_of_range_scores(self) -> None:
        brief_neg = generate_incident_brief("DoS", threat_score=-25, shap_top3=[])
        self.assertEqual(brief_neg["threat_score"], 0)
        self.assertEqual(brief_neg["severity"], "Low")
        self.assertIn("not available", brief_neg["summary"])

        brief_high = generate_incident_brief("Exploits", threat_score=140, shap_top3=None)
        self.assertEqual(brief_high["threat_score"], 100)
        self.assertEqual(brief_high["severity"], "Critical")

    def test_11_deterministic_incident_brief_differentiation_and_shap_direction(self) -> None:
        shap = [
            {"feature": "Byte_Ratio", "impact": 0.85},
            {"feature": "Bytes_Per_Packet", "impact": -0.42},
        ]
        b_dos = generate_incident_brief("DoS", 91, "Critical", shap)
        b_recon = generate_incident_brief("Reconnaissance", 70, "Medium", shap)
        b_zd = generate_incident_brief(
            "allow", 55, "Medium", shap, is_zero_day_anomaly=True
        )
        self.assertNotEqual(b_dos["summary"], b_recon["summary"])
        self.assertIn("not a confirmed zero-day exploit", b_zd["summary"])
        # Confirm signed SHAP values and direction without fake percentage signs
        self.assertIn("+0.8500, supporting", b_dos["summary"])
        self.assertIn("-0.4200, opposing", b_dos["summary"])
        self.assertNotIn("%", b_dos["summary"])
        # Determinism check
        self.assertEqual(b_dos, generate_incident_brief("DoS", 91, "Critical", shap))

    def test_12_no_os_command_execution_imports(self) -> None:
        source = (PROJECT_ROOT / "backend" / "mitigation.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        self.assertNotIn("subprocess", imported)
        self.assertNotIn("os", imported)


if __name__ == "__main__":
    unittest.main(verbosity=2)
