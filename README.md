# Anrok Seller Health — Local DB

A set of tools for pulling seller transaction data from Omni and converting it to USD-normalised CSV files, ready for analysis.

The main thing here is a Claude Code skill — `/fetch-sdts-usd` — that you can run in Claude to pull data for any date range without writing any code yourself.

---

## One-time setup

You'll need to do this once before using the skill for the first time.

### 1. Install Python

Check whether you already have it by opening **Terminal** (press `Cmd+Space`, type "Terminal", hit Enter) and running:

```
python3 --version
```

If you see something like `Python 3.11.4`, you're good. If you get an error, download Python from [python.org/downloads](https://www.python.org/downloads/) and install it.

### 2. Install DuckDB

In Terminal, run:

```
pip3 install duckdb
```

### 3. Download this repo

Click the green **Code** button at the top of this GitHub page, choose **Download ZIP**, and unzip it somewhere on your Mac (e.g. your Documents folder).

If you're comfortable with git, you can clone it instead:

```
git clone https://github.com/david-pickavance-anrok/fetch_sdts_usd
```

### 4. Install Claude Code

Download the Claude desktop app from [claude.ai/download](https://claude.ai/download) if you don't already have it. Make sure you have the **Claude Code** feature enabled — you should see a `>_` terminal icon in the sidebar.

### 5. Make sure Omni is connected in Claude

The skill pulls data from Omni. If you already use Omni through Claude elsewhere, it should work automatically. If you're not sure, ask someone who set it up for you.

---

## Using the skill

### Open the project in Claude Code

Open the Claude desktop app, then open the folder you downloaded in step 3:
- Go to **File → Open Folder** (or similar, depending on your Claude version)
- Select the `anrok-local-db` folder

The `/fetch-sdts-usd` skill only appears when this folder is open in Claude Code.

### Run the skill

In the Claude Code chat, type `/fetch-sdts-usd` followed by the date range you want:

```
/fetch-sdts-usd 2025-01-01 2025-03-31
```

You can also use natural language:

```
/fetch-sdts-usd Q1 2025
/fetch-sdts-usd January through March 2025
/fetch-sdts-usd last month
```

If the date range is ambiguous, Claude will ask you to clarify before doing anything.

### Filtering by seller

You can add a seller ID to limit the results to a single seller. This also makes the run much faster, since Claude only needs to fetch a few pages of data instead of the full dataset:

```
/fetch-sdts-usd Q1 2025 for seller s25kkdnssx5
/fetch-sdts-usd 2025-01-01 2025-03-31 seller ID abc123
/fetch-sdts-usd last month s25kkdnssx5
```

The output file will include the seller ID in its name so it doesn't overwrite a full-dataset run.

### What happens next

Claude will start fetching data from Omni in chunks of 1,000 rows at a time. For a full month of data this takes a few minutes. You'll see progress updates in the chat as it goes.

**You may be asked to approve Omni data requests** as Claude runs — click **Allow** each time (or **Always allow** if you don't want to be asked again mid-run).

### Where to find your results

When it's done, the output CSV will be at:

```
results/sdts_usd_YYYY-MM-DD_to_YYYY-MM-DD.csv
```

inside the `anrok-local-db` folder. You can open it directly in Excel or Google Sheets.

Each row in the file represents one seller on one day. All monetary values are in USD.

---

## Troubleshooting

**`command not found: python3`** — Python isn't installed. Follow step 1 above.

**`No module named duckdb`** — DuckDB isn't installed. Run `pip3 install duckdb` in Terminal.

**The skill doesn't appear when I type `/fetch`** — Make sure you've opened the `anrok-local-db` folder in Claude Code (not just a file inside it).

**Claude asks for Omni permission on every page** — Click **Always allow** the first time it asks to avoid repeated prompts.

**The run stops partway through** — Try again; occasional network timeouts from the Omni API can interrupt long fetches.
