# TransitLens Toronto

An end-to-end data engineering and analytics platform for Toronto Transit Commission (TTC) service delay records. TransitLens extracts public transit data, retains auditable snapshots, bulk-loads a PostgreSQL warehouse, transforms records with dbt, orchestrates refreshes with Apache Airflow, and presents an interactive Streamlit dashboard.

## Verified results

During the December 24, 2026 development run, the dashboard covered January 1, 2025 through November 30, 2026:

| Metric | Result |
| --- | ---: |
| Reported incident records | 198,168 |
| Subway records | 53,411 |
| Bus records | 117,611 |
| Streetcar records | 27,146 |
| Total reported delay minutes | 3,157,040 |
| Mean reported delay duration | 15.9 minutes |
| Reported delays of at least 15 minutes | 58,970 |
| Valid duration coverage | 100% |
| Undated records | 0 |

A local Airflow run also completed all three pipeline tasks successfully. These figures describe that particular snapshot, not permanently fixed values.

## Architecture

```mermaid
flowchart LR
    A["Toronto Open Data<br/>CKAN API"] --> B["Python ingestion<br/>Pagination & retries"]
    B --> C["Bronze<br/>NDJSON + SHA-256 manifest"]
    C --> D["PostgreSQL<br/>Raw JSONB + COPY"]
    D --> E["Silver<br/>dbt staging view"]
    E --> F["Gold<br/>Fact, dimensions & marts"]
    F --> G["Streamlit + Plotly<br/>Interactive dashboard"]
    H["Airflow<br/>Monthly DAG"] -. orchestrates .-> B
    H -. orchestrates .-> D
    H -. orchestrates .-> E
```

- **Extract:** Finds the active CKAN datastore resource, retrieves ordered pages, checks exact row counts and publishes immutable snapshots with a checksum.
- **Load:** Uses PostgreSQL COPY for bulk loading, snapshot metadata and primary keys for idempotency, and transactions to roll back invalid loads.
- **Transform:** dbt normalizes source values, selects the latest complete snapshot per mode, and builds dimensional models and analytics marts.
- **Orchestrate:** Airflow schedules refreshes monthly on the 25th at 06:00 Toronto time; task dependencies, retry policies and single active run control the workflow.
- **Present:** Streamlit uses parameterized SQL and cached aggregations against the Gold warehouse. Users filter by transport mode and dates, inspect trends and export route summaries.

## Warehouse design

| Layer | Model | Grain |
| --- | --- | --- |
| Bronze | raw.ingestion_runs | One row per mode and ingestion run |
| Bronze | raw.delay_records | One JSON record per source ID and run |
| Silver | analytics.stg_delays | One current source delay record per mode and ID |
| Gold | analytics.dim_routes | One row per mode and source route |
| Gold | analytics.dim_dates | One row per observed valid date |
| Gold | analytics.fct_delays | One current reported incident record |
| Gold | analytics.mart_daily_delays | One row per incident date and mode |
| Gold | analytics.mart_route_delays | One row per mode and route |

## Getting started

Prerequisites: Python 3.12 recommended, Docker Desktop or Docker Engine with Compose, Git. Run commands in the repository root. The default local ports are 5433 (PostgreSQL), 8081 (Airflow), and 8501 (Streamlit).

### 1. Create a local environment

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dashboard.txt
test -f .env || python3 -c 'import secrets; print("POSTGRES_PASSWORD="+secrets.token_hex(24))' > .env
```

Do not commit `.env`, raw datasets, virtual environments or generated logs. The password is local only.

### 2. Start the database

```bash
docker compose up -d --wait postgres
docker compose exec -T postgres psql -U transit -d transit -v ON_ERROR_STOP=1 < sql/001_raw.sql
```

### 3. Extract and load

```bash
python -m unittest discover -v
python -m transit.extract --max-records 500
python -m transit.load --sample

python -m transit.extract
python -m transit.load
```

The first two data commands are an optional smoke test. The first 500 records from each resource are not representative samples and are excluded from analytics. Full extraction may take several minutes.

### 4. Transform and test

```bash
source .env
export DBT_ENV_SECRET_PASSWORD="$POSTGRES_PASSWORD"
dbt build --project-dir transform --profiles-dir transform
```

### 5. Launch the dashboard

```bash
python -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
```

Open http://127.0.0.1:8501. The dashboard uses the current Gold tables, not static screenshots or mock data.

### 6. Launch Airflow

Use a separate terminal. On macOS or Linux:

```bash
grep -q '^AIRFLOW_UID=' .env || printf '\nAIRFLOW_UID=%s\n' "$(id -u)" >> .env
docker compose -f compose.yaml -f compose.airflow.yaml up -d --build airflow
```

Open http://127.0.0.1:8081. Retrieve the generated local admin password:

```bash
docker compose -f compose.yaml -f compose.airflow.yaml exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Keep the password private. Enable and monitor the `transitlens_monthly_refresh` DAG. A manual trigger is useful for verifying the pipeline. Keep Docker running for future monthly scheduled runs.

Airflow standalone is intentionally a local development environment, not a production deployment. Its metadata storage is separate from the transit warehouse.

### Stop the local services

Stop Streamlit with Ctrl+C in its terminal. Stop the Docker services while preserving volumes:

```bash
docker compose -f compose.yaml -f compose.airflow.yaml stop
```

## Data quality and testing

- Offline unit tests exercise resource discovery, pagination, manifest checks, sample isolation, and failure handling.
- The loader uses SHA-256 and exact row counts to reject corrupted or incomplete snapshots.
- dbt checks primary-key uniqueness, required fields, complete snapshot coverage, and at least 99% valid dates per mode.
- GitHub Actions is configured to run the unit tests plus a PostgreSQL-backed integration test using six synthetic CI-only records, including the bus timestamp format. It reruns the loader to verify idempotency and checks the fact table. The workflow does not call the public API or touch your local warehouse.

### Real-world debugging example

Bus dates arrived as ISO midnight timestamps (for example, `2025-01-01T00:00:00`); subway and streetcar dates arrived as date-only strings. The initial parser omitted bus records from the date-filtered dashboard. The transformation was changed to accept both formats, with a date-coverage regression test. The dashboard subsequently showed all 198,168 records and no undated records.

## Sources and limitations

Data provided by the Toronto Transit Commission through the City of Toronto Open Data portal under the Open Government Licence – Toronto:

- [Subway delay data](https://open.toronto.ca/dataset/ttc-subway-delay-data/)
- [Bus delay data](https://open.toronto.ca/dataset/ttc-bus-delay-data/)
- [Streetcar delay data](https://open.toronto.ca/dataset/ttc-streetcar-delay-data/)
- [Open Government Licence – Toronto](https://open.toronto.ca/open-data-license/)

The source publishes monthly incident records from 2025 onward in the selected tables. Record counts do not represent unique network-wide events or the percentage of trips delayed. Reported delay minutes do not represent passenger-minutes. The 15-minute long-delay threshold is a project-specific analytical convention. Missing or invalid durations are excluded from duration aggregates. Full snapshots can include corrections to prior records and accumulate on disk; the latest complete snapshot per mode is selected for analysis. A cross-source refresh is not globally atomic, and count/schema checks alone cannot guarantee source snapshot isolation.

Independent portfolio project by Abd-Ur-Raheem Chahal. Not affiliated with the TTC or City of Toronto.
