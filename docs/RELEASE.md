# 갤러리 브랜치와 배포 매뉴얼

프론트와 백엔드는 독립 저장소다. 각 저장소에서 **feature/* → develop → main** 순서를 지킨다. 사람은 main과 develop에 직접 커밋하거나 푸시하지 않는다. 동동드럼의 릴리스 PR, 승인, 스쿼시 병합, 태그, 역동기화 절차를 적용했다. 서버 배포는 갤러리의 ECR과 SSM을 사용한다.

## 최초 설정

1. 각 저장소에서 `git status -sb`와 `git fetch origin`으로 기준을 확인한다. 로컬에 이미 만든 develop이 origin/main과 같고 원격 develop이 없을 때만 `git push -u origin develop`으로 최초 생성한다. 원격에 develop이 생겼다면 먼저 차이를 확인한다.
2. 현재 feature/gallery-service에서 변경 파일을 검토하고 관련 경로만 명시해 커밋한다. `git push -u origin feature/gallery-service` 후 develop을 대상으로 PR을 만든다. 사진, 환경 파일, 개인 설정과 토큰은 제외한다.
3. GitHub에서 squash와 merge commit을 허용하고 병합 후 브랜치 자동 삭제를 끈다. main과 develop의 강제 푸시와 삭제를 차단한다. PR 검사가 한 번 실행되면 프론트는 `build`, 백엔드는 `verify`를 필수 검사로 등록한다. main은 PR과 독립 승인 1명 이상을 요구하고 새 커밋이 올라오면 기존 승인을 취소한다. 관리자도 우회하지 않는다. 승인자가 없으면 릴리스를 보류한다.
4. develop도 PR을 요구한다. 자동 동기화에는 develop 전용 규칙에서만 예외를 가진 GitHub App의 토큰을 `SYNC_TOKEN`으로 사용할 수 있다. 없으면 기본 토큰으로 시도한다. 정책으로 거부되면 아래 동기화 복구 절차를 따른다. main 예외는 두지 않는다.
5. 첫 도입 시 기본 브랜치에 Release가 없으므로 feature PR 병합 후 `develop → main` PR을 직접 연다. 제목은 `[Release] v0.1.0`처럼 정한다. 검사와 승인 뒤 자동화 실행 여부를 확인하고, 실행되지 않은 경우에만 같은 버전명으로 squash 병합하고 아래 복구 순서대로 릴리스와 동기화를 완료한다. 두 저장소 모두 AWS_CD_ENABLED는 비워 둔다.

## 평소 작업

작업 트리가 깨끗할 때 다음처럼 새 작업을 시작한다.

```powershell
git fetch origin
git switch develop
git merge --ff-only origin/develop
git switch -c feature/photo-editor
# 수정과 테스트 후 관련 파일만 git add하고 커밋한다.
git push -u origin feature/photo-editor
```

- feature PR은 develop으로 보낸다. CI와 리뷰를 통과한 뒤 병합한다. 기능 브랜치만 정리한다.
- main과 develop의 push 및 두 브랜치 대상 PR은 검증만 한다. PR 경로 검사는 CI에 포함된다. 실제 직접 푸시 차단은 원격 브랜치 규칙에서 설정해야 한다.

## 정식 릴리스

1. Actions → Release → Run workflow에서 main을 선택하고 `1.2.3`처럼 v 없는 새 버전을 입력한다. 진행 중인 릴리스, 중복 태그, 변경 없음, 동기화 누락을 먼저 정리한다.
2. 기본 토큰으로 PR을 만들려면 Actions 설정에서 PR 생성 권한을 허용한다. 자동 생성 PR의 CI가 대기하면 실행을 승인한다. 필요하면 저장소 한정 Contents 읽기와 Pull requests 쓰기 권한의 별도 봇 토큰을 `RELEASE_PR_TOKEN`으로 등록하거나 같은 형식의 PR을 직접 만든다.
3. `[Release] v1.2.3` PR의 변경 내역을 검토한다. Generate release notes를 해제하면 PR 본문이 릴리스 노트가 된다. 검토 중 develop 병합을 잠시 멈춘다.
4. 최신 커밋 승인과 필수 검사 통과 후 Release가 해당 커밋을 squash 병합한다. 병합 SHA에 GitHub Release와 태그를 만들고 `[Sync] v1.2.3`으로 main을 develop에 병합한다. develop은 삭제하지 않는다.
5. **운영 S3 구현과 검증, DB 백업, AWS 권한 설정 전까지 AWS_CD_ENABLED를 켜지 않는다.** 백엔드의 docs/AWS.md를 따른다. 활성화하면 동기화 성공 뒤 main에서 ci.yml을 호출한다. 다시 검증한 이미지를 ECR로 보내고 SSM으로 배포한다. ecr과 production 환경은 main만 허용한다. 버전 태그와 이미지 식별자는 다르므로 실행 요약의 이미지 태그도 기록한다.

## 실패 복구

- 병합 전이면 필수 검사와 승인 상태를 확인한다. 변경 후에는 새 승인을 받는다.
- 병합 후라면 PR의 병합 SHA와 main을 대조한다. 릴리스가 없을 때만 해당 SHA에 `gh release create v1.2.3 --target <병합SHA> --generate-notes`를 실행한다. 예시 버전과 SHA는 실제 값으로 바꾼다. 기존 태그를 옮기지 않는다.
- 동기화 실패 시 `main → develop` PR을 `[Sync] v1.2.3` 제목으로 열고 **merge commit**으로 병합한다. 충돌이 있으면 develop에서 feature/sync-1.2.3을 만들고 origin/main을 병합해 충돌을 해결한 뒤 develop PR을 merge commit으로 병합한다. main이 develop의 조상인지 확인한다.
- 배포 재시도는 동기화 후 Actions → CI/CD → main에서 release_tag에 현재 main과 일치하는 공개된 정식 릴리스 태그를 넣는다. publish만 체크하면 ECR 발행까지만 수행한다. 이전 버전 배포가 필요하면 feature에서 revert하고 새 버전으로 릴리스한다. DB 마이그레이션은 이미지 복구와 별개다.
