# PropertyLens AI

PropertyLens answers natural-language questions about 99acres listings. Ask for homes within a budget, compare two properties, or find a larger home that costs more overall but less per square foot. Each result links to the original listing so you can check the asking price and area.

## Application Walkthrough

### 1. Search in natural language

> Show me 2 BHK apartments in Pune under 1 crore with their prices, areas and original 99acres links.

Choose **Live provider API**, set a page limit and select **Ask assistant**. Follow-up questions reuse the conversation's filters.

![PropertyLens home screen with the Pune search and three-page limit](screenshots/home.png)

### 2. Check the source and coverage

OpenRouter proposes a structured search plan. Python validates it and requests 99acres results through API.SH. In this search, three pages returned **77 records**. Only **10 listings** qualified for comparison. The ranking applies to those matches, and the warning flags partial coverage.

![OpenRouter planner, API.SH source, retrieval counts and partial coverage warning](screenshots/search.png)

### 3. Rank and verify listings

Python divides the asking price in rupees by the selected area in square feet. The cards show the leading matches by carpet-area rate for this search.

![Ranked cards for Lotus Nandanvan, DMK Stella and Shankeshwar Gravity](screenshots/cards.png)

Sort the table, select two rows and choose **Compare selected**. Open a property name to verify the price and area on 99acres. **Use as benchmark** sets a reference for follow-ups.

![Sortable table with original listing links and the lowest unit rate highlighted](screenshots/comparison.png)

### 4. Weigh extra space against the purchase price

Both flats below are 2 BHK listings in Moshi, Pune. These figures come from the captured search and may change.

| Property | Asking price | Carpet area | Price per sq ft |
| --- | ---: | ---: | ---: |
| Lotus Nandanvan | ₹60,00,000 | 735 sq ft | ₹8,163.27 |
| DMK Stella | ₹55,00,000 | 650 sq ft | ₹8,461.54 |

Lotus Nandanvan costs ₹5,00,000 more overall and offers **85 additional sq ft**. Its price per square foot is **approximately 3.53% lower** than DMK Stella's. The calculation uses unrounded rates.

`100 × (1 − (60,00,000 ÷ 735) / (55,00,000 ÷ 650)) = 3.53%`

Expand the size versus price trade-off to explore the Pareto frontier. A listing stays on the frontier if no other match offers at least as much space at an equal or lower unit rate with a strict improvement in either measure.

![Search summary showing the lowest rate, largest area and two non-dominated options](screenshots/trade-offs.png)

## Windows quick start

Use Python 3.10 or newer and Git. In PowerShell, run the following commands.

```powershell
git clone https://github.com/HarshwardhanBhaskar/propertylens-ai.git
cd propertylens-ai
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe configure.py
.\.venv\Scripts\python.exe app.py
```

Open [localhost on port 8765](http://127.0.0.1:8765). If the port is busy, set `$env:PORT = "8766"` before starting the server and open [port 8766](http://127.0.0.1:8766). Stop the server with Ctrl+C.

### API configuration

The setup script prompts for keys without echoing them. It saves them to the ignored local `.env` file. Restart the server after changes. Existing environment variables take precedence.

| Variable | Purpose |
| --- | --- |
| `APISH_KEY` | Required for live [API.SH 99acres search](https://api.sh/docs/99acres-search). Searches may consume credits. |
| `OPENROUTER_API_KEY` | Enables [OpenRouter](https://openrouter.ai/settings/keys) tool calling. A labeled rule-based planner handles missing keys and model failures. |
| `OPENROUTER_MODEL` | Defaults to `openrouter/free`. Choose a model that supports tool calling. |

Keep keys on the server. When enabled, OpenRouter receives the question and structured filter context, including in import and historical modes. Live searches send listing filters to API.SH.

Without credentials, select **Historical source examples** and ask for two-bedroom flats in Mumbai. The three records come from published API.SH [search](https://api.sh/docs/99acres-search) and [listing](https://api.sh/docs/99acres-listing) examples. Availability is unknown. A failed live search never switches to historical data.

## Example follow-ups

- Which property offers the best value per square foot?
- Compare the first two properties.
- What is the average asking price of these properties?
- Show me similar properties in another locality.

## Architecture and data flow

The application uses Python's threaded HTTP server, vanilla HTML/CSS/JavaScript, and `python-dotenv`. No database or frontend build is required.

1. The browser sends the question, prior plan, and displayed listing IDs to `POST /chat`.
2. OpenRouter proposes a structured tool call. Python validates the action and filters.
3. The server requests pages from API.SH or reads the explicitly selected local source.
4. Python normalizes INR amounts, checks 99acres listing URLs, removes duplicates and filters by area definition. Project cards appear separately.
5. Python computes the metrics and returns a grounded explanation, source links, table data and a trace. The browser keeps conversation history in memory.

### Cross-property comparison

To find a larger home that costs more overall but less per square foot, Python scans listings in ascending price order and tracks the highest previous unit rate. It returns the first pair that meets all three conditions. Comparisons use a single area definition and separate sales from monthly rentals. Missing areas and price ranges are excluded.

## Coverage and limitations

- Live mode defaults to Pune, sale and carpet area. Searches follow `next_page` and `total_pages` for up to three pages. Rankings cover only the retrieved comparable records. A later page failure leaves an explicit partial-results warning.
- Matching searches can reuse in-memory results for three minutes. API.SH may also cache responses. Listings can expire and asking prices can change.
- Import a UTF-8 CSV, JSON listing, array or API.SH results envelope. Use the bundled JSON for field names. Supply an original 99acres URL, exact INR price and at least one labeled area in square feet. Imports are limited to 10,000 rows and a 5 MB request. Source links are checked structurally. Availability is not independently verified.
- Live retrieval depends on API.SH access, quota and availability. Free-model latency and availability vary. The rule parser handles common phrasing and can miss unusual requests. The server is intended for local use.

## Tests

Run `.\.venv\Scripts\python.exe -m unittest -v` from the project root. Tests cover HTTP responses, filtering, price calculations, pair selection, contextual follow-ups, imports, pagination and error handling.

For the optional Windows browser smoke test, use Chrome and Node.js 22 with Python on PATH and port 18765 free. Run `node smoke.cjs` for offline testing. Setting `$env:LIVE_SMOKE = "1"` enables a live Pune search and OpenRouter request, which require configured keys and may consume credits.
