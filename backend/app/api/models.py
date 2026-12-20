from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.database.adapter import Plan, Result
from app.guardrails.sql import Scalar

Mode = Literal["quick", "deep", "sql"]
Source = Literal["demo", "live"]
ChartKind = Literal["auto", "line", "bar", "stacked", "pie", "scatter", "heatmap", "table"]
Status = Literal["running", "clarification", "approval", "completed", "failed", "cancelled"]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Region = Literal["North", "South", "Europe", "Asia Pacific", "West"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Filters(Input):
    start: date | None = None
    end: date | None = None
    region: Region | None = None
    returning_only: bool = False

    @model_validator(mode="after")
    def check_window(self) -> "Filters":
        if bool(self.start) != bool(self.end):
            raise ValueError("Supply both start and end dates.")
        if self.start and self.end and (self.end <= self.start or (self.end - self.start).days > 1830):
            raise ValueError("Date ranges must be positive and at most five years.")
        return self


class AnalysisInput(Input):
    question: str = Field(min_length=3, max_length=1500)
    mode: Mode = "quick"
    source: Source = "demo"
    model: str | None = Field(default=None, max_length=48)
    previous_id: Identifier | None = None
    execute_sql: bool = False
    chart: ChartKind = "auto"
    filters: Filters = Field(default_factory=Filters)


class ResumeInput(Input):
    clarification: str | None = Field(default=None, min_length=2, max_length=750)
    approve: bool | None = None

    @model_validator(mode="after")
    def check_choice(self) -> "ResumeInput":
        if (self.clarification is None) == (self.approve is None):
            raise ValueError("Provide either a clarification or an approval decision.")
        return self


class SqlInput(Input):
    sql: str = Field(min_length=1, max_length=16000)
    params: dict[str, Scalar] = Field(default_factory=dict, max_length=65)


class SqlExecution(SqlInput):
    approval_id: Identifier | None = None


class Validation(BaseModel):
    accepted: bool
    message: str
    sql: str | None = None
    formatted: str | None = None
    params: dict[str, Scalar] = Field(default_factory=dict)
    tables: list[str] = Field(default_factory=list)
    plan: Plan | None = None
    requires_approval: bool = False
    approval_id: str | None = None
    explanation: str | None = None


class SqlOutput(BaseModel):
    validation: Validation
    result: Result


class Event(BaseModel):
    step: str
    label: str
    status: Literal["running", "done", "waiting", "error"]
    detail: str | None = None
    duration_ms: float | None = None
    timestamp: str


class Evidence(BaseModel):
    task: str
    title: str
    sql: str
    tables: list[str]
    metrics: list[str]
    filters: dict[str, Scalar]
    plan: Plan | None = None
    result: Result | None = None


class Reference(BaseModel):
    query_id: str
    row: int
    column: str
    value: Scalar


class Finding(BaseModel):
    text: str
    references: list[Reference]


class KPI(BaseModel):
    label: str
    value: Scalar
    format: Literal["number", "currency", "percent"]
    delta: float | None = None
    reference: Reference


class Check(BaseModel):
    name: str
    status: Literal["pass", "warning"]
    detail: str


class Chart(BaseModel):
    kind: ChartKind
    title: str
    query_id: str
    data: list[dict[str, Any]]
    layout: dict[str, Any]


class Usage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_usd: float | None = None


class Report(BaseModel):
    title: str
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    kpis: list[KPI] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)
    chart: Chart | None = None
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)


class AnalysisView(BaseModel):
    id: str
    question: str
    mode: Mode
    source: Source
    status: Status
    created_at: str
    duration_ms: float | None = None
    events: list[Event] = Field(default_factory=list)
    pending: dict[str, Any] | None = None
    error: str | None = None
    report: Report | None = None


class PinInput(Input):
    analysis_id: Identifier
    query_id: Identifier
    label: str = Field(min_length=1, max_length=80)


class Pin(BaseModel):
    id: str
    label: str
    analysis_id: str
    query_id: str
    question: str
    filter_question: str | None = None
    source: Source
    mode: Mode
    created_at: str
    evidence: Evidence
    chart: Chart | None = None
    kpis: list[KPI] = Field(default_factory=list)


class Health(BaseModel):
    status: Literal["ready", "degraded"]
    dataset: str
    reference_date: date
    fiscal_start_month: int
    dialect: str
    demo_available: bool
    sql_enabled: bool
    live_requires_token: bool
    models: list[dict[str, str]]
