import re

import docker
from docker.errors import BuildError, NotFound

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")

_client = None


def get_client():
    global _client
    if _client is None:
        _client = docker.from_env()
    return _client


def build_image(path: str, tag: str) -> None:
    client = get_client()
    build_log = client.api.build(path=path, tag=tag, rm=True, decode=True)
    for chunk in build_log:
        if "errorDetail" in chunk:
            raise BuildError(chunk["errorDetail"]["message"], build_log)


def replace_container(tag: str, container_name: str, host_port: int, container_port: int):
    client = get_client()
    try:
        client.containers.get(container_name).remove(force=True)
    except NotFound:
        pass

    return client.containers.run(
        tag,
        name=container_name,
        ports={f"{container_port}/tcp": host_port},
        detach=True,
    )


def get_container(container_name: str):
    try:
        return get_client().containers.get(container_name)
    except NotFound:
        return None


def get_logs(container_name: str, tail: int = 200) -> str:
    container = get_container(container_name)
    if container is None:
        return ""
    raw = container.logs(tail=tail).decode("utf-8", errors="replace")
    return _ANSI_ESCAPE_RE.sub("", raw)


def get_stats(container_name: str) -> dict:
    container = get_container(container_name)
    if container is None:
        return {}

    raw = container.stats(stream=False)
    cpu_delta = raw["cpu_stats"]["cpu_usage"]["total_usage"] - raw["precpu_stats"]["cpu_usage"]["total_usage"]
    system_delta = raw["cpu_stats"]["system_cpu_usage"] - raw["precpu_stats"]["system_cpu_usage"]
    cpu_percent = 0.0
    if system_delta > 0 and cpu_delta > 0:
        num_cpus = raw["cpu_stats"].get("online_cpus", 1)
        cpu_percent = round((cpu_delta / system_delta) * num_cpus * 100.0, 2)

    mem_usage = raw["memory_stats"].get("usage", 0)
    mem_limit = raw["memory_stats"].get("limit", 1)

    return {
        "cpu_percent": cpu_percent,
        "memory_usage_mb": round(mem_usage / (1024 * 1024), 2),
        "memory_limit_mb": round(mem_limit / (1024 * 1024), 2),
    }


def stop_container(container_name: str) -> bool:
    container = get_container(container_name)
    if container is None:
        return False
    container.stop()
    return True
