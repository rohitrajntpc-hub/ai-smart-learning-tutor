import base64
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings
from app.core.errors import AppError
from app.services.ai_providers import Provider, matching_chat_key, provider


def vision_provider() -> Provider | None:
    key = settings.vision_api_key.get_secret_value() or matching_chat_key(
        settings.vision_provider, settings.vision_base_url,
    )
    return provider(settings.vision_provider, settings.vision_model, settings.vision_base_url, key)


def image_data(raw: bytes) -> str:
    try:
        with Image.open(BytesIO(raw)) as original:
            if original.format not in {"JPEG", "PNG", "WEBP"} or getattr(original, "is_animated", False):
                raise ValueError()
            if original.width * original.height > 20_000_000:
                raise ValueError()
            clean = ImageOps.exif_transpose(original).convert("RGB")
            clean.thumbnail((2048, 2048))
            with BytesIO() as output:
                clean.save(output, format="JPEG", quality=88)
                return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise AppError(415, "invalid_question_image", "Choose one JPEG, PNG, or WebP image up to 20 megapixels.") from error
