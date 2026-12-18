# Rajant Telemetry Bridge

Rajant BreadCrumb 3대의 상태·무선 링크·GPS·전원 정보를 저지연으로 수집하고, 후속 단계에서 독립 지도 UI 및 선택적 ROS 2 Topic으로 연결하기 위한 연구실 개발 저장소.

> 현재 단계: BC|Commander 연결 성공. BCAPI 직접 수집 및 최신 펌웨어 호환성은 아직 검증 중. ROS 2 Publisher와 지도 UI는 미구현.

## 1. 개발 환경 및 확인된 사실

| 항목 | 확인 내용 |
|---|---|
| Host | Ubuntu 데스크탑 |
| 현재 연결 장비 | AG1-5250M, 펌웨어 11.31.1_b9 |
| 관리 프로그램 | BC\|Commander 11.32.1 |
| 네트워크 | 공유기/유선 LAN, IPv6 link-local 관리 세션 연결 성공 |
| 유선 ping | RTT 평균 약 0.449 ms (초기 2회 응답, 손실 0%; 메시 무선 구간이나 BCAPI 지연 측정값은 아님) |
| 장비 로그인 | Rajant 자체 계정으로 인증 후 Connected 확인 (자격증명 저장 금지) |
| BCAPI Explorer | state, model, rules, meta, sups 최상위 항목 관찰 |
| 일반 업데이트 설정 | General Update Interval 0~3600 s; 0은 자동, 1초 설정 후 재로그인 필요 |
| Antenna Tune | AG1 문서상 Signal/SNR/Cost 1 Hz 갱신; 더 높은 주파수 지원 여부 미확인 |
| 목표 구성 | Rajant 3대, GPS 위치 지도 및 향후 ROS 2 연동 |

## 2. 아키텍처

```mermaid
flowchart LR
  A["AG1/ES1 노드 1~3"] -->|"BCAPI / TCP-TLS"| B["직접 수집 client"]
  B --> C["프레이밍 / Protobuf parsing"]
  C --> D["타임스탬프 / 필수 필드 추출"]
  D --> E["터미널 (1차)"]
  D -.-> F["ROS 2 Publisher (후속)"]
  D -.-> M["독립 Map UI (ROS 2 불필요)"]
  F -.-> G["ROS 2 소비 노드 / 로깅"]
  A --> H["BC Commander (설정·검증용 별도 세션)"]
```

- **직접 수집 우선:** Commander는 관리 GUI이고 펌웨어가 통신을 수행한다. 자체 인증 및 수신 client를 구동하는 데 Commander는 필수 아님.
- **GUI 경유 대안:** BC|Commander의 Mesh Snapshot 기능은 시점별 저장·진단용. 실시간 외부 스트리밍, Explorer 전체 MD 내보내기, 현재 버전 CSV 범위는 미확인. GUI 스크래핑을 1차 경로로 사용하지 않는다.
- **공식 중계 서비스 대안:** Rajant → BC|Connector → BC|Commander / BC|Enterprise. 기본 장비 BCAPI TCP 2300, 탐색 UDP 35057, Connector API TCP 23000, metrics TCP 23002. 사용자 정의 client의 Connector 인증·metrics 호환성은 미확인.
- 최초 연결 성공 이후에는 관리 세션을 재사용하고, 신규 메시지를 수신한 즉시 처리한다. 세 장비의 업데이트를 기다려 배치화하지 않는다.

## 3. 필수 데이터 명세 (현 시점 최소 후보)

아래 경로는 2023년 공개 Protobuf 스키마에서 확인한 후보이며, 실제 최신 펌웨어에서의 값 존재·단위·스케일은 GUI와 직접 수신 결과를 대조해야 한다.

