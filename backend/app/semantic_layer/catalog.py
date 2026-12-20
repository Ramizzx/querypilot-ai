from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

CATALOG_FILE = Path(__file__).with_name("catalog.yml")


class Table(BaseModel):
    description: str
    key: str
    columns: dict[str, str]
    kind: Literal["table", "view"] = "table"


class Relationship(BaseModel):
    source: str
    target: str
    cardinality: Literal["many-to-one", "one-to-one"] = "many-to-one"
    physical: bool = True


class Metric(BaseModel):
    name: str
    description: str
    calculation: str
    grain: str
    date_field: str
    tables: list[str]
    dimensions: list[str]
    synonyms: list[str]
    rules: list[str] = Field(default_factory=list)


class Catalog(BaseModel):
    schema_name: str = Field(alias="schema")
    dataset: str
    tables: dict[str, Table]
    relationships: list[Relationship]
    metrics: dict[str, Metric]

    def subset(self, names: list[str], metrics: list[str]) -> dict:
        approved = set(names)
        return {
            "schema": self.schema_name,
            "tables": {name: self.tables[name].model_dump() for name in names if name in self.tables},
            "metrics": {name: self.metrics[name].model_dump() for name in metrics if name in self.metrics},
            "relationships": [
                relation.model_dump() for relation in self.relationships
                if {relation.source.split(".")[0], relation.target.split(".")[0]} <= approved
            ],
        }


CATALOG = Catalog.model_validate(yaml.safe_load(CATALOG_FILE.read_text(encoding="utf-8")))
