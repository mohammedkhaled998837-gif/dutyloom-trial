"""One place that builds every repository from a session.

Services take a :class:`Repos` rather than a bag of individual repositories, so
wiring a new service never means threading eight constructor arguments through
the CLI, and a test can build the same object from a temporary database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from dutyloom.clock import day_of
from dutyloom.store.assessments_repo import AssessmentsRepo
from dutyloom.store.audit_repo import AuditRepo
from dutyloom.store.billing_repo import BillingRepo
from dutyloom.store.credit_refunds_repo import CreditRefundsRepo
from dutyloom.store.db import Session
from dutyloom.store.declarations_repo import DeclarationsRepo
from dutyloom.store.disputes_repo import DisputesRepo
from dutyloom.store.documents_repo import DocumentsRepo
from dutyloom.store.drawback_repo import DrawbackRepo
from dutyloom.store.fx_repo import FxRepo
from dutyloom.store.licences_repo import LicencesRepo
from dutyloom.store.plans_repo import PlansRepo
from dutyloom.store.programs_repo import ProgramsRepo
from dutyloom.store.quotas_repo import QuotasRepo
from dutyloom.store.refunds_repo import RefundsRepo
from dutyloom.store.settings_repo import SettingsRepo
from dutyloom.store.shipments_repo import ShipmentsRepo
from dutyloom.store.tariff_repo import TariffRepo
from dutyloom.store.traders_repo import TradersRepo
from dutyloom.store.waivers_repo import InterestWaiversRepo
from dutyloom.store.write_offs_repo import WriteOffsRepo


@dataclass(frozen=True)
class Repos:
    """Every repository the domain needs, built on one session."""

    session: Session
    traders: TradersRepo
    tariff: TariffRepo
    programs: ProgramsRepo
    quotas: QuotasRepo
    fx: FxRepo
    shipments: ShipmentsRepo
    declarations: DeclarationsRepo
    assessments: AssessmentsRepo
    billing: BillingRepo
    plans: PlansRepo
    refunds: RefundsRepo
    drawback: DrawbackRepo
    licences: LicencesRepo
    settings: SettingsRepo
    write_offs: WriteOffsRepo
    credit_refunds: CreditRefundsRepo
    disputes: DisputesRepo
    waivers: InterestWaiversRepo
    documents: DocumentsRepo
    audit: AuditRepo

    def today(self) -> date:
        """The operator's calendar day, never the UTC day.

        A rule that asks what day it is - an age, a window, a deadline, a late fee - asks here,
        so the answer is the day the desk is working and not the day a stored UTC instant
        happens to fall in.
        """
        return day_of(self.session.clock.now(), self.session.timezone)

    @classmethod
    def of(cls, session: Session) -> Repos:
        return cls(
            session=session,
            traders=TradersRepo(session),
            tariff=TariffRepo(session),
            programs=ProgramsRepo(session),
            quotas=QuotasRepo(session),
            fx=FxRepo(session),
            shipments=ShipmentsRepo(session),
            declarations=DeclarationsRepo(session),
            assessments=AssessmentsRepo(session),
            billing=BillingRepo(session),
            plans=PlansRepo(session),
            refunds=RefundsRepo(session),
            drawback=DrawbackRepo(session),
            licences=LicencesRepo(session),
            write_offs=WriteOffsRepo(session),
            credit_refunds=CreditRefundsRepo(session),
            disputes=DisputesRepo(session),
            waivers=InterestWaiversRepo(session),
            settings=SettingsRepo(session),
            documents=DocumentsRepo(session),
            audit=AuditRepo(session),
        )

    @property
    def actor(self) -> str:
        return self.session.actor
