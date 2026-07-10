# Course Materials RAG System

A Retrieval-Augmented Generation (RAG) system designed to answer questions about course materials using semantic search and AI-powered responses.

## Overview

This application is a full-stack web application that enables users to query course materials and receive intelligent, context-aware responses. It uses ChromaDB for vector storage, Anthropic's Claude for AI generation, and provides a web interface for interaction.


## Prerequisites

- Python 3.13 or higher
- uv (Python package manager)
- An Anthropic API key (for Claude AI)
- **For Windows**: Use Git Bash to run the application commands - [Download Git for Windows](https://git-scm.com/downloads/win)

## Installation

1. **Install uv** (if not already installed)
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. **Install Python dependencies**
   ```bash
   uv sync
   ```

3. **Set up environment variables**
   
   Create a `.env` file in the root directory:
   ```bash
   ANTHROPIC_API_KEY=your_anthropic_api_key_here
   ```

## Running the Application

### Quick Start

Use the provided shell script:
```bash
chmod +x run.sh
./run.sh
```

### Manual Start

```bash
cd backend
uv run uvicorn app:app --reload --port 8000
```

The application will be available at:
- Web Interface: `http://localhost:8000`
- API Documentation: `http://localhost:8000/docs`

## Code Quality

The project uses [Black](https://black.readthedocs.io/) for automatic, consistent Python
formatting. Black and its config live in the `dev` dependency group and `[tool.black]`
section of `pyproject.toml`.

Dev scripts (run from the repo root with Git Bash):

| Script | Purpose |
|---|---|
| `./scripts/format.sh` | Auto-format all Python code with Black. |
| `./scripts/lint.sh` | Check formatting without writing changes (fails if any file needs reformatting). Use in CI / pre-commit. |
| `./scripts/quality.sh` | Full quality gate: formatting check **plus** the test suite. |

First-time setup installs the dev tools:
```bash
uv sync --group dev
```

