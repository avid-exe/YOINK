import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"service"))
from archive import DETAIL, PinnedConnection, read_https, select_item

class ArchivePolicy(unittest.TestCase):
    def test_public_domain_only(self):
        meta={"identifier":"clip","mediatype":"movies","licenseurl":"https://creativecommons.org/publicdomain/zero/1.0/"}
        record={"metadata":meta,"files":[{"name":"short.mp4","size":"1000"}]}
        self.assertEqual(select_item("clip",record)["size"],1000)
        for change in ({"access-restricted-item":"true"},{"licenseurl":"unknown"}):
            with self.assertRaises(ValueError):
                select_item("clip",dict(record,metadata={**meta,**change}))
        with self.assertRaises(ValueError):
            select_item("clip",dict(record,files=[{"name":"huge.mp4","size":"4000000"}]))
    def test_destination_policy(self):
        self.assertIsNone(DETAIL.fullmatch("https://archive.org.example/details/test"))
        with self.assertRaises(ValueError):
            read_https("https://example.org/clip",100)
        answers=[(2,1,6,"",("127.0.0.1",443))]
        with patch("socket.getaddrinfo",return_value=answers), patch("socket.create_connection") as connect:
            with self.assertRaises(ValueError):
                PinnedConnection("archive.org").connect()
            connect.assert_not_called()


    def test_native_downloader_uses_pinned_transport(self):
        from downloader import download_selected
        payload=b"private fixture"*1024
        with tempfile.TemporaryDirectory() as folder, patch("downloader.read_https",return_value=payload) as transport:
            target=Path(folder)/"source.partial"
            download_selected({"url":"https://archive.org/download/test/test.mp4","size":len(payload)},target)
            self.assertEqual(target.read_bytes(),payload)
            transport.assert_called_once()
