# 4. Speech runs on the processor, inside ARAI

| Part | Choice |
|---|---|
| Speech to text | Whisper large-v3-turbo, 8-bit, through sherpa-onnx |
| "Hey ARAI" | sherpa-onnx keyword spotter listening for "hey array" |
| Speech or silence | Silero VAD |
| ARAI's voice | Kokoro 82M through kokoro-onnx |

[Decision 5](0005-seeing-and-hearing.md) adds a second listener and a second voice model.

**What changed from the plan.** The plan put Whisper on the graphics card with faster-whisper, and
trained a wake word for openWakeWord. The graphics route needs over 1 GB of extra NVIDIA files and
competes with the local model and games for memory. On a slow 4-core cloud machine the processor
wrote down a 4 second question in 2 seconds, so a desktop processor should be faster. The keyword
spotter needs no training, but it can miss
the name depending on the exact moment you start speaking, so four listeners run a fraction of a
second apart. On 132 tries with made-up voices they heard the name 127 times (118 with noise), where
one alone heard 110 (105 with noise). In 132 tries with other, similar-sounding speech they were
wrong 3 times. Real rooms are harder. Each engine is one class in `core/arai/voice/engines.py`, so
any of them can still be replaced.

**Whisper is told "Filipino", not left to guess.** Left alone it took Taglish for English and
translated it. Told Filipino, it wrote Filipino properly and still left plain English as it was.

**Kokoro only knows English spelling,** so "sige" came out as "sidge". Words that aren't English and
follow Filipino spelling get their sounds from the rules in `pronounce.py`.

**The dashboard window owns the microphone and loudspeaker,** even while hidden. The web view knows
what it is playing, so it can remove ARAI's voice from what the microphone hears. Core decides when
the microphone may open, in one place: `mic_wanted` in `service.py`. The indicator shows whether it
is really open, not whether it should be.

**Approvals can't be given by voice.** Anything the microphone hears could say "yes", including a
video. ARAI says that it needs approval, and the answer is a click.

**Before sharing ARAI:** kokoro-onnx uses espeak-ng, which is under the GPL, and the wake word model
was trained on [GigaSpeech](https://huggingface.co/datasets/speechcolab/gigaspeech), whose audio is
offered for non-commercial research and education. Check both before ARAI goes to other people.
