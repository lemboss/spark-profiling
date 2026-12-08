from pathlib import Path


def test_namenode_healthcheck_does_not_wait_for_safe_mode_to_end():
    compose = (Path(__file__).parents[2] / "compose.yaml").read_text()
    namenode = compose.split("  namenode:", 1)[1].split("  datanode:", 1)[0]

    assert (
        "hdfs dfsadmin -report >/dev/null" in namenode
        and "Safe mode is OFF" not in namenode
    ), "NameNode healthcheck still waits for Safe mode to end"
