from io import BytesIO
from math import sqrt
import wave

import pytest

from app.core.config import settings
from app.services.ai_providers import E5_MODEL, embed, embedding_spec
from app.services.local_ai import embeddings_ready, speech_ready
from app.services.speech import speak, speech_provider


def test_local_embeddings_rank_english_and_hindi_without_cloud(monkeypatch):
    if not embeddings_ready():
        pytest.skip("Install the optional local embedding runtime and model.")
    monkeypatch.setattr(settings, "embedding_provider", "local-onnx")
    monkeypatch.setattr(settings, "embedding_model", E5_MODEL)
    monkeypatch.setattr(settings, "embedding_dimensions", 384)
    spec = embedding_spec()
    assert spec and spec.provider.name == "local-onnx"

    passages = embed(spec, [
        "A red blood cell carries oxygen using hemoglobin.",
        "Saturn is a planet with icy rings.",
        "पौधे प्रकाश संश्लेषण से शर्करा बनाते हैं।",
    ])
    questions = embed(spec, [
        "What protein lets a red blood cell transport oxygen?",
        "कौन सा ग्रह अपने बर्फीले छल्लों के लिए जाना जाता है?",
        "How do plants make sugar from sunlight?",
        "What is the maximum range of Wi-Fi routers?",
    ], query=True)
    for vector in passages + questions:
        assert len(vector) == 384
        assert sqrt(sum(value * value for value in vector)) == pytest.approx(1, abs=1e-5)
    for expected, query in enumerate(questions[:-1]):
        similarity = [sum(a * b for a, b in zip(query, passage, strict=True)) for passage in passages]
        assert max(similarity) >= 0.77
        assert max(range(len(similarity)), key=similarity.__getitem__) == expected
    assert max(sum(a * b for a, b in zip(questions[-1], passage, strict=True)) for passage in passages) < 0.77


@pytest.mark.parametrize(("language", "text"), [
    ("en", "Water moves through a selectively permeable membrane."),
    ("hi", "पानी अर्धपारगम्य झिल्ली से गुजरता है।"),
])
def test_local_speech_produces_real_wav(monkeypatch, language, text):
    if not speech_ready():
        pytest.skip("Install the optional Piper runtime and both voice files.")
    monkeypatch.setattr(settings, "tts_provider", "local")
    monkeypatch.setattr(settings, "tts_model", "piper")
    source = speech_provider("tts")
    assert source and not source.api_key
    with wave.open(BytesIO(speak(source, text, language))) as audio:
        assert audio.getnframes() > 1000
        assert audio.getframerate() >= 16000
        assert any(audio.readframes(audio.getnframes()))
