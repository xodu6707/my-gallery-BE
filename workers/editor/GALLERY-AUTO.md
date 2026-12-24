# Gallery Auto 사용법

## 갤러리에서 보정하기

1. 이 PC의 **Start-Gallery.cmd**를 실행한다. Docker Desktop, 로컬 갤러리, PC 워커가 시작된다. 워커는 갤러리 전용 ComfyUI가 꺼져 있으면 함께 실행한다. 이 PC는 Windows 로그인 시 Gallery Auto 바로가기가 브라우저 없이 실행된다. 자동 실행을 해제하려면 Win+R에서 shell:startup을 열어 Gallery Auto 바로가기를 다른 폴더로 옮긴다.
2. 최초 한 번 [가입 화면](http://127.0.0.1:15175/signup)에 `owner@example.com` 또는 회원용 `photographer@example.com`을 입력한다. [로컬 메일함](http://127.0.0.1:18027/)에서 인증 링크를 열어 본인이 사용할 테스트 비밀번호를 정한다. 외부로 메일을 보내지 않는다. 이 PC에 접근할 수 있는 다른 사람도 테스트 메일함을 볼 수 있으므로 실제 서비스의 비밀번호를 사용하지 않는다.
3. [사진 관리](http://127.0.0.1:15175/manage)에 로그인하고 촬영 세션을 만든다. **업로드할 사진 자동 보정**을 먼저 체크하고 JPEG 또는 소니 ARW를 선택한다. ARW는 자동 보정을 끄더라도 기본 현상본을 만든다. 첫 실행 시 갤러리 전용 .smoke/raw-libs에 rawpy 0.28.0을 설치한다. 기존 사진은 **AI 보정 요청**을 누른다.
4. 보정 대기 → AI 보정 중 → 보정 완료 순서로 표시된다. **보정본 비교**에서 원본과 AI 보정본을 전환하고 고해상도 보정본을 다운로드한다. 비교 화면의 세로선을 드래그하거나 방향키로 움직인다. 기본은 비공개다. 사진 카드에서 원본 공개, 현상본 공개, 보정본 공개 중 원하는 버전을 선택한다. 게시 후에도 공개 버전을 바꾸거나 비공개로 돌릴 수 있다. 고해상도 다운로드는 소유자만 가능하다. 사진이나 촬영 세션을 삭제하면 보정본도 함께 삭제된다.
5. **Stop-Worker.cmd**는 현재 작업이 끝난 뒤 새 작업 수신을 멈춘다. 이미 실행 중인 ComfyUI와 Docker 컨테이너는 유지된다. 다시 **Start-Gallery.cmd**를 실행하면 대기열을 이어서 처리한다. 전체 로컬 서버 중지는 backend에서 `docker compose -p gallery-editor -f compose.yaml -f compose.editor-local.yaml stop`을 실행한다. 이때도 EDITOR_TOKEN이 필요하므로 아래 명령을 사용한다.

```powershell
$env:EDITOR_TOKEN = [IO.File]::ReadAllText("$env:LOCALAPPDATA/GalleryAuto/editor.key").Trim()
docker compose -p gallery-editor -f compose.yaml -f compose.editor-local.yaml stop
$env:EDITOR_TOKEN = $null
```

### 실행 환경

현재 PC의 Comfy Desktop, Docker Desktop과 캐시된 a6400-stack-smoke 이미지, 로컬 빌드 결과를 사용한다. 웹 15175와 Mailpit 18027은 로컬 전용이다. gallery-editor 프로젝트의 PostgreSQL과 저장소 볼륨은 재시작 후에도 남는다. 백업용 저장소가 아니므로 원본은 별도로 보관한다. 소스를 변경하면 API jar와 frontend/dist를 다시 빌드하고 해당 컨테이너를 재생성한다.

워커는 5초 간격으로 지정된 작업만 요청한다. 별도 워커 키는 사용자 폴더의 %LOCALAPPDATA%/GalleryAuto/editor.key에 저장된다. 키를 공유하거나 저장소에 넣지 않는다. 작업 중 PC가 꺼지면 마지막 갱신에서 5분 뒤 재배정할 수 있다. 네트워크 오류는 자동 재연결하고, 최대 3회 처리 실패 시 사진 카드에서 다시 요청한다. PC는 로컬에 있는 고정 API 그래프만 실행한다. 정상 완료 시 임시 복사본을 지운다. 비정상 종료 시 임시 파일이 남을 수 있다.

기존 Connect-Gallery.cmd는 촬영 세션 전체를 복사하는 초기 실험용이다. 위의 자동 보정과 동시에 실행하지 않는다.

## 이 PC에서 한 장 보정하기

1. backend/workers/editor 안의 **Open-Gallery-Auto.cmd**를 두 번 클릭한다. 갤러리 전용 [ComfyUI](http://127.0.0.1:8189/)가 열린다. Comfy Desktop의 기본 창과 큐는 그대로 유지된다.
2. 왼쪽 Workflows에서 **Gallery-Auto**를 연다. 목록에 없다면 [이 파일](../../workflows/comfyui/Gallery-Auto.json)을 캔버스로 끌어온다.
3. 왼쪽 Gallery JPEG에서 사진을 업로드하고 **Run**을 누른다. JPEG만 지원한다. 오른쪽 노드에서 결과를 확인한다. 처음에는 모델을 GPU에 올리느라 시간이 더 걸린다.
4. 완성본은 갤러리 프로젝트의 `.smoke/comfy/output/GalleryAuto`에 저장된다. 수동으로 올린 입력 복사본은 `.smoke/comfy/input`에 남는다. 원본은 덮어쓰지 않는다.

| 조절값 | 기본 | 사용법 |
|---|---|---|
| correction | 1.0 | 사진의 밝기 분포와 중립색을 보고 노출, 색 균형, 대비, 채도, 선명도를 조절한다. 효과가 강하면 0.5로 낮춘다. |
| bokeh | 0.7 | 배경 흐림 강도다. 인물은 0.7부터, 풍경과 단체 사진은 0부터 시작한다. 둘 다 0으로 해도 sRGB 변환과 JPEG 저장은 수행한다. |

[Depth Anything V2 Small](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/tree/5426e4f0f36572d16453bbda7a8389317b1bef99)은 한 장에서 상대적인 거리를 추정한다. 중앙 부근의 가까운 물체를 기준으로 뒤쪽에만 흐림을 섞는다. 얼굴 인식은 하지 않는다. 화면 가장자리 피사체나 머리카락, 유리, 단체 사진은 확대 확인한다. 잘못 흐려진 경우 bokeh를 0으로 다시 실행한다.

- EXIF 방향 적용, 프로필이 있으면 sRGB 변환, 긴 변 최대 7,680px, 확대 없음. 프로필이 없는 RGB JPEG는 sRGB로 간주한다.
- JPEG 품질 93부터 80까지 낮추고 그래도 크면 가로세로를 90%로 줄여 반복한다. 최종 파일은 40,000,000바이트 미만이며 EXIF와 GPS를 복사하지 않는다. 서버의 원본 업로드 제한은 별개다.
- 모델은 최초 설치 때만 내려받으며 이후 로컬에서 실행한다. ComfyUI는 127.0.0.1에만 바인딩한다. 8189를 외부에 공개하지 않는다.

## 로컬 테스트 기록

[raw.pixls.us](https://raw.pixls.us/)의 CC0 소니 ILCE-6400 자료 3406, 3151을 각각 .smoke/sony-12.ARW, .smoke/sony-14.ARW로 저장하고 배포 SHA-256과 대조했다. 두 샘플 모두 6000×4000으로 현상했다. RAW_INTEGRATION=1과 COMFY_PYTHON으로 frontend/tests/raw-flow.spec.ts를 실행한다. 소유자와 회원 간 접근 차단, 현상과 보정, 슬라이더, 공개 이미지 전환과 취소를 확인한다.

test_batch.py는 샘플 11장을 JPEG로 변환하고 ARW 2장을 함께 올려 3개씩 동시 전송한다. 테스트 서버에 다른 작업이 없는 상태에서만 실행한다. 테스트에 사용한 세션은 종료 시 삭제한다.

## 개발 검증

일회용 테스트 서버는 compose.auth-test.yaml과 compose.editor-test.yaml을 조합한 gallery-auto-local 프로젝트다. 15174와 18026을 사용하며 종료 시 테스트 DB가 초기화된다. 이 환경의 EDITOR_TOKEN은 %LOCALAPPDATA%/GalleryAuto/local.key에 별도로 준비한다. 실제 사진은 넣지 않는다.

- frontend의 auth-flow.spec.ts로 가상 소유자 가입과 인증을 검증하고 photo-flow.spec.ts로 기존 사진 관리 기능을 확인한다.
- COMFY_PYTHON을 ComfyUI 가상환경 python.exe로 지정하고 EDITOR_INTEGRATION=1로 tests/editor-flow.spec.ts를 실행한다. 입력은 .smoke/comfy/input/gallery-chart.jpg다.
- 같은 가상환경에서 test_editor_queue.py를 실행한다. 이 테스트는 격리 DB의 테스트 사진에만 만료 시각을 조정하며 작업 중복, 권한, 재시도, 삭제 경합을 확인한다.
