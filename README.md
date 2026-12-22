# Restaurant Review Agent

A Python restaurant-search and review-analysis agent grounded in the included pizza and historical Yelp review datasets, helping users find matching restaurants and understand review themes without presenting historical records as live business information.

## Live demo

[Try the Restaurant Review Agent](https://restaurant-review-agent.vercel.app)

The Vercel demo uses a lightweight keyword-overlap retrieval path. It reads the bundled datasets and does not accept review submissions. The full local app uses Chroma-based retrieval and supports submitting reviews to a backend-managed CSV store.

## Features

- Finds restaurants using cuisine, city, and review-based preferences, and returns matching business details when present in the dataset.
- Answers questions about review themes and can show matching review examples.
- Calculates review counts, rating distributions, and average ratings from the included datasets.
- Uses Gemini for grounded answer synthesis when `GOOGLE_API_KEY` is configured; retrieval, analytics, and fallback answers work without it.
- The local app accepts structured review submissions and refreshes the Chroma index. Submitted-review files and indexes are stored on the backend, not exposed by the UI.
- Provides `/health`, `/metrics`, `/chat`, and (locally) `/reviews` API endpoints.

## Local setup

Clone the repository and run the macOS launcher:

```sh
git clone https://github.com/vrx-voltzee/restaurant-review-agent.git
cd restaurant-review-agent
./start_demo.command
```

The launcher requires `python3.11`, creates `.venv`, installs `requirements.txt`, starts the local API, and opens the app at [http://127.0.0.1:8000](http://127.0.0.1:8000). First startup downloads the embedding model and indexes the bundled CSV files.

For manual setup:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Add a Google AI Studio key as `GOOGLE_API_KEY` in `.env` to enable Gemini synthesis. It is optional. Run the existing unit tests with:

```sh
python -m unittest discover -s tests
```

**Python metadata note:** `start_demo.command` and `Dockerfile` use Python 3.11, while `pyproject.toml` declares Python `>=3.12,<3.13`. Use the provided launcher or Docker configuration for the full local app.

## Project structure

```text
api.py                         Local FastAPI app with Chroma retrieval
restaurant_app.py              Lightweight serverless/Vercel FastAPI app
main.py                        Local Uvicorn entry point
agent.py                       Request routing and review analytics
chat.py                        Grounded answer synthesis and fallbacks
ingest.py                      CSV loading and Chroma indexing
csv_data.py                    Backend-only submitted-review persistence
config.py                      App paths and model settings
static/                        Browser interface
tests/test_agent.py            Agent routing and analytics tests
requirements.txt               Python dependencies
pyproject.toml                 Package and Vercel entry-point metadata
start_demo.command             macOS local demo launcher
Dockerfile                     Container configuration
vercel.json                    Serverless function configuration
```

## Data limitations

Yelp records date from 2005–2018 and may not reflect current business status, hours, availability, or ratings. The local app persists submitted reviews; review submission is disabled in the Vercel serverless demo, which has no persistent local storage.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