| 데이터 | 후보 필드/출처 | 단위/처리 |
|---|---|---|
| Node ID | 장비 serial / encapId | 문자열/정수, 노드 식별 |
| Radio ID | state.wireless[].key / name | 라디오별 구분 |
| Peer ID | state.wireless[].peer[].mac / encapId | 방향성 링크 구분 |
| 연결 상태 | peer 존재 / enabled / age / heartbeat | 단순 enabled를 실시간 연결 상태로 오인하지 말 것 |
| 신호 세기 | state.wireless[].peer[].signal | dBm 후보, 스케일 확인 |
| SNR / RSSI | peer[].rssi, radio noise 등 | SNR 단위 dB; rssi와 SNR의 정의·스케일 확인; 검증 없이 동일시하지 말 것 |
| 송신 출력 | peer[].txpower / wireless[].txpower | dBm 후보; 송신 방향 및 단위 확인 |
| 링크 전송률 | peer[].rate | Mbps 후보; PHY rate와 실제 throughput 구분 |
| 사용 채널 | wireless[].channel | 채널 번호 |
| GPS 위치 및 유효성 | state.gps | 위도·경도, fix/유효 여부, 타임스탬프 |
| 배터리 | state.battery / system.sensors (지원 확인) 또는 외부 Smart BMS | SOC(%), 필요하면 전압·전류 별도 |
| 데이터 수신 시간 | 호스트 monotonic 시계 | 수신→처리 지연용 ns→ms |
| 원본 통계 시간 | statsTimestampMillis (있을 때) | 장비 시계 의미·동기화 검증 |

### 선택 또는 제거 대상
- 선택: link cost, noise, 채널 busy 비율, 통계 카운터 변화량(실제 throughput, 오류/드롭), Uptime/최소 health 정보.
- 제외(1차): 모든 ARP/ND/진단 로그·세부 하드웨어·설정·보안·파일 전송 데이터. raw 전체 스키마는 참고만 한다.
- 통계 카운터는 샘플 차분과 시간 차분으로 계산할 수 있지만 재부팅/리셋에 주의. 개별 카운터를 E2E 손실률로 해석하지 않는다.
- 링크는 node_id + radio_id + peer_id의 방향성 단위로 분리. 3개 노드가 항상 모두 연결된다고 가정하지 않는다.
- GPS 지도는 후속 별도 모듈. AG1은 USB GPS 지원; GPS 모듈 및 fix 상태 검증 필요. 외부 배터리 SOC는 DC-DC 뒤 입력 전압만으로 추정하지 않으며 Smart BMS 필요 여부를 확인한다.

## 4. BC|Commander 간단 사용 매뉴얼

1. Rajant와 PC를 같은 LAN에 연결하고 전원·Ethernet 상태 확인.
2. `ip -br addr`, `ip -6 neigh`, `ip route`로 인터페이스·네트워크 진단. IPv6 link-local ping은 해당 인터페이스를 지정.
3. File → Preferences → BreadCrumb Discovery → Both. Mesh → Scan for BreadCrumbs.
4. BreadCrumb Table의 헤더 우클릭 → Connection Status 활성화. 장비 행 우클릭 → Login. 장비 관리 계정 사용(Host sudo와 별개).
5. Connected 표시 및 Last Update, Details → Radios/Ethernet, Peers, Clients, Topology View 확인.
6. View → BCAPI Explorer. state 아래 wireless, instamesh, fastPeerUpdate, gps, battery, system, wired 확인. Path 표시로 필드 경로 파악.
7. File → Preferences → BCAPI에서 General Update Interval = 1초를 시험하고 재로그인. GPS/Alert는 필요에 따라 설정. 1Hz 실제 신선한 샘플 보장은 아님.
8. 두 번째 이상의 노드에서 Peers → 무선 peer 행 우클릭 → Antenna Tune으로 Signal/SNR/Cost 대조. 연결된 peer가 없다면 RF 링크 데이터가 나타나지 않을 수 있음.
9. File → Save Mesh Snapshot As는 진단 저장. 설정 변경 및 초기화/펌웨어 변경은 사전 승인 없이 수행하지 않음.

## 5. 1차 검증 및 성능 목표

**목표: 터미널에서 최신 상태를 가능한 한 낮은 software overhead로 수신/표시.** 데이터 생성·전송·처리 지연은 각각 다름.

