# Rajant Telemetry Bridge

## 1. 실행 명령어

**실시간 표는 `./ui.sh`, ROS 2 발행까지 함께 하려면 `./ui.sh lab --ros2`를 실행** 아래 명령은 각각 독립적으로 실행

```bash
cd rajent                                # 클론한 저장소 폴더로 이동

./ui.sh                                  # 실시간 표
./ui.sh lab --ros2                       # 실시간 표 + ROS 2
./run.sh lab --ros2                      # ROS 2만 발행
./run.sh lab                             # 직접 구독, JSONL 출력
./run.sh lab --samples 5                 # 5건 수신 후 종료
./run.sh lab --poll --interval 1         # 1초마다 전체 상태 요청
./ui.sh prompt                           # 시작할 때 VIEW 비밀번호 입력
./ui.sh commander                        # BC|Commander 캐시 읽기
./run.sh lab --web 8765                  # 로컬 지도 + HTTP API + JSONL
```

### ROS 2 배포판별 실행

설치한 배포판에 맞는 한 블록만 새 터미널에서 실행한다. `--ros2`는 현재 `ROS_DISTRO`를 우선 사용한다. 환경을 불러오지 않았다면 Jazzy, Humble 순으로 찾는다.

```bash
# Humble / Ubuntu 22.04
source /opt/ros/humble/setup.bash
./ui.sh lab --ros2
```

```bash
# Jazzy / Ubuntu 24.04
source /opt/ros/jazzy/setup.bash
./ui.sh lab --ros2
```

표 없이 발행하려면 두 버전 모두 `./run.sh lab --ros2`를 사용한다. 수집기는 Python 3.12로 유지한다. Humble은 `ros2_humble.py`가 시스템 Python 3.10 발행기를 따로 실행하고, Jazzy는 `ros2_jazzy.py`가 수집기 안에서 발행한다. 두 버전의 토픽 이름과 타입은 `bridge/output/ros2.py`에서 관리한다.

Humble에서 토픽을 확인할 때는 2절의 Jazzy 명령 대신 다른 터미널에서 다음을 실행한다.

```bash
source /opt/ros/humble/setup.bash
export ROS_LOCALHOST_ONLY=1
ros2 topic list -t | grep '^/rajant/'
```

### 다른 PC에서 처음 실행할 때

저장소 루트에서 아래 명령을 실행한다. 기존 PC의 가상환경이나 로그는 복사할 필요가 없다.

```bash
./run.sh install            # Python 3.12 가상환경 생성 및 패키지 설치
./run.sh test               # 선택 사항. 장비 없이 실행하며 openssl 필요
mkdir -p -m 700 .local      # 직접 연결용 설정 폴더
```

