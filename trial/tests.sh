. trial/lib.sh
IMG=ghcr.io/astral-sh/uv:python3.12-bookworm
say facts
docker version --format '{{.Server.Version}}'; id; sudo -n true && echo passwordless-sudo; uname -r
say pull and digest
time docker pull -q $IMG
docker image inspect $IMG --format '{{index .RepoDigests 0}} created={{.Created}}'
docker buildx imagetools inspect $IMG --format '{{.Manifest.Digest}} {{.Manifest.MediaType}}'
say copy as a one-commit repository
W=$(mktemp -d); git archive HEAD | tar -x -C "$W"
git -C "$W" init -q && git -C "$W" add -A && git -C "$W" -c user.name=t -c user.email=t@t commit -qm copy && echo ok
say install, network on, result in a volume
docker volume create deps >/dev/null
docker run --rm --user 0 -v deps:/deps $IMG chown $(id -u):$(id -g) /deps
ENVS="-e HOME=/tmp -e UV_CACHE_DIR=/deps/cache -e UV_PROJECT_ENVIRONMENT=/deps/venv -e UV_LINK_MODE=copy"
time docker run --rm $SAFE $ENVS -v "$W":/work -w /work -v deps:/deps $IMG uv sync --locked 2>&1 | tail -4
say test, no network, whole suite
mkdir "$W.out"
time docker run --rm $SAFE --network none $ENVS -e UV_OFFLINE=1 -v "$W":/work -w /work -v deps:/deps -v "$W.out":/out $IMG \
  uv run --no-sync pytest -q -p no:cacheprovider --junitxml=/out/report.xml 2>&1 | tail -25
ls -l "$W.out"
say what the test container can see
docker run --rm $SAFE --network none $IMG sh -c 'env | grep -c FAKE; grep -la made-up-secret /proc/[0-9]*/environ 2>/dev/null; ls /var/run/docker.sock; sudo -n true; echo done'
say network
docker run --rm $SAFE --network none $IMG python3 -c 'import socket
for h in ["pypi.org","1.1.1.1","172.17.0.1"]:
  try: socket.create_connection((h,443),3); print(h,"REACHED")
  except Exception as e: print(h,type(e).__name__)'
say memory limit
docker run --name oom --memory 200m --memory-swap 200m $IMG python3 -c 'x=bytearray(800_000_000)'; echo exit=$?
docker inspect oom --format 'oomkilled={{.State.OOMKilled}} code={{.State.ExitCode}}'; docker rm -f oom >/dev/null
say memory limit hit by a child only
docker run --name oom2 --memory 200m --memory-swap 200m $IMG sh -c 'python3 -c "x=bytearray(800_000_000)"; echo child=$?'; echo exit=$?
docker inspect oom2 --format 'oomkilled={{.State.OOMKilled}}'; docker rm -f oom2 >/dev/null
say killing the client leaves the container
timeout 5 docker run --name slow $IMG sleep 60; echo exit=$?; docker inspect slow --format 'running={{.State.Running}}'; docker rm -f slow >/dev/null
say process limit
docker run --rm --pids-limit 64 $IMG sh -c 'for i in $(seq 1 200); do sleep 5 & done 2>&1 | head -2'
say report swapped for a link
docker run --rm $SAFE --network none -v "$W.out":/out $IMG sh -c 'ln -sf /etc/passwd /out/report.xml'; ls -l "$W.out"
