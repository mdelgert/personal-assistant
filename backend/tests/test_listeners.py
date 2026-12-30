"""Who listens: one model at a time, and only what the owner chose."""

import hashlib
import re
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from personal_assistant import gpu, listeners, voice_routes
from personal_assistant.api import create_app
from personal_assistant.ears import Ears
from personal_assistant.listeners import FILES, Choice, Files
from personal_assistant.settings import Settings

from .caller import call
from .conftest import BASE_URL, PASSWORD
from .fake_speech import FakeSpeech
from .test_connectors import wait_for_tools

ROOT = Path(__file__).parents[2]
TURBO = Choice("whisper-large-v3-turbo", "gpu")
SMALL = Choice("whisper-small", "cpu")
PARAKEET = Choice("parakeet", "cpu")


class Memory:
    """Counts the models that are loaded, and can run out of room for the GPU."""

    def __init__(self) -> None:
        self.loaded: list[Choice] = []
        self.events: list[str] = []
        self.full = False
        self.broken = False

    def load(self, choice: Choice, folder: Path) -> Model:
        assert not self.loaded, "the model from before is still there"
        self.events.append(f"load {choice} from {folder.name}")
        if self.broken or (self.full and choice.device == "gpu"):
            raise RuntimeError("CUDA failed with error out of memory")
        self.loaded.append(choice)
        return Model(self, choice)


class Model:
    def __init__(self, memory: Memory, choice: Choice) -> None:
        self.memory = memory
        self.choice = choice

    def hear(self, sound: bytes) -> str:
        if self.memory.full and self.choice.device == "gpu":
            raise RuntimeError("CUDA failed with error out of memory")
        return str(self.choice)

    def close(self) -> None:
        self.memory.loaded.remove(self.choice)
        self.memory.events.append(f"unload {self.choice}")


def folder(choice: Choice) -> Path:
    return Path(choice.folder)


def test_switching_unloads_the_old_model_before_the_new_one_loads() -> None:
    memory = Memory()
    ears = Ears(memory.load)
    for choice in (PARAKEET, SMALL, TURBO, TURBO, PARAKEET):
        ears.use(choice, folder(choice))
        assert memory.loaded == [choice] == [ears.using]
    assert memory.events == [
        "load Parakeet on the CPU from parakeet",
        "unload Parakeet on the CPU",
        "load Whisper small on the CPU from whisper-small",
        "unload Whisper small on the CPU",
        "load Whisper large-v3-turbo on the GPU from faster-whisper-large-v3-turbo",
        "unload Whisper large-v3-turbo on the GPU",
        "load Parakeet on the CPU from parakeet",
    ]


def test_the_cpu_takes_over_from_a_full_gpu_with_the_same_model() -> None:
    memory = Memory()
    ears = Ears(memory.load)
    memory.full = True
    ears.use(TURBO, folder(TURBO))
    on_cpu = Choice(TURBO.listener, "cpu")
    assert memory.loaded == [on_cpu] == [ears.using]
    assert ears.note == "The GPU is out of memory, so the CPU is used."
    assert memory.events[-1].endswith("on the CPU from faster-whisper-large-v3-turbo")
    # The next session tries the GPU again.
    memory.full = False
    ears.use(TURBO, folder(TURBO))
    assert memory.loaded == [TURBO] and not ears.note
    # It can also fill up during a conversation. What was said isn't lost.
    memory.full = True
    assert ears.hear(b"") == str(on_cpu)
    assert memory.loaded == [on_cpu]


def test_no_other_model_takes_over_on_the_cpu() -> None:
    memory = Memory()
    memory.broken = True
    ears = Ears(memory.load)
    with pytest.raises(RuntimeError):
        ears.use(SMALL, folder(SMALL))
    assert len(memory.events) == 1 and ears.using is None


def test_the_download_script_has_the_same_models() -> None:
    script = (ROOT / "scripts/get-speech-models.sh").read_text()
    sources = dict(re.findall(r"\[([\w-]+)\]=\$hugging/(\S+)", script))
    sums: dict[str, dict[str, str]] = {}
    for checksum, model, name in re.findall(r"^([0-9a-f]{64})  ([\w-]+)/(\S+)$", script, re.M):
        sums.setdefault(model, {})[name] = checksum
    del sums["kokoro"]
    assert sources == {name: files.source for name, files in FILES.items()}
    assert sums == {name: files.sums for name, files in FILES.items()}


GOOD, BAD = b"a small model", b"something else"


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """What the download site sends for each model."""
    small = {
        name: Files(name, len(GOOD), {"model": hashlib.sha256(GOOD).hexdigest()}) for name in FILES
    }
    monkeypatch.setattr(listeners, "FILES", small)
    monkeypatch.setattr(voice_routes, "FILES", small)
    return {}


def owner(settings: Settings, network: dict[str, bytes], speech: FakeSpeech) -> TestClient:
    def answer(request: httpx2.Request) -> httpx2.Response:
        model = request.url.path.split("/")[1]
        return httpx2.Response(200 if model in network else 404, content=network.get(model, b""))

    app = create_app(settings, speech=speech, transport=httpx2.MockTransport(answer))
    client = TestClient(app, base_url=BASE_URL)
    client.post("/api/sign-in", json={"password": PASSWORD})
    return client


