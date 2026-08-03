import sys
import time

from sqlmodel import Session, select

import services
from db import engine, init_db
from models import App, Deployment, DeploymentStatus

sys.stdout.reconfigure(line_buffering=True)

POLL_INTERVAL_SECONDS = 2


def claim_next_deployment(session: Session):
    statement = (
        select(Deployment)
        .where(Deployment.status == DeploymentStatus.queued)
        .order_by(Deployment.created_at)
    )
    deployment = session.exec(statement).first()
    if deployment is None:
        return None

    app_row = session.get(App, deployment.app_id)
    deployment.status = DeploymentStatus.building
    session.add(deployment)
    session.commit()
    session.refresh(deployment)
    return deployment, app_row


def main():
    init_db()
    print("Worker started, polling for queued deployments...")
    while True:
        with Session(engine) as session:
            claimed = claim_next_deployment(session)
            if claimed is None:
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            deployment, app_row = claimed
            print(f"Deploying '{app_row.name}' (deployment {deployment.id})...")
            services.execute_deployment(session, deployment, app_row)
            print(f"Deployment {deployment.id} finished: {deployment.status.value}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nWorker stopped.")
