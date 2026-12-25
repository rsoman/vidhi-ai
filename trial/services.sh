. trial/lib.sh
PG=postgres:16; time docker pull -q $PG
say holder with no network, service and test share it
docker run -d --name holder --network none $PG sleep 600 >/dev/null
docker run -d --name db --network container:holder --user postgres --cap-drop ALL --security-opt no-new-privileges --memory 2g -e POSTGRES_PASSWORD=throwaway $PG >/dev/null
for i in $(seq 1 30); do docker run --rm --network container:holder $PG pg_isready -h localhost -q && break; sleep 1; done; echo ready-after=${i}s
docker run --rm $SAFE --network container:holder -e PGPASSWORD=throwaway $PG psql -h localhost -U postgres -tAc 'select 1+1'
say what it can reach
python3 -m http.server 8999 --bind 0.0.0.0 >/dev/null 2>&1 & sleep 1
docker run --rm $SAFE --network container:holder $PG bash -c 'for t in 172.17.0.1:8999 1.1.1.1:443; do timeout 3 bash -c "</dev/tcp/${t%:*}/${t#*:}" 2>/dev/null && echo $t REACHED || echo $t blocked; done; getent hosts example.com || echo no-name-lookup'
say two services on one port
docker run -d --name db2 --network container:holder --user postgres -e POSTGRES_PASSWORD=throwaway $PG >/dev/null; sleep 8
docker inspect db2 --format 'running={{.State.Running}} code={{.State.ExitCode}}'; docker logs db2 2>&1 | grep -i -m3 -E 'in use|could not'
docker rm -f db db2 holder >/dev/null
