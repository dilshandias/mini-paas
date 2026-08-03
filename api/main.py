from datetime import datetime
from pathlib import Path
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from sqlmodel import Session, select

import docker_ops
import git_ops
from db import get_session, init_db
from models import App, AppCreate, Deployment, DeploymentStatus

app = FastAPI(title="mini-paas")

WORKSPACES_DIR = Path(__file__).parent / "workspaces"


@app.on_event("startup")
def on_startup():
    init_db()


def container_name_for(app_row: App) -> str:
    return f"mini-paas-{app_row.name}"


def next_host_port(session: Session) -> int:
    used_ports = set(session.exec(select(App.host_port)).all())
    port = 8000
    while port in used_ports:
        port += 1
    return port


def get_app_or_404(app_id: int, session: Session) -> App:
    app_row = session.get(App, app_id)
    if app_row is None:
        raise HTTPException(status_code=404, detail="App not found")
    return app_row


@app.post("/apps", response_model=App)
def create_app(payload: AppCreate, session: Session = Depends(get_session)):
    app_row = App(
        name=payload.name,
        repo_url=payload.repo_url,
        branch=payload.branch,
        container_port=payload.container_port,
        host_port=next_host_port(session),
    )
    session.add(app_row)
    session.commit()
    session.refresh(app_row)
    return app_row


@app.get("/apps", response_model=List[App])
def list_apps(session: Session = Depends(get_session)):
    return session.exec(select(App)).all()


@app.get("/apps/{app_id}", response_model=App)
def get_app(app_id: int, session: Session = Depends(get_session)):
    return get_app_or_404(app_id, session)


@app.post("/apps/{app_id}/deployments", response_model=Deployment)
def create_deployment(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)

    deployment = Deployment(app_id=app_id, image_tag="", status=DeploymentStatus.building)
    session.add(deployment)
    session.commit()
    session.refresh(deployment)

    image_tag = f"{app_row.name}:{deployment.id}"
    deployment.image_tag = image_tag
    workspace = WORKSPACES_DIR / app_row.name / str(deployment.id)

    try:
        deployment.commit_sha = git_ops.clone_repo(app_row.repo_url, app_row.branch, workspace)

        docker_ops.build_image(str(workspace), image_tag)
        docker_ops.replace_container(
            image_tag,
            container_name_for(app_row),
            app_row.host_port,
            app_row.container_port,
        )

        previous_statement = select(Deployment).where(
            Deployment.app_id == app_id,
            Deployment.status == DeploymentStatus.running,
        )
        for previous in session.exec(previous_statement).all():
            previous.status = DeploymentStatus.stopped
            session.add(previous)

        deployment.status = DeploymentStatus.running
        deployment.started_at = datetime.utcnow()
    except Exception as e:
        deployment.status = DeploymentStatus.failed
        deployment.error_message = str(e)
    finally:
        if workspace.exists():
            git_ops.remove_workspace(workspace)

    session.add(deployment)
    session.commit()
    session.refresh(deployment)
    return deployment


@app.get("/apps/{app_id}/deployments", response_model=List[Deployment])
def list_deployments(app_id: int, session: Session = Depends(get_session)):
    get_app_or_404(app_id, session)
    statement = select(Deployment).where(Deployment.app_id == app_id).order_by(Deployment.created_at.desc())
    return session.exec(statement).all()


@app.get("/deployments/{deployment_id}", response_model=Deployment)
def get_deployment(deployment_id: int, session: Session = Depends(get_session)):
    deployment = session.get(Deployment, deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment


@app.get("/apps/{app_id}/logs")
def get_logs(app_id: int, tail: int = 200, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    return {"logs": docker_ops.get_logs(container_name_for(app_row), tail=tail)}


@app.get("/apps/{app_id}/stats")
def get_stats(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    stats = docker_ops.get_stats(container_name_for(app_row))
    if not stats:
        raise HTTPException(status_code=404, detail="App has no running container")
    return stats


@app.post("/apps/{app_id}/stop")
def stop_app(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    stopped = docker_ops.stop_container(container_name_for(app_row))
    if not stopped:
        raise HTTPException(status_code=404, detail="App has no running container")
    return {"stopped": True}
