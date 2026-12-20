import queue
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import yt_downloader


class _Cookies:
    def get(self):
        return "Nenhum"


class _ArgsBuilder:
    aria = "aria2c"
    ffmpeg = ""
    cookies = _Cookies()
    build_args = yt_downloader.App.build_args
    _net_args = yt_downloader.App._net_args


class _ImmediatePool:
    def submit(self, callback):
        callback()


class _ThumbnailLoader:
    pool = _ImmediatePool()
    msgq = queue.Queue()


class _FakeYoutubeDL:
    download_calls = []
    process_calls = []
    process_error = None

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def download(self, urls):
        self.download_calls.append(urls)
        return 0

    def process_ie_result(self, info, download):
        self.process_calls.append((info, download))
        if self.process_error:
            raise self.process_error
        return info


class _FakeYt:
    utils = SimpleNamespace(DownloadError=RuntimeError)

    @staticmethod
    def parse_options(args):
        return SimpleNamespace(ydl_opts={})

    YoutubeDL = _FakeYoutubeDL


class _DownloadRunner:
    yt = _FakeYt()
    _rpc_of = staticmethod(yt_downloader.App._rpc_of)

    def __init__(self):
        self.msgq = queue.Queue()


class _Label:
    def winfo_exists(self):
        return True

    def configure(self, **kwargs):
        self.options = kwargs


class DownloadPolicyTests(unittest.TestCase):
    def setUp(self):
        _FakeYoutubeDL.download_calls.clear()
        _FakeYoutubeDL.process_calls.clear()
        _FakeYoutubeDL.process_error = None

    def _task(self, estimated_size):
        spec = {
            "url": "https://example.com/video",
            "title": "test",
            "outdir": ".",
            "base": ".",
            "tmpl": "%(title)s.%(ext)s",
            "archive": False,
            "estimated_size": estimated_size,
            "snap": {
                "video": True,
                "fmt": "mp4",
                "quality": "360p",
                "conns": 16,
                "limit": "",
                "subs": False,
                "thumb": False,
                "meta": False,
            },
        }
        return yt_downloader.App._make_task(_ArgsBuilder(), spec)

    def test_small_files_use_normal_downloader_before_aria2(self):
        task = self._task(1024 * 1024)

        self.assertIn("-N", task.args)
        self.assertNotIn("https:aria2c", task.args)
        self.assertIn("https:aria2c", task.args_fb)

    def test_large_or_unknown_files_keep_aria2_as_first_attempt(self):
        for size in (yt_downloader.ARIA2_MIN_SIZE, None):
            with self.subTest(size=size):
                task = self._task(size)

                self.assertIn("https:aria2c", task.args)
                self.assertIn("-N", task.args_fb)

    def test_thumbnail_failure_emits_ui_fallback_event(self):
        loader = _ThumbnailLoader()
        loader.msgq = queue.Queue()

        with patch.object(yt_downloader, "fetch_bytes", side_effect=OSError("offline")):
            yt_downloader.App._load_thumb(loader, "https://example.com/thumb.jpg",
                                          "video", (288, 162))

        self.assertEqual(loader.msgq.get_nowait(), ("thumb_err", (288, 162), None))

    def test_thumbnail_failure_replaces_loading_state(self):
        label = _Label()

        yt_downloader.App._thumbnail_failed(None, (288, 162), label)

        self.assertEqual(label.options["text"], "Miniatura indisponível")
        self.assertIsNone(label.options["image"])

    def test_download_reports_preparation_stage(self):
        runner = _DownloadRunner()
        task = yt_downloader.Task(
            {"url": "https://example.com/video", "title": "test", "outdir": "."},
            [],
            [],
        )

        yt_downloader.App._run_task(runner, task)

        messages = list(runner.msgq.queue)
        self.assertIn(("tstage", task.id, "A preparar o download…"), messages)
        self.assertEqual(next(m[2] for m in messages if m[0] == "tstate"), "done")

    def test_fresh_preview_metadata_skips_repeated_extraction(self):
        runner = _DownloadRunner()
        info = {"id": "cached"}
        task = yt_downloader.Task(
            {"url": "https://example.com/video", "title": "test", "outdir": "."},
            ["primary"],
            [],
            info,
        )

        yt_downloader.App._run_task(runner, task)

        self.assertEqual(_FakeYoutubeDL.process_calls, [(info, True)])
        self.assertEqual(_FakeYoutubeDL.download_calls, [])

    def test_expired_preview_metadata_is_fetched_again(self):
        runner = _DownloadRunner()
        task = yt_downloader.Task(
            {"url": "https://example.com/video", "title": "test", "outdir": "."},
            ["primary"],
            [],
            {"id": "expired"},
        )
        task.download_info_time = time.monotonic() - yt_downloader.DOWNLOAD_INFO_TTL - 1

        yt_downloader.App._run_task(runner, task)

        self.assertEqual(_FakeYoutubeDL.process_calls, [])
        self.assertEqual(_FakeYoutubeDL.download_calls, [["https://example.com/video"]])

    def test_stale_preview_urls_trigger_fresh_extraction(self):
        runner = _DownloadRunner()
        info = {"id": "stale"}
        task = yt_downloader.Task(
            {"url": "https://example.com/video", "title": "test", "outdir": "."},
            ["primary"],
            [],
            info,
        )
        _FakeYoutubeDL.process_error = RuntimeError("expired URL")

        yt_downloader.App._run_task(runner, task)

        self.assertEqual(_FakeYoutubeDL.process_calls, [(info, True)])
        self.assertEqual(_FakeYoutubeDL.download_calls, [["https://example.com/video"]])


if __name__ == "__main__":
    unittest.main()
