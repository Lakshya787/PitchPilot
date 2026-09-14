# PitchPilot

> **Upload your presentation. Defend it against an AI audience.**

PitchPilot is a multimodal AI presentation coach that analyzes presentation slides, simulates realistic Q&A sessions, evaluates answers, and identifies inconsistencies across a presentation.

It combines **frontier AI APIs, multimodal inference, structured outputs, function calling, and an adaptive agent loop** into a full-stack application.

## Features

* Upload and analyze presentation slides
* Understand text, charts, diagrams, and screenshots
* Generate presentation-specific questions
* Simulate different audiences:

  * Investor
  * Technical interviewer
  * Customer
  * Professor
  * Skeptical audience
* Adaptive AI Q&A based on previous answers
* Function calling with custom tools
* Cross-slide consistency checking
* Text and voice-based answers
* Answer and presentation evaluation
* Streaming AI responses
* Final presentation performance report
* Multiple model-provider support

## Architecture

```text
                    PitchPilot
                        │
           ┌────────────┴────────────┐
           │                         │
       Frontend                   Backend
       Next.js                   FastAPI
      TypeScript                  Python
           │                         │
           │              ┌──────────┼──────────┐
           │              │          │          │
           │            Agent      Models    Processing
           │              │          │          │
           │            Tools    Groq/Gemini  PDF/Audio
           │              │
           │              ▼
           │        Multimodal LLM
           │              │
           └──────────────┘
```

## Core Flow

```text
Presentation
     │
     ▼
PDF / Images
     │
     ▼
Multimodal Model
     │
     ▼
Structured Presentation Analysis
     │
     ├──────────────┐
     ▼              ▼
Consistency      Presentation
Checking         Profile
     │              │
     └──────┬───────┘
            ▼
          Agent
            │
            ▼
       AI Question
            │
            ▼
       User Answer
        │       │
      Text     Voice
        │       │
        └───┬───┘
            ▼
      Answer Evaluation
            │
            ▼
      Adaptive Follow-up
            │
            ▼
       Final Report
```

## Agent Tools

PitchPilot provides the agent with specialized tools:

```text
analyze_slide()
calculate()
evaluate_answer()
compare_claims()
generate_question()
```

The agent decides when a tool is required, the backend executes it, and the result is returned to the model.

## Example

A presentation contains:

```text
Slide 3:
12,000 users

Slide 8:
15,000 users
```

PitchPilot can identify:

```text
⚠️ CONSISTENCY ISSUE

The presentation contains conflicting
user-count figures on slides 3 and 8.
```

During an interview:

```text
AI:
Your presentation claims a 10× improvement.
How did you measure that?

User:
We compared our system against the
previous manual workflow.

AI:
What was the baseline time for the
manual workflow?
```

The follow-up is generated from the user's previous answer rather than being a fixed question.

## Tech Stack

### Frontend

* Next.js
* React
* TypeScript
* Tailwind CSS
* MediaRecorder API
* Server-Sent Events (SSE)

### Backend

* Python
* FastAPI
* Pydantic
* Uvicorn
* python-dotenv

### AI

* Groq
* Gemini
* OpenAI-compatible APIs
* Multimodal foundation models
* Structured outputs
* Function calling
* Agentic workflows

### Processing

* PyMuPDF
* Python audio processing

### Deployment

* Vercel
* Render

## Project Structure

```text
pitchpilot/
│
├── frontend/
│   ├── app/
│   │   ├── page.tsx
│   │   ├── interview/
│   │   │   └── page.tsx
│   │   ├── presentation/
│   │   │   └── page.tsx
│   │   └── report/
│   │       └── page.tsx
│   │
│   ├── components/
│   │   ├── UploadZone.tsx
│   │   ├── SlideViewer.tsx
│   │   ├── SlideList.tsx
│   │   ├── AgentPanel.tsx
│   │   ├── AudioRecorder.tsx
│   │   ├── ModelSelector.tsx
│   │   ├── ScoreCard.tsx
│   │   └── IssueCard.tsx
│   │
│   ├── lib/
│   │   └── api.ts
│   │
│   └── types/
│       └── index.ts
│
├── backend/
│   └── app/
│       ├── main.py
│       │
│       ├── api/
│       │   ├── presentations.py
│       │   ├── interviews.py
│       │   └── reports.py
│       │
│       ├── agent/
│       │   ├── agent.py
│       │   ├── state.py
│       │   ├── prompts.py
│       │   └── tools.py
│       │
│       ├── models/
│       │   ├── base.py
│       │   ├── groq.py
│       │   └── gemini.py
│       │
│       ├── processing/
│       │   ├── pdf.py
│       │   └── audio.py
│       │
│       ├── schemas/
│       │   ├── presentation.py
│       │   ├── interview.py
│       │   └── report.py
│       │
│       └── services/
│           ├── presentation_service.py
│           └── evaluation_service.py
│
└── README.md
```

## Getting Started

### Prerequisites

* Node.js
* Python 3.10+
* Git
* API key for at least one supported model provider

### Backend

```bash
cd backend

python -m venv venv
```

Windows:

```powershell
.\venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create `.env`:

```env
GROQ_API_KEY=your_key_here
GEMINI_API_KEY=your_key_here
```

Run the server:

```bash
uvicorn app.main:app --reload
```

API:

```text
http://localhost:8000
```

Swagger documentation:

```text
http://localhost:8000/docs
```

### Frontend

```bash
cd frontend
npm install
```

Create `.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Run:

```bash
npm run dev
```

Application:

```text
http://localhost:3000
```

## Environment Variables

Never commit API keys.

```gitignore
.env
.env.local
venv/
__pycache__/
node_modules/
.next/
```

## Design Constraints

PitchPilot intentionally keeps the Week 2 scope focused.

### Not included in the core version

```text
RAG
Vector databases
Embeddings
Fine-tuning
QLoRA
Blockchain
Complex web-search agents
Multi-agent systems
Redis
PostgreSQL
```

The focus is:

```text
Multimodal AI
      +
Frontier APIs
      +
Structured Outputs
      +
Function Calling
      +
Agents
      +
Full-Stack AI
```

## Roadmap

* [ ] PDF upload and processing
* [ ] Multimodal slide analysis
* [ ] Structured presentation schema
* [ ] Function-calling tools
* [ ] Agent loop
* [ ] Adaptive Q&A
* [ ] FastAPI backend
* [ ] Next.js frontend
* [ ] Streaming responses
* [ ] Voice answers
* [ ] Answer evaluation
* [ ] Cross-slide consistency checking
* [ ] Final performance report
* [ ] Deployment

## Learning Goals

PitchPilot is designed to explore the complete path from a foundation model to a usable AI product:

```text
Foundation Model
       ↓
Multimodal Input
       ↓
Structured Output
       ↓
Function Calling
       ↓
Agent Loop
       ↓
State Management
       ↓
FastAPI
       ↓
Next.js
       ↓
Production AI Application
```

## License

MIT
