"""Voice input (DIF-08): the API turns a recording into text and never sends it to the agent."""

from types import SimpleNamespace

import httpx
import pytest
from openai import APIConnectionError

from copilot import api
from copilot.config import Settings
from copilot.roles import TRANSCRIPTIONS_PER_MINUTE, TRANSCRIPTIONS_PER_SESSION, Role
from copilot.voice import MAX_AUDIO_BYTES, Recording, Transcriber, TranscriptionFailed, UnsupportedAudio
from tests.test_api import AGENT_CODE, CUSTOMER_CODE, client, start  # noqa: F401  (client is a fixture)

WEBM = {"Content-Type": "audio/webm;codecs=opus"}


class FakeTranscriber:
    def __init__(self, text: str = " Where is my order? ", error: Exception | None = None):
        self.text, self.error, self.calls = text, error, []

    def transcribe(self, recording: Recording) -> str:
        self.calls.append(recording)
        if self.error:
            raise self.error
        return self.text.strip()


class FailingAgent:
    def ask(self, *args):
        raise AssertionError("a transcription must never reach the agent")


@pytest.fixture
def transcriber(client):  # noqa: F811
    fake = FakeTranscriber()
    api.app.state.transcriber = fake
    api.app.state.agent = FailingAgent()
    return fake


def record(client, session_id, audio=b"voice", headers=WEBM, locale="pt-BR"):  # noqa: F811
    return client.post(
        "/api/voice", params={"session_id": session_id, "locale": locale}, content=audio, headers=headers
    )


def test_voice_returns_editable_text_without_asking_the_agent(client, transcriber):  # noqa: F811
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    response = record(client, session_id)
    assert response.status_code == 200
    assert response.json() == {
        "text": "Where is my order?",
        "transcriptions_left": TRANSCRIPTIONS_PER_SESSION[Role.CUSTOMER] - 1,
    }
    assert transcriber.calls[0].locale == "pt-BR"


def test_voice_needs_a_session(client, transcriber):  # noqa: F811
    assert record(client, "nope").status_code == 401


def test_voice_is_503_when_off(client):  # noqa: F811
    api.app.state.transcriber = None
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert record(client, session_id).status_code == 503


def test_voice_rejects_a_language_the_screen_does_not_offer(client, transcriber):  # noqa: F811
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert record(client, session_id, locale="fr").status_code == 422


def test_voice_rejects_an_unknown_format_without_spending_a_recording(client, transcriber):  # noqa: F811
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert record(client, session_id, headers={"Content-Type": "video/avi"}).status_code == 415
    assert transcriber.calls == []
    assert record(client, session_id).json()["transcriptions_left"] == TRANSCRIPTIONS_PER_SESSION[Role.CUSTOMER] - 1


def test_voice_rejects_empty_and_too_long_recordings(client, transcriber):  # noqa: F811
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert record(client, session_id, audio=b"").status_code == 422
    assert record(client, session_id, audio=b"x" * (MAX_AUDIO_BYTES + 1)).status_code == 413
    assert transcriber.calls == []


def test_customer_recordings_per_minute_are_limited(client, transcriber):  # noqa: F811
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    statuses = [record(client, session_id).status_code for _ in range(TRANSCRIPTIONS_PER_MINUTE[Role.CUSTOMER] + 1)]
    assert statuses[-1] == 429
    assert set(statuses[:-1]) == {200}


def test_customer_recordings_per_session_are_limited(client, transcriber):  # noqa: F811
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    session = api.app.state.sessions[session_id]
    session.transcribed = [-1000.0] * TRANSCRIPTIONS_PER_SESSION[Role.CUSTOMER]  # all long ago
    assert record(client, session_id).status_code == 429


def test_a_failed_transcription_is_502(client):  # noqa: F811
    api.app.state.transcriber = FakeTranscriber(error=TranscriptionFailed("APIConnectionError"))
    session_id = start(client, AGENT_CODE).json()["session_id"]
    assert record(client, session_id).status_code == 502


def test_health_says_whether_voice_is_on(client):  # noqa: F811
    api.app.state.transcriber = None
    assert client.get("/api/health").json().get("voice", False) is False


def test_recording_needs_a_supported_type():
    with pytest.raises(UnsupportedAudio):
        Recording(b"x", "", "en")
    assert Recording(b"x", "audio/mp4", "en").file_name() == "question.mp4"


def test_no_voice_in_replay_mode_or_without_a_key():
    assert Transcriber.from_settings(Settings(_env_file=None, llm_mode="replay", openai_api_key="sk-test")) is None
    assert Transcriber.from_settings(Settings(_env_file=None, openai_api_key=None)) is None


class FakeTranscriptions:
    def __init__(self, error=None):
        self.error, self.kwargs = error, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return SimpleNamespace(text="  ¿Dónde está mi pedido?\n")


def openai_with(transcriptions):
    return SimpleNamespace(audio=SimpleNamespace(transcriptions=transcriptions))


def test_transcriber_sends_the_screen_language_and_store_name():
    transcriptions = FakeTranscriptions()
    text = Transcriber(openai_with(transcriptions), "gpt-transcribe").transcribe(Recording(b"a", "audio/webm", "es"))
    assert text == "¿Dónde está mi pedido?"
    assert transcriptions.kwargs["languages"] == ["es"]
    assert transcriptions.kwargs["file"] == ("question.webm", b"a", "audio/webm")
    assert "MyOnlineRetail" in transcriptions.kwargs["keywords"]


def test_transcriber_turns_openai_errors_into_transcription_failed():
    error = APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/audio/transcriptions"))
    with pytest.raises(TranscriptionFailed):
        Transcriber(openai_with(FakeTranscriptions(error)), "m").transcribe(Recording(b"a", "audio/mp4", "en"))


def test_the_session_tells_the_screen_whether_to_show_the_microphone(client, transcriber):  # noqa: F811
    session = start(client, CUSTOMER_CODE).json()
    assert session["voice"] is True
    api.app.state.transcriber = None
    assert start(client, CUSTOMER_CODE).json()["voice"] is False
