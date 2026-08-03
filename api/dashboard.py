from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

import docker_ops
import services
from db import get_session
from models import App, AppCreate, Deployment

router = APIRouter(prefix="/dashboard")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def get_app_or_404(app_id: int, session: Session) -> App:
    app_row = session.get(App, app_id)
    if app_row is None:
        raise HTTPException(status_code=404, detail="App not found")
    return app_row


@router.get("")
def apps_list(request: Request, session: Session = Depends(get_session)):
    apps = session.exec(select(App)).all()
    return templates.TemplateResponse("apps_list.html", {"request": request, "apps": apps})


@router.post("/apps")
def create_app(
    name: str = Form(...),
    repo_url: str = Form(...),
    branch: str = Form("main"),
    container_port: int = Form(5000),
    session: Session = Depends(get_session),
):
    payload = AppCreate(name=name, repo_url=repo_url, branch=branch, container_port=container_port)
    app_row = services.create_app(session, payload)
    return RedirectResponse(url=f"/dashboard/apps/{app_row.id}", status_code=303)


@router.get("/apps/{app_id}")
def app_detail(app_id: int, request: Request, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    statement = select(Deployment).where(Deployment.app_id == app_id).order_by(Deployment.created_at.desc())
    deployments = session.exec(statement).all()
    return templates.TemplateResponse(
        "app_detail.html", {"request": request, "app": app_row, "deployments": deployments}
    )


@router.post("/apps/{app_id}/deploy")
def deploy_app(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    services.queue_deployment(session, app_row)
    return RedirectResponse(url=f"/dashboard/apps/{app_id}", status_code=303)


@router.post("/apps/{app_id}/stop")
def stop_app(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    docker_ops.stop_container(services.container_name_for(app_row))
    return RedirectResponse(url=f"/dashboard/apps/{app_id}", status_code=303)
