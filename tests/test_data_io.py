"""CSV import and export, backups and restores, through the CLI."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult

SCHEDULE = """
code,description,unit,basis,ad_valorem_rate,specific_rate,de_minimis
8471.30,Portable computers,pcs,ad_valorem,8%,,
2202.10,Sweetened waters,l,specific,,0.35,
8517.62,Routers,pcs,compound_max,5%,1.00,100
"""


class TestTariffImport:
    def test_imports_a_schedule(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file("schedule.csv", SCHEDULE)
        result = cli("data", "import-tariff", str(path))
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["created"] == 3
        assert len(cli("tariff", "list").rows()) == 3

    def test_import_skips_an_existing_code_and_exits_partial(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file("schedule.csv", SCHEDULE)
        cli("data", "import-tariff", str(path))
        again = cli("data", "import-tariff", str(path))
        assert again.code == 1
        assert again.payload is not None
        assert again.payload["created"] == 0
        assert len(again.payload["skipped"]) == 3

    def test_refuses_a_missing_column(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file("bad.csv", "code,description\n8471.30,Laptops")
        assert cli("data", "import-tariff", str(path)).code == 2

    def test_refuses_an_unknown_column(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file(
            "bad.csv",
            "code,description,unit,basis,mystery\n8471.30,Laptops,pcs,ad_valorem,8%",
        )
        assert cli("data", "import-tariff", str(path)).code == 2

    def test_refuses_a_restricted_row_without_an_authority(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file(
            "bad.csv",
            "code,description,unit,basis,ad_valorem_rate,restricted\n2202.10,Water,l,ad_valorem,5%,true",
        )
        assert cli("data", "import-tariff", str(path)).code == 2

    def test_refuses_an_ad_valorem_row_without_a_rate(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file("bad.csv", "code,description,unit,basis\n8471.30,Laptops,pcs,ad_valorem")
        assert cli("data", "import-tariff", str(path)).code == 2

    def test_a_failed_import_leaves_nothing_behind(
        self, cli: Callable[..., CliResult], csv_file: Callable[[str, str], Path]
    ) -> None:
        path = csv_file(
            "mixed.csv",
            "code,description,unit,basis,ad_valorem_rate\n"
            "1111.11,Good,pcs,ad_valorem,5%\n"
            "2222.22,Bad,pcs,ad_valorem,not-a-rate",
        )
        assert cli("data", "import-tariff", str(path)).code == 2
        assert cli("tariff", "list").rows() == []


class TestExports:
    def test_export_declarations(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "declarations.csv"
        result = cli("data", "export-declarations", str(path))
        assert result.code == 0
        body = path.read_text(encoding="utf-8")
        assert "DECL-1" in body
        assert "1,1141.83" not in body

    def test_export_lines_keeps_the_rule(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "lines.csv"
        cli("data", "export-lines", str(path))
        body = path.read_text(encoding="utf-8")
        assert "ad_valorem" in body
        assert "specific" in body
        assert "802.33" in body

    def test_export_payments(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100",
            "--method",
            "cash",
            "--received-at",
            "2026-03-05T10:00:00Z",
        )
        path = tmp_path / "payments.csv"
        result = cli("data", "export-payments", str(path))
        assert result.code == 0
        assert "ACME" in path.read_text(encoding="utf-8")


class TestBackup:
    def test_backup_and_verify(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "backup.sqlite"
        created = cli("data", "backup", str(path))
        assert created.code == 0
        assert path.exists()
        assert (tmp_path / "backup.sqlite.sha256.json").exists()
        verified = cli("data", "verify", str(path))
        assert verified.code == 0
        assert verified.first()["sha256"] == created.first()["sha256"]

    def test_verify_refuses_a_tampered_backup(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "backup.sqlite"
        cli("data", "backup", str(path))
        with path.open("ab") as handle:
            handle.write(b"tampered")
        assert cli("data", "verify", str(path)).code == 2

    def test_verify_refuses_a_backup_without_a_checksum(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "backup.sqlite"
        cli("data", "backup", str(path))
        (tmp_path / "backup.sqlite.sha256.json").unlink()
        assert cli("data", "verify", str(path)).code == 2

    def test_restore_needs_confirmation(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "backup.sqlite"
        cli("data", "backup", str(path))
        assert cli("data", "restore", str(path)).code == 2

    def test_restore_brings_back_old_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "backup.sqlite"
        cli("data", "backup", str(path))
        cli("trader", "add", "--code", "LATER", "--name", "Later Trading")
        assert len(cli("trader", "list").rows()) == 2
        restored = cli("data", "restore", str(path), "--yes")
        assert restored.code == 0
        assert len(cli("trader", "list").rows()) == 1

    def test_integrity_check_is_clean(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = cli("data", "integrity")
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["problems"] == 0


class TestAuditTrail:
    def test_every_write_is_recorded(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        rows = cli("audit", "list", "--limit", "200").rows()
        entities = {row["entity"] for row in rows}
        assert {"trader", "heading", "shipment", "declaration", "assessment"} <= entities
        assert all(row["actor"] == "tester" for row in rows)

    def test_audit_can_be_filtered_by_entity(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        rows = cli("audit", "list", "--entity", "payment").rows()
        assert rows == []


class TestLinesImport:
    LINES = """
heading,description,quantity,unit_price,origin,licence
8471.30,Laptops,2,900,DE,
2202.10,Cans,10,0.8,DE,LIC-9
"""

    def _draft(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("declaration", "create", "--number", "D-1", "--shipment", "SHP-1", "--currency", "EUR")

    def test_imports_every_line(
        self,
        cli: Callable[..., CliResult],
        seeded: dict[str, str],
        csv_file: Callable[[str, str], Path],
    ) -> None:
        self._draft(cli, seeded)
        path = csv_file("lines.csv", self.LINES)
        result = cli("data", "import-lines", "--declaration", "D-1", str(path))
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["imported"] == 2
        assert [row["line_no"] for row in result.rows()] == [1, 2]

    def test_a_bad_row_leaves_the_declaration_untouched(
        self,
        cli: Callable[..., CliResult],
        seeded: dict[str, str],
        csv_file: Callable[[str, str], Path],
    ) -> None:
        self._draft(cli, seeded)
        path = csv_file(
            "lines.csv",
            "heading,description,quantity,unit_price,origin\n"
            "8471.30,Laptops,1,100,DE\n"
            "0000.00,Unknown,1,100,DE",
        )
        assert cli("data", "import-lines", "--declaration", "D-1", str(path)).code == 2
        assert cli("declaration", "show", "--declaration", "D-1").first()["lines"] == []

    def test_an_unknown_program_is_refused(
        self,
        cli: Callable[..., CliResult],
        seeded: dict[str, str],
        csv_file: Callable[[str, str], Path],
    ) -> None:
        self._draft(cli, seeded)
        path = csv_file(
            "lines.csv",
            "heading,description,quantity,unit_price,origin,program\n8471.30,Laptops,1,100,DE,NOPE",
        )
        assert cli("data", "import-lines", "--declaration", "D-1", str(path)).code == 2

    def test_import_then_lodge_works(
        self,
        cli: Callable[..., CliResult],
        seeded: dict[str, str],
        csv_file: Callable[[str, str], Path],
    ) -> None:
        self._draft(cli, seeded)
        path = csv_file("lines.csv", self.LINES)
        cli("data", "import-lines", "--declaration", "D-1", str(path))
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 0
