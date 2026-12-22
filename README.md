# PitchPilot

**Upload your deck. Defend it against an AI audience.**

PitchPilot is a multimodal AI presentation coach. It reads your slides (text, charts, screenshots), finds claims that contradict each other across slides, and then interviews you as an investor, technical reviewer or skeptic. Each follow-up question is based on how you answered the last one. At the end you get a report on weak slides and weak answers.

> 🚧 **In active development.** The [Status](#status) table shows what works today and what is planned. Features are only marked done once they run end to end.

<!-- Add once live:
**Live demo:** https://pitchpilot.vercel.app
**Demo video (90 s):** link
![PitchPilot interview screen](docs/screenshot-interview.png)
-->

---

## Why it's interesting

- **Multimodal input.** Every slide is rendered to an image and read by a vision model, so charts and screenshots count, not just the text layer.
- **The LLM extracts, code checks.** The model pulls structured claims out of each slide (metric, value, unit, slide, quote). Plain Python then compares them and checks the math. The model never has to "do arithmetic in its head".
- **An agent loop written by hand.** No agent framework. The loop keeps its own state, lets the model choose tools, runs them, feeds the results back, and stops at a step limit. Every tool call streams to the UI as a visible trace.
- **Measured, not just demoed.** A benchmark of decks with planted contradictions reports how many the checker catches and how many false alarms it raises.

---

## Status

| Area | Feature | State |
| --- | --- | --- |
| Slides | PDF upload, page rendering with PyMuPDF | ⬜ Planned |
| Slides | Per-slide vision analysis into Pydantic schemas | ⬜ Planned |
| Slides | Parallel analysis with rate limiting, cache by file hash | ⬜ Planned |
| Consistency | Claim extraction and cross-slide comparison | ⬜ Planned |
| Consistency | Math checks (growth %, TAM → SAM → SOM, timelines) | ⬜ Planned |
| Agent | Hand-written tool-calling loop with step limit | ⬜ Planned |
| Agent | Investor and technical personas | ⬜ Planned |
| Agent | Live trace of tokens and tool calls over SSE | ⬜ Planned |
| Report | Rubric scoring per answer, final report | ⬜ Planned |
| Evals | Planted-inconsistency benchmark | ⬜ Planned |
| Voice | Spoken answers, delivery analytics (pace, fillers, pauses) | ⬜ Planned |
| Deploy | Frontend on Vercel, backend on Render | ⬜ Planned |

Legend: ✅ done · 🟡 in progress · ⬜ planned

---

## How it works

```mermaid
flowchart LR
    A[PDF deck] --> B[PyMuPDF<br/>image + text per slide]
    B --> C[Gemini vision<br/>SlideAnalysis + Claims]
    C --> D[Consistency checker<br/>plain Python]
    C --> E[Interviewer agent]
    D --> E
    E <--> U[You<br/>text or voice]
    E --> F[Scoring + final report]
```

1. **Slide understanding.** Each page becomes an image plus its text. A vision model returns a validated `SlideAnalysis`: title, key points, chart descriptions and a list of `Claim`s.
2. **Consistency checking.** Claims about the same metric are grouped and compared. Conflicting values, math that doesn't add up and contradicting dates become issues, each linked to its slides.
3. **The interview.** The agent picks questions from weak spots in the deck and in your previous answers. Every question cites the slide it comes from.
4. **The report.** Each answer is scored on clarity, evidence, consistency with the slides and composure. The report lists weak slides, rewrite suggestions and the questions you struggled with.

### The agent loop

```mermaid
flowchart TD
    S[State: deck analysis, issues,<br/>persona, answers so far] --> M[Model chooses<br/>a tool or a question]
    M -->|tool call| T[Backend runs the tool]
    T --> S
    M -->|question| Q[Stream question to UI]
    Q --> A[Your answer]
    A --> S
    M -->|step limit or done| R[Final report]
```

| Tool | What it does |
| --- | --- |
| `get_slide(n)` | Returns the analysis of one slide |
| `calculate(expr)` | Safe arithmetic for checking numbers in claims and answers |
| `compare_claims(metric)` | Returns every claim about one metric across the deck |
| `evaluate_answer(answer)` | Scores an answer against the rubric and the slides |
| `next_question(focus)` | Produces the next question for the current persona |

### Example

Slide 3 says *12,000 users* and slide 8 says *15,000 users*:

```text
⚠️ Consistency issue — slides 3 and 8
"Active users" is 12,000 on slide 3 and 15,000 on slide 8.
```

In the interview:

```text
AI:   Slide 5 claims a 10× improvement. How did you measure it?
You:  We compared it against the previous manual workflow.
AI:   What was the baseline time for the manual workflow,
      and how many runs did you measure?
```

---

## Design decisions

- **No RAG.** A deck fits in context after per-slide analysis, so retrieval would add complexity without improving answers.
- **No agent framework.** Writing the loop directly keeps every step visible and testable: state, tool choice, step limit, retries.
- **Provider routing by task.** Gemini handles vision, Groq handles fast text turns. Both sit behind one provider interface, so either can be swapped.
- **Validated output everywhere.** Every model response is parsed into a Pydantic model. Invalid output is retried, never patched with string cleanup.

---

## Tech stack

| Layer | Tools |
| --- | --- |
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Server-Sent Events, MediaRecorder |
| Backend | Python, FastAPI, Pydantic, asyncio, Uvicorn |
| AI | Gemini (vision), Groq (text, Whisper speech-to-text), structured outputs, function calling |
| Processing | PyMuPDF |
| Deployment | Vercel (frontend), Render (backend) |

---

## Project structure

```text
pitchpilot/
├── frontend/                  # Next.js app
│   ├── app/
│   │   ├── page.tsx           # Upload
│   │   ├── presentation/      # Slide analysis and issues
│   │   ├── interview/         # Live Q&A with agent trace
│   │   └── report/            # Final report
│   ├── components/
│   └── lib/api.ts
└── backend/                   # FastAPI app
    └── app/
        ├── main.py
        ├── api/               # presentations, interviews, reports
        ├── agent/             # loop, state, prompts, tools
        ├── models/            # provider interface, Gemini, Groq
        ├── processing/        # PDF and audio
        ├── schemas/           # Pydantic models
        ├── services/          # analysis, consistency, evaluation
        └── evals/             # planted-inconsistency benchmark
```

---

## Getting started

**Requirements:** Node.js 20+, Python 3.10+, a Gemini API key, a Groq API key.

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\activate
pip install -r requirements.txt
```

Create `backend/.env`:

```env
GEMINI_API_KEY=your_key_here
GROQ_API_KEY=your_key_here
```

Run it:

```bash
uvicorn app.main:app --reload
```

The API runs at `http://localhost:8000`, with interactive docs at `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
```

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Run it:

```bash
npm run dev
```

Open `http://localhost:3000`.

---

## Evaluation

The benchmark uses decks with known, planted contradictions (conflicting metrics, broken percentages, impossible timelines) and reports:

| Metric | Result |
| --- | --- |
| Planted inconsistencies caught | — |
| False alarms per deck | — |
| Median analysis time per deck | — |

```bash
cd backend
python -m app.evals.run
```

Results are filled in once the benchmark runs on the full set.

---

## Roadmap

- [ ] Slide understanding with validated schemas
- [ ] Cross-slide consistency checking
- [ ] Interviewer agent with live trace
- [ ] Scoring and final report
- [ ] Planted-inconsistency benchmark
- [ ] Deployment and demo video
- [ ] Voice answers with delivery analytics
- [ ] Text-to-speech questions and interrupting the AI mid-question
- [ ] Fact-checking market-size claims with web search
- [ ] Panel mode: several personas taking turns

---

## License

See [LICENSE](LICENSE).