def wait(client: TestClient, ready: Callable[[dict[str, object]], object]) -> dict[str, object]:
    for _ in range(200):
        if ready(state := client.get("/api/voice").json()["listening"]):
            return state
        time.sleep(0.02)
    raise AssertionError("it never came")


def loaded_by_talking(client: TestClient) -> object:
    connecting, _ = call(client)
    with connecting.connection:
        # Hanging up earlier would stop it from loading.
        return wait(client, lambda now: now["loaded"])["loaded"]


def test_a_missing_model_is_downloaded_checked_and_then_used(
    settings: Settings, network: dict[str, bytes]
) -> None:
    speech = FakeSpeech()
    with owner(settings, network, speech) as client:
        wait_for_tools(client)
        assert loaded_by_talking(client) == "Parakeet on the CPU"

        def choose(name: str) -> None:
            assert client.put("/api/voice/listening", json={"listener": name}).status_code == 200

        network["whisper-base"] = BAD
        for problem in ("The download isn't what was expected", "The download failed"):
            choose("whisper-base")
            state = wait(client, lambda now: (now["download"] or {}).get("problem"))  # type: ignore[attr-defined]
            assert problem in str(state["download"])
            assert state["listener"] == "parakeet", "until it is there, the one from before listens"
            network.clear()
        assert not list((settings.data_dir / "speech").rglob("*.part"))

        network["whisper-base"] = GOOD
        choose("whisper-base")
        state = wait(client, lambda now: now["listener"] == "whisper-base")
        assert state["download"] is None
        assert state["loaded"] == "", "the old model doesn't stay until the next conversation"
        assert loaded_by_talking(client) == "Whisper base on the CPU"
        assert client.put("/api/voice/listening", json={"listener": "x"}).status_code == 404
    with owner(settings, {}, speech) as client:
        assert client.get("/api/voice").json()["listening"]["listener"] == "whisper-base"


def test_whisper_turbo_on_the_gpu_is_the_default_once_everything_is_there(
    settings: Settings, network: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    def chosen() -> tuple[str, str]:
        with owner(settings, network, FakeSpeech()) as client:
            state = client.get("/api/voice").json()["listening"]
            return state["listener"], state["device"]

    monkeypatch.setattr(gpu.Gpu, "problem", "")
    assert chosen() == ("parakeet", "cpu"), "nothing is downloaded unasked"
    model = settings.data_dir / "speech/faster-whisper-large-v3-turbo/model"
    model.parent.mkdir(parents=True)
    model.write_bytes(GOOD)
    assert chosen() == ("whisper-large-v3-turbo", "gpu")
    monkeypatch.setattr(gpu.Gpu, "problem", "No NVIDIA GPU was found.")
    assert chosen() == ("parakeet", "cpu")


def test_without_its_gpu_the_same_files_run_on_the_cpu(
    settings: Settings,
    network: dict[str, bytes],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    model = settings.data_dir / "speech/faster-whisper-small/model"
    model.parent.mkdir(parents=True)
    model.write_bytes(GOOD)
    monkeypatch.setattr(gpu.Gpu, "problem", "")
    settings = replace(settings, gpu_dir=tmp_path)
    with owner(settings, network, FakeSpeech()) as client:
        client.put("/api/voice/listening", json={"listener": "whisper-small", "device": "gpu"})
    monkeypatch.setattr(gpu.Gpu, "problem", "No NVIDIA GPU was found.")
    with owner(settings, network, FakeSpeech()) as client:
        assert not client.get("/api/voice").json()["available"], "nothing here can run them"
    monkeypatch.setattr(gpu.Gpu, "folder", tmp_path)
    with owner(settings, network, FakeSpeech()) as client:
        wait_for_tools(client)
        assert loaded_by_talking(client) == "Whisper small on the CPU"
    assert "Speech runs on the CPU. No NVIDIA GPU was found." in caplog.text


def test_parakeet_stays_on_the_cpu(
    settings: Settings, network: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gpu.Gpu, "problem", "")
    with owner(settings, network, FakeSpeech()) as client:
        change = {"listener": "parakeet", "device": "gpu"}
        assert client.put("/api/voice/listening", json=change).json()["device"] == "cpu"


def test_why_there_is_no_gpu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    listed = tmp_path / "gpu.txt"
    monkeypatch.setattr(gpu, "LIST", listed)
    monkeypatch.setattr(gpu, "cards", lambda: 0)
    assert gpu.Gpu(tmp_path, tmp_path).problem == "No NVIDIA GPU was found."
    monkeypatch.setattr(gpu, "cards", lambda: 1)
    assert "Run the installer" in gpu.Gpu(tmp_path, tmp_path).problem
    listed.write_text("a==1")
    gpu.place(tmp_path, "a==1").mkdir()
    assert not gpu.Gpu(tmp_path, tmp_path).problem
    # Another version of the app needs other files.
    listed.write_text("a==2")
    assert "Run the installer" in gpu.Gpu(tmp_path, tmp_path).problem


def test_what_the_image_has_is_not_downloaded_again() -> None:
    numpy = gpu.version("numpy")
    other = "av==1.0 ; y \\\n    --hash=sha256:b\n"
    listed = f"# made by uv\nnumpy=={numpy} \\\n    --hash=sha256:a\n    # via x\n{other}"
    assert gpu.missing(listed) == other
    assert "numpy==0.1" in gpu.missing("numpy==0.1 \\\n    --hash=sha256:a\n")
