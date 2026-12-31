import os
import json
import urllib.parse
import requests
from flask import Flask, request, redirect, render_template_string

app = Flask(__name__)

# Configuration via environment variables
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "muse-glimmer-1.5:latest")
READECK_INTERNAL_URL = os.environ.get("READECK_INTERNAL_URL", "http://readeck:8000")
READECK_PUBLIC_URL = os.environ.get("READECK_PUBLIC_URL", "http://localhost:8000")
READECK_TOKEN = os.environ.get("READECK_TOKEN", "")
ONTOLOGY_PATH = os.environ.get("ONTOLOGY_PATH", "/data/ontology.json")


def load_ontology():
    if os.path.exists(ONTOLOGY_PATH):
        with open(ONTOLOGY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"articles": [], "keywords": {}}


def save_ontology(data):
    os.makedirs(os.path.dirname(ONTOLOGY_PATH), exist_ok=True)
    with open(ONTOLOGY_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def ask_ollama_json(prompt):
    resp = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "format": "json",
            "stream": False,
        },
        timeout=120,
    )
    resp.raise_for_status()
    content = resp.json()["message"]["content"]
    return json.loads(content)


def generate_keywords_and_links(url, title, notes, existing_keywords):
    prompt = f"""Analyze this bookmark and extract 3 to 6 concise, lowercase keywords/topics.
Also identify up to 3 directly related keywords from the existing ontology list if relevant.
URL: {url}
Title/Hint: {title}
Notes: {notes}
Existing keywords: {existing_keywords}
Respond strictly in JSON with this exact schema:
{{"keywords": ["kw1", "kw2"], "related_existing": ["existing_kw1"]}}"""
    result = ask_ollama_json(prompt)
    keywords = [k.strip().lower() for k in result.get("keywords", []) if k.strip()]
    related = [k.strip().lower() for k in result.get("related_existing", []) if k.strip()]
    return list(dict.fromkeys(keywords)), list(dict.fromkeys(related))


def query_ontology_semantically(query, ontology):
    all_keywords = list(ontology.get("keywords", {}).keys())
    if not all_keywords:
        return [query]
    prompt = f"""You are a semantic search engine over a personal bookmark ontology.
Given the user's natural language sentence, select the 1 to 3 most relevant keywords from the available list.
User query: "{query}"
Available keywords and their connections: {json.dumps(ontology.get("keywords", {}))}
Respond strictly in JSON with this exact schema:
{{"matched_keywords": ["kw1", "kw2"]}}"""
    result = ask_ollama_json(prompt)
    matched = [k.strip().lower() for k in result.get("matched_keywords", []) if k.strip()]
    return matched if matched else [query]


def push_to_readeck(url, title, labels):
    headers = {"Content-Type": "application/json"}
    if READECK_TOKEN:
        headers["Authorization"] = f"Bearer {READECK_TOKEN}"
    payload = {"url": url, "labels": labels}
    if title:
        payload["title"] = title
    resp = requests.post(
        f"{READECK_INTERNAL_URL}/api/bookmarks",
        headers=headers,
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json() if resp.text else {}


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Readeck + Muse Ontology</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 720px; margin: 2rem auto; padding: 0 1rem; color: #222; }
    h1, h2 { margin-bottom: 0.5rem; }
    .card { border: 1px solid #ddd; border-radius: 8px; padding: 1.25rem; margin-bottom: 1.5rem; }
    label { display: block; font-weight: 600; margin-top: 0.75rem; }
    input, textarea { width: 100%; padding: 0.5rem; margin-top: 0.25rem; box-sizing: border-box; }
    button { margin-top: 1rem; padding: 0.6rem 1.2rem; background: #1a73e8; color: #fff; border: none; border-radius: 4px; cursor: pointer; }
    button:hover { background: #1558b0; }
    .msg { background: #e8f5e9; padding: 0.75rem; border-radius: 4px; margin-bottom: 1rem; }
    .err { background: #ffebee; padding: 0.75rem; border-radius: 4px; margin-bottom: 1rem; }
    pre { background: #f5f5f5; padding: 0.75rem; overflow-x: auto; font-size: 0.85rem; }
  </style>
</head>
<body>
  <h1>Readeck AI Organizer</h1>
  {% if message %}<div class="msg">{{ message }}</div>{% endif %}
  {% if error %}<div class="err">{{ error }}</div>{% endif %}
  <div class="card">
    <h2>1. Semantic Search (opens Readeck)</h2>
    <form method="post" action="/search">
      <label>Ask a question or describe what you want to find:</label>
      <input type="text" name="query" placeholder="e.g. articles about running local LLMs on ubuntu" required>
      <button type="submit">Search Readeck</button>
    </form>
  </div>
  <div class="card">
    <h2>2. Add Article / Video</h2>
    <form method="post" action="/add">
      <label>URL</label>
      <input type="url" name="url" placeholder="https://..." required>
      <label>Title (optional hint for Muse)</label>
      <input type="text" name="title" placeholder="Article or video title">
      <label>Notes / Summary (optional)</label>
      <textarea name="notes" rows="3" placeholder="Brief context to help generate better keywords"></textarea>
      <button type="submit">Tag with Muse &amp; Save to Readeck</button>
    </form>
  </div>
  <div class="card">
    <h2>Current Ontology ({{ article_count }} items, {{ kw_count }} keywords)</h2>
    <pre>{{ ontology_json }}</pre>
  </div>
</body>
</html>"""


@app.route("/", methods=["GET"])
def index():
    ontology = load_ontology()
    return render_template_string(
        HTML_TEMPLATE,
        article_count=len(ontology["articles"]),
        kw_count=len(ontology["keywords"]),
        ontology_json=json.dumps(ontology, indent=2),
        message=request.args.get("message"),
        error=request.args.get("error"),
    )


@app.route("/add", methods=["POST"])
def add_item():
    url = request.form["url"].strip()
    title = request.form.get("title", "").strip()
    notes = request.form.get("notes", "").strip()
    try:
        ontology = load_ontology()
        existing_kws = list(ontology["keywords"].keys())
        keywords, related_existing = generate_keywords_and_links(url, title, notes, existing_kws)
        push_to_readeck(url, title, keywords)
        # Update ontology JSON graph
        ontology["articles"].append({"url": url, "title": title, "keywords": keywords})
        for kw in keywords:
            node = ontology["keywords"].setdefault(kw, {"articles": [], "related": []})
            if url not in node["articles"]:
                node["articles"].append(url)
            for rel in related_existing:
                if rel != kw and rel not in node["related"]:
                    node["related"].append(rel)
            for peer in keywords:
                if peer != kw and peer not in node["related"]:
                    node["related"].append(peer)
        save_ontology(ontology)
        return redirect(f"/?message=Saved to Readeck with keywords: {', '.join(keywords)}")
    except Exception as e:
        return redirect(f"/?error={urllib.parse.quote(str(e))}")


@app.route("/search", methods=["POST"])
def search():
    query = request.form["query"].strip()
    try:
        ontology = load_ontology()
        matched_kws = query_ontology_semantically(query, ontology)
        search_param = urllib.parse.quote(" ".join(matched_kws))
        return redirect(f"{READECK_PUBLIC_URL}/bookmarks?search={search_param}")
    except Exception as e:
        return redirect(f"/?error={urllib.parse.quote(str(e))}")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
