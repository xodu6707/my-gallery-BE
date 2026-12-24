#!/usr/bin/env bash
set -euo pipefail
sandbox=$(mktemp -d)
trap 'rm -f "$sandbox"/{calls,deploy.lock,deploy.sh,initialized,release.tags,release.next}; rmdir "$sandbox"' EXIT
sed 's|^cd /opt/gallery$|:|' "$(dirname "$0")/deploy.sh" > "$sandbox/deploy.sh"
cd "$sandbox"
grep -q '^cd /opt/gallery' deploy.sh && exit 2
flock(){ :; }
aws(){ echo fake; }
docker(){
  if [[ "$*" == *" up "* ]]; then
    echo "$API_IMAGE $WEB_IMAGE $*" >> calls
    [[ "$API_IMAGE" != *-4-1 ]]
  fi
}
curl(){ echo 'id="root"'; }
jq(){ cat >/dev/null; }
export -f flock aws docker curl jq
sha=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
status=0
bash deploy.sh backend "$sha-2-1" || status=$?
[[ $status == 4 ]]
printf '%s %s' "$sha-1-1" "$sha-1-1" > release.tags
bash deploy.sh backend "$sha-2-1"
bash deploy.sh frontend "$sha-3-1"
status=0
bash deploy.sh backend "$sha-1-1" || status=$?
[[ $status == 3 ]]
status=0
bash deploy.sh backend "$sha-4-1" || status=$?
[[ $status == 1 ]]
[[ $(cat release.tags) == "$sha-2-1 $sha-3-1" ]]
[[ $(wc -l < calls) == 4 ]]
grep -q -- '--no-deps web' calls
tail -1 calls | grep -q "$sha-2-1.*$sha-3-1"
echo 'Deployment simulation passed'
