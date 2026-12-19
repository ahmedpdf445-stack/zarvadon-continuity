import json
import os
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from zarvadon_continuity.checks.dns import (
    _encode_name,
    _registrable,
    build_query,
    check_nameserver_failover,
    parse_response,
)
from zarvadon_continuity.checks.export import check_export
from zarvadon_continuity.checks.kit import check_kit
from zarvadon_continuity.checks.mail import MailRoute, check_mail, confirm_delivery, send_probe
from zarvadon_continuity.testing.servers import IMAPLite, SMTPSink


def response_packet() -> bytes:
    """A DNS response with one A record and one NS record, using compression."""
    question = _encode_name("example.com") + struct.pack(">HH", 1, 1)
    header = struct.pack(">HHHHHH", 0x1234, 0x8180, 1, 2, 0, 0)
    pointer = b"\xc0\x0c"
    a_record = pointer + struct.pack(">HHIH", 1, 1, 300, 4) + bytes([93, 184, 216, 34])
    ns_name = _encode_name("ns1.example.com")
    ns_record = pointer + struct.pack(">HHIH", 2, 1, 300, len(ns_name)) + ns_name
    return header + question + a_record + ns_record


class DNSTests(unittest.TestCase):
    def test_parse_response_reads_records_and_pointers(self):
        resp = parse_response(response_packet())
        self.assertEqual(resp.rcode, 0)
        self.assertEqual(resp.values("A"), ["93.184.216.34"])
        self.assertEqual(resp.values("NS"), ["ns1.example.com"])

    def test_build_query_has_a_question(self):
        packet = build_query("example.com", 1, qid=7)
        self.assertEqual(packet[:2], b"\x00\x07")
        self.assertEqual(struct.unpack(">H", packet[4:6])[0], 1)

    def test_registrable_domain_groups_nameservers(self):
        self.assertEqual(_registrable("elliott.ns.cloudflare.com"), "cloudflare.com")
        self.assertEqual(_registrable("ns1.example.co.uk"), "example.co.uk")

    def test_failover_check_fails_when_nothing_answers(self):
        result = check_nameserver_failover("example.com", ("192.0.2.1",), timeout=0.3)
        self.assertFalse(result["pass"])
        self.assertEqual(result["answering_count"], 0)


class MailTests(unittest.TestCase):
    def setUp(self):
        self.user = "recovery@secondary.test"
        self.password = "s3cret"
        os.environ["TEST_MAIL_PW"] = self.password
        self.sink = SMTPSink(users={self.user: self.password}).start()
        self.imap = IMAPLite(users={self.user: self.password}).start()
        self.route = MailRoute(
            smtp_host="127.0.0.1",
            smtp_port=self.sink.port,
            smtp_starttls=False,
            smtp_user=self.user,
            smtp_password_env="TEST_MAIL_PW",
            imap_host="127.0.0.1",
            imap_port=self.imap.port,
            imap_ssl=False,
            imap_user=self.user,
            imap_password_env="TEST_MAIL_PW",
            timeout=5.0,
        )

    def tearDown(self):
        self.sink.stop()
        self.imap.stop()
        os.environ.pop("TEST_MAIL_PW", None)

    def test_delivery_is_confirmed_end_to_end(self):
        sent = send_probe(self.route, "billing@primary.test", self.user)
        self.assertTrue(sent["pass"])
        self.imap.messages = list(self.sink.messages)
        confirmed = confirm_delivery(self.route, str(sent["message_id"]), timeout=3, poll_interval=0.2)
        self.assertTrue(confirmed["pass"])
        self.assertEqual(confirmed["found"], ["1"])

    def test_check_mail_requires_both_halves(self):
        # The IMAP store never receives the message, so the route must fail
        # even though the SMTP server accepted it.
        result = check_mail(self.route, "billing@primary.test", self.user, confirm_timeout=0)
        self.assertFalse(result["pass"])
        self.assertEqual(result["stage"], "confirm")

    def test_wrong_password_fails_at_auth(self):
        os.environ["TEST_MAIL_PW"] = "wrong"
        result = send_probe(self.route, "billing@primary.test", self.user)
        self.assertFalse(result["pass"])
        self.assertIn("error", result)

    def test_missing_message_never_confirms(self):
        self.imap.messages = []
        result = confirm_delivery(self.route, "<nope@probe>", timeout=0.5, poll_interval=0.2)
        self.assertFalse(result["pass"])


class KitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, payload):
        path = self.dir / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_complete_kit_passes(self):
        path = self.write(
            "kit.json",
            {"assets": {"mail": {"username": "u", "secret_ref": "vault://mail"}}},
        )
        result = check_kit(path, ["mail"])
        self.assertTrue(result["pass"])
        self.assertTrue(result["per_asset"]["mail"]["pass"])

    def test_missing_asset_fails_but_covered_assets_still_count(self):
        path = self.write(
            "kit.json",
            {"assets": {"mail": {"username": "u", "secret_ref": "vault://mail"}}},
        )
        result = check_kit(path, ["mail", "payments"])
        self.assertFalse(result["pass"])
        self.assertTrue(result["per_asset"]["mail"]["pass"])
        self.assertFalse(result["per_asset"]["payments"]["pass"])
        self.assertEqual(result["missing"], ["payments"])

    def test_entry_without_secret_is_incomplete(self):
        path = self.write("kit.json", {"assets": {"mail": {"username": "u"}}})
        result = check_kit(path, ["mail"])
        self.assertFalse(result["pass"])
        self.assertEqual(result["incomplete"], ["mail"])

    def test_missing_file_fails(self):
        result = check_kit(self.dir / "nope.json", ["mail"])
        self.assertFalse(result["pass"])

    def test_kit_in_a_synced_folder_warns(self):
        synced = self.dir / "Dropbox"
        synced.mkdir()
        path = synced / "kit.json"
        path.write_text(json.dumps({"assets": {"mail": {"username": "u", "secret_ref": "v"}}}), encoding="utf-8")
        result = check_kit(path, ["mail"])
        self.assertTrue(result["warnings"])


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_real_archive_passes(self):
        path = self.dir / "export.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("a.txt", "hello")
        result = check_export(path)
        self.assertTrue(result["pass"])
        self.assertEqual(result["members"], 1)

    def test_empty_file_fails(self):
        path = self.dir / "empty.zip"
        path.write_bytes(b"")
        self.assertFalse(check_export(path)["pass"])

    def test_stale_archive_fails(self):
        path = self.dir / "old.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("a.txt", "hello")
        old = time.time() - 90 * 86400
        os.utime(path, (old, old))
        result = check_export(path, max_age_days=30)
        self.assertFalse(result["pass"])
        self.assertGreater(result["age_days"], 30)

    def test_missing_archive_fails(self):
        self.assertFalse(check_export(self.dir / "nope.zip")["pass"])


if __name__ == "__main__":
    unittest.main()
