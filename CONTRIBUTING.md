# Contributing

Thank you for considering a contribution. This project provides a local restaurant-review agent and a lighter serverless demo, both grounded in the included review datasets.

## Getting started

For the full local app, use the repository launcher:

```sh
./start_demo.command
```

It requires Python 3.11, installs `requirements.txt`, and starts the local API and Chroma retrieval app. See [README.md](README.md) for manual setup and the optional Gemini configuration.

## Tests

Run the existing unit tests:

```sh
python -m unittest discover -s tests
```

Add or update focused tests in `tests/` when changing agent routing or review analytics.

## Project-specific guidance

- Keep answers grounded in retrieved rows from the bundled datasets; do not invent restaurant details.
- Treat Yelp data as historical. Do not imply that business status, hours, availability, or ratings are current.
- Keep the local Chroma application (`api.py`) distinct from the lightweight Vercel application (`restaurant_app.py`). Review submissions are supported locally and disabled in the serverless demo.
- Do not commit API keys, `.env` files, submitted review data, generated indexes, or unrelated files.

## Proposing a change

For substantial changes, open an issue first to discuss the intended behavior. For a pull request, describe the change and its impact, link any related issue, and include the test command and outcome. Keep changes focused and update the README when user-facing behavior or commands change.
