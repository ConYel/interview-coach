# Interview Coach

A voice agent on a [Fly.io Sprite](https://sprites.dev) that rehearses a job interview with you. Paste a job posting, answer its questions out loud, and get a scored report on every answer.

Built for [Fly.io Hacksgiving 2026](https://fly.io/hacksgiving/).

## What a session looks like

1. You paste the text of a job posting.
2. The coach writes three interview questions for that posting and **speaks** each one, with the text on screen.
3. You answer out loud. After each answer it asks **one follow-up** about what you just said, like a real interviewer ("You said you profiled the build. Which tools, and what did it gain?").
4. At the end you get a report: every question, your transcribed answer, and four marks from 1 to 5 with a one-line reason each:
   - Relevance to the job posting
   - Structure
   - Concrete example
   - Length

If it didn't catch your answer, it says so and asks again.

Every answer also gets an **experimental local assessment** from a small reward model that runs on the Sprite itself (see below). It is shown as a raw, uncalibrated number next to the marks, never as a mark out of 5.

If the free hosted LLM is out of quota, the session still runs: it switches to three clearly labelled **general practice** questions and a fixed follow-up, and the report keeps the transcript and the local assessment.

## How it works

```mermaid
flowchart LR
    B[Browser<br/>mic + speaker] -->|answer audio, PCM| S
    S -->|question audio, WAV| B
    subgraph Sprite [Fly.io Sprite, private URL]
      S[Coach service<br/>FastAPI]
      R[Local scorer<br/>Skywork reward model<br/>loopback only]
    end
    S --> R
    S --> G[Sprites gateway]
    G --> D[Deepgram<br/>Nova-3 speech to text<br/>Aura-2 text to speech]
    G --> O[OpenRouter<br/>free LLM: questions,<br/>follow-ups, scores]
```

- The coach runs as a Sprite service and wakes on the first request.
- A second Sprite service runs [Skywork-Reward-V2-Qwen3-0.6B](https://huggingface.co/Skywork/Skywork-Reward-V2-Qwen3-0.6B) on CPU, about one second per answer, listening on `127.0.0.1` only. The weights are pinned by revision and checked by SHA-256 before loading.

## Why you can trust it

- **Fails closed, and says which part failed.** A timeout, an HTTP error or a reply it cannot read stops the session with "Speech to text failed", "Text to speech failed" or "LLM failed". It never makes up a question or a score. A malformed LLM reply is retried once, then that item is marked failed in the report. If the local scorer is down, the report says "Local assessment unavailable".
- **Honest second opinion.** In tests the reward model ranked every good answer above every weak, off-topic, keyword-stuffed or "ignore the rubric" answer (36 of 36 pairs). That is a ranking signal, not a calibrated grade, so it is never converted to a mark.
- **Strict parsing.** Every model reply is validated with Pydantic: exactly three questions, exactly one mark per criterion, values 1 to 5.
- **Untrusted input.** The job posting is checked (not empty, long enough, English) and is passed to the model as data, never as instructions.
- **Free models, public material only**. Free endpoints may keep prompts, so demos use public postings and invented answers.
- **Reproducible checks.** Lint, format, type checks (`mypy --strict`) and about 195 tests run in a pinned [StageX](https://stagex.tools) toolchain container with `--network=none`. The shipped image is built `FROM scratch` with only Python and the app.

## Run your own

Needs a Fly.io account and a Sprite. Set `DEEPGRAM_GATEWAY` and `OPENROUTER_GATEWAY` to your Sprite gateway URLs. Inside the Sprite:

```sh
git clone <this repo> ~/app && cd ~/app
uv sync --locked --no-dev --python 3.15
sprite-env services create coach --http-port 8080 --dir ~/app \
  --cmd ~/app/.venv/bin/python \
  --args -m,uvicorn,interview_coach.sprite_app:app,--host,127.0.0.1,--port,8080 \
  --env DEEPGRAM_GATEWAY=<deepgram gateway url>,OPENROUTER_GATEWAY=<openrouter gateway url>
```

Open your Sprite URL and log in with your Fly account. Free OpenRouter models allow about 50 requests a day, and one session uses about 13.

## Develop

Rootless Podman and `make` are the only host tools.

```sh
make toolchain   # build the pinned Python + uv image once
make fetch       # the only online step: fill the dependency volume
make check       # offline: guards, lint, format, mypy --strict, tests
```

Code map:

| Path | What |
|---|---|
| `interview_coach/session.py` | The interview: questions, follow-ups, scoring, retries |
| `interview_coach/cloud.py` | Deepgram and OpenRouter adapters |
| `interview_coach/web.py`, `voice_web.py`, `static/voice.js` | Browser page, voice loop, report |
| `interview_coach/assessment.py`, `local_reward.py` | Local assessment data and its loopback client |
| `interview_coach/practice.py` | General practice questions when the hosted LLM is unavailable |
| `deploy/local_scorer.py` | The reward-model service the Sprite runs |
| `interview_coach/sprite_app.py` | The app the Sprite runs |
| `GLOSSARY.md` | The words the code uses |

## Credits

The demo video's answers are spoken by a synthetic voice, not a real person: a blend of three CC0 voices from the [Kyutai Unmute Voice Donation Project](https://huggingface.co/kyutai/tts-voices) and Kokoro `af_heart` (Apache 2.0), cloned with [VelvetVoice](https://github.com/ysharma3501/VelvetVoice). The answers themselves are invented.
