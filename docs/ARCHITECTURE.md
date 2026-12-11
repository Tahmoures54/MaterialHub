# MaterialHub Architecture

This document describes the system architecture, data model, and API surface
of MaterialHub v1.1.0.

## System Architecture

```
                    ┌─────────────────────────────────────────────────────┐
                    │                   Public Internet                    │
                    └────────────────────┬────────────────────────────────┘
                                         │
                          ┌──────────────▼──────────────┐
                          │     Nginx (TLS termination)  │
                          │   nginx/nginx.conf           │
                          └──────────────┬──────────────┘
                                         │
                    ┌────────────────────▼────────────────────────────────┐
                    │              Flask Application (Gunicorn)            │
                    │                                                      │
                    │  ┌─────────┐  ┌──────────┐  ┌───────────────────┐  │
                    │  │  Auth   │  │ Reports  │  │  Material         │  │
                    │  │  (TOTP  │  │ (share,  │  │  Requisition      │  │
                    │  │  2FA)   │  │ CSV, QR) │  │  (MR workflow)    │  │
                    │  └─────────┘  └──────────┘  └───────────────────┘  │
                    │  ┌─────────┐  ┌──────────┐  ┌───────────────────┐  │
                    │  │Purchase │  │ Warehouse│  │  Quality Control   │  │
                    │  │ Order   │  │ (inventory│  │  (pre-purchase +  │  │
                    │  │(PO, tender│ │ receiving │  │   receipt QC)     │  │
                    │  │ bid)    │  │ OS&D)    │  │                   │  │
                    │  └─────────┘  └──────────┘  └───────────────────┘  │
                    │  ┌─────────┐  ┌──────────┐  ┌───────────────────┐  │
                    │  │Supplier │  │Intelligence│ │  Operations       │  │
                    │  │Marketplace│ │(trace, RFQ│  │  Copilot          │  │
                    │  │         │  │ 3-way)   │  │  (risk, readiness)│  │
                    │  └─────────┘  └──────────┘  └───────────────────┘  │
                    │                                                      │
                    │  ┌──────────────────────────────────────────────┐   │
                    │  │         Central Tenant Isolation Layer        │   │
                    │  │  tenant_query() / company_filter() /          │   │
                    │  │  require_same_tenant()  (utils.py)            │   │
                    │  └──────────────────────────────────────────────┘   │
                    │                                                      │
                    │  ┌────────────┐  ┌───────────┐  ┌──────────────┐   │
                    │  │ Prometheus │  │ OpenTelem.│  │ Rate Limiter  │   │
                    │  │ /metrics   │  │ (OTLP)    │  │ (Redis-backed)│   │
                    │  └────────────┘  └───────────┘  └──────────────┘   │
                    └──────┬──────────────┬──────────────┬───────────────┘
                           │              │              │
                    ┌──────▼──────┐ ┌─────▼─────┐ ┌─────▼─────┐
                    │ PostgreSQL  │ │   Redis   │ │  Vercel   │
                    │  (primary   │ │ (rate     │ │ (serverless│
                    │   database) │ │  limit,   │ │  hosting)  │
                    │             │ │  cache)   │ │            │
                    └─────────────┘ └───────────┘ └────────────┘
```

## Data Model (ERD)

The following Mermaid diagram shows the core entities and their relationships.
Tenant scoping is via `company_id` (preferred FK) with `company_name` as
compatibility fallback.