- 최초 구현: read-only 인증, 상태 조회, 실제 필드 path/type 확인.
- 이후: persistent TCP/TLS, 정상적인 메시지 프레이밍(부분 수신/다중 메시지), 비동기 또는 전용 수신 루프, 타임아웃·재연결.
- 2023 스키마에 watchRequest.watchObject[].messagePath/interval, watchResponse.state가 존재. push 구독 의미/단위 및 현재 펌웨어 동작을 확인하고 가능한 경우 사용. `get_state`의 반복 호출과 ping은 실험 기준선으로만 사용.
- 지표: 수신 간격 분포, 실제 신규 측정 간격, 수신→파싱→처리→출력 시간 p50/p95/p99, 누락/재연결. 호스트 monotonic으로 구간 시간을 재고 장비 timestamp는 동기화된 경우에만 end-to-end age 계산.
- 처리 지연 초기 목표 p95 ≤ 5 ms (가설/목표이며 실측 아님). 1 Hz 원본 데이터는 빠르게 전달해도 1ms 간격으로 새 측정값이 생기지 않음.
- 압축·배치 전송·지도·ROS 2는 초기 단계에서 제외. 예시로 노드당 1 KB×3대×1 Hz=약 3 KB/s(실제 크기 미측정). 저용량 텔레메트리에는 추가 압축 이득이 작음.
- 터미널/UI 출력과 수신을 분리해 출력 지연으로 수신이 막히지 않게 설계. 생산 시스템에서 bounded queue / latest-value 정책 고려와 누락 집계.
- 장비 1대부터 성공 → 2대 peer 데이터 → 3대 동시 수신 → 장시간 재연결 시험 → 독립 지도 UI → 필요할 때 ROS 2 어댑터.
- 낮은 지연이 필요한 제어는 별도 E2E RTT/손실/데이터 age 측정 검토. 관리 데이터만으로 로봇 안전 제어를 보장하지 않음.

## 6. 제공 검사 도구

```bash
# 전체 공개 스키마를 구버전 패키지에서 오프라인으로 생성 (입력 디렉터리 필요)
python3 tools/bcapi_schema_export.py /path/to/rajant_api --output BCAPI_schema.md

# read-only 실장비 검사 (구형 API 및 Python 3.11 권장; IPv4-only)
# 독립 venv에서 고정된 패키지/의존성 검토 후 설치
python3 -m pip install 'rajant-api==0.1.1'
python3 tools/bcapi_live_fields.py --host <reachable-device-ipv4> --samples 5
```

장비 계정은 프롬프트로 입력. 검사 스크립트는 상태의 필드명/타입만 기록하고 값을 저장하지 않음. 기존 라이브러리는 IPv4 AF_INET, 구형 ssl.wrap_socket, 매번 ping, 단일 recv를 가정하므로 현 IPv6 link-local 환경 및 최신 Python에서는 수정 필요. TLS 인증서 검증, 실제 메시지 framing, 호환성, 예외처리를 검토하기 전에는 운영 코드로 사용하지 않는다. 구버전 디코더에 없는 새 필드는 목록에 누락될 수 있다.

## 7. 파일 및 출처

- `AGENTS.md`: IDE agent 개발 지침 및 완료 기준.
- `docs/BCAPI_2023_schema.md`: 기존 2023 Protobuf 정의의 전개된 전체 필드 경로(9,313개 경로, 219개 자료형, 중복·설정/명령 포함). 장비 실측 아님.
- `tools/bcapi_schema_export.py`: 스키마 추출기(외부 모듈 실행 없음).
- `tools/bcapi_live_fields.py`: 구형 비공식 API 기반 read-only 호환성 검사(실장비 검증 전).

### 참고 문서

