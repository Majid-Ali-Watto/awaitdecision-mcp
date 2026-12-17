"""The REST API, mounted at /api. One module per resource."""

from fastapi import APIRouter

from awaitdecision_mcp.api import attachments, notes, overview, projects, questions, trash

router = APIRouter()
for module_router in (
    projects.router,
    overview.router,
    questions.router,
    questions.export_router,
    notes.router,
    attachments.router,
    trash.router,
):
    router.include_router(module_router)
