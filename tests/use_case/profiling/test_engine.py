from use_case.profiling.engine import EngineProtocol


def test_engine_protocol_has_explicit_name() -> None:
    assert (
        EngineProtocol.__name__ == "EngineProtocol"
    ), "engine protocol did not expose its role"
