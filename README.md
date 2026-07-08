# Lumbini ICT Q&A Chatbot

An institutional knowledge portal for **lict.edu.np** — a secure,
Streamlit-based chatbot backed by a scraped-and-normalized knowledge
base, gated behind bcrypt-secured admin authentication.

## Architecture

```
lumbini_ict_qsn_ans_chatbot/
├── config/             # Environment loading (.env from parent dir), settings singleton
│   └── settings.py
├── data_pipeline/       # Scrapers and JSON normalizers
│   ├── scraper.py       # Hybrid BeautifulSoup + Selenium scraper
│   └── transformer.py   # Raw HTML -> hierarchical JSON -> knowledge_base table
├── database/            # SQLite schema, models, and query layer
│   ├── schema.sql
│   ├── db_setup.py
│   ├── models.py
│   └── queries.py
├── auth/                 # Identity management and session middleware
│   ├── validators.py     # Email regex, password policy
│   ├── auth_manager.py   # Registration, bcrypt hashing, login + lockout
│   └── middleware.py     # Session-guard: issue/validate/revoke tokens
├── app/                  # Streamlit UI and state management
│   ├── state_manager.py
│   ├── ui_components.py
│   └── main.py
├── scripts/
│   └── seed_admin.py     # CLI to bootstrap the first admin account
├── requirements.txt
└── .env.example
```

## Environment configuration

Per the architecture spec, sensitive configuration is **not** stored
inside this project. Copy `.env.example` to:

```
/Users/pratiksha/nwee/helloo_there/.env
```

(two directories above this project root) and fill in real values.
`config/settings.py` resolves this path automatically via
`python-dotenv` and exposes a single `settings` object used everywhere
else in the codebase — no module calls `os.getenv()` directly outside
of `config/settings.py`.

## Setup

```bash
cd lumbini_ict_qsn_ans_chatbot
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Selenium additionally requires a matching Chrome/Chromium build and
driver on the host machine (or set `SELENIUM_DRIVER_PATH` in `.env`
to a manually managed `chromedriver` binary).

## Bootstrap the database and first admin

```bash
python -m database.db_setup      # applies schema.sql (idempotent)
python -m scripts.seed_admin     # interactive prompt to create the first admin
```

## Run the scraper / pipeline (populate the knowledge base)

```bash
python -m data_pipeline.scraper       # optional manual smoke test
python -c "
from data_pipeline.scraper import HybridScraper
from data_pipeline.transformer import build_normalized_site, save_json, persist_to_knowledge_base
from config.settings import settings

with HybridScraper() as scraper:
    pages = scraper.scrape_many([settings.SCRAPE_BASE_URL])

site = build_normalized_site(pages)
save_json(site)
persist_to_knowledge_base(site)
"
```

## Run the chatbot

```bash
streamlit run app/main.py
```

## Security notes

- Passwords are hashed with **bcrypt** (per-user salt embedded in the hash); plaintext passwords are never stored or logged.
- Email addresses are validated against `^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$` before registration.
- All SQL is parameterized — no string-interpolated queries anywhere in `database/queries.py`.
- Sessions are opaque, server-side tokens (`sessions` table) with expiry and revocation, re-validated on every Streamlit rerun — not just trusted from `st.session_state` alone.
- Accounts lock temporarily after 5 consecutive failed login attempts.
- No secrets are hardcoded; all are loaded via `config.settings` from the external `.env`.

## Known follow-ups before production

- The scraper's CSS selectors in `transformer.py` are placeholders and must be updated against the live DOM of lict.edu.np.
- `search_knowledge_base` uses simple `LIKE` matching; swap in an embeddings-based retrieval layer for better answer quality at scale.
- Set a strong, unique `SESSION_SECRET` in `.env` and call `settings.validate_production()` at startup for production deployments.
