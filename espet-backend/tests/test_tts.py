import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.testclient import TestClient
import config_store
from api import config_router, voice_router
from api.cloud_router import registry
from api.voice_router import pcm_to_wav_bytes, wav_bytes_to_pcm16
from config import settings


class TestTTS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import main

        cls.client = TestClient(main.app)

    def test_tts_valid_wav(self):
        resp = self.client.post(
            "/api/voice/tts",
            json={"text": "Hello test"},
            headers={"Authorization": f"Bearer {settings.device_api_key}"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("content-type"), "audio/wav")
        self.assertGreater(len(resp.content), 44)
        self.assertEqual(resp.content[:4], b"RIFF")
        self.assertEqual(resp.content[8:12], b"WAVE")


class TestSpeakerVolume(unittest.TestCase):
    def test_saved_speaker_volume_controls_device_wav(self):
        app = FastAPI()
        app.include_router(config_router.router)
        app.include_router(voice_router.router)
        client = TestClient(app)
        headers = {
            "Authorization": f"Bearer {settings.device_api_key}",
            "X-Device-Id": "volume-test",
        }
        sample = pcm_to_wav_bytes(np.full(3200, 8000, dtype=np.int16))

        class TestSpeech:
            def __init__(self, text, voice):
                pass

            async def save(self, path):
                Path(path).write_bytes(sample)

        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(config_store, "_DATA_DIR", Path(directory)),
            patch.object(config_store, "_CONFIG_FILE", Path(directory) / "config.json"),
            patch("edge_tts.Communicate", TestSpeech),
        ):
            config_path = "/api/config?device_id=volume-test"
            save_path = "/api/ui/device?device_id=volume-test"
            config = client.get(config_path, headers=headers)
            self.assertEqual(config.json()["device"].get("tts_volume"), 100)
            for volume, expected_sample in ((0, 0), (50, 4000), (100, 8000), (200, 16000)):
                with self.subTest(volume=volume):
                    saved = client.put(save_path, json={"tts_volume": volume}, headers=headers)
                    self.assertEqual(saved.status_code, 200, saved.text)
                    config = client.get(config_path, headers=headers)
                    self.assertEqual(config.json()["device"]["tts_volume"], volume)
                    wav = client.post("/api/voice/tts", json={"text": "Hello"}, headers=headers)
                    self.assertEqual(wav.status_code, 200, wav.text)
                    pcm = wav_bytes_to_pcm16(wav.content)
                    self.assertEqual(len(pcm), 3200)
                    self.assertEqual(int(pcm[1600]), expected_sample)

            for invalid in (-1, 201, True, "100"):
                saved = client.put(save_path, json={"tts_volume": invalid}, headers=headers)
                self.assertEqual(saved.status_code, 422)

            saved = client.put(save_path, json={"name": "Mimi"}, headers=headers)
            self.assertEqual(saved.json()["device"]["tts_volume"], 200)

            with patch.object(registry, "get_latest_device_id", return_value="volume-test"):
                wav = client.post(
                    "/api/voice/tts",
                    json={"text": "Hello"},
                    headers={"Authorization": headers["Authorization"]},
                )
            self.assertEqual(wav.status_code, 200, wav.text)
            self.assertEqual(int(wav_bytes_to_pcm16(wav.content)[1600]), 16000)


if __name__ == "__main__":
    unittest.main()
