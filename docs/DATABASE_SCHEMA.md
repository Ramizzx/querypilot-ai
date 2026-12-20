# Database schema

**Meridian Supply** is a fictional global e-commerce company. The snapshot uses dataset `meridian-retail-v1`, Python random seed `3162026`, and orders from January 2022 through December 2025. The reporting reference is **January 1, 2026**, exclusive, with a January fiscal-year start. All monetary values are in USD.

| Relation | Grain | Seed rows |
| --- | --- | ---: |
| regions | Sales region | 5 |
| categories | Product category | 6 |
| customers | Customer | 10,000 |
| products | Product | 30 |
| marketing_campaigns | Campaign and calendar month | 192 |
| orders | Checkout | 66,000 |
| order_items | Order line | 120,742 |
| payments | Payment record per checkout | 66,000 |
| returns | Returned order line | 6,276 |
| web_sessions | Visit | 320,843 |
| inventory | Product, region, and month | 7,200 |
| sales_facts | Completed order line | View |

```mermaid
erDiagram
    regions ||--o{ customers : contains
    regions ||--o{ orders : ships
    categories ||--o{ products : groups
    customers ||--o{ orders : places
    marketing_campaigns o|--o{ orders : attributes
    orders ||--|{ order_items : includes
    products ||--o{ order_items : ordered_as
    orders ||--|| payments : settles
    order_items ||--o| returns : may_return
    customers o|--o{ web_sessions : visits
    orders o|--o| web_sessions : converts
    regions ||--o{ web_sessions : receives
    marketing_campaigns o|--o{ web_sessions : attributes
    products ||--o{ inventory : stocks
    regions ||--o{ inventory : tracks
```

The catalog uses one order-line grain for revenue, one order grain for average order value, one session grain for conversion, and one customer grain for retention. Compare complete periods unless the question explicitly specifies date bounds. Snapshot refunds are allocated to the original order date. For late December orders, fewer days of return history are observable.

## Reproducible scenarios

The expected directions follow the fixed seed and are tested against explicit reference queries in [cases.json](../evaluations/cases.json). The corresponding rows are in [expected.json](../evaluations/expected.json).

- South revenue falls in the last complete quarter, with product and category contributions that reconcile to the total.
- Electronics and Apparel have reduced late-year product weights. Month and category comparisons expose the effect after discounts and returns.
- Social acquisition has higher simulated churn. Cohort calculations compare distinct customers who bought in both windows.
- The Creator Reach campaign has greater spending and weaker order attribution late in the snapshot.
- Several South region products are under their reorder point from September 2025.
- Weekend volume and average daily revenue increase relative to weekdays. Holiday seasonality increases order frequency in November and December.
- Traffic increases late in 2025 without a similar checkout increase. More anonymous, unconverted visits lower conversion.

The bootstrap applies migrations and seeds once per dataset version. It copies deterministic rows within one transaction and records successful completion in `qp_admin.datasets`.
