"""Versioned transport adapter for the project report register."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .api_errors import APIError
from .application.authorization import AuthorizationContext
from .report_application import ReportApplicationService
from .report_export import (
    REPORT_EXPORT_FORMATS,
    REPORT_EXPORT_LOCALES,
    ReportExportDocument,
)
from .report_parameters import parameter_catalogue
from .report_persistence import (
    ReportAuditEvent,
    ReportDefinition,
    ReportRun,
    StoredReportDefinition,
    report_catalogue,
)
from .report_schedules import (
    SCHEDULE_CADENCES,
    ReportSchedule,
    ReportScheduleError,
    ReportScheduleService,
)
from .report_organizations import (
    ReportBatch,
    ReportBatchRunResult,
    ReportGroup,
    ReportOrganizationError,
    ReportOrganizationService,
)

REPORT_API_VERSION = "p6-report-api.v1"


@dataclass(frozen=True)
class ReportAPI:
    """Thin DTO boundary over the report application service."""

    service: ReportApplicationService
    schedules: ReportScheduleService | None = None
    organizations: ReportOrganizationService | None = None

    def catalogue(self) -> dict[str, Any]:
        return {
            "contract_version": REPORT_API_VERSION,
            "subjects": report_catalogue(),
            "export_formats": list(REPORT_EXPORT_FORMATS),
            "export_locales": list(REPORT_EXPORT_LOCALES),
            "parameters": parameter_catalogue(),
            "schedule_cadences": list(SCHEDULE_CADENCES),
        }

    def list_definitions(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        subject: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": REPORT_API_VERSION,
                "catalogue": report_catalogue(),
                "reports": [
                    _definition(item)
                    for item in self.service.list_definitions(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        context=context,
                        subject=subject,
                        search=search,
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def read_definition(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return _definition(
                self.service.read_definition(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    report_id=report_id,
                    context=context,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def definition_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": REPORT_API_VERSION,
                "events": [
                    _event(item)
                    for item in self.service.definition_history(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        report_id=report_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def create_definition(
        self,
        definition: ReportDefinition,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _definition(
                self.service.create_definition(
                    definition,
                    idempotency_key=idempotency_key,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def update_definition(
        self,
        definition: ReportDefinition,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> dict[str, Any]:
        try:
            return _definition(
                self.service.update_definition(
                    definition,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                    reason=reason,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def delete_definition(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> dict[str, Any]:
        try:
            self.service.delete_definition(
                tenant_id=tenant_id,
                project_id=project_id,
                report_id=report_id,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
                reason=reason,
            )
            return {"contract_version": REPORT_API_VERSION, "deleted": True}
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def run_report(
        self,
        *,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        report_id: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        parameters: dict[str, object] | None = None,
    ) -> dict[str, Any]:
        try:
            return _run(
                self.service.run_report(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    project_revision=project_revision,
                    report_id=report_id,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                    parameters=parameters,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def list_runs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            runs = self.service.list_runs(
                tenant_id=tenant_id,
                project_id=project_id,
                report_id=report_id,
                context=context,
            )
            return {
                "contract_version": REPORT_API_VERSION,
                "report_id": report_id,
                "runs": [_run_summary(item) for item in runs],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def read_run(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        run_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return _run(
                self.service.read_run(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    report_id=report_id,
                    run_id=run_id,
                    context=context,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def export_run(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        run_id: str,
        export_format: str,
        context: AuthorizationContext,
        locale: str = "en",
    ) -> ReportExportDocument | dict[str, Any]:
        try:
            return self.service.export_run(
                tenant_id=tenant_id,
                project_id=project_id,
                report_id=report_id,
                run_id=run_id,
                export_format=export_format,
                context=context,
                locale=locale,
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    # -- schedules ---------------------------------------------------------
    def list_schedules(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": REPORT_API_VERSION,
                "report_id": report_id,
                "schedules": [
                    _schedule(item)
                    for item in self._schedules().list(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        report_id=report_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return _error(ReportScheduleService.error_dto(exc))

    def read_schedule(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        schedule_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return _schedule(
                self._schedules().get(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    report_id=report_id,
                    schedule_id=schedule_id,
                    context=context,
                )
            )
        except Exception as exc:
            return _error(ReportScheduleService.error_dto(exc))

    def create_schedule(
        self,
        schedule: ReportSchedule,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _schedule(
                self._schedules().create(
                    schedule,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _error(ReportScheduleService.error_dto(exc))

    def update_schedule(
        self,
        schedule: ReportSchedule,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _schedule(
                self._schedules().update(
                    schedule,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _error(ReportScheduleService.error_dto(exc))

    def delete_schedule(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        schedule_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._schedules().delete(
                tenant_id=tenant_id,
                project_id=project_id,
                report_id=report_id,
                schedule_id=schedule_id,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return {"contract_version": REPORT_API_VERSION, "deleted": True}
        except Exception as exc:
            return _error(ReportScheduleService.error_dto(exc))

    def schedule_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        report_id: str,
        schedule_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": REPORT_API_VERSION,
                "schedule_id": schedule_id,
                "events": [
                    _event(item)
                    for item in self._schedules().history(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        report_id=report_id,
                        schedule_id=schedule_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return _error(ReportScheduleService.error_dto(exc))

    def _schedules(self) -> ReportScheduleService:
        if self.schedules is None:
            raise ReportScheduleError("REPORT_SCHEDULES_UNAVAILABLE")
        return self.schedules

    # -- report groups -----------------------------------------------------
    def list_groups(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": REPORT_API_VERSION,
                "groups": [
                    _group(item)
                    for item in self._organizations().list_groups(
                        tenant_id=tenant_id, project_id=project_id, context=context
                    )
                ],
            }
        except Exception as exc:
            return _organization_error(exc)

    def read_group(
        self, *, tenant_id: str, project_id: str, group_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        try:
            return _group(
                self._organizations().get_group(
                    tenant_id=tenant_id, project_id=project_id, group_id=group_id, context=context
                )
            )
        except Exception as exc:
            return _organization_error(exc)

    def create_group(
        self,
        group: ReportGroup,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _group(
                self._organizations().create_group(
                    group, context=context, actor_id=actor_id, occurred_at=occurred_at
                )
            )
        except Exception as exc:
            return _organization_error(exc)

    def update_group(
        self,
        group: ReportGroup,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _group(
                self._organizations().update_group(
                    group,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _organization_error(exc)

    def delete_group(
        self,
        *,
        tenant_id: str,
        project_id: str,
        group_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._organizations().delete_group(
                tenant_id=tenant_id,
                project_id=project_id,
                group_id=group_id,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return {"contract_version": REPORT_API_VERSION, "deleted": True}
        except Exception as exc:
            return _organization_error(exc)

    # -- report batches ----------------------------------------------------
    def list_batches(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": REPORT_API_VERSION,
                "batches": [
                    _batch(item)
                    for item in self._organizations().list_batches(
                        tenant_id=tenant_id, project_id=project_id, context=context
                    )
                ],
            }
        except Exception as exc:
            return _organization_error(exc)

    def read_batch(
        self, *, tenant_id: str, project_id: str, batch_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        try:
            return _batch(
                self._organizations().get_batch(
                    tenant_id=tenant_id, project_id=project_id, batch_id=batch_id, context=context
                )
            )
        except Exception as exc:
            return _organization_error(exc)

    def create_batch(
        self,
        batch: ReportBatch,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _batch(
                self._organizations().create_batch(
                    batch, context=context, actor_id=actor_id, occurred_at=occurred_at
                )
            )
        except Exception as exc:
            return _organization_error(exc)

    def update_batch(
        self,
        batch: ReportBatch,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _batch(
                self._organizations().update_batch(
                    batch,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _organization_error(exc)

    def delete_batch(
        self,
        *,
        tenant_id: str,
        project_id: str,
        batch_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._organizations().delete_batch(
                tenant_id=tenant_id,
                project_id=project_id,
                batch_id=batch_id,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return {"contract_version": REPORT_API_VERSION, "deleted": True}
        except Exception as exc:
            return _organization_error(exc)

    def run_batch(
        self,
        *,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        batch_id: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        """Run every member of a batch through the single-report path.

        Each member produces the same immutable ``ReportRun`` a direct run
        produces; a member that cannot run answers a per-member error code and
        the batch result stays addressable. A batch with a member that no
        longer exists is not rewritten here - the register owns that fact.
        """
        try:
            batch = self._organizations().get_batch(
                tenant_id=tenant_id, project_id=project_id, batch_id=batch_id, context=context
            )
        except Exception as exc:
            return _organization_error(exc)
        results: list[dict[str, Any]] = []
        for report_id in batch.report_ids:
            try:
                run = self.service.run_report(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    project_revision=project_revision,
                    report_id=report_id,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
                results.append(
                    ReportBatchRunResult(
                        report_id=report_id,
                        status="stored",
                        run_id=run.run_id,
                        row_count=len(run.rows),
                    ).as_dict()
                )
            except Exception as exc:
                error = self.service.error_dto(exc)
                results.append(
                    ReportBatchRunResult(
                        report_id=report_id,
                        status="error",
                        error_code=error.code,
                    ).as_dict()
                )
        return {
            "contract_version": REPORT_API_VERSION,
            "batch_id": batch.batch_id,
            "batch_revision": batch.revision,
            "results": results,
        }

    def _organizations(self) -> ReportOrganizationService:
        if self.organizations is None:
            raise ReportOrganizationError("REPORT_ORGANIZATIONS_UNAVAILABLE")
        return self.organizations


def _definition(stored: StoredReportDefinition) -> dict[str, Any]:
    return {"contract_version": REPORT_API_VERSION, **stored.as_dict()}


def _run(run: ReportRun) -> dict[str, Any]:
    return {"contract_version": REPORT_API_VERSION, **run.as_dict()}


def _run_summary(run: ReportRun) -> dict[str, Any]:
    return {
        "contract_version": REPORT_API_VERSION,
        "run_id": run.run_id,
        "report_id": run.report_id,
        "report_revision": run.report_revision,
        "project_revision": run.project_revision,
        "subject": run.subject,
        "columns": list(run.columns),
        "row_count": len(run.rows),
        "generated_at": run.generated_at.isoformat(),
        "generated_by": run.generated_by,
        "parameters": dict(run.parameters),
        "parameter_sources": dict(run.parameter_sources),
    }


def _event(event: ReportAuditEvent) -> dict[str, Any]:
    return {"contract_version": REPORT_API_VERSION, **event.as_dict()}


def _schedule(schedule: ReportSchedule) -> dict[str, Any]:
    return {"contract_version": REPORT_API_VERSION, **schedule.as_dict()}


def _group(group) -> dict[str, Any]:
    return {"contract_version": REPORT_API_VERSION, **group.as_dict()}


def _batch(batch) -> dict[str, Any]:
    return {"contract_version": REPORT_API_VERSION, **batch.as_dict()}


def _organization_error(exc: Exception) -> dict[str, Any]:
    error = ReportOrganizationService.error_dto(exc)
    error.validate()
    return {
        "contract_version": REPORT_API_VERSION,
        "category": error.category.value,
        "code": error.code,
        "message": error.message,
        "retryable": error.retryable,
    }


def _error(error: APIError) -> dict[str, Any]:
    error.validate()
    return {
        "contract_version": REPORT_API_VERSION,
        "category": error.category.value,
        "code": error.code,
        "message": error.message,
        "retryable": error.retryable,
    }


__all__ = ["REPORT_API_VERSION", "ReportAPI"]
