"""One conversation with the real speech models and a real language model. No microphone needed.

scripts/try-voice.sh runs it. It prints what was heard and said, and how long each step took.
"""

import os
import tempfile
import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from personal_assistant.api import create_app
from personal_assistant.auth import hash_password
from personal_assistant.settings import Settings
from personal_assistant.speech import Parakeet

from .caller import RATE, Caller, call, recording
from .conftest import BASE_URL, PASSWORD
from .test_connectors import wait_for_tools


def main() -> None:
    listener = os.environ.get("PA_LISTENER", "")
    folder = tempfile.mkdtemp()
    model = os.environ.get("PA_MODEL") or Settings.model
    settings = Settings(
        Path(folder),
        password_hash=hash_password(PASSWORD),
        model=model,
        speech_dir=Path("/speech"),
        listener=listener,
    )
    app = create_app(settings)
    with TestClient(app, base_url=BASE_URL) as client:
        client.post("/api/sign-in", json={"password": PASSWORD})
        wait_for_tools(client)
        connecting, voice = call(client)
        with connecting.connection:
            caller = Caller(client, connecting, voice)
            for name in ("question", "stop"):
                before = len(caller.said)
                asked = time.monotonic() + len(recording(name)) / 2 / RATE
                caller.say(name)
                caller.wait(lambda seen=before: len(caller.said) > seen)
                heard = time.monotonic()
                print(f"Heard, {heard - asked:.1f} s after the recording ended: {caller.said[-1]}")
                caller.ask(caller.said[-1])
                caller.wait(lambda since=heard: any(when > since for when, _ in caller.sound), 60)
                first = next(when for when, _ in caller.sound if when > heard)
                print(f"Spoke, {first - asked:.1f} s after the recording ended")
                if name == "question":
                    # Long enough to hear a little of the reply, then talk over it.
                    time.sleep(1)
            time.sleep(8)
            caller.close()
        for message in client.get("/api/chats/chat-1").json()["messages"]:
            text = "".join(part.get("text", "") for part in message["parts"])
            print(f"Saved, {message['role']}: {text}")
    sound = b"".join(caller.pieces)
    ears = Parakeet(Path("/speech/parakeet"))
    print(f"The sound that was sent, heard again: {ears.hear(at_rate(sound, 24000))}")


def at_rate(sound: bytes, rate: int) -> bytes:
    samples = np.frombuffer(sound, "<i2").astype(float)
    times = np.arange(int(len(samples) * RATE / rate)) * rate / RATE
    return np.interp(times, np.arange(len(samples)), samples).astype("<i2").tobytes()


if __name__ == "__main__":
    main()
