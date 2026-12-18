# Rajant Telemetry Bridge

Rajant BreadCrumb 3대의 상태·무선 링크·GPS·전원 정보를 저지연으로 수집하고, 후속 단계에서 ROS 2 Topic 및 지도 UI로 연결하기 위한 연구실 개발 저장소.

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
  F -.-> G["Map UI / 로깅 / 소비 노드"]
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
- 장비 1대부터 성공 → 2대 peer 데이터 → 3대 동시 수신 → 장시간 재연결 시험 → ROS 2 및 지도 모듈.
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
