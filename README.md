# PropertyLens AI

PropertyLens answers natural-language questions about 99acres listings. Ask for homes within a budget, compare two properties, or find a larger home that costs more overall but less per square foot. Each result links to the original listing so you can check the asking price and area.

## Features

- Search a city by locality, BHK, budget, area, sale or rent, and ready-to-move status.
- Sort results, select two listings for comparison, or choose a benchmark for a follow-up.
- Compare total prices and unit rates, calculate averages and medians, and identify the best space-to-rate trade-offs.
- Inspect source timestamps, coverage, comparable record counts and the execution trace.
- Analyze authorized CSV or JSON exports locally. Historical examples are available as a separate mode.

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

## Try a conversation

Start with **Find me a property in Pune which is larger and more expensive overall than another property but has a cheaper price per square foot.**

Reset the conversation, then try these questions in order.

1. Show me 2 BHK properties in Pune under 1 crore.
2. Which property offers the best value per sqft?
3. Which is the largest property under 80 lakh?
4. Compare the first two properties.
5. What is the average price of these properties?
6. Show me similar properties in another locality.

The last question uses the benchmark or first displayed property. Alternatives must have the same BHK and a different locality. The ranking uses the sum of relative differences in area and price.

## Architecture and data flow

The application uses Python's threaded HTTP server, vanilla HTML/CSS/JavaScript, and `python-dotenv`. No database or frontend build is required.

1. The browser sends the question, prior plan, and displayed listing IDs to `POST /chat`.
2. OpenRouter proposes a structured tool call. Python validates the action and filters.
3. The server requests pages from API.SH or reads the explicitly selected local source.
4. Python normalizes INR amounts, checks 99acres listing URLs, removes duplicates and filters by area definition. Project cards appear separately.
5. Python computes the metrics and returns a grounded explanation, source links, table data and a trace. The browser keeps conversation history in memory.

## How the comparison works

**Unit rate = total asking price in INR ÷ area in square feet.** Carpet, built-up and super built-up measurements are kept separate. Sale prices and monthly rents are analyzed separately. Missing areas, nonpositive prices and price ranges are excluded from unit comparisons.

For a candidate A and reference B, all three conditions must hold.

- Area A > area B
- Price A > price B
- Rate A < rate B

The algorithm sorts by increasing price and then increasing unit rate. It tracks the highest prior rate and returns the first qualifying pair. This takes O(n log n) time including sorting. Percentage savings use the reference listing as the denominator.

```text
Unit savings (%) = 100 × (rate B − rate A) / rate B
```

For example, a Pune search returned [Sara City](https://www.99acres.com/1-bhk-bedroom-apartment-flat-for-sale-in-sara-city-chakan-pune-386-sqft-r2-spid-Q80509463) at ₹22 lakh for 386 carpet sq ft and [Aapla Ghar Chakan](https://www.99acres.com/1-bhk-bedroom-apartment-flat-for-sale-in-aapla-ghar-chakan-chakan-pune-270-sqft-spid-P92951912) at ₹20 lakh for 270 carpet sq ft. The first offered 116 more sq ft for ₹2 lakh more. Its unit rate was ₹5,699.48 versus ₹7,407.41, a **23.06% saving**. This is a past observation. Live results can change.

For maximum-space queries, the Pareto frontier retains listings for which no other match offers at least as much space at an equal or lower rate with a strict improvement in either measure.

## Coverage and limitations

- Live mode defaults to Pune, sale and carpet area. Searches follow `next_page` and `total_pages` for up to three pages. Rankings cover only the retrieved comparable records. A later page failure leaves an explicit partial-results warning.
- Matching searches can reuse in-memory results for three minutes. API.SH may also cache responses. Listings can expire and asking prices can change.
- Import a UTF-8 CSV, JSON listing, array or API.SH results envelope. Use the bundled JSON for field names. Supply an original 99acres URL, exact INR price and at least one labeled area in square feet. Imports are limited to 10,000 rows and a 5 MB request. Source links are checked structurally. Availability is not independently verified.
- Free-model latency and availability vary. The rule parser handles common phrasing and can miss unusual requests. The server is intended for local use.

## Tests

Run `.\.venv\Scripts\python.exe -m unittest -v` from the project root. Tests cover HTTP responses, filtering, price calculations, pair selection, contextual follow-ups, imports, pagination and error handling.

For the optional Windows browser smoke test, use Chrome and Node.js 22 with Python on PATH and port 18765 free. Run `node smoke.cjs` for offline testing. Setting `$env:LIVE_SMOKE = "1"` enables a live Pune search and OpenRouter request, which require configured keys and may consume credits.
