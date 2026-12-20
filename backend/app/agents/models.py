from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.api.models import ChartKind, Filters
from app.guardrails.sql import Scalar

ShortText = Annotated[str, StringConstraints(max_length=220)]


class Intent(BaseModel):
    title: ShortText
    goal: ShortText
    metric_ids: list[str] = Field(default_factory=list, max_length=5)
    tables: list[str] = Field(default_factory=list, max_length=8)
    dimensions: list[str] = Field(default_factory=list, max_length=5)
    filters: Filters = Field(default_factory=Filters)
    compare: bool = False
    investigate: bool = False
    chart: ChartKind = "auto"
    clarification: ShortText | None = None
    unsupported: bool = False
    recipe: str | None = None
    period_shift: int = Field(default=0, ge=0, le=12)


class Task(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")
    title: ShortText
    objective: ShortText
    metric: str = ""
    dimension: str = ""


class AnalysisPlan(BaseModel):
    tasks: list[Task] = Field(min_length=1, max_length=5)


class Draft(BaseModel):
    sql: str = Field(min_length=1, max_length=16000)
    # A list of structured bindings maintains portable provider schemas.
    bindings: list["Binding"] = Field(default_factory=list, max_length=65)

    def params(self) -> dict[str, Scalar]:
        if len({binding.name for binding in self.bindings}) != len(self.bindings):
            raise ValueError("Each binding name must be unique.")
        return {binding.name: binding.value for binding in self.bindings}

    @classmethod
    def from_query(cls, sql: str, params: dict[str, Scalar]) -> "Draft":
        return cls(sql=sql, bindings=[Binding(name=name, value=value) for name, value in params.items()])


class Binding(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
    value: Scalar
