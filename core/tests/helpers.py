import asyncio


async def next_request(assistant, seconds=5):
    """Wait for ARAI to ask for approval, and return what it asked."""
    async with asyncio.timeout(seconds):
        while not assistant.gate.pending():
            await asyncio.sleep(0.01)
    return assistant.gate.pending()[0]


async def until(condition, seconds=5):
    async with asyncio.timeout(seconds):
        while not condition():
            await asyncio.sleep(0.01)


class FakeBrain:
    """Plays a scripted reply: text to say, coroutines to run, or an error to raise."""

    def __init__(self, *steps):
        self.steps = steps
        self.turns = []
        self.closed = False
        self.stopped = asyncio.Event()

    async def reply(self, turn):
        self.turns.append(turn)
        for step in self.steps:
            if isinstance(step, str):
                yield step
            elif isinstance(step, Exception):
                raise step
            else:
                await step(self)

    async def prepare(self):
        self.prepared = True

    async def stop(self):
        self.stopped.set()

    async def close(self):
        self.closed = True
