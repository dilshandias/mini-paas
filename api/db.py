from sqlmodel import Session, SQLModel, create_engine

engine = create_engine(
    "sqlite:///./mini_paas.db",
    connect_args={"check_same_thread": False, "timeout": 15},
)


def init_db():
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
