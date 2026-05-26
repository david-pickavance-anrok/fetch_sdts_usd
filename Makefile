PYTHON := .venv/bin/python3

.venv:
	python3 -m venv .venv
	.venv/bin/pip install duckdb

init: .venv
	$(PYTHON) scripts/init_db.py

reset: .venv
	rm -f anrok.duckdb
	$(PYTHON) scripts/init_db.py

# Run a SQL file against the persistent DB.
# Usage: make query SQL=queries/some_query.sql
query: .venv
	$(PYTHON) -c "import duckdb, sys; con = duckdb.connect('anrok.duckdb'); print(con.execute(open('$(SQL)').read()).df().to_string(index=False))"

# Run a SQL file and write results to a CSV in results/.
# Usage: make query-csv SQL=queries/some_query.sql
query-csv: .venv
	@mkdir -p results
	$(PYTHON) -c "\
import duckdb, os; \
con = duckdb.connect('anrok.duckdb'); \
out = 'results/' + os.path.splitext(os.path.basename('$(SQL)'))[0] + '.csv'; \
con.execute(open('$(SQL)').read()).df().to_csv(out, index=False); \
print('Written to', out)"

.PHONY: init reset query query-csv