```mermaid
erDiagram
    CompanyRegistry ||--o{ User : "owns"
    CompanyRegistry ||--o{ Project : "scopes"
    CompanyRegistry ||--o{ MaterialMaster : "scopes"
    CompanyRegistry ||--o{ MaterialRequisition : "scopes"
    CompanyRegistry ||--o{ PurchaseOrder : "scopes"
    CompanyRegistry ||--o{ Delivery : "scopes"
    CompanyRegistry ||--o{ WarehouseInventory : "scopes"
    CompanyRegistry ||--o{ PackingList : "scopes"
    CompanyRegistry ||--o{ GoodsReceipt : "scopes"
    CompanyRegistry ||--o{ OSDReport : "scopes"
    CompanyRegistry ||--o{ Tender : "scopes"
    CompanyRegistry ||--o{ ReportShare : "scopes"

    User ||--o{ MaterialRequisition : "creates"
    User ||--o{ PurchaseOrder : "issues"
    User ||--o{ Delivery : "manages"
    User ||--o{ QualityControl : "inspects"

    Project ||--o{ MaterialRequisition : "contains"
    MaterialMaster ||--o{ MaterialRequisition : "requested"
    MaterialMaster ||--o{ WarehouseInventory : "stocked"

    MaterialRequisition ||--o{ Tender : "sources"
    MaterialRequisition ||--o{ PurchaseOrderItem : "fulfilled"

    Tender ||--o{ Bid : "receives"
    Bid }o--|| User : "supplier"

    PurchaseOrder ||--o{ PurchaseOrderItem : "contains"
    PurchaseOrder ||--o{ Delivery : "ships"
    PurchaseOrder ||--o{ QualityControl : "inspected"
    PurchaseOrder ||--|{ WarehouseTransaction : "moves"

    Delivery ||--o{ PackingList : "manifests"
    PackingList ||--o{ PackingListLine : "items"
    PackingList ||--o{ GoodsReceipt : "received"
    GoodsReceipt ||--o{ GoodsReceiptLine : "lines"
    GoodsReceipt ||--o{ OSDReport : "discrepancies"
    OSDReport ||--o{ OSDReportLine : "variances"
    GoodsReceiptLine ||--o{ OSDReportLine : "reports"

    WarehouseInventory ||--o{ WarehouseTransaction : "ledger"
    GoodsReceiptLine ||--o{ WarehouseTransaction : "traces"
    GoodsReceiptLine ||--o{ QualityControl : "inspected"

    MaterialRequisition {
        string mr_no PK
        int company_id FK
        int material_id FK
        int project_id FK
        float quantity
        enum status "pending|approved|rejected"
        string quality_status "not_required|pending|passed|failed"
    }

    PurchaseOrder {
        string order_no PK
        int company_id FK
        int supplier_id FK
        int project_id FK
        float total_price
        enum status "pending|issued|delivered|cancelled"
        date issued_date
    }

    PackingList {
        string packing_list_no PK
        int company_id FK
        int order_id FK
        int delivery_id FK
        date packing_list_date
    }

    GoodsReceipt {
        string receipt_no PK
        int company_id FK
        int packing_list_id FK
        string warehouse_id
        enum status "posted"
        date receipt_date
    }

    WarehouseInventory {
        string warehouse_id PK
        int company_id FK
        int material_id FK
        float received_qty
        float available_qty
        float quarantine_qty
        enum workflow_status "warehouse|approved|rejected"
    }
```

## Material Lifecycle (Seven Stages)

```
Need → MR → Approval → Tender/RFQ → PO → Delivery → QC → Warehouse → Availability
  │      │      │          │         │      │        │      │
  │      │      │          │         │      │        │      └── available_qty
  │      │      │          │         │      │        └── release quarantine
  │      │      │          │         │      └── OS&D on variance
  │      │      │          │         └── Packing List → Goods Receipt
  │      │      │          └── Bid acceptance → PO issued
  │      │      └── pre-purchase QC gate (quality_status)
  │      └── tenant-scoped document numbering (MR-0001)
  └── MaterialMaster identity required
```

## API Surface

### Public (no auth)

| Method | Path | Description |
|---|---|---|
| GET | `/` | Landing page |
| GET | `/contact` | Contact form |
| GET | `/tender` | Public tender board |
| GET | `/material_marketplace` | Supplier catalog |
| GET | `/robots.txt` | Robots |
| GET | `/sitemap.xml` | Sitemap |
| GET | `/health/live` | Liveness probe |
| GET | `/health/ready` | Readiness probe (DB + Redis) |
| GET | `/metrics` | Prometheus metrics |
| GET | `/reports/shared/<token>` | Shared report (token-auth) |

### Authenticated

