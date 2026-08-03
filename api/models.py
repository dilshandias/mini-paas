from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class DeploymentStatus(str, Enum):
    building = "building"
    running = "running"
    failed = "failed"
    stopped = "stopped"


class App(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)
    source_path: str
    host_port: int
    container_port: int = 5000
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AppCreate(SQLModel):
    name: str
    source_path: str
    container_port: int = 5000


class Deployment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    app_id: int = Field(foreign_key="app.id")
    image_tag: str
    status: DeploymentStatus
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
