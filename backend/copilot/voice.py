"""Voice input (DIF-08): the browser records a short question, OpenAI turns it into text.

The text goes back to the screen, where the person reads and edits it before sending:
a transcription never reaches the agent by itself. The audio lives only in memory for
the duration of the request; it is not saved, logged or sent anywhere but OpenAI.
"""

import logging
import time
from dataclasses import dataclass

from openai import OpenAI, OpenAIError

from copilot.config import Settings

log = logging.getLogger("copilot.voice")

# Screen language -> ISO 639-1 code the transcription model expects.
LANGUAGE_CODES = {"pt-BR": "pt", "en": "en", "es": "es"}


def spoken_languages(locale: str) -> list[str]:
    """The screen's language first, then the others: a customer may speak another language than the screen's."""
    first = LANGUAGE_CODES[locale]
    return [first, *(code for code in LANGUAGE_CODES.values() if code != first)]


# Words the model would otherwise misspell; ids and names come from the conversation, not from here.
KEYWORDS = ("MyOnlineRetail",)
# The screen stops recording at 30 s; 2 MB covers 30 s of any browser codec with room to spare.
MAX_AUDIO_BYTES = 2_000_000
# Formats the transcription endpoint accepts, by MIME type; the extension tells OpenAI the format.
EXTENSION_BY_TYPE = {
    "audio/webm": "webm",  # Chrome, Firefox, Android
    "audio/mp4": "mp4",  # Safari, iPhone
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
}
TIMEOUT_SECONDS = 20


class UnsupportedAudio(ValueError):
    """The upload is not one of the audio formats in EXTENSION_BY_TYPE."""


class TranscriptionFailed(RuntimeError):
    """OpenAI did not return a transcription (network, quota, bad audio)."""


@dataclass(frozen=True)
class Recording:
    audio: bytes
    content_type: str  # as the browser sent it, e.g. "audio/webm;codecs=opus"
    locale: str  # language chosen on the screen

    def __post_init__(self):
        if self.media_type() not in EXTENSION_BY_TYPE:
            raise UnsupportedAudio(self.media_type() or "missing Content-Type")

    def media_type(self) -> str:
        return self.content_type.split(";", 1)[0].strip().lower()

    def file_name(self) -> str:
        return f"question.{EXTENSION_BY_TYPE[self.media_type()]}"


class Transcriber:
    def __init__(self, client: OpenAI, model: str):
        self.client = client
        self.model = model

    @classmethod
    def from_settings(cls, settings: Settings) -> "Transcriber | None":
        """None when voice cannot work: no OpenAI key, or replay mode (the demo runs without OpenAI)."""
        if settings.llm_mode == "replay" or settings.openai_api_key is None:
            return None
        client = OpenAI(api_key=settings.openai_api_key.get_secret_value(), timeout=TIMEOUT_SECONDS, max_retries=1)
        return cls(client, settings.transcription_model)

    def transcribe(self, recording: Recording) -> str:
        """The spoken text, trimmed; empty when nothing was heard."""
        upload = (recording.file_name(), recording.audio, recording.content_type)
        started = time.monotonic()
        try:
            result = self.client.audio.transcriptions.create(
                file=upload,
                model=self.model,
                languages=spoken_languages(recording.locale),
                keywords=list(KEYWORDS),
            )
        except OpenAIError as error:
            log.warning("transcription failed: %s", type(error).__name__)
            raise TranscriptionFailed(type(error).__name__) from error
        elapsed_ms = round((time.monotonic() - started) * 1000)
        # Size and time only: the question itself stays out of the logs.
        log.info("transcribed %d bytes (%s) in %d ms", len(recording.audio), recording.locale, elapsed_ms)
        return result.text.strip()
