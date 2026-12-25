"""Makes the recordings of what Mira says out loud in the demo.

A machine reads her answers, and the demo sends that through the model that writes down what
people say. So her answers come about like everyone's, and we notice when that doesn't work any
more. Nobody else gets to hear them.

    uv run python -m landswell.scripts.demo_voice

It needs espeak-ng and ffmpeg.
"""

import subprocess
import tempfile
from pathlib import Path

from landswell import demo
from landswell.demo.story import BOARD

# People say about 140 words a minute.
SPEED = 150


def _run(*command: object) -> None:
    subprocess.run([str(part) for part in command], check=True)  # noqa: S603


def main() -> None:
    folder = Path(demo.__file__).parent
    answers = [
        answer
        for progress in BOARD.values()
        for rehearsed in progress.rehearsed
        for answer in rehearsed.tries
        if answer.spoken
    ]
    for answer in answers:
        assert answer.spoken is not None
        with tempfile.TemporaryDirectory() as scratch:
            sound = Path(scratch) / "answer.wav"
            _run("espeak-ng", "-v", "en-gb", "-s", SPEED, "-w", sound, answer.text)
            _run(
                "ffmpeg", "-v", "error", "-y", "-i", sound, "-ac", "1", "-c:a", "libopus",
                "-b:a", "12k", "-application", "voip", folder / answer.spoken,
            )  # fmt: skip
        print(answer.spoken, (folder / answer.spoken).stat().st_size, "bytes")


if __name__ == "__main__":
    main()
