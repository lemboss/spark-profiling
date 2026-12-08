from sqlglot import parse_one

from domain.ast import AST, SparkAST


def test_spark_ast_serializes_expression_in_spark_dialect():
    ast: AST = SparkAST(parse_one("SELECT APPROX_COUNT_DISTINCT(value)", read="spark"))

    assert (
        ast.sql() == "SELECT\n  APPROX_COUNT_DISTINCT(value)"
    ), "AST did not serialize Spark SQL"


def test_spark_ast_copies_external_expression():
    expression = parse_one("SELECT value", read="spark")
    ast = SparkAST(expression)
    expression.set("limit", parse_one("SELECT 1 LIMIT 2", read="spark").args["limit"])

    assert "LIMIT" not in ast.sql(), "AST changed after source expression mutation"
