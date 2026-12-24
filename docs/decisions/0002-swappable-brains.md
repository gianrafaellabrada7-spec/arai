# 2. The brain is swappable, and starts on the Claude plan

Every brain implements the small interface in `core/arai/brain/base.py`. ARAI keeps the history and
memory itself, so switching brains loses nothing.

**Claude on your plan** runs through Anthropic's Claude Agent SDK. Signing in happens in Claude's
own program, and ARAI never sees the password or token. This suits personal use. Sharing ARAI with
other people means each of them needs their own API key, because Anthropic doesn't let an app offer
Claude plan sign-in to others without approval.

**The API key** brain has a monthly cap, which is an estimate checked before each turn, so one long
turn can pass it slightly. **The local model** goes through Ollama and never leaves the PC.

Claude Code's own tools, settings files and saved transcripts are switched off. The model sees only
ARAI's tools and web search.
