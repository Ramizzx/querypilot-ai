# Agent design

```mermaid
flowchart TD
    Start((Start)) --> Intent["Intent analyzer"]
    Intent -->|"Ambiguous scope"| Clarify["Clarification interrupt"]
    Clarify --> Intent
    Intent --> Discovery["Approved schema discovery"]
    Discovery --> Plan["Analysis planner"]
    Plan --> Generate["Dialect-aware SQL generation"]
    Generate --> Validate["AST validation and estimated plan"]
    Validate -->|"Accepted and under threshold"| Execute["Restricted execution"]
    Validate -->|"Explicit approval needed"| Approval["Approval interrupt"]
    Approval --> Execute
    Validate -->|"Recoverable policy or plan error"| Repair["SQL repair"]
    Execute -->|"Sanitized failure"| Repair
    Repair -->|"At most three repairs"| Validate
    Execute --> Verify["Result verification"]
    Verify -->|"Further evidence requested"| Drivers["Root-cause investigation"]
    Drivers --> Generate
    Verify --> Chart["Plotly visualization"]
    Chart --> Report["Evidence-backed insight report"]
```

## State and routing

The typed state tracks the user request, scoped catalog, task index, query budget, draft, checked query, verified results, citations, and any interrupt. The checkpointer stores state per run. A follow-up loads only the preceding intent owned by the same browser session. Clarification and query approval resume their original checkpoint with LangGraph's `Command(resume=...)`.

Quick Answer allows up to two successful queries, Deep Analysis up to six, and SQL Assistant one. Each run permits three total repair attempts and at most fourteen model calls. SQL Assistant can stop at a validated preview or execute on explicit request. Model choice is restricted to the administrator's configuration, and structured outputs use Pydantic schemas.

## Verification and grounding

The graph checks row availability, output aliases, repeated rows, unexpected missing values, bounded rates, and metric metadata. For the monthly revenue demo, it compares independently queried totals with the time series. For regional investigations it reconciles category, segment, and product deltas to the regional total. For generated joins without a known template it flags the need for a grain review. A result equivalent to a benchmark oracle requires independent tests.

Reports reference specific source cells. The presentation stage formats those cells directly. It uses the configured metric definitions, approved dimensions and known period boundaries and can show partial supporting evidence with a limitation. Causal claims need evidence beyond the observational attribution used here.

The seeded driver queries allocate absolute change with signed contribution shares. An offsetting driver may show a negative share. The dollar contribution and direction remain the primary evidence.

References. [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) · [LangChain structured output](https://docs.langchain.com/oss/python/langchain/structured-output) · [LangSmith input and output masking](https://docs.langchain.com/langsmith/mask-inputs-outputs)
