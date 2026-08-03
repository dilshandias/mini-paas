from typing import List

from fastapi import Depends, FastAPI, HTTPException, status
from sqlmodel import Session, select

import auth
import dashboard
import docker_ops
import services
from db import get_session, init_db
from models import App, AppCreate, Deployment

app = FastAPI(title="mini-paas", dependencies=[Depends(auth.require_login)])
app.include_router(dashboard.router)


@app.on_event("startup")
def on_startup():
    init_db()


def get_app_or_404(app_id: int, session: Session) -> App:
    app_row = session.get(App, app_id)
    if app_row is None:
        raise HTTPException(status_code=404, detail="App not found")
    return app_row


@app.post("/apps", response_model=App)
def create_app(payload: AppCreate, session: Session = Depends(get_session)):
    return services.create_app(session, payload)


@app.get("/apps", response_model=List[App])
def list_apps(session: Session = Depends(get_session)):
    return session.exec(select(App)).all()


@app.get("/apps/{app_id}", response_model=App)
def get_app(app_id: int, session: Session = Depends(get_session)):
    return get_app_or_404(app_id, session)


@app.post("/apps/{app_id}/deployments", response_model=Deployment, status_code=status.HTTP_202_ACCEPTED)
def create_deployment(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    return services.queue_deployment(session, app_row)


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
    return {"logs": docker_ops.get_logs(services.container_name_for(app_row), tail=tail)}


@app.get("/apps/{app_id}/stats")
def get_stats(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    stats = docker_ops.get_stats(services.container_name_for(app_row))
    if not stats:
        raise HTTPException(status_code=404, detail="App has no running container")
    return stats


@app.post("/apps/{app_id}/stop")
def stop_app(app_id: int, session: Session = Depends(get_session)):
    app_row = get_app_or_404(app_id, session)
    stopped = docker_ops.stop_container(services.container_name_for(app_row))
    if not stopped:
        raise HTTPException(status_code=404, detail="App has no running container")
    return {"stopped": True}
