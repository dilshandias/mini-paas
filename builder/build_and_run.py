import argparse
import sys

import docker
from docker.errors import APIError, BuildError, NotFound


def build_image(client, path, tag):
    print(f"Building image '{tag}' from {path}")
    build_log = client.api.build(path=path, tag=tag, rm=True, decode=True)
    for chunk in build_log:
        if "stream" in chunk:
            line = chunk["stream"].strip()
            if line:
                print(f"  {line}")
        elif "errorDetail" in chunk:
            raise BuildError(chunk["errorDetail"]["message"], build_log)
    print("Build complete.")


def run_container(client, tag, container_name, host_port, container_port):
    try:
        old = client.containers.get(container_name)
        print(f"Removing existing container '{container_name}'")
        old.remove(force=True)
    except NotFound:
        pass

    print(f"Starting container '{container_name}' from '{tag}'")
    container = client.containers.run(
        tag,
        name=container_name,
        ports={f"{container_port}/tcp": host_port},
        detach=True,
    )
    return container


def stream_logs(container):
    print("Streaming logs (Ctrl+C stops watching; the container keeps running)")
    try:
        for line in container.logs(stream=True, follow=True):
            print(line.decode("utf-8", errors="replace").rstrip())
    except KeyboardInterrupt:
        print("\nStopped watching logs.")


def main():
    parser = argparse.ArgumentParser(description="Build and run a Dockerized app.")
    parser.add_argument("path", help="Path to the app folder (must contain a Dockerfile)")
    parser.add_argument("--name", default="mini-paas-app", help="Image and container name")
    parser.add_argument("--host-port", type=int, default=8000)
    parser.add_argument("--container-port", type=int, default=5000)
    args = parser.parse_args()

    client = docker.from_env()

    try:
        build_image(client, args.path, tag=args.name)
    except BuildError as e:
        print(f"Build failed: {e}", file=sys.stderr)
        sys.exit(1)
    except APIError as e:
        print(f"Docker API error during build: {e}", file=sys.stderr)
        sys.exit(1)

    container = run_container(client, args.name, args.name, args.host_port, args.container_port)
    print(f"App running at http://localhost:{args.host_port}")

    stream_logs(container)


if __name__ == "__main__":
    main()
