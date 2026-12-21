#!/usr/bin/env bash
# One-off: split-build the 4 TB2 images that exceed the Instances maxImageSizeMb quota.
# Moves the Python site-packages dir and /root/.cache (pip cache) of each image to S3.
set -uo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
# Env: ECR=<ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com  S3=s3://<BUCKET>/bench-runner/images
ECR=${ECR:?set ECR to the ECR registry}
S3=${S3:?set S3 to the S3 prefix for the moved layers}
for t in "$@"; do
  img=alexgshaw/$t:20251031
  docker image inspect "$img" >/dev/null 2>&1 || docker pull -q --platform linux/amd64 "$img" >/dev/null
  sp=$(docker run --rm --entrypoint python3 "$img" -c 'import site;print(site.getsitepackages()[0])')
  paths=("$sp")
  docker run --rm --entrypoint test "$img" -d /root/.cache && paths+=(/root/.cache)
  echo "== $t: moving ${paths[*]}"
  if "$HERE/scripts/build_split.sh" "$img" "$ECR/bench/$t" "$S3/$t" "${paths[@]}"; then
    aws ecr describe-images --region us-east-1 --repository-name "bench/$t" --image-ids imageTag=split \
      --query 'imageDetails[0].imageSizeInBytes' --output text | awk -v t="$t" '{printf "%s split size %.0f MB\n", t, $1/1e6}'
  else
    echo "$t: split FAILED"
  fi
done
