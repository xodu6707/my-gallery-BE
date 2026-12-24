# My Gallery AWS 첫 배포 순서

서울 리전의 소규모 포트폴리오 기준 제안이다. 비용 승인 전에는 리소스를 만들지 않는다. 현재 준비된 범위는 GitHub Actions 자동 배포와 [서버 Compose](../compose.aws.yaml)까지다. AWS 계정 연결과 운영 반영은 아직 없다.

## 1. 배포 전 해결할 조건

- **운영 S3 검증 전에는 두 저장소 모두 AWS_CD_ENABLED를 켜지 않는다.** PhotoStorage.kt의 S3MockStorage는 aws 프로필에서 제외되므로 현재 운영 API는 기동에 실패한다. AWS SDK의 인스턴스 역할 인증으로 StoragePort의 PUT/GET/HEAD/DELETE를 구현하고 운영 프로필로 기동을 확인한다.
- [인증](AUTH.md)과 [사진](PHOTOS.md) 통합 검사를 격리 환경에서 실행하고 별도 테스트 버킷에서 업로드, 조회, 삭제, 다른 사용자 접근 거부를 확인한다. 이 조건 전에는 아래 서버를 외부에 열지 않는다.
- AWS 루트 MFA와 비용 알림을 설정한다. [계산기](https://calculator.aws/)에서 EC2 Linux x86 t3.medium 730시간, gp3 30GB, 공인 IPv4 한 개, RDS PostgreSQL 17 Single-AZ db.t4g.micro 20GB를 출발점으로 비교한다. 가용 사양 확인 후 S3 원본·파생본, PC 다운로드 트래픽, ECR, 백업, 로그, DNS와 메일 비용도 더한다. 예산 알림은 과금 상한이 아니다. 실험 종료 시 인스턴스와 DB 외에 남은 볼륨·스냅샷·주소·이미지도 확인한다.

## 2. 이미지 발행만 먼저 검증

1. ECR → Private repositories에서 gallery-api, gallery-ingest, gallery-web을 태그 변경 불가로 만든다. ECR은 배포용 Docker 이미지 저장소다. 사진은 S3에 둔다.
2. IAM → Identity providers에서 GitHub OIDC 공급자 https://token.actions.githubusercontent.com 과 audience `sts.amazonaws.com`을 확인한다. OIDC는 GitHub 실행 신원을 AWS가 확인하고 임시 권한을 주므로 액세스 키를 저장할 필요가 없다.
3. 각 GitHub 저장소 Settings → Environments에서 `ecr` 생성 후 배포 브랜치를 main으로 제한한다. IAM에서 저장소마다 웹 자격 증명 역할을 만든다. 신뢰 정책에서 해당 공급자의 `sts:AssumeRoleWithWebIdentity`에 대해 aud와 sub를 StringEquals로 고정한다. 기존 형식의 sub 예시는 `repo:xodu6707/my-gallery-BE:environment:ecr`와 `repo:xodu6707/my-gallery-FE:environment:ecr`이다. **ID 포함 형식인 저장소는 실제 owner/repo ID를 포함한 값으로 교체한다.** 환경 기반 sub에는 브랜치가 없으므로 GitHub 환경 제한이 필수다. [GitHub 신뢰 정책 안내](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
4. [ECR 발행 정책 예시](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-push-iam.html)에서 GetAuthorizationToken만 전체 리소스로 두고 나머지는 BE 역할에 api·ingest, FE 역할에 web 저장소 ARN만 허용한다. 서버 변경 권한은 제외한다. 각 환경 Variables에 해당 역할 ARN을 `AWS_ROLE_ARN`으로 등록한다.
5. 변경 병합 후 각 Actions → CI → Run workflow → main → publish 체크. PR·일반 push는 항상 검사만 한다. 별도 발행 작업이 검증한 이미지 파일을 받아 올린다. 실패 시 전체 워크플로를 다시 실행한다. 전체 재실행 시 시도 번호가 바뀌므로 일부만 올라간 이전 세트와 섞지 않는다. Summary의 태그와 ECR의 이미지 digest(내용 해시)를 대조하고 세 URI를 한 릴리스로 기록한다.

## 3. 서버 만들기

1. VPC에 인터넷 게이트웨이로 라우팅되는 공개 서브넷과 서로 다른 가용 영역의 DB용 비공개 서브넷 두 개를 준비한다. EC2는 공개 서브넷에 둔다. 보안 그룹은 HTTPS 443과 인증서용 80만 공개하고 SSH는 닫는다. RDS는 public access 끄기, DB 서브넷 그룹 지정, 5432 출처를 EC2 보안 그룹으로 제한한다. 암호화와 자동 백업을 켜고 gallery DB와 전용 사용자로 연결을 확인한다.
2. S3 버킷은 [퍼블릭 액세스 차단](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html) 전체 활성화, 기본 암호화 확인. EC2 역할은 해당 객체 경로의 GetObject/PutObject/DeleteObject, 세 ECR 저장소 pull, 지정 비밀 읽기, SSM 관리 권한만 부여한다. HEAD 누락 시 ListBucket 권한에 따라 403이 올 수 있으므로 403을 무조건 누락으로 처리하지 않는다. IMDSv2 필수, 컨테이너의 역할 접근과 불필요한 컨테이너의 메타데이터 접근 차단을 검증한다.
3. Ubuntu LTS x86_64 EC2에 역할을 연결하고 SSM Agent와 외부 HTTPS 통신을 확인한다. [Session Manager](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html)로 접속하면 SSH 포트 없이 관리할 수 있다. Docker Engine과 Compose 플러그인, AWS CLI, 호스트 Nginx를 준비하고 `docker compose version`, `aws sts get-caller-identity`로 확인한다.
4. 도메인 A 레코드를 고정 주소에 연결한다. 호스트 Nginx에 TLS 인증서와 갱신을 설정하고 HTTP는 HTTPS로 전환한다. HTTPS 요청은 127.0.0.1:15173으로 전달하고 본문 제한 51m, 읽기 제한 180s 이상으로 맞춘다. 내부 web Nginx가 /api/를 api:8080으로 보낸다. 두 프록시의 인증 링크 쿼리·토큰 로그를 차단한다. DB, ingest, ComfyUI는 외부 포트를 열지 않는다.

## 4. 첫 반영과 복구

서버 /opt/gallery에 Compose 파일을 두고 Secrets Manager 등에서 읽은 값을 저장소 밖 /etc/gallery/runtime.env에 권한 600으로 구성한다. Compose의 필수 변수명을 그대로 쓴다. 이미지 변수는 스크립트가 지정한다. DATABASE_URL에 RDS CA를 신뢰하도록 설정한 JDBC URL과 sslmode=verify-full, PUBLIC_URL에 HTTPS 주소, INGEST_TOKEN에 임의의 32바이트 이상을 인코딩한 문자열을 쓴다. SMTP는 587 STARTTLS와 검증한 발신자를 준비한다.

## 5. GitHub Actions 자동 배포 활성화

1. EC2에 curl, jq, flock, AWS CLI v2, Docker Compose v2와 ENV_VAR 보간을 지원하는 최신 SSM Agent를 설치한다. [deploy.sh](../deploy/deploy.sh)와 compose.aws.yaml을 /opt/gallery에 root 소유로 배치하고 deploy.sh는 chmod 750으로 설정한다. 이 두 파일 자체의 변경은 별도 검토 후 서버에 갱신한다.
2. Systems Manager → Documents → Create command document에서 [GalleryDeployBackend](../deploy/GalleryDeployBackend.yaml)와 [GalleryDeployFrontend](../deploy/GalleryDeployFrontend.yaml)를 각각 확장자를 뺀 이름으로 등록한다. 문서는 이미지 태그만 받는다. 임의 명령 실행 권한은 GitHub에 주지 않는다.
3. 두 저장소에서 production 환경을 만들고 main만 허용한다. 각 환경 Variables에 EC2_INSTANCE_ID와 AWS_DEPLOY_ROLE_ARN을 지정한다. 자동 실행하려면 수동 승인 규칙을 두지 않는다. 2절처럼 production 환경용 OIDC 역할을 각각 만든다. sub의 환경은 production이다. ssm:SendCommand는 해당 저장소의 문서 ARN과 대상 EC2 인스턴스 ARN에만, ssm:GetCommandInvocation은 리소스 *에 허용한다. ECR 역할과 분리한다.
4. 최초 한 번만 2절에서 수동 발행한 BE와 FE 태그를 순서대로 공백 하나로 구분해 /opt/gallery/release.tags 한 줄에 저장한다. 각 URI에서 콜론 뒤의 커밋SHA-실행번호-시도번호만 사용한다. 이후 스크립트가 성공 시 갱신한다. ECR 태그 불변 설정을 유지한다.
5. S3 구현과 DB 백업 확인 후 두 저장소 Settings → Secrets and variables → Actions → Variables에 **저장소 변수 AWS_CD_ENABLED=true**를 설정한다. [릴리스 매뉴얼](RELEASE.md)에 따라 승인된 릴리스를 동기화하면 검증 → ECR → SSM → EC2 순서로 실행한다. 수동 재배포는 main에서 release_tag에 현재 버전을 입력한다. publish만 체크하면 ECR 발행까지만 진행한다. 중단하려면 변수를 false로 바꾼다. 이미 전송한 명령은 별도 확인한다.
6. Actions의 deploy 결과와 Systems Manager → Run Command 기록을 확인한다. [명령 상태 조회](https://docs.aws.amazon.com/cli/latest/reference/ssm/get-command-invocation.html)가 성공해야 배포가 성공한다. 서버는 /login, /api/stack의 DB와 ingest /health를 검사한다. 외부 HTTPS, Secure 쿠키, 업로드·삭제와 권한은 별도 점검한다. 최초 소유자가 없으면 가입 중에만 서버 Compose의 REGISTRATION_OPEN을 true로 변경해 OWNER_EMAIL 인증을 마치고 false로 복원한다. 설정 변경은 BE 배포로 반영한다.

## 6. 동시 배포와 장애 대응

서버에서 flock으로 한 번에 한 배포만 실행한다. 저장소별 실행 번호와 시도 번호가 이전보다 낮으면 거부한다. 워크플로 교체로 번호가 초기화되면 태그 기준을 검토한다. FE는 web만 교체하고 BE는 Nginx가 새 API 주소를 찾도록 web도 재생성한다. 재시작 중 짧은 중단이 있다.

기동 또는 상태 검사 실패 시 직전 이미지로 재기동을 시도하며 Actions는 실패로 표시한다. 최초 실패는 이전 릴리스가 없어 서비스를 중지한다. 서버 중단, 명령 시간 초과, 복구 실패 시 SSM에서 컨테이너와 release.tags를 대조한다. 이전 태그와 로컬 이미지를 보존한다. 정상 배포 후 발견한 결함은 feature 브랜치에서 원인 변경을 revert한 뒤 develop PR과 새 릴리스를 거친다. Flyway의 DB 변경은 이미지 복구로 취소되지 않는다. 하위 호환이 깨졌으면 쓰기를 멈추고 별도 DB로 복원해 차이를 확인한다.
