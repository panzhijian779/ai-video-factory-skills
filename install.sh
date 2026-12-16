#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_SRC="${REPO_ROOT}/skills"
SKILLS_DST="${HOME}/.agents/skills"

mkdir -p "${SKILLS_DST}"

for s in viral-copywriting alien-video-director viral-video-pipeline video-factory-master; do
  rm -rf "${SKILLS_DST:?}/${s}"
  cp -R "${SKILLS_SRC}/${s}" "${SKILLS_DST}/${s}"
  echo "Installed skill: ${s} -> ${SKILLS_DST}/${s}"
done

STUDIO_ROOT="${AI_VIDEO_STUDIO_ROOT:-${HOME}/AI_Video_Factory}"
mkdir -p \
  "${STUDIO_ROOT}/01_IP角色库" \
  "${STUDIO_ROOT}/03_项目工程_Projects" \
  "${STUDIO_ROOT}/05_批量工厂_Factory" \
  "${STUDIO_ROOT}/00_知识库_长期进化/L3_拆片观察池_Staging" \
  "${STUDIO_ROOT}/.locks"

echo ""
echo "All 4 skills installed cleanly into ${SKILLS_DST}"
echo "Studio workspace initialized at ${STUDIO_ROOT}"
echo "Run stack check: python3 \"${SKILLS_DST}/viral-video-pipeline/scripts/run_antigravity_loop.py\" --check-stack"