- **필수** — [uv](https://docs.astral.sh/uv/getting-started/installation/)를 먼저 설치한다. `./run.sh install`이 `requirements-bridge.txt`의 `protobuf==7.37.1`과 `rajant-api==0.1.1`을 설치한다. 구형 API 패키지에서 스키마만 읽으므로 일반 `pip install -r` 대신 스크립트의 `--no-deps` 설치 방식을 사용한다.
- **선택** — 터미널, JSONL, 지도에는 ROS 2가 필요 없다. `--ros2` 사용 시에만 아래 2절의 ROS 2 환경을 별도로 준비한다. `commander` 모드에서만 BC|Commander 캐시가 필요하다.
- **장비 설정** — 아래 파일은 Git에서 제외된다. `lab`은 세 파일 모두, `prompt`는 주소와 지문만 준비한다.

| 파일 | 한 줄에 넣을 값 |
|---|---|
| `.local/host` | 장비 IP. IPv6 link-local은 주소 뒤에 `%eno1`처럼 실제 인터페이스를 지정 |
| `.local/pin` | 신뢰한 장비 인증서의 DER SHA256 지문 |
| `.local/view.txt` | 실험용 VIEW 비밀번호. `prompt` 모드에서는 필요 없음 |

`.local/`은 권한 700, 안의 접속 정보 파일은 600으로 유지
비밀번호와 장비 주소는 커밋하지 않음
직접 연결은 TCP 2300과 TLS를 사용하며 Commander가 필요 없음

**여러 장비**는 주소와 지문을 같은 순서로 지정
아래 변수에 각 장비의 실제 값을 설정한 뒤 실행
최대 3대까지 지원, 비밀번호는 장비별로 입력

```bash
./ui.sh direct "$IP1" "$IP2" "$IP3" --pin "$PIN1" --pin "$PIN2" --pin "$PIN3"
```

---

## 2. ROS 2 토픽 예시

**검증 환경은 Ubuntu 24.04, Python 3.12, ROS 2 Jazzy**다. [Jazzy 설치 안내](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html)에 따라 ROS 2 APT 저장소를 등록한 PC에서는 아래 패키지를 설치한다. 이미 설치했다면 생략한다.

```bash
sudo apt install ros-jazzy-ros-base ros-jazzy-rclpy ros-jazzy-std-msgs ros-jazzy-ros2topic
```

`ROS_DISTRO`가 비어 있으면 실행기가 Jazzy를 자동으로 불러온다. 다른 배포판은 해당 환경의 `setup.bash`를 먼저 불러와야 한다. [배포판별 Python 버전](https://github.com/ros-infrastructure/rep/blob/master/rep-2000.rst)과 [rclpy 바이너리의 Python 호환 조건](https://github.com/ros2/ros2_documentation/blob/jazzy/source/How-To-Guides/Using-Python-Packages.rst)을 확인한다.

- **Kilted / Ubuntu 24.04** — Python 3.12가 같지만 이 프로젝트에서 실행 검증하지 않았다.
- **Humble / Ubuntu 22.04** — 기본 Python 3.10용 `rclpy`는 현재 Python 3.12 가상환경에 그대로 불러올 수 없다. ROS 2 없이 수집하는 모드는 이 제약을 받지 않는다.

한 터미널에서 `./ui.sh lab --ros2`를 실행하고 다른 터미널에서 아래 명령으로 확인. 두 터미널의 `ROS_DOMAIN_ID`를 맞춤

```bash
source /opt/ros/jazzy/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
ros2 topic list -t | grep '^/rajant/'
ros2 topic echo /rajant/node_123456/wlan0/channel
```

`123456`은 예시다.
목록에서 실제 노드 ID와 인터페이스 이름을 확인
아래 경로 앞에 `/rajant/node_<ID>/`가 붙으며 타입은 `std_msgs/msg` 기준

| 토픽 경로 | 타입 | 의미 |
|---|---|---|
| `serial` | String | 장비 일련번호 |
| `host_ns` | UInt64 | PC 수신 시각, Unix ns |
| `wlan0/channel` | UInt32 | 채널 번호 |
| `wlan0/tx_power` | Int32 | 송신 출력 원시값 |
| `wlan1/noise` | Int32 | 잡음 원시값 |
| `wlan0/stats/rx_bytes`, `wlan0/stats/tx_bytes` | UInt64 | 누적 수신·송신 바이트 |
| `wlan0/stats/rx_packets`, `wlan0/stats/tx_packets` | UInt64 | 누적 수신·송신 패킷 |
| `wlan0/stats/stats_timestamp_millis` | UInt64 | 장비가 기록한 통계 시각, ms |
| `radio_0/peer_<ID>/signal`, `radio_0/peer_<ID>/rssi` | Int32 | 방향별 링크 원시값. ID는 MAC을 우선 사용. |
| `gps/latitude`, `gps/longitude` | String | GPS 원본 문자열. 좌표 형식을 확인한 후 변환. |
| `battery/capacity_percent` | UInt32 | 배터리 잔량, % |

값이 들어온 항목만 발행
구독 변경분을 이전 상태에 합치므로 같은 값이 반복될 수 있음
무선 통계가 새로 측정됐는지는 해당 인터페이스의 `stats_timestamp_millis`로 확인
개별 토픽에 공통 시간 헤더는 없음

---

## 3. 폴더 구조

```text
rajent/
├── run.sh                       # 설치, 수집, 진단, 테스트 실행
├── ui.sh                        # 터미널 표 실행
├── requirements-bridge.txt      # 수집기 패키지 버전
├── bridge/
│   ├── __main__.py              # 입력과 출력을 연결하고 장비별 세션 실행
│   ├── options.py               # 명령행 옵션과 기본값 검사
│   ├── bcapi/
│   │   ├── connection.py        # TCP/TLS 연결과 인증서 지문 확인
│   │   ├── auth.py              # VIEW 비밀번호 입력과 인증
│   │   ├── frame.py             # 프레임 송수신과 압축 해제
│   │   ├── protobuf.py          # Protobuf 바이트와 스키마 읽기
│   │   ├── schema.py            # BCAPI 메시지 타입 구성
│   │   └── subscription.py      # 구독 경로, 순번 검사, 변경분 병합
│   ├── sources/
│   │   ├── direct.py            # 직접 구독, Poll 전환, 자동 재연결
│   │   └── commander.py         # Commander 캐시 변경 감지와 해석
│   ├── telemetry/
│   │   ├── fields.py            # 노드·인터페이스·피어 필드 선택과 카운터 차분
│   │   └── metrics.py           # 수신 시각, 도착 간격, 처리 지연 측정
│   └── output/
│       ├── stream.py            # 출력 큐와 JSONL·표·웹·ROS 2 전달
│       ├── terminal.py          # 터미널 표, 열 너비, 증감 표시
│       ├── ros2.py              # 토픽 이름, 메시지 타입, 발행
│       ├── server.py            # 로컬 HTTP API와 지도 제공
│       └── map.html             # GPS 위치와 방향별 링크 표시
├── tools/
│   ├── bcapi_live_fields.py     # 장비가 보낸 필드명과 타입 확인
│   └── bcapi_schema_export.py   # 공개 스키마의 전체 경로 추출
├── docs/BCAPI_2023_schema.md    # 공개 스키마의 필드 목록
├── tests/                       # 통신, 변경분 병합, 화면, 진단 도구 시험
├── .local/                      # 로컬 접속 정보와 진단 자료, Git 제외
└── runs/                        # 별도로 기록한 실험별 설정과 측정값, Git 제외
```

---

## 4. 데이터와 기능 추가

**수집할 값은 `fields.py`에서 고르고 표시하거나 발행할 곳만 수정** 데이터 하나마다 파일을 만들 필요는 없음