- [Rajant AG1 Cardinal Guide](https://rajant.com/wp-content/uploads/2024/04/AG1-Guide_02_29_24-new.pdf)
- [Rajant AG1 사양서](https://rajant.com/wp-content/uploads/2023/12/Cardinal_SpecSheet_rev_121423.pdf)
- [BC Commander 제품 사양](https://rajant.com/wp-content/uploads/2025/07/Rajant_DataSheet_BCCommander-070125.pdf)
- [Rajant 공식 FAQ](https://rajant.odoo.com/)
- [Rajant 공식 지원 포털](https://secure.rajant.com/)
- [기존 Python API](https://github.com/MrTwister96/rajant-api), [PyPI](https://pypi.org/project/rajant-api/) — v0.1.1, 2023-08-06. 원본 [commit ee09d968](https://github.com/MrTwister96/rajant-api/commit/ee09d96830c42f6a1cec13e35b32d77c9da99095). 원본 프로젝트 라이선스 표기 CC BY-NC 4.0; 연구 용도 검토, 기업 납품/상용화 시 권한 확인.

### 안전 및 보안
비밀번호, 키, 실장비 serial / IP, 스냅샷 내부 값은 저장소에 커밋하지 않는다. 초기 인증 정보가 설정되어 있는 장비는 독립된 시험망에서만 검증하고 현장 배치 전 담당자와 보안/국가 및 주파수 설정을 검토한다. 장비 관리 권한은 필요한 범위만 사용.

## 8. 지도 시각화 (후속 단계, ROS 2 불필요)

**사용자 확정 방향:** 3대의 Rajant를 약 50 m 간격으로 배치할 때 위치 오차 약 5 m이면 충분하며, 지도는 먼저 ROS 2 없이 독립 코드 기반 프로그램으로 구현한다. RTK GPS는 현재 요구하지 않는다. GPS 실제 정확도는 수신기 및 주변 환경에 좌우되며, 위경도 자릿수는 실제 정확도와 동일하지 않다.

- 보통 개방된 환경에서 일반 GPS의 위치 오차가 약 5 m 수준이지만 건물·수목 등으로 악화될 수 있다. AG1의 실제 GPS 수신기와 fix 상태는 미검증.
- WGS84 위도/경도는 float64로 유지. 부산 위도에서 소수점 5자리의 표현 간격은 약 1.11m(위도), 0.91m(경도). 지도 표시 정확도가 그 수준이라는 의미는 아님.
- 지도 기본 구현 후보: **Leaflet + OpenStreetMap** (개발용, 공개 타일 정책 및 attribution 준수; 인터넷 필요). 3대 위치 마커, GPS 오차 반경(정확도 추정이 있는 경우), 방향 별 무선 링크 색상, 신호·전송률·배터리 상태, 데이터 age 및 stale 표시.
- 지도 타일은 최초 로딩/팬/줌에 필요한 만큼만 갱신. 텔레메트리는 마커와 선만 변경. 지도 로딩 및 UI는 저지연 수집 루프와 독립 실행하고 bounded/latest-value 전달 사용.
- 대안: Google Maps JavaScript API (일반적으로 API key 및 Google Cloud 결제 설정 필요). Google Maps Embed API는 무료이나 이 프로젝트의 여러 실시간 사용자 정의 마커·링크 표시에는 적합하지 않음.
- API 키는 저장소에 커밋하지 않으며 Google 사용 전 quota, 키 제한, 과금 및 이용약관 확인. 지도 공급자를 교체할 수 있도록 UI 모듈 분리.
- 공개 OSM 타일은 대규모/오프라인 다운로드용이 아니며, 현장 오프라인 사용이 필요해지면 허용된 자체 타일 공급 또는 정적 지도 등 별도 검토.

```mermaid
flowchart LR
  N["Rajant telemetry collector"] --> M["Latest state / local API or WebSocket"]
  M --> U["HTML + JavaScript + Leaflet"]
  T["OSM / Google Maps (basemap)"] --> U
  N -.-> R["Optional ROS 2 adapter"]
```

참고: [GPS Accuracy](https://www.gps.gov/gps-accuracy), [Leaflet Quick Start](https://leafletjs.com/examples/quick-start/), [OSM Tile Usage Policy](https://operations.osmfoundation.org/policies/tiles/), [Google Maps JavaScript API Usage and Billing](https://developers.google.com/maps/documentation/javascript/usage-and-billing). 지도 코드는 아직 구현하지 않음.

## 9. 집/연구실 IDE 시작: 기존 rajant-api 참조 설치

기존 공개 라이브러리는 [GitHub 원본](https://github.com/MrTwister96/rajant-api/tree/main#installation) / [PyPI v0.1.1](https://pypi.org/project/rajant-api/0.1.1/) (2023-08-06)에서 제공된다. 이 패키지는 **BCAPI 인증과 상태 조회를 실험하기 위한 참고 구현**이지 최신 IPv6 및 저지연 동작이 검증된 운영 코드가 아니다.

### 9.1 프로젝트 Clone / 독립 환경

```bash
git clone https://github.com/sg6290a-creator/rajent.git
cd rajent
# Python 3.11이 설치된 경우에만 아래 명령 사용 (Ubuntu 24.04 기본 3.12와 분리).
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install 'rajant-api==0.1.1'
python -m pip show rajant-api
python -c "from rajant_api import Breadcrumb; print('import OK')"
```

원본 setup.py에 명시된 의존성: grpcio==1.56.2, grpcio-tools==1.56.2, protobuf==4.23.4. 패키지 설명은 Python 3.6~3.8 문구를 담고 있고, 3.11 추천은 구형 ssl API를 시험하기 위한 호환성 가설이다. 설치 및 import가 사용자 환경에서 실제 성공하는지 확인할 것. 실패 시 시스템 Python을 다운그레이드하지 말고 독립 환경의 오류를 기록한 후 현대화한다. grpcio 의존성 존재가 BCAPI 자체의 gRPC 사용을 의미하지는 않는다.

### 9.2 원본 코드를 별도로 열어 분석 (필요 시)

```bash
# 현재 프로젝트 밖에서 별도 clone. 이 프로젝트에 원본을 복사하거나 submodule로 추가하지 않음.
git clone https://github.com/MrTwister96/rajant-api.git ../rajant-api-reference
cd ../rajant-api-reference
git checkout ee09d96830c42f6a1cec13e35b32d77c9da99095
```

확인할 부분: `rajant_api/__init__.py` (Breadcrumb 인증, socket, get_state); `helper_functions.py` (BCAPI framing/packing); `Message_pb2.py`, `State_pb2.py` (Protobuf schema). 원본은 매 요청마다 ping하며 AF_INET 소켓과 구형 SSL을 사용하고 하나의 recv가 전체 메시지라고 가정하므로 운영 저지연 구현에 그대로 사용하지 않는다.

오프라인에서는 장비 없이 스키마 추출, 소스 분석, 프레이밍 테스트를 시작할 수 있다. 실제 read-only 검사(IPv4 도달 가능 및 VIEW 인증 정보가 있을 때만):

```bash
python tools/bcapi_live_fields.py --host <device-ipv4> --samples 5
```

### 9.3 연구실 Rajant에 집에서 접근할 경우

- 집 PC에 장비가 직접 연결되어 있다면 로컬 네트워크에서 먼저 연결·인증을 시험.
- 장비가 연구실 LAN에 있고 기존에 허가된 원격 SSH/VPN이 구성되어 있다면 그 경로로 **연구실 수집 PC에 접속해 코드를 실행**한다. 로컬 IDE의 Remote SSH를 사용할 수 있음. IPv6 link-local 주소는 라우터 밖으로 직접 전달되지 않는다. 원격 연결 구성 여부·접근 권한은 별도 확인.
- 공개 인터넷에 Rajant 관리 포트 2300을 노출하지 않는다. 장비 IP와 인증 정보를 Github에 기록하지 않는다.
- 실장비 연결 불가 상태라면 오늘은 설치, 스키마 확인, 테스트 설계 및 mock 데이터 생성까지만 수행. 실제 수집 성공·갱신 주기는 연구실/장비 연결 상태에서 측정한다.

