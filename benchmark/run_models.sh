#!/bin/sh
# Go zapishuva kompjuterot (masina.json) i gi pushta modelite vo worker kontejnerot.
#   ./run_models.sh 01        ili   ./run_models.sh   (site videa)
set -e
cd "$(dirname "$0")"

# aplikacijata ne smee da obrabotuva video vo istoto vreme
busy=$(docker exec transcriber-db-1 psql -U reels -d reels -tAc \
  "select count(*) from video_jobs where status not in ('FINISHED','FAILED','UPLOADED')" 2>/dev/null || echo "?")
if [ "$busy" != "0" ]; then
  echo "Aplikacijata obrabotuva video (ili bazata ne odgovara: $busy). Prekinuvam."; exit 1
fi

cat > masina.json <<EOF
{
  "cpu": "$(sysctl -n machdep.cpu.brand_string)",
  "cpu_cores": $(sysctl -n hw.ncpu),
  "ram_gb": $(( $(sysctl -n hw.memsize) / 1073741824 )),
  "macos": "$(sw_vers -productVersion)",
  "docker": "$(docker version --format '{{.Server.Version}}')",
  "docker_cpus": $(docker info --format '{{.NCPU}}'),
  "docker_mem_gb": $(docker info --format '{{.MemTotal}}' | awk '{printf "%.1f", $1/1073741824}'),
  "date": "$(date +%Y-%m-%d)"
}
EOF

cd ..
docker compose run --rm -e LLM_MODEL= -v "$PWD/benchmark:/benchmark" worker \
  python /benchmark/run_models.py "$@"
