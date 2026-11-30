<div align="center">
  <img src="frontend/src/assets/checkinn-logo.webp" width="340" alt="CheckInn" />
  <h1>A place for every resident.</h1>
  <p>Rooms, residents, payments, and maintenance in one hostel workspace.</p>
  <p>
    <img alt="React 19" src="https://img.shields.io/badge/React-19-185440?style=flat-square" />
    <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-185440?style=flat-square" />
    <img alt="SQLite" src="https://img.shields.io/badge/Database-SQLite-185440?style=flat-square" />
  </p>
  <p><a href="#what-you-can-do">Features</a> · <a href="#run-locally">Quick start</a> · <a href="#render">Deployment</a> · <a href="https://github.com/Rakshit-Rangarajan/CheckInn/issues">Report an issue</a></p>
</div>

---

## What you can do

| Workspace | Everyday workflow |
| --- | --- |
| Rooms & beds | Create rooms by building and floor, view available beds, and adjust capacity. |
| Residents | Register a resident, assign a bed, transfer rooms, and check out with a complete stay history. |
| Fees & payments | Issue rent and deposit charges, accept partial payments, and download receipts. |
| Maintenance | Submit an issue and track it through open, in progress, and resolved. |
| Overview | See occupancy, vacancies, overdue balances, and outstanding maintenance. |
| Access | Administrators manage accounts, wardens manage operations, and residents view their own records. |

## Try the full workflow

Create a room → register a resident → assign a bed → add a charge → record payment → download the receipt → check out.

The demo includes sample residents and a role selector for exploring all three experiences.

## Run locally

Use Node 22.12+ and Python 3.12+.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
CHECKINN_DEMO=1 uvicorn backend.main:app --port 8080
```

Open http://localhost:8080. The demo creates an isolated sample workspace for each session. Use the role selector to try each interface.

For development, run `npm --prefix frontend run dev` in another terminal and use the Vite URL. It proxies API requests to port 8080.

For your own hostel, omit `CHECKINN_DEMO`. At first startup set `CHECKINN_ADMIN_PASSWORD` to a password of at least 12 characters, then sign in as `admin`. The optional `CHECKINN_ADMIN_USERNAME` sets a different initial login. After the admin record exists, changing those variables does not change its credentials. SQLite defaults to `data/checkinn.sqlite3`, and `CHECKINN_DATA_DIR` overrides the directory.

## Run as one container

```sh
podman build -t checkinn .
podman run --rm -p 8080:8080 -e CHECKINN_DEMO=1 checkinn
```

For live use, mount a local volume at `/app/data` and pass the initial administrator password through your environment or secret store.

## Render

The free demo uses the Docker runtime and `CHECKINN_DEMO=1`. Demo changes can reset after a restart or deploy. Use sample information.

`render.yaml` defines a separate paid Starter deployment with a persistent disk and administrator sign-in for live data. Supply the initial administrator password through Render. The API health endpoint is `/api/health`.

Branding assets are in [frontend/src/assets](frontend/src/assets).

## How it fits together

React builds into static assets served by FastAPI. API requests and the interface share one origin. SQLite stores rooms, residents, stays, charges, payments, requests, accounts, and sessions.

Bed assignments and payments use transactions to prevent duplicate occupancy and overpayment. Amounts are stored as integer paise. Sessions use HttpOnly cookies, and permissions are enforced on the backend.

## Design references

The documentation layout draws on [Best-README-Template](https://github.com/othneildrew/Best-README-Template). Dashboard organization was informed by [Tabler](https://github.com/tabler/tabler). CheckInn uses its own interface, warm green-and-ivory palette, and generated house-and-checkmark logo.

## Currency and exchange rates

Open **Settings · Currency** to choose a display currency and enter the INR value of one unit. **Swap direction** reverses the calculator. Applying a display rate changes how balances appear. Billing records keep the exchange rate used when they were saved.

Choose the billing currency when recording a charge or payment. Downloaded receipts include the original payment amount and rate. Posted conversions round to the nearest paise, with half a paise rounded up.

### Automatic exchange rates

Supported currencies: ₹ INR, $ USD, € EUR, £ GBP, C$ CAD, A$ AUD, S$ SGD, د.إ AED and රු. LKR. Symbols are disambiguated for dollar currencies.

- Provider: [ExchangeRate-API open access](https://www.exchangerate-api.com/docs/free). No API key or paid account required.
- Endpoint: `GET https://open.er-api.com/v6/latest/INR`. Rates update daily, not tick-by-tick. Conversions calculate instantly.
- The browser caches rates until the provider's next update and checks hourly while open. Automatic updates apply to the saved display currency and billing forms. Manual overrides remain available; if the provider is unreachable, use a saved or manual rate.
- Default currency, rate and automatic/manual preference persist in browser storage. Posted transactions retain their original rate; historical ledger values are not rewritten. INR remains the underlying accounting currency.
- [Rates By Exchange Rate API](https://www.exchangerate-api.com). Rates are indicative, not guaranteed bank settlement prices.
