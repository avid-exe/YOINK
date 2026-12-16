import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"service"))
from adapters import official_asset
from engine import adapter
from platforms import REGISTRY,BY_ID,platform_for
from tiktok_source import select_format
from yt_dlp.utils import DownloadError

class PlatformScope(unittest.TestCase):
    def test_all_81_samples_route_to_their_platform(self):
        samples=json.loads((BASE/"tests/platform_samples.json").read_text())
        self.assertEqual(len(REGISTRY),81)
        self.assertEqual(sum(bool(p["types"]) for p in REGISTRY),72)
        self.assertEqual(set(samples),set(BY_ID))
        for row in REGISTRY:
            with self.subTest(platform=row["id"]):
                self.assertEqual(platform_for(samples[row["id"]]["url"])["id"],row["id"])
                self.assertTrue(row["engines"] and row["authentication"] and row["limitations"])
                self.assertIn("last_live_test",row)
                self.assertIsNone(platform_for("https://"+row["hosts"][0]+".invalid/post/1"))
                if not row["types"]:
                    self.assertEqual(row["engines"],["official-link"])

    def test_tiktok_native_quality_requires_creator_download(self):
        official={"format_id":"download","format_note":"watermarked"}
        hd={"format_id":"source","protocol":"https","height":1080,"width":1080,"vcodec":"h265","filesize":5000000}
        sd={**hd,"height":576,"width":576}
        self.assertEqual(list(select_format({"formats":[official,sd,hd]})),[hd])
        self.assertEqual(list(select_format({"formats":[official]})),[official])
        with self.assertRaises(DownloadError):
            list(select_format({"formats":[hd]}))

    def test_rss_enclosure_uses_the_published_audio_url(self):
        source="https://feeds.acast.com/feed.xml"
        feed=b'<rss><channel><item><title>Test episode</title><enclosure url="https://cdn.acast.com/owned.mp3"/></item></channel></rss>'
        class Feed(io.BytesIO):
            def geturl(self):
                return source
        with tempfile.TemporaryDirectory() as tmp,patch("engine.urllib.request.build_opener") as opener,patch("engine.get",return_value=(b"ID3fixture","audio/mpeg","https://cdn.acast.com/owned.mp3")):
            opener.return_value.open.return_value=Feed(feed)
            path,title=adapter("rss",source,BY_ID["rss"],Path(tmp))
            self.assertEqual(title,"Test episode")
            self.assertEqual(path.read_bytes(),b"ID3fixture")

    def test_official_mastodon_attachment_uses_original(self):
        def get(url,_):
            self.assertEqual(url,"https://mastodon.social/api/v1/statuses/123")
            return json.dumps({"visibility":"public","media_attachments":[{"type":"image","url":"https://media.mastodon.social/art.png","description":"Test image"}]}).encode(),None,None
        self.assertEqual(official_asset("mast","https://mastodon.social/@artist/123",get),("https://media.mastodon.social/art.png","Test image"))

