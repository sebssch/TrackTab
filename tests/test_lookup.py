"""Abruf fremder Adressen (app/lookup.py): nur oeffentliche Ziele, alle Adressen versuchen."""
import socket
import unittest
from unittest import mock

from app import lookup


def infos(*ips):
    return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]


class PublicAddress(unittest.TestCase):
    def addrs(self, *ips):
        with mock.patch.object(lookup.socket, "getaddrinfo", return_value=infos(*ips)):
            return lookup._public_addrs("bild.example")

    def test_one_private_address_blocks_all(self):
        self.assertEqual(self.addrs("8.8.8.8", "127.0.0.1"), [])
        self.assertEqual(self.addrs("2606:4700::1111", "192.168.1.1"), [])
        self.assertEqual(self.addrs(), [])
        # CGNAT/Tailscale: weder privat noch reserviert, aber nicht oeffentlich.
        self.assertEqual(self.addrs("100.64.0.1"), [])
        self.assertEqual(self.addrs("8.8.8.8", "100.127.255.254"), [])

    def test_all_addresses_in_order(self):
        self.assertEqual(self.addrs("2606:4700::1111", "8.8.8.8", "8.8.8.8"), ["2606:4700::1111", "8.8.8.8"])

    def test_broken_ipv6_falls_back(self):
        for scheme in ("http", "https"):
            tried = []

            def connect(address, *a, **kw):
                tried.append(address[0])
                raise TimeoutError("timed out") if ":" in address[0] else ConnectionRefusedError()

            with self.subTest(scheme), \
                 mock.patch.object(lookup.socket, "getaddrinfo", return_value=infos("2606:4700::1111", "8.8.8.8")), \
                 mock.patch.object(lookup.socket, "create_connection", connect):
                self.assertIsNone(lookup.fetch_cover(f"{scheme}://bild.example/a.jpg"))
            self.assertEqual(tried, ["2606:4700::1111", "8.8.8.8"])
