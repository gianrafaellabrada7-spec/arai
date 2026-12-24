import asyncio


async def next_request(assistant, seconds=5):
    """Wait for ARAI to ask for approval, and return what it asked."""
    async with asyncio.timeout(seconds):
        while not assistant.gate.pending():
            await asyncio.sleep(0.01)
    return assistant.gate.pending()[0]
