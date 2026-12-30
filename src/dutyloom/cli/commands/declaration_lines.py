"""Declaration lines: adding, removing and costing a line before it is lodged.

Split out of the declarations module once that file passed 250 lines.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_code
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import parse_rate_micro
from dutyloom.spec.declarations import DeclarationLine


def register_lines(group: click.Group) -> None:
    """Attach the line commands to the declarations group."""
    for command in (
        declaration_add_line,
        declaration_remove_line,
        declaration_set_costs,
        declaration_set_line_preference,
        declaration_set_line_licence,
    ):
        group.add_command(command)


@click.command("add-line")
@click.option("--declaration", "number", required=True)
@click.option("--heading", "heading_code", required=True)
@click.option("--description", required=True)
@click.option("--quantity", required=True, help="Quantity in the heading's unit.")
@click.option("--unit-price", required=True, help="Price per unit in the declaration currency.")
@click.option("--origin", required=True, help="Two-letter origin country code.")
@click.option("--program", "program_code", default=None, help="Preference program code.")
@click.option("--certificate", "certificate_ref", default=None)
@click.option("--licence", "licence_ref", default=None)
@click.option("--dry-run", is_flag=True, help="Add the line and undo it, so the report is real.")
@click.pass_context
def declaration_add_line(
    ctx: click.Context,
    number: str,
    heading_code: str,
    description: str,
    quantity: str,
    unit_price: str,
    origin: str,
    program_code: str | None,
    certificate_ref: str | None,
    licence_ref: str | None,
    dry_run: bool,
) -> int:
    """Add a goods line to a draft declaration."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        heading = repos.tariff.require_by_code(require_code(heading_code, field="heading code"))
        program_id = None
        if program_code:
            program = repos.programs.require_by_code(require_code(program_code, field="program code"))
            program_id = program.id
        service = DeclarationService(repos)

        def add_and_read() -> list[DeclarationLine]:
            service.add_line(
                declaration.id,
                heading_id=heading.id,
                description=description,
                quantity=Quantity.parse(quantity),
                unit_price=Money.parse(unit_price),
                origin_country=origin,
                preference_program_id=program_id,
                certificate_ref=certificate_ref,
                licence_ref=licence_ref,
            )
            return repos.declarations.lines(declaration.id)

        lines = plan_or_apply(repos, dry_run, add_and_read)
    return emit_payload(
        ctx,
        {
            "rows": [line.to_dict() for line in lines],
            "declaration": declaration.number,
            "lines": len(lines),
        },
        title="declaration lines",
    )


@click.command("remove-line")
@click.option("--declaration", "number", required=True)
@click.option("--line", "line_no", type=int, required=True)
@click.option("--dry-run", is_flag=True, help="Remove the line and undo it, so the report is real.")
@click.pass_context
def declaration_remove_line(ctx: click.Context, number: str, line_no: int, dry_run: bool) -> int:
    """Remove a line from a draft declaration by its line number."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        match = [line for line in repos.declarations.lines(declaration.id) if line.line_no == line_no]
        if not match:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no line with that number on this declaration",
                details={"declaration": number, "line_no": line_no},
            )
        service = DeclarationService(repos)
        updated = plan_or_apply(repos, dry_run, lambda: service.remove_line(declaration.id, match[0].id))
        lines = repos.declarations.lines(updated.id)
    return emit_payload(
        ctx,
        {
            "rows": [line.to_dict() for line in lines],
            "declaration": updated.number,
            "lines": len(lines),
        },
        title="declaration lines",
    )


@click.command("set-line-preference")
@click.option("--declaration", "number", required=True)
@click.option("--line", "line_id", required=True)
@click.option("--program", "program_code", default=None, help="Program code, or omit to drop the claim.")
@click.option("--certificate", "certificate_ref", default=None, help="Certificate the program is claimed on.")
@click.option("--dry-run", is_flag=True, help="Claim the program and undo it, so the report is real.")
@click.pass_context
def declaration_set_line_preference(
    ctx: click.Context,
    number: str,
    line_id: str,
    program_code: str | None,
    certificate_ref: str | None,
    dry_run: bool,
) -> int:
    """Claim a preference program on a line, or drop the claim."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        line = plan_or_apply(
            repos,
            dry_run,
            lambda: service.set_line_preference(
                declaration.id, line_id, program_code=program_code, certificate_ref=certificate_ref
            ),
        )
    detail = line.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "line": line.id, "rows": [detail]}, title="declaration line")


@click.command("set-line-licence")
@click.option("--declaration", "number", required=True)
@click.option("--line", "line_id", required=True)
@click.option("--licence", "licence_ref", default=None, help="Reference to record, or omit to clear it.")
@click.option("--dry-run", is_flag=True, help="Name the licence and undo it, so the report is real.")
@click.pass_context
def declaration_set_line_licence(
    ctx: click.Context, number: str, line_id: str, licence_ref: str | None, dry_run: bool
) -> int:
    """Name the licence a restricted line is lodged under, or clear it."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        line = plan_or_apply(
            repos,
            dry_run,
            lambda: service.set_line_licence(declaration.id, line_id, licence_ref=licence_ref),
        )
    detail = line.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "line": line.id, "rows": [detail]}, title="declaration line")


@click.command("set-costs")
@click.option("--declaration", "number", required=True)
@click.option("--freight", default=None, help="Freight cost in the declaration currency.")
@click.option("--insurance", default=None, help="Insurance cost in the declaration currency.")
@click.option("--other-costs", default=None, help="Any further cost to apportion.")
@click.option("--fx-rate", default=None, help="Override the recorded rate, six decimals.")
@click.option("--dry-run", is_flag=True, help="Change the costs and undo it, so the report is real.")
@click.pass_context
def declaration_set_costs(
    ctx: click.Context,
    number: str,
    freight: str | None,
    insurance: str | None,
    other_costs: str | None,
    fx_rate: str | None,
    dry_run: bool,
) -> int:
    """Correct costs or override the exchange rate on a draft or amendment."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        DeclarationService(repos).require_editable(declaration.id, what="costs")
        rate = parse_rate_micro(fx_rate) if fx_rate is not None else declaration.fx_rate_micro
        updated = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.declarations.update_costs(
                declaration.id,
                freight_cents=(
                    Money.parse(freight).cents if freight is not None else declaration.freight.cents
                ),
                insurance_cents=(
                    Money.parse(insurance).cents if insurance is not None else declaration.insurance.cents
                ),
                other_costs_cents=(
                    Money.parse(other_costs).cents
                    if other_costs is not None
                    else declaration.other_costs.cents
                ),
                fx_rate_micro=rate,
                manual_fx=fx_rate is not None,
            ),
        )
    detail = updated.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": updated.number}, title="declaration")
