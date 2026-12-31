# ClassDesk 전체 기술·제품 감사

2026-12-03 KST · 기준 main `e2c65b29f59c40533ffa3a74acfa437ebe6f058c` (v199) · 문서 제안

## 결론

P0는 백업 복원과 동기화의 실패 복구, 권한 경계 검증, 릴리스 검사 정비다. P1은 현재 평가·수업 운영을 유지하면서 학생별 워크시트 준비를 연결하는 것이다. 현재 사용 중인 단일 운영자 앱의 저장소 및 배포 구조는 유지하는 전제로 계획했다.

- [PR #74](https://github.com/amber67-git/classdesk/pull/74)는 병합됐다. 마지막 head `5eba9b3d96f428412a05e92ed64c1423b3e2f402`와 기준 main 트리 차이 없음. CSV의 ID 우선·미매칭 시 거부 및 영역별 판단 시점 값 캡처가 반영됐다. 이 두 건은 재수정 대신 회귀 검사 대상으로 넘긴다. Overall 의미 문제는 남아 있다.
- [PR #75](https://github.com/amber67-git/classdesk/pull/75)는 열린 Draft다. head `95605136569bbbc0867479a01fb1687889510be6`에서 validate를 실행해 추적된 `CLAUDE.md` 차단을 재현했다. 공개 팀 안내는 허용된 파일명에 두고 기존 차단은 유지한다. 실패는 파일명 정책 위반을 증명하며 해당 문서 내용의 개인정보 여부를 의미하지 않는다. [실패 실행](https://github.com/amber67-git/classdesk/actions/runs/46922873406)
- 이 제안은 최신 main에서 독립적으로 작성했다. #75의 업무 원칙을 참조하며 기존 PR에 수정 커밋을 추가하지 않았다.

## 기능, 운영 흐름과 중복

아래 운영 흐름은 메뉴·코드·Guide에서 재구성했다. 실제 사용 빈도, 화면 전환 횟수와 처리 시간은 관찰하지 않았다.

| 화면 | 소스에서 확인한 기능 | 업무 흐름과 개선 후보 |
|---|---|---|
| Dashboard | 일정·재정 요약, 할 일, Google Calendar 연동 진입점 | 오늘 일정 → 수업 카드. 월말 금액은 Payments와 동일한 수업 발생·상태 규칙으로 비교한다. |
| Students | 학생·시간표·수업 파트·수업 그룹·보관 | 최초 등록 뒤 개별 편집, 시험 시작 레벨, Levels Overall에서 같은 그룹에 닿을 수 있다. 변경 의도를 드러내고 API·저장 규칙을 공유한다. |
| Classes | 정규·추가 수업, 출결·취소·기록, 숙제와 읽은 책, 메모 | 지난 수업과 숙제를 다음 준비에 재사용한다. 일정 변경과 기록 정정은 별개 이벤트로 다룬다. |
| Reading / Reports | 수업 독서 기록 집계, 기간별 리포트·학부모 문안 | 학생·기간 선택을 재사용한다. 평가 리포트와 수업 리포트는 목적이 다르므로 전송 전 미리보기를 공유한다. |
| Payments | 월별 수업료, 수납·미수, 별도 수입, 문구 템플릿, PIN | 수업 기록 → 정산 → 안내 초안. 금액 추정·입금 확정 및 전송은 교사 확인을 유지한다. |
| Level test | 적응형 읽기, 종이 시험지와 답 입력, 영역 평가, 최종 확정, 그룹 요약, 리포트, CSV·Levels | 기존 평가·보고서 재사용. 증거가 없는 영역은 미설정. 테스트 결과와 수업 배치의 변경 경로를 명확히 표시한다. |
| Curriculum | 주차·주제·그룹, 학생·파트 필터, 시트 편집, CSV 미리보기, 월별 안내, 뉴스 자료 | 이번 주 → 학생 선택 → 수업 자료 준비. 그룹 선택을 유지하면서 영역별 자료 추천은 별도 문맥으로 연결한다. |
| Workbooks / Books / Material | 교재·도서·교구 카탈로그, 도서 표지 검색, 학습지 인쇄, 숙제 확인표 | 제목·개인 숙제의 반복 입력을 줄인다. 기존 숙제 가져오기 기능을 활용하고 자료 레지스트리는 ID로 참조한다. |
| Settings / PWA | 언어·통화·시간대·기능·열 설정, 백업·복원, Firebase 로그인, 설치·오프라인 셸 | 장치별 설정과 동기화 설정을 안내에 표시하고 복원 전 적용 범위를 요약한다. |

운영 측정 제안은 가상 수업으로 ① 오늘 수업 준비 ② 기록·숙제 작성 ③ 월말 정산 ④ 평가 결과로 다음 수업 자료 준비를 한 번씩 수행하고 화면 전환, 재입력, 예외를 기록하는 것이다. 자동화 우선순위는 이번 주 자동 선택과 문맥 유지 → 학부모·정산 초안 → 결정적 PDF 추천이다. 메시지 발송, 수납 확정, 평가 확정과 데이터 삭제는 사용자가 결정한다.

## 구조와 데이터 흐름

- 약 20,000줄의 `index.html`에 렌더러, 평가 엔진, 데이터·마이그레이션, 두 언어 Guide를 함께 둔다. GitHub Pages의 무빌드 정적 배포이며 `sw.js`와 manifest가 PWA 셸을 담당한다. 설계·배포 계약은 README, DESIGN 및 CodeRabbit 설정을 함께 본다.
- `mc_*`에 학생·수업·숙제·커리큘럼·교재·도서·교구·할 일·수입·평가·설정을 로컬 저장, `cd_*` 등은 주로 기기 전용이다. Firebase Auth와 Firestore 오프라인 캐시는 브라우저에 남는다. Firestore는 UID별 경로에 컬렉션별 레코드·삭제표시, 구형 청크는 읽기 호환을 유지한다. [index.html L1655](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L1655) · [index.html L4769](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L4769)
- 편집 → 로컬 저장 → 레코드별 `_u` 비교 및 클라우드 업로드 → 다른 장치 적용. 서로 다른 레코드 충돌은 줄지만 같은 레코드 전체가 갱신 단위다. 안정적인 ID와 기존 배열 참조, 시간표 적용일, 정규 수업 삭제표시가 중요하다.
- 결제 계산의 회귀 기준은 Dashboard와 Payments 월합계 일치, 취소 금액 제외·유료 취소 포함, 취소 취소 시 금액 복구, 같은 날 정규·추가 수업 독립, 과거 시간표 적용일 보존이다. [index.html L5288](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L5288) · [index.html L5476](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L5476)

## 위험 등록부

| ID / 우선순위 | 코드에서 확인한 경로 | 영향 및 검증 상태 |
|---|---|---|
| D1 / P0 | 복원은 앱 이름과 data 객체 위주로 검사한 뒤 현재 키를 제거하고 허용 키를 기록한다. 허용 키·컬렉션 완전성·버전의 사전 검사 없이 `cd_restore_pending`을 지정하며 서버에만 있는 레코드를 삭제표시할 수 있다. [index.html L7012](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L7012) · [index.html L19346](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L19346) | 부분·손상 파일이 전체 기준으로 적용될 가능성. 로컬 롤백은 최선 노력이고, 롤백 자체 실패 시 안내가 성공을 단정한다. 합성 장치 재현 대기. |
| D2 / P0 | 최초 서버 콜백은 작업 전에 `syncReconciled`를 세우고 별도로 `syncSettled`를 기록한다. 복원·삭제표시 정리는 전자의 전체 참을 사용한다. 실패 뒤 같은 리스너는 최초 조정을 다시 실행하지 않는다. 업로드는 400개 단위 배치다. [index.html L19271](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L19271) · [index.html L19353](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L19353) · [index.html L1661](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L1661) | 한 컬렉션 실패·지연 중 복원 표지가 정리되거나 일부 배치만 반영될 가능성. 두 재현 모두 가짜 adapter와 emulator에서 확인한다. |
| D3 / P1 | 원격 적용은 레코드 단위 타임스탬프, 저장은 배치 set이다. 일반 업로드 실패 처리에는 상태 문구가 있으나 그 자리의 명시적 지속 재시도 경로는 보이지 않는다. [index.html L18475](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L18475) | 두 장치의 같은 학생에서 서로 다른 변경이 유실될 수 있다. SDK의 일시적 재시도와 앱의 영구 오류 재처리를 구분한다. |
| S1 / P0 | 클라이언트는 UID 경로를 사용하고 결제 PIN은 UI 수준 잠금이다. 배포 규칙·스토리지 규칙·권한 테스트가 기준 트리에 없다. [index.html L1655](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L1655) · [index.html L5025](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L5025) | UID 경로는 인가의 증거가 아니다. 비로그인·다른 UID·사진 접근 차단 등은 미검증이다. 운영 레코드를 조회하지 않고 규칙 사본과 emulator로 확인한다. |
| S2 / P0 | 일부 설정 태그 렌더링에서 입력값을 HTML로 조합한다. 브라우저 키 저장 및 선택한 쓰기 사진 URL의 AI 요청 경로가 있다. [index.html L7059](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L7059) · [index.html L10978](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L10978) · [index.html L11031](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L11031) | 텍스트 렌더링·브라우저 비밀정보·아동 자료의 외부처리를 함께 검토한다. 실제 키·사진·API 호출은 확인하지 않았다. |
| S3 / P1 | JSON 백업에 수납·학생 기록과 커스텀 검색 키가 포함될 수 있고 Firebase Storage의 사진 등은 별도 경로에 존재한다. [index.html L6992](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L6992) | JSON 완전 복구 범위, 미디어 URL 재현, 보유·폐기 기준을 명시한다. 로컬 여러 앱의 동일 origin 저장소 정리 및 기기 분실을 복구 시나리오에 포함한다. |
| L1 / P1 | Overall은 `student.group`을 우선하고 확정된 결과의 불일치에서는 리뷰 플래그를 표시하지 않는다. 시작 시점·커리큘럼·학급 요약의 소비 방식이 다르다. [index.html L9090](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L9090) · [index.html L14114](https://github.com/amber67-git/classdesk/blob/e2c65b29f59c40533ffa3a74acfa437ebe6f058c/index.html#L14114) | 화면 간 불일치는 소스로 확인. 의도와 변경 정책은 소유자 결정. 과거 그룹을 일괄 수정하지 않는다. |

## 검증 증거 및 한계

| 구분 | 결과 |
|---|---|
| 저장소 확인 | 기준 트리, 두 PR 상태와 코드 차이, README·DESIGN·Guide·설정, 리뷰와 CI 설정, 최근 Actions 및 Protect Main ruleset 확인. |
| 실행 | main `node .github/scripts/validate.mjs` 통과. 구문, 버전·Guide, HTML, 번역, manifest, 뉴스 데이터, 추적 금지 파일을 검사한다. #75 별도 worktree에서 추적 금지 검사 실패 재현. |
| 합성 함수 검사 | Node VM에서 소스 함수와 테스트 대역으로 7건 통과. Story 미설정, 소수 단계의 팩 매핑, 잘못된 ID 거부, 동명이인 거부, CSV의 저장 전 대기, 영역 변경 시 본 결과 캡처, 단어 중복 제거와 순서 재현. 브라우저나 통합 저장 검사는 포함되지 않는다. |
| 기존 QA | [#74](https://github.com/amber67-git/classdesk/pull/74) 설명의 기능 테스트 결과는 작성자 보고다. 기준 트리에 재실행 가능한 해당 테스트군이 없다. 저장소의 브라우저 i18n sweep은 별도 수동 스크립트이며 기본 화면 목록에 Level test가 빠져 있다. |
| GitHub 검사 | 기준 main push의 Validate 및 Pages 기록이 성공이다. read-only Validate는 main push, PR, 수동 실행으로 구동. CodeRabbit의 실제 #74 리뷰 확인, Draft는 설정상 자동 리뷰 제외. [ruleset](https://github.com/amber67-git/classdesk/rules/28580699)은 PR과 Validate 필수, 삭제·강제 푸시 제한, 승인 0명, 스레드 해결 비필수다. |
| 미검증 | Chromium 실행 파일 누락으로 브라우저 실행 실패. 화면·인쇄·서비스 워커·모바일·백업 복원·동시 편집·실제 Firebase 규칙과 배포 환경 미검증. Git 이력의 개인정보·비밀 전체 검사 및 실제 업무 관찰 미완료. 운영 데이터, 로그인, API 키, 유료 호출 없이 점검했다. |

다음 작업은 [개발 작업지시서](CLASSDESK_DEVELOPMENT_BRIEF.md)를 따른다.
