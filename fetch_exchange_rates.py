import csv
import json
import urllib.request
from datetime import date

url = "https://open.er-api.com/v6/latest/USD"

with urllib.request.urlopen(url) as response:
    data = json.loads(response.read())

rates = data["rates"]
today = date.today().isoformat()

with open("exchange_rates.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["date", "currency_code", "conversion_amount"])
    for currency, amount in rates.items():
        writer.writerow([today, currency, amount])

print(f"Wrote {len(rates)} rows to exchange_rates.csv")
