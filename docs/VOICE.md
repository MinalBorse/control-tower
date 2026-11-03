# Guide: ask by voice

The **Ask by voice** page records a question in the browser. Turning speech into text needs a speech model:

| Option | How | Privacy |
|---|---|---|
| Local | `uv add faster-whisper` (downloads a model on first use) | nothing leaves the computer |
| OpenAI API | add `OPENAI_API_KEY=...` to `.env` | audio is sent to OpenAI |

The transcribed question goes through the same guard, routing and approval as a typed question.
