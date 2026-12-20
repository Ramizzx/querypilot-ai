"""Fail-closed SQL policy. The configured database role is an independent boundary."""

import re
from dataclasses import dataclass

from sqlglot import ErrorLevel, exp, parse
from sqlglot.errors import SqlglotError
from sqlglot.generators.postgres import PostgresGenerator
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope

from app.semantic_layer.catalog import CATALOG, Catalog

Scalar = str | int | float | bool | None
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
PARAM_NUMBER = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
APPROVED_NODES = frozenset("""
    Select Union Intersect Except With CTE Subquery Table TableAlias Identifier
    Column Star Alias From Join Where Group Having Order Ordered Distinct
    Limit Offset Literal Null Boolean Placeholder Tuple Paren Between In Is
    And Or Not EQ NEQ NullSafeEQ GT GTE LT LTE Like ILike Escape Exists
    Add Sub Mul Div IntDiv Mod Neg DPipe Case If Cast TryCast DataType
    DataTypeParam Window WindowSpec Filter Var Interval Extract
""".split())
FUNCTIONS = frozenset("""
    ABS AVG CEIL CEILING COALESCE CONCAT CONCAT_WS COUNT CUME_DIST DATE DATE_ADD DATE_DIFF
    DATE_FROM_PARTS DATE_PART DATE_SUB DATE_TRUNC DAY DAY_OF_WEEK DENSE_RANK EXP EXTRACT
    FIRST_VALUE FLOOR GREATEST IF LAG LAST_DAY LAST_VALUE LEAD LEAST LEFT LENGTH
    LOG LOWER LTRIM MAX MEDIAN MIN MONTH NULLIF NTILE PERCENT_RANK POWER RANK REPLACE
    RIGHT ROUND ROW_NUMBER RTRIM SIGN SQRT STDDEV STDDEV_POP SUBSTRING SUM TIMESTAMP_TRUNC
    TIME_TO_STR TO_CHAR TRIM UPPER VARIANCE WEEK YEAR
""".split())
TYPES = frozenset("""
    BOOLEAN BIGINT DATE DATETIME DECIMAL DOUBLE FLOAT INT SMALLINT TEXT TIME TIMESTAMP
    TIMESTAMPTZ VARCHAR CHAR
""".split())
DATE_PARTS = frozenset("""
    YEAR QUARTER MONTH WEEK DAY DOW ISODOW DOY HOUR MINUTE SECOND EPOCH
    DAYOFWEEK DAYOFYEAR MICROSECOND MILLISECOND
""".split())


class PolicyError(ValueError):
    pass


class NamedPostgresGenerator(PostgresGenerator):
    def placeholder_sql(self, expression: exp.Placeholder) -> str:
        return f":{expression.name}"


@dataclass(frozen=True)
class ValidatedQuery:
    sql: str
    params: dict[str, Scalar]
    tables: tuple[str, ...]
    joins: int
    ctes: int
    node_count: int

    @property
    def complex(self) -> bool:
        return self.joins >= 6 or self.ctes >= 5 or self.node_count >= 600


