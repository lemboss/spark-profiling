from pathlib import Path


def dependencies(folder: Path, prefixes: tuple[str, ...]) -> tuple[str, ...]:
    result = []
    for file in folder.rglob("*.py"):
        for line in file.read_text(encoding="utf-8").splitlines():
            source = line.strip()
            if any(
                source.startswith((f"from {prefix}", f"import {prefix}"))
                for prefix in prefixes
            ):
                result.append(f"{file.relative_to(folder.parent)}: {source}")
    return tuple(result)


def test_domain_does_not_depend_on_outer_layers() -> None:
    result = dependencies(
        Path(__file__).parent.parent / "src" / "domain",
        ("use_case", "infrastructure"),
    )

    assert result == (), f"domain depended on outer layers: {result}"


def test_use_case_does_not_depend_on_infrastructure() -> None:
    result = dependencies(
        Path(__file__).parent.parent / "src" / "use_case", ("infrastructure",)
    )

    assert result == (), f"use_case depended on infrastructure: {result}"