| Method | Path | Blueprint | Description |
|---|---|---|---|
| GET/POST | `/auth/*` | auth | Login, register, 2FA, recovery |
| GET | `/workspace/` | role_workspace | Role-aware workspace hub |
| GET/POST | `/material_requisitions/*` | material_requisition | MR CRUD + CSV + approve |
| GET/POST | `/purchase_order/*` | purchase_order | PO + tenders + bids |
| GET/POST | `/delivery/*` | delivery | Delivery tracking |
| GET/POST | `/warehouse/api/*` | warehouse | Inventory + transactions + receiving |
| GET/PATCH | `/quality_control/api/*` | quality_control | QC inspections + pre-purchase review |
| GET/POST | `/supplier/*` | supplier | Supplier marketplace + performance |
| GET | `/control-center` | control_center | Executive dashboard + `/api/overview` |
| GET | `/reports/*` | reports | Document reports + reconciliation |
| GET | `/material-reconciliation` | material_reconciliation | MR→PO→Delivery→Warehouse chain |
| GET | `/operations-copilot/*` | operations_copilot | Risk + RFQ + 3-way match |
| GET | `/material-intelligence` | intelligence | Traceability + Excel import |
| GET | `/admin/*` | admin | Platform admin (is_admin only) |

## Tenant Isolation Architecture

All business-data reads flow through three central helpers in `utils.py`:

```
┌─────────────────────────────────────────────────────────┐
│                   utils.py (central helpers)             │
│                                                          │
│  tenant_query(model, allow_admin=False)                 │
│    → returns company_filter(model.query, model, ...)    │
│                                                          │
│  company_filter(query, model, allow_admin=False)        │
│    → prefers model.company_id == current_user.company_id│
│    → falls back to model.company_name                   │
│    → fails closed (filter(False)) if no tenant identity │
│    → allow_admin=True bypasses for platform super-admin │
│                                                          │
│  require_same_tenant(record, allow_admin=False)         │
│    → aborts 404 if record.company_id != current_user    │
│    → call after fetching by primary key (IDOR defeat)   │
└─────────────────────────────────────────────────────────┘
```

**Key invariants:**
- Every `<int:id>` route fetches via `tenant_query(Model).filter_by(id=...)`, never bare `Model.query.get(id)`
- All exports (CSV/JSON) scope at the SQL level
- All imports stamp `company_id` from `current_user`
- `company_filter()` fails closed when no tenant identity is available
- `is_company_admin` never bypasses tenant scope (only `is_admin` does, via explicit `allow_admin=True`)
- Child line tables (`PackingListLine`, `GoodsReceiptLine`, `OSDReportLine`, `PurchaseOrderItem`) have `company_id NOT NULL` (migration `20261210_0025`)

## Deployment Topology

### Production (Vercel serverless)

```
Vercel → vercel_migrate.py → PostgreSQL (Vercel Postgres)
                           → Redis (Upstash)
                           → Flask app (serverless function)
```

### Self-hosted (Docker Compose)

```
Nginx (TLS) → Gunicorn (Flask) → PostgreSQL 16
                               → Redis 7
                               → Prometheus /metrics
                               → OpenTelemetry OTLP
```

## CI/CD Pipeline

```
Push/PR → quality job (Ruff, Mypy, Pytest+coverage, Bandit, pip-audit)
       → integration job (PostgreSQL migrations, TOTP replay, backup/restore)
       → docker job (Nginx config, image build, Trivy scan)
       → Vercel Preview deployment
```

## Observability

| Signal | Endpoint | Format |
|---|---|---|
| Liveness | `/health/live` | `{"check": "liveness"}` |
| Readiness | `/health/ready` | `{"status": "ready"}` + DB/Redis check |
| Metrics | `/metrics` | Prometheus text format |
| Request ID | `X-Request-ID` header | UUID4 (echoed on every response) |
| Structured logs | stdout JSON | `{timestamp, level, request_id, user_id, duration_ms, status_code, method, path}` |
| Distributed traces | OTLP exporter | OpenTelemetry Flask + SQLAlchemy instrumentation |