class SQLPolicy:
    def __init__(self, dialect: str, catalog: Catalog = CATALOG):
        self.dialect = dialect
        self.catalog = catalog

    def validate(self, source: str, params: dict[str, Scalar] | None = None) -> ValidatedQuery:
        if not source.strip() or len(source) > 16000:
            raise PolicyError("Provide a single SELECT query of at most 16,000 characters.")
        params = dict(params or {})
        if len(params) > 65 or any(not PARAM_NUMBER.fullmatch(name) for name in params):
            raise PolicyError("Use at most 65 named parameters with simple identifiers.")
        if any(isinstance(value, str) and (len(value) > 500 or "\x00" in value) for value in params.values()):
            raise PolicyError("Binding values must be text of at most 500 characters without NUL bytes.")

        try:
            statements = parse(source, read=self.dialect)
            if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.SetOperation)):
                raise PolicyError("Only one read-only SELECT statement is permitted.")
            tree = statements[0]
            nodes = list(tree.walk())
            joins = [node for node in nodes if isinstance(node, exp.Join)]
            ctes = [node for node in nodes if isinstance(node, exp.CTE)]
            if len(nodes) > 1200 or len(joins) > 9 or len(ctes) > 8:
                raise PolicyError("Query exceeds the hard complexity limit.")
            for node in nodes:
                self._check_node(node)

            table_names = self._resolve_tables(tree)
            placeholders = {node.name for node in tree.find_all(exp.Placeholder)}
            if placeholders != set(params) or "" in placeholders:
                raise PolicyError("Supply exactly one binding for each named SQL parameter.")

            mapping: dict[str, object] = {
                self.catalog.schema_name: {
                    name: self.catalog.tables[name].columns for name in sorted(table_names)
                }
            }
            qualify(
                tree.copy(), dialect=self.dialect, schema=mapping,
                qualify_columns=True, validate_qualify_columns=True, identify=False, quote_identifiers=False,
                expand_stars=False,
            )

            # SQLAlchemy text statements use colon-prefixed named parameters.
            for position, node in enumerate(nodes):
                if isinstance(node, exp.Literal) and node.is_string and not isinstance(node.parent, exp.Interval):
                    name = f"qp_literal_{position}"
                    while name in params:
                        name = "x" + name
                    if len(node.this) > 500 or "\x00" in node.this:
                        raise PolicyError("Text literals must be at most 500 characters without NUL bytes.")
                    params[name] = node.this
                    node.replace(exp.Placeholder(this=name))
            if len(params) > 65:
                raise PolicyError("Query has too many bound values.")
            if self.dialect == "postgres":
                sql = NamedPostgresGenerator(dialect="postgres", comments=False, unsupported_level=ErrorLevel.RAISE).generate(tree)
            else:
                sql = tree.sql(dialect=self.dialect, comments=False, unsupported_level=ErrorLevel.RAISE)
            return ValidatedQuery(sql, params, tuple(sorted(table_names)), len(joins), len(ctes), len(nodes))
        except PolicyError:
            raise
        except (SqlglotError, RecursionError, ValueError, TypeError) as error:
            raise PolicyError("SQL could not be parsed or an approved column could not be resolved.") from error

    def _resolve_tables(self, tree: exp.Expression) -> set[str]:
        names = set()
        resolved: set[int] = set()
        for scope in traverse_scope(tree):
            if isinstance(scope.expression, exp.Select) and len(scope.expression.expressions) > 50:
                raise PolicyError("A query block may project at most 50 named expressions.")
            for (_, source) in scope.selected_sources.values():
                if not isinstance(source, exp.Table):
                    continue
                table = source.name.lower()
                if (source.catalog or source.db.lower() not in ("", self.catalog.schema_name)
                        or table not in self.catalog.tables):
                    raise PolicyError("Query references a table outside the approved catalog.")
                source.set("db", exp.to_identifier(self.catalog.schema_name))
                names.add(table)
                resolved.add(id(source))
        for reference in tree.find_all(exp.Table):
            if id(reference) not in resolved and (reference.db or reference.catalog):
                raise PolicyError("Unexpected qualified reference inside a derived query.")
        if not names:
            raise PolicyError("Query must read from at least one approved table or view.")
        return names

    def _check_node(self, node: exp.Expr) -> None:
        if type(node).__name__ in APPROVED_NODES:
            pass
        elif isinstance(node, exp.Func):
            name = node.name if isinstance(node, exp.Anonymous) else node.sql_name()
            if name.upper() not in FUNCTIONS:
                raise PolicyError("Query uses a function outside the approved analytics set.")
        else:
            raise PolicyError("Query contains a SQL construct outside the read-only policy.")

        if isinstance(node, exp.Identifier):
            if not IDENTIFIER.fullmatch(node.name) or (node.quoted and node.name != node.name.lower()):
                raise PolicyError("Use simple SQL identifiers and unquoted aliases.")
        if isinstance(node, exp.Table):
            if not isinstance(node.this, exp.Identifier) or set(node.args) - {"this", "db", "catalog", "alias"}:
                raise PolicyError("Only approved tables and ordinary aliases are supported.")
        if isinstance(node, exp.Column) and (node.db or node.catalog):
            raise PolicyError("Qualify columns with a table alias.")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise PolicyError("Recursive queries exceed the interactive policy.")
        if isinstance(node, exp.Join) and (
            node.args.get("on") is None or node.args.get("method") or node.args.get("using")
        ):
            raise PolicyError("Joins require an explicit ON condition.")
        if isinstance(node, exp.Star) and not isinstance(node.parent, exp.Count):
            raise PolicyError("Select approved columns explicitly. COUNT(*) is permitted.")
        if isinstance(node, exp.Star) and any(node.args.values()):
            raise PolicyError("Qualified or modified stars are outside the policy.")
        if isinstance(node, exp.DataType) and node.this.value.upper() not in TYPES:
            raise PolicyError("Use a standard numeric, text or date type.")
        if isinstance(node, exp.Var) and node.name.upper() not in DATE_PARTS:
            raise PolicyError("Unsupported date or interval unit.")
        if isinstance(node, exp.Interval):
            value = node.this
            if not isinstance(value, exp.Literal) or not re.fullmatch(r"[+-]?[0-9]{1,5}", value.this):
                raise PolicyError("Intervals must have a small numeric magnitude and an approved unit.")
        if isinstance(node, (exp.Limit, exp.Offset)):
            value = node.expression
            if not isinstance(value, exp.Literal) or not value.is_int or not 0 <= int(value.this) <= 10000:
                raise PolicyError("LIMIT and OFFSET require an integer between 0 and 10,000.")
