"""
Standalone test and latency benchmark for STT acceleration and device fallback.

Run:
    python tests/test_stt_speed.py
or:
    python -m pytest tests/test_stt_speed.py -v
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np

# Ensure backend root is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import voice_router
from api.voice_router import (
    _get_stt_model,
    _normalize_stt_language,
    _setup_windows_cuda_dlls,
    _transcribe_pcm,
    pcm_to_wav_bytes,
)
from config import settings


def test_windows_cuda_dll_helper_runs():
    """Verify DLL search helper runs safely on any platform."""
    _setup_windows_cuda_dlls()


def test_stt_model_initialization():
    """Verify STT model loads with configured default ('base')."""
    model = _get_stt_model()
    assert model is not None
    assert settings.voice_stt_model == "base"
    assert settings.voice_stt_beam_size == 1


def test_stt_transcribe_pcm_synthetic_latency():
    """Verify transcribe_pcm runs with greedy decoding and low latency."""
    # 1 second of 16 kHz mono 16-bit PCM (silence/low white noise)
    rng = np.random.default_rng(42)
    noise = (rng.normal(0, 100, 16000)).astype(np.int16)

    t0 = time.perf_counter()
    text, avg_logprob, no_speech_prob = _transcribe_pcm(noise, language="en")
    elapsed = time.perf_counter() - t0

    print(f"\n[STT Benchmark] 1.0s audio transcribe latency: {elapsed * 1000:.1f} ms")
    print(f"[STT Benchmark] text='{text}', logprob={avg_logprob:.2f}, no_speech={no_speech_prob:.2f}")

    assert isinstance(text, str)
    assert isinstance(avg_logprob, float)
    assert isinstance(no_speech_prob, float)
    # CPU latency for 1s on 'base' model with greedy decoding is typically 300-800ms
    # Allow up to 3.0s as generous test ceiling for CI/loaded CPU machines
    assert elapsed < 3.0, f"STT took too long: {elapsed:.2f}s"


def test_groq_stt_primary_and_local_fallback():
    """Verify /api/voice/transcribe uses Groq when configured and falls back locally on errors."""
    app = FastAPI()
    app.include_router(voice_router.router)
    client = TestClient(app)
    headers = {
        "Authorization": f"Bearer {settings.device_api_key}",
        "Content-Type": "audio/wav",
        "X-STT-Mode": "command",
    }
    # Loud enough synthetic wave to pass voice_min_rms
    t = np.linspace(0, 1.0, 16000, endpoint=False)
    pcm = (np.sin(2 * np.pi * 440 * t) * 6000).astype(np.int16)
    wav_blob = pcm_to_wav_bytes(pcm)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "task": "transcribe",
        "language": "English",
        "duration": 1.0,
        "text": " All good, how can I help?",
        "segments": [{"avg_logprob": -0.11, "no_speech_prob": 0.02}],
    }
    mock_http = MagicMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    with (
        patch.object(settings, "voice_stt_provider", "auto"),
        patch.object(settings, "groq_api_key", "gsk_test_key"),
        patch.object(settings, "voice_allowed_languages", "en,zh"),
        patch.object(voice_router, "_get_groq_http_client", return_value=mock_http),
        patch.object(voice_router, "_transcribe_pcm_impl") as local_mock,
    ):
        resp = client.post("/api/voice/transcribe", content=wav_blob, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["raw_text"] == "All good, how can I help?"
        mock_http.post.assert_awaited_once()
        local_mock.assert_not_called()

    # Fallback to local faster-whisper when Groq returns HTTP 429
    err_resp = MagicMock()
    err_resp.status_code = 429
    err_resp.text = "rate limit exceeded"
    mock_http.post = AsyncMock(return_value=err_resp)
    local_result = {
        "text": "fallback transcript",
        "avg_logprob": -0.2,
        "no_speech_prob": 0.05,
        "detected_language": "en",
        "language_prob": 0.99,
        "duration_s": 1.0,
        "rms_processed": 3000.0,
        "wav_bytes": wav_blob,
        "samples_out": 16000,
    }
    with (
        patch.object(settings, "voice_stt_provider", "auto"),
        patch.object(settings, "groq_api_key", "gsk_test_key"),
        patch.object(voice_router, "_get_groq_http_client", return_value=mock_http),
        patch.object(voice_router, "_transcribe_pcm_impl", return_value=local_result) as local_mock,
    ):
        resp = client.post("/api/voice/transcribe", content=wav_blob, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["raw_text"] == "fallback transcript"
        local_mock.assert_called_once()

    # Explicit "local" bypasses Groq even if GROQ_API_KEY is set
    mock_http.post = AsyncMock()
    with (
        patch.object(settings, "voice_stt_provider", "local"),
        patch.object(settings, "groq_api_key", "gsk_test_key"),
        patch.object(voice_router, "_get_groq_http_client", return_value=mock_http),
        patch.object(voice_router, "_transcribe_pcm_impl", return_value=local_result) as local_mock,
    ):
        resp = client.post("/api/voice/transcribe", content=wav_blob, headers=headers)
        assert resp.status_code == 200
        mock_http.post.assert_not_called()
        local_mock.assert_called_once()

    assert _normalize_stt_language("English") == "en"
    assert _normalize_stt_language("Chinese") == "zh"


if __name__ == "__main__":
    print("Running STT speed & device verification tests...")
    test_windows_cuda_dll_helper_runs()
    print("  ✓ DLL directory helper passed")
    test_stt_model_initialization()
    print("  ✓ Model initialization passed")
    test_stt_transcribe_pcm_synthetic_latency()
    print("  ✓ Transcribe latency test passed")
    print("ALL STT TESTS PASSED.")
