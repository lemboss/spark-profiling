from application.query_engine import QueryEngine, QueryResultProtocol


def test_query_engine_has_explicit_name() -> None:
    assert QueryEngine.__name__ == "QueryEngine", "query engine did not expose its role"


def test_query_result_protocol_has_explicit_name() -> None:
    assert (
        QueryResultProtocol.__name__ == "QueryResultProtocol"
    ), "query result protocol did not expose its role"
