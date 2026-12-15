"""CPU inference using the model files installed in the project."""
from functools import lru_cache
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from threading import Lock
import wave

from app.core.config import ROOT, settings
from app.core.errors import AppError

E5_MODEL = "multilingual-e5-small-int8"
VOICE_FILES = {"en": "en_US-lessac-medium.onnx", "hi": "hi_IN-pratham-medium.onnx"}
voice_lock = Lock()


def model_root() -> Path:
    return ROOT / settings.local_ai_models_dir


def embeddings_ready() -> bool:
    base = model_root() / "multilingual-e5-small"
    return bool(find_spec("onnxruntime") and find_spec("tokenizers")
                and (base / "model_quantized.onnx").is_file() and (base / "tokenizer.json").is_file())


def speech_ready() -> bool:
    base = model_root() / "piper"
    return bool(find_spec("piper_tts") and all(
        (base / filename).is_file() and (base / (filename + ".json")).is_file()
        for filename in VOICE_FILES.values()
    ))


@lru_cache(maxsize=1)
def _encoder(folder: Path):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(folder / "model_quantized.onnx"), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    return session, tokenizer


def e5_vectors(texts: list[str], *, query: bool) -> list[list[float]]:
    try:
        import numpy as np

        session, tokenizer = _encoder(model_root() / "multilingual-e5-small")
        prefix = "query: " if query else "passage: "
        tokens = tokenizer.encode_batch([prefix + text for text in texts])
        inputs = {
            "input_ids": np.asarray([token.ids for token in tokens], dtype=np.int64),
            "attention_mask": np.asarray([token.attention_mask for token in tokens], dtype=np.int64),
            "token_type_ids": np.asarray([token.type_ids for token in tokens], dtype=np.int64),
        }
        states = session.run(["last_hidden_state"], {item.name: inputs[item.name] for item in session.get_inputs()})[0]
        mask = inputs["attention_mask"][:, :, None]
        vectors = (states * mask).sum(axis=1) / mask.sum(axis=1)
        return (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).tolist()
    except Exception as error:
        raise AppError(502, "local_embedding_failed", "The local search model could not process this text.") from error


@lru_cache(maxsize=2)
def _voice(path: Path):
    from piper_tts import PiperVoice

    return PiperVoice.load(path)


def piper_audio(text: str, language: str | None) -> bytes:
    if language not in VOICE_FILES:
        language = "hi" if any("\u0900" <= character <= "\u097f" for character in text) else "en"
    path = model_root() / "piper" / VOICE_FILES[language]
    try:
        # eSpeak phonemization is shared across voices in the process.
        with voice_lock, BytesIO() as output:
            voice = _voice(path)
            with wave.open(output, "wb") as wav:
                voice.synthesize_wav(text, wav)
            return output.getvalue()
    except Exception as error:
        raise AppError(502, "local_speech_failed", "The local voice could not generate audio for this answer.") from error
