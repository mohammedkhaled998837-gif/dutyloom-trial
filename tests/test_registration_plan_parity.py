"""A register entry can be read before it is written.

A trader, a heading, a licence, a bond and a shipment are all rows the rest of the desk stands on,
so each plan runs the write inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


class TestThePlans:
    def test_the_five_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        for group, name in (
            ("trader", "add"),
            ("tariff", "add"),
            ("licence", "add"),
            ("bond", "add"),
            ("shipment", "add"),
        ):
            assert any(param.name == "dry_run" for param in cli.commands[group].commands[name].params), (
                f"{group} {name}"
            )

    def test_a_planned_trader_leaves_the_book(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("trader", "add", "--code", "NEWCO", "--name", "New Co", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        codes = [row["code"] for row in cli("trader", "list").payload["rows"]]
        assert "NEWCO" not in codes

    def test_a_planned_heading_leaves_the_schedule(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli(
            "tariff",
            "add",
            "--code",
            "9999.99",
            "--description",
            "test goods",
            "--unit",
            "kg",
            "--basis",
            "ad_valorem",
            "--ad-valorem",
            "5%",
            "--dry-run",
        )
        assert planned.code == 0
        codes = [row["code"] for row in cli("tariff", "list").payload["rows"]]
        assert "9999.99" not in codes

    def test_the_write_adds_the_heading(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert (
            cli(
                "tariff",
                "add",
                "--code",
                "9999.99",
                "--description",
                "test goods",
                "--unit",
                "kg",
                "--basis",
                "ad_valorem",
                "--ad-valorem",
                "5%",
            ).code
            == 0
        )
        codes = [row["code"] for row in cli("tariff", "list").payload["rows"]]
        assert "9999.99" in codes

    def test_a_planned_licence_leaves_none(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli(
            "licence",
            "add",
            "--trader",
            "ACME",
            "--heading",
            "8471.30",
            "--authority",
            "MoT",
            "--reference",
            "LIC-NEW",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
            "--dry-run",
        )
        assert planned.code == 0
        references = [row["reference"] for row in cli("licence", "list").payload["rows"]]
        assert "LIC-NEW" not in references

    def test_the_plan_refuses_a_duplicate_trader_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        args = ("trader", "add", "--code", "ACME", "--name", "Acme again")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
