# AI-Powered Personal Library

A private, self-hosted Personal Library combining **Ollama (Muse Glimmer 1.5)**, **Readeck**, and a custom **Flask web app** running on an Ubuntu server via Docker.

## Architecture

1. **Ollama + Muse Glimmer 1.5 (`ollama/`)** — Private local LLM for generating keywords, connecting topics, and semantic search.
2. **Readeck (`readeck/`)** — Clean, clutter-free bookmark manager and read-it-later bookshelf.
3. **Smart Librarian (`readeck-ai/`)** — Flask web app that takes a URL, asks Muse to tag it and update `ontology.json`, saves it to Readeck, and enables natural-language search.

## Prerequisites

- Ubuntu server reachable on your home network
- Docker with the Docker Compose plugin
- **Hardware note:** `muse-glimmer-1.5` is ~19 GB. An NVIDIA GPU (24 GB VRAM recommended) is ideal; CPU-only requires 32 GB+ RAM.

## Quick Start

### 1. Start Ollama + Muse Glimmer 1.5
```bash
cd ollama
docker compose up -d
```
*(If you do not have an NVIDIA GPU, remove the `deploy:` block in `ollama/compose.yaml` before running.)*

### 2. Start Readeck
```bash
cd ../readeck
docker compose up -d
```
Open `http://<YOUR_SERVER_IP>:8000` in your browser, create your account, then go to **Settings → API Tokens** to generate an API token.

### 3. Configure & Start the Flask App (`readeck-ai`)
```bash
cd ../readeck-ai
```
Edit `compose.yaml` (replace `<YOUR_SERVER_IP>` and `<YOUR_READECK_API_TOKEN>` with your real details), then run:
```bash
docker compose up -d --build
```
Open `http://<YOUR_SERVER_IP>:5000` in your browser.

## Troubleshooting

- Check container status: `docker ps`
- View Flask app logs: `docker logs readeck-ai`
- Check Ollama model download progress: `docker logs ollama`
