import xml.etree.ElementTree as ET
from pathlib import Path


def test_hdfs_site_uses_local_datanode_hostname():
    root = ET.parse(Path(__file__).parents[2] / "docker/hadoop/hdfs-site.xml").getroot()
    properties = {
        prop.findtext("name"): prop.findtext("value")
        for prop in root.findall("property")
    }

    assert {
        key: properties[key]
        for key in (
            "dfs.datanode.hostname",
            "dfs.client.use.datanode.hostname",
            "dfs.datanode.use.datanode.hostname",
        )
    } == {
        "dfs.datanode.hostname": "localhost",
        "dfs.client.use.datanode.hostname": "true",
        "dfs.datanode.use.datanode.hostname": "true",
    }, "DataNode hostname is not localhost or hostname use is disabled"
