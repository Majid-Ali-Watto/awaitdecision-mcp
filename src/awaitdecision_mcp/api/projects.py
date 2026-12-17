from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError

from awaitdecision_mcp.database import SessionDep
from awaitdecision_mcp.models import Project, Question, question_projects
from awaitdecision_mcp.schemas import ProjectCreate, ProjectOut, ProjectUpdate
from awaitdecision_mcp.services.questions import IN_TRASH, LIVE

router = APIRouter(prefix="/projects", tags=["projects"])


def _get_project(session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Project {project_id} not found")
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(session: SessionDep) -> list[ProjectOut]:
    """Projects with how many of their questions are not done yet, and in all (the trash is left out)."""
    rows = session.execute(
        select(Project, func.count(Question.id), func.count(Question.id).filter(Question.status != "done"))
        .outerjoin(question_projects, question_projects.c.project_id == Project.id)
        .outerjoin(Question, and_(Question.id == question_projects.c.question_id, LIVE))
        .group_by(Project.id)
        .order_by(Project.name)
    ).all()
    return [
        ProjectOut(id=p.id, name=p.name, color=p.color, total_count=total, open_count=open_) for p, total, open_ in rows
    ]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, session: SessionDep) -> ProjectOut:
    project = Project(name=body.name, color=body.color)
    session.add(project)
    try:
        session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Project '{body.name}' already exists") from None
    return ProjectOut(id=project.id, name=project.name, color=project.color, open_count=0, total_count=0)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, body: ProjectUpdate, session: SessionDep) -> ProjectOut:
    project = _get_project(session, project_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(project, field, value)
    try:
        session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Project '{body.name}' already exists") from None
    return next(p for p in list_projects(session) if p.id == project_id)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, session: SessionDep) -> Response:
    """Refused (409) while any question uses the project, including questions in the trash."""
    project = _get_project(session, project_id)
    live, trashed = session.execute(
        select(func.count().filter(LIVE), func.count().filter(IN_TRASH))
        .select_from(question_projects)
        .join(Question, Question.id == question_projects.c.question_id)
        .where(question_projects.c.project_id == project_id)
    ).one()
    if live:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Project '{project.name}' still has {live} question(s). Move or delete them first.",
        )
    if trashed:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Project '{project.name}' still has {trashed} question(s) in the trash. Empty the trash first.",
        )
    session.delete(project)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
