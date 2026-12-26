# -*- coding: utf-8 -*-
"""Network egress verification test.

Proves that under default configuration, NO external network calls are made to:
  - DashScope (*.aliyuncs.com)
  - Alibaba Cloud OSS (*.aliyuncs.com)
  - DeepSeek (*.deepseek.com)
  - Any other non-allowlisted external host
"""

import unittest
import socket
import urllib.request
import urllib.error
import http.client
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.normpath(os.path.join(HERE, "..", "service"))
BACKEND_DIR = os.path.normpath(os.path.join(HERE, ".."))
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import asr
from ocr import OCRAdapter
import timetable


ALLOWLISTED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "::1",
}

FORBIDDEN_PATTERNS = [
    "aliyuncs.com",
    "dashscope",
    "deepseek.com",
    "oss-",
]


class NetworkEgressViolationError(Exception):
    """Raised when an unallowlisted network connection is attempted."""
    pass


class EgressGuard:
    def __init__(self, allowlist=None):
        self.allowlist = set(allowlist or ALLOWLISTED_HOSTS)
        self.recorded_connections = []
        self._orig_socket_connect = socket.socket.connect
        self._orig_create_connection = socket.create_connection

    def __enter__(self):
        guard = self

        def guarded_connect(sock, address):
            host, port = address[0], address[1]
            guard.recorded_connections.append((host, port))
            if host not in guard.allowlist:
                raise NetworkEgressViolationError(
                    f"Forbidden external network egress attempt to non-allowlisted host: {host}:{port}"
                )
            return guard._orig_socket_connect(sock, address)

        def guarded_create_connection(address, *args, **kwargs):
            host, port = address[0], address[1]
            guard.recorded_connections.append((host, port))
            if host not in guard.allowlist:
                raise NetworkEgressViolationError(
                    f"Forbidden external network egress attempt to non-allowlisted host: {host}:{port}"
                )
            return guard._orig_create_connection(address, *args, **kwargs)

        socket.socket.connect = guarded_connect
        socket.create_connection = guarded_create_connection
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        socket.socket.connect = self._orig_socket_connect
        socket.create_connection = self._orig_create_connection


class TestNetworkEgress(unittest.TestCase):
    def test_forbidden_hosts_are_blocked(self):
        with EgressGuard() as guard:
            with self.assertRaises(NetworkEgressViolationError):
                s = socket.socket()
                s.connect(("dashscope.aliyuncs.com", 443))

            with self.assertRaises(NetworkEgressViolationError):
                s = socket.socket()
                s.connect(("api.deepseek.com", 443))

            with self.assertRaises(NetworkEgressViolationError):
                s = socket.socket()
                s.connect(("my-bucket.oss-cn-shanghai.aliyuncs.com", 443))

    def test_default_asr_provider_makes_no_egress(self):
        with EgressGuard() as guard:
            # Load default configured provider (indicconformer)
            prov = asr.get_provider("indicconformer", {"asr": {"backend": "indicconformer"}})
            sess_id = "test_egress_session"
            prov.stream_start(sess_id, language="hi")
            # Feed 1 second of silence
            pcm = b"\x00" * 32000
            partials, finals = prov.feed_pcm16k(sess_id, pcm)
            prov.close(sess_id)
            # Verify 0 external connections made
            for host, port in guard.recorded_connections:
                self.assertIn(host, ALLOWLISTED_HOSTS)

    def test_switching_provider_in_config_requires_no_code_change(self):
        # Switching provider from indicconformer to whisper or sarvam via config dictionary
        cfg_indic = {"asr": {"backend": "indicconformer"}}
        p1 = asr.get_provider(cfg=cfg_indic)
        self.assertEqual(p1.name, "indicconformer")

        cfg_whisper = {"asr": {"backend": "whisper"}}
        p2 = asr.get_provider(cfg=cfg_whisper)
        self.assertEqual(p2.name, "whisper")

        cfg_sarvam = {"asr": {"backend": "sarvam"}}
        p3 = asr.get_provider(cfg=cfg_sarvam)
        self.assertEqual(p3.name, "sarvam")

    def test_default_ocr_adapter_makes_no_egress(self):
        with EgressGuard() as guard:
            ocr = OCRAdapter({"ocr": {"provider": "rapidocr"}})
            # Test empty or tiny image byte buffer
            dummy_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
            text = ocr.extract_text(dummy_bytes)
            # Verify 0 external connections
            for host, port in guard.recorded_connections:
                self.assertIn(host, ALLOWLISTED_HOSTS)

    def test_default_timetable_parser_makes_no_egress(self):
        with EgressGuard() as guard:
            csv_sample = "day,start,end,course,location\nMon,09:00,09:55,Engineering Mathematics,Room 101"
            res = timetable.parse_csv_timetable(csv_sample)
            self.assertEqual(len(res["courses"]), 1)
            self.assertEqual(res["courses"][0]["name"], "Engineering Mathematics")
            for host, port in guard.recorded_connections:
                self.assertIn(host, ALLOWLISTED_HOSTS)


if __name__ == "__main__":
    unittest.main()
