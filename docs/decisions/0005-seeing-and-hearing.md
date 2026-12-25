# 5. One look at a time, two listeners, two kinds of voice

**ARAI looks once, when asked.** A question that needs the camera or the screen takes a single
picture after approval. There is no watching in the background. The dashboard window owns the camera,
as it does the microphone, and Core decides when it may open. The chat shows the picture ARAI saw until
the next message, so nothing is looked at unseen. ARAI hides its own windows from screenshots.

**Files open without asking only in folders the user added.** Text and code open in an editor and
never run. Anything that could run counts as risky and is asked about every time, even in an added
folder.

**Two speech models listen together when the language isn't English only.** Whisper knows no Bisaya.
Wrong words out of 100, on real recordings of people reading (24 to 30 clips from
[FLEURS](https://huggingface.co/datasets/google/fleurs) for each number):

| Model | Filipino | Bisaya |
|---|---|---|
| Whisper large-v3-turbo, told "Filipino" | 11 | 39 |
| Omnilingual ASR 1B | 12 | 15 |
| Omnilingual ASR 300M | 18 | 23 |

Omnilingual writes no punctuation or numbers and spells English by sound, so it can't replace
Whisper. ARAI shows the Omnilingual text when it has Bisaya words in it and Whisper's otherwise, and
gives the brain both. This costs 1 GB of disk and about as much memory. They run side by side, and
Whisper is the slower one, so there is no extra wait.

**Supertonic 3 is the new default voice, and Kokoro stays.** Supertonic was made to sound more
natural and is over twice as fast. It has no Filipino. Read as Indonesian, which is spelled the same
way, Omnilingual understood it slightly better than Kokoro with our own Filipino rules. Bisaya came
out about the same. It has no British voice, so Kokoro's remain for those who want one. Only the
chosen model is in memory. How natural a voice sounds is for people to judge, and wasn't measured.

**An ongoing conversation keeps the microphone open until it ends.** It is off by default, starts only
when the user talks to ARAI, and shows in the microphone status. Everything that stops ARAI also ends
it. So do 5 quiet minutes, because an open microphone that nobody remembers would send whatever it
hears in the room to the brain, and use up the plan.

**Not chosen for now:** OmniVoice can do Filipino, Bisaya and a voice designed from a description,
but it needs the graphics card and several more gigabytes, and its weights are for non-commercial use.

**Licences:** Omnilingual ASR is Apache 2.0. The Supertonic package says MIT. Check the terms of the
original Supertonic weights before ARAI goes to other people.
