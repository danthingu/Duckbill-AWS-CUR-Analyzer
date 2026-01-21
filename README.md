# AWS CUR Analyzer

This is a toy version of an AWS cost analyzer. It operates on a cost-and-usage (CUR) parquet file. In real life, we ingest hundreds of these per month per customer, but we'll just read from this one for now.

Imagine you had a contract with AWS giving you some discounts on different types of cloud usage. This app takes a set of contractual discounts ("You have 12% off of EC2 boxes running Linux") and rates ("You pay $0.0037/gb-hr for S3 storage"), applies them to a CUR file, and tells you what your overall savings rate is from your contract over this period.

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) package manager

### Installation

```bash
# Clone and navigate to the project
cd project_directory

# Install dependencies
make install

# Fixture some discounts
make fixtures # fixed from 'make fixture'

# Run the development server
make dev
```

The server will start at http://localhost:8000

### API Endpoints (Quick Reference)
- `GET /api/services`
- `GET /api/filter-options`
- `GET /api/costs/blended-rate`
- `GET /api/discounts`
  - `POST /api/discounts`
  - `PUT /api/discounts/{discount_id}`
  - `DELETE /api/discounts/{discount_id}`
- `GET /api/rates`
  - `POST /api/rates`
  - `PUT /api/rates/{rate_id}`
  - `DELETE /api/rates/{rate_id}`
- `GET /api/commitments`
  - `POST /api/commitments`
  - `PUT /api/commitments/{commitment_id}`
  - `DELETE /api/commitments/{commitment_id}`
- `GET /api/commitments/fees`

### Testing

Run from the repo root:

```bash
uv run pytest backend/tests
```

Run from the backend folder:

```bash
cd backend
uv run pytest
```

Run a single test file:

```bash
uv run pytest backend/tests/test_commitments.py
```

Run a single test by name:

```bash
uv run pytest backend/tests/test_commitments.py::test_spend_commitment_shortfall_adds_fee
```

### Recent Improvements
- Commitment fee breakdown endpoint for transparency.
  Example:
  ```bash
  curl http://localhost:8000/api/commitments/fees
  ```
  This makes it easy to explain *why* a fee was charged.
- Commitment logic uses a base class with spend/usage subclasses, which keeps fee math
  isolated and makes new commitment types (e.g., request count) easier to add.
- SQL rule conditions are parameterized to prevent injection.
- Fixture loading uses logging so it can be reused in scripts and CI.


### Documentation Added
- `docs/ARCHITECTURE.md`: Onboarding-oriented architecture overview with data-flow diagram.
- `docs/ENHANCEMENTS.md`: Implemented changes, tradeoffs, and future improvements.
- `docs/META.md`: Responses to the takehome meta questions.
- `docs/PROJECT_WRITEUP.md`: ~1 page project walkthrough for new engineers.
- `docs/RFC_COMMITMENTS.md`: Design RFC covering commitment data model, APIs, and fee math.
- `docs/specs/01-fix-injection.md`: Spec for the SQL injection fix in `_build_rule_condition`.
- `docs/specs/02-commitments.md`: Spec for commitment support and fee calculations.
- `docs/specs/03-commitment-tests.md`: Spec for tests covering commitment fees and edge cases.
