"""Factories for the tests: one entity, ready to use, with the defaults a case needs.

Every test used to spell out the trader, the shipment, the declaration, its lines and the money
before it could assert anything, which is most of the time a test spends running. A factory takes
the seeded world the fixtures already build and adds the one thing the case is about, so a test
reads as the case and nothing else.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from dutyloom.clock import Clock, SystemClock

if TYPE_CHECKING:  # the fixture module imports the factories, so the type comes the other way
    from tests.conftest import CliResult

__all__ = ["Factories"]


class Factories:
    """Builds the entities a command needs, one call each."""

    def __init__(self, cli: Callable[..., CliResult], clock: Clock | None = None) -> None:
        self.cli = cli
        self.clock = clock or SystemClock()
        self._count = 0

    def now(self) -> datetime:
        """The instant a factory should stamp, from the same clock the command reads."""
        return self.clock.now()

    # -- helpers ---------------------------------------------------------
    def _next(self, prefix: str) -> str:
        self._count += 1
        return f"{prefix}{self._count}"

    def _ok(self, result: CliResult, what: str) -> CliResult:
        assert result.code in (0, 1), f"{what}: {result.text}"
        return result

    def _payload(self, result: CliResult) -> dict[str, Any]:
        assert result.payload is not None, result.text
        return result.payload

    # -- traders ---------------------------------------------------------
    def trader(self, code: str | None = None, *, name: str | None = None) -> str:
        """A trader, ready to declare against."""
        code = code or self._next("TRD-X")
        self._ok(
            self.cli("trader", "add", "--code", code, "--name", name or f"{code} Imports Ltd"),
            "trader add",
        )
        return code

    # -- shipments -------------------------------------------------------
    def shipment(
        self,
        reference: str | None = None,
        *,
        trader: str = "ACME",
        mode: str = "sea",
        port: str = "ALEX",
        arrival: str = "2026-03-01T09:00:00Z",
    ) -> str:
        """A consignment for a trader."""
        reference = reference or self._next("SHP-X")
        self._ok(
            self.cli(
                "shipment",
                "add",
                "--reference",
                reference,
                "--trader",
                trader,
                "--mode",
                mode,
                "--port",
                port,
                "--arrival",
                arrival,
            ),
            "shipment add",
        )
        return reference

    # -- declarations ----------------------------------------------------
    def declaration(
        self,
        number: str | None = None,
        *,
        shipment: str = "SHP-1",
        currency: str = "EUR",
        freight: str = "0",
        insurance: str = "0",
        other_costs: str = "0",
        notes: str | None = None,
    ) -> str:
        """A draft declaration on a shipment."""
        number = number or self._next("DECL-X")
        args = [
            "declaration",
            "create",
            "--number",
            number,
            "--shipment",
            shipment,
            "--currency",
            currency,
            "--freight",
            freight,
            "--insurance",
            insurance,
        ]
        if other_costs != "0":
            args += ["--other-costs", other_costs]
        if notes is not None:
            args += ["--notes", notes]
        self._ok(self.cli(*args), "declaration create")
        return number

    def line(
        self,
        declaration: str,
        *,
        heading: str = "8471.30",
        description: str = "Goods",
        quantity: str = "1",
        unit_price: str = "100",
        origin: str = "DE",
        licence: str | None = None,
        program: str | None = None,
        certificate: str | None = None,
    ) -> dict[str, Any]:
        """A line on a draft declaration, returned as the command reported it."""
        args = [
            "declaration",
            "add-line",
            "--declaration",
            declaration,
            "--heading",
            heading,
            "--description",
            description,
            "--quantity",
            quantity,
            "--unit-price",
            unit_price,
            "--origin",
            origin,
        ]
        if licence is not None:
            args += ["--licence", licence]
        if program is not None:
            args += ["--program", program]
        if certificate is not None:
            args += ["--certificate", certificate]
        return self._payload(self._ok(self.cli(*args), "declaration add-line"))

    def lodged(
        self,
        number: str | None = None,
        *,
        shipment: str = "SHP-1",
        currency: str = "EUR",
        freight: str = "0",
        insurance: str = "0",
        heading: str = "8471.30",
        quantity: str = "1",
        unit_price: str = "100",
        assess: bool = True,
    ) -> str:
        """A declaration with one line, lodged, and assessed unless asked otherwise."""
        number = self.declaration(
            number, shipment=shipment, currency=currency, freight=freight, insurance=insurance
        )
        self.line(number, heading=heading, quantity=quantity, unit_price=unit_price)
        self._ok(self.cli("declaration", "lodge", "--declaration", number), "declaration lodge")
        if assess:
            self._ok(self.cli("declaration", "assess", "--declaration", number), "declaration assess")
        return number

    def paid(
        self,
        number: str | None = None,
        *,
        shipment: str = "SHP-1",
        currency: str = "EUR",
        heading: str = "8471.30",
        quantity: str = "1",
        unit_price: str = "100",
    ) -> str:
        """A declaration with one line, lodged, assessed and paid in full.

        Three tests hand-rolled "lodge it, then record a payment for the total" before they could
        open a drawback claim; the amount they paid was the one the assessment reported.
        """
        number = self.declaration(number, shipment=shipment, currency=currency)
        self.line(number, heading=heading, quantity=quantity, unit_price=unit_price)
        lodged = self._payload(self._ok(self.cli("declaration", "lodge", "--declaration", number), "lodge"))
        self._ok(self.cli("declaration", "assess", "--declaration", number), "declaration assess")
        total = str(lodged["totals"]["total"]).lstrip("$").replace(",", "")
        self.payment(amount=total, allocate=True)
        return number

    def refund_claim(
        self,
        assessment: str,
        *,
        amount: str = "5.00",
        reason: str = "overpaid",
    ) -> str:
        """An open refund claim on a charge, and its id."""
        payload = self._payload(
            self._ok(
                self.cli(
                    "payment",
                    "refund-open",
                    "--assessment",
                    assessment,
                    "--amount",
                    amount,
                    "--reason",
                    reason,
                ),
                "payment refund-open",
            )
        )
        return str(payload["rows"][0]["id"])

    def plan(
        self,
        assessment: str,
        *,
        parts: int = 3,
        first_due: str = "2026-04-01",
    ) -> str:
        """A payment plan over a charge, and its id."""
        payload = self._payload(
            self._ok(
                self.cli(
                    "payment",
                    "plan-open",
                    "--assessment",
                    assessment,
                    "--instalments",
                    str(parts),
                    "--first-due",
                    first_due,
                ),
                "payment plan-open",
            )
        )
        return str(payload["plan"])

    def dispute(self, number: str, *, reason: str = "misclassified") -> str:
        """An open dispute on a declaration, and its id."""
        payload = self._payload(
            self._ok(
                self.cli("dispute", "open", "--declaration", number, "--reason", reason),
                "dispute open",
            )
        )
        return str(payload["rows"][0]["id"])

    def write_off(
        self,
        number: str,
        *,
        amount: str = "1.00",
        reason: str = "uncollectable",
    ) -> None:
        """Abandon part of a declaration's balance, the way the desk does at a month end."""
        self._ok(
            self.cli(
                "declaration",
                "write-off",
                "--declaration",
                number,
                "--amount",
                amount,
                "--reason",
                reason,
            ),
            "declaration write-off",
        )

    # -- money -----------------------------------------------------------
    def payment(
        self,
        *,
        trader: str = "ACME",
        amount: str = "100.00",
        method: str = "transfer",
        received_at: datetime | None = None,
        allocate: bool = False,
        reference: str | None = None,
    ) -> str:
        """A recorded payment, holding its money unless ``allocate`` is asked for."""
        args = [
            "payment",
            "record",
            "--trader",
            trader,
            "--amount",
            amount,
            "--method",
            method,
            "--received-at",
            (received_at or self.now()).isoformat(),
        ]
        if reference is not None:
            args += ["--reference", reference]
        if not allocate:
            args += ["--no-allocate"]
        payload = self._payload(self._ok(self.cli(*args), "payment record"))
        return str(payload["payment"]["id"])

    def bond(
        self,
        *,
        trader: str = "ACME",
        reference: str | None = None,
        kind: str = "surety",
        limit: str = "1000",
        valid_until: str = "2026-12-31T00:00:00Z",
    ) -> str:
        """A bond facility for a trader."""
        reference = reference or self._next("BND-X")
        self._ok(
            self.cli(
                "bond",
                "add",
                "--trader",
                trader,
                "--reference",
                reference,
                "--kind",
                kind,
                "--limit",
                limit,
                "--valid-until",
                valid_until,
            ),
            "bond add",
        )
        return reference

    # -- settings --------------------------------------------------------
    def write_off_limit(self, amount: str) -> None:
        self._ok(self.cli("config", "set-write-off-limit", amount), "config set-write-off-limit")

    def program(
        self,
        *,
        code: str | None = None,
        reduced_rate: str = "0%",
        valid_from: str = "2026-01-01",
        valid_to: str = "2026-12-31",
    ) -> str:
        """A preference program open for the year, and the code it was filed under."""
        code = code or self._next("PRG-X")
        self._ok(
            self.cli(
                "program",
                "add",
                "--code",
                code,
                "--name",
                "Test agreement",
                "--agreement",
                "Test agreement",
                "--reduced-rate",
                reduced_rate,
                "--origins",
                "DE,FR",
                "--valid-from",
                valid_from,
                "--valid-to",
                valid_to,
            ),
            "program add",
        )
        return code

    def quota(
        self,
        heading: str,
        *,
        limit: str = "1000",
        start: str = "2026-01-01",
        end: str = "2026-12-31",
    ) -> str:
        """A quota open for a heading."""
        payload = self._payload(
            self._ok(
                self.cli(
                    "quota",
                    "open",
                    "--heading",
                    heading,
                    "--limit",
                    limit,
                    "--rate",
                    "0%",
                    "--from",
                    start,
                    "--to",
                    end,
                ),
                "quota open",
            )
        )
        return str(payload["quota"])

    def licence(
        self,
        *,
        trader: str = "ACME",
        heading: str = "8471.30",
        authority: str | None = None,
        reference: str | None = None,
        valid_from: str = "2026-01-01",
        valid_to: str = "2026-12-31",
    ) -> str:
        """A licence held by a trader for a heading, and the reference it was filed under.

        Two licences from one authority covering the same heading and days are refused as an
        ambiguity, so each factory licence is issued by its own authority unless the case names
        one: the point of a second licence in a test is that it exists, not that it clashes.
        """
        reference = reference or self._next("LIC-X")
        authority = authority or f"MoT-{reference}"
        self._ok(
            self.cli(
                "licence",
                "add",
                "--trader",
                trader,
                "--heading",
                heading,
                "--authority",
                authority,
                "--reference",
                reference,
                "--from",
                valid_from,
                "--to",
                valid_to,
            ),
            "licence add",
        )
        return reference

    def document(
        self,
        number: str,
        *,
        kind: str = "invoice",
        reference: str | None = None,
        issued: str | None = None,
    ) -> str:
        """One paper filed against a declaration, by the reference on its face."""
        reference = reference or self._next("DOC-X")
        args = ["declaration", "attach", "--declaration", number, "--kind", kind, "--reference", reference]
        if issued is not None:
            args += ["--issued", issued]
        self._ok(self.cli(*args), "declaration attach")
        return reference
