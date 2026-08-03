from datetime import datetime
from pathlib import Path

from sqlmodel import Session, select

import docker_ops
import git_ops
from models import App, AppCreate, Deployment, DeploymentStatus

WORKSPACES_DIR = Path(__file__).parent / "workspaces"


def container_name_for(app_row: App) -> str:
    return f"mini-paas-{app_row.name}"


def next_host_port(session: Session) -> int:
    used_ports = set(session.exec(select(App.host_port)).all())
    port = 8000
    while port in used_ports:
        port += 1
    return port


def create_app(session: Session, payload: AppCreate) -> App:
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


def queue_deployment(session: Session, app_row: App) -> Deployment:
    deployment = Deployment(app_id=app_row.id, image_tag="", status=DeploymentStatus.queued)
    session.add(deployment)
    session.commit()
    session.refresh(deployment)
    return deployment


def execute_deployment(session: Session, deployment: Deployment, app_row: App) -> Deployment:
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
            Deployment.app_id == app_row.id,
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
