# FE_SPEC.md — FA26AI42 Frontend Handoff Specification

Base specification verified on 2026-11-21; grouped-alert UI extension verified on 2026-11-25. Task 4 extension verified on 2026-11-26. Read the Task 4 extension at the end first: it supersedes the older ungrouped Live/Events presentation and adds Appendix A.15.
Documentation language: English. Application UI language: Vietnamese.

This document specifies a replacement presentation for the existing frontend. It is not authorization to change backend behavior or introduce new product features. Source code and the owner's decisions take precedence over older README claims. UNKNOWN means the repository and owner have not established the requested fact.

The UI implementation is not delivered or certified by this document. Immediate integration is a delivery requirement, verified by Section 11 against the actual returned code.

## 1. Overview and scope

### 1.1 Product

- Project: FA26AI42.
- Display name: `Giám sát an ninh khu dân cư`.
- Purpose: residential surveillance using MP4/RTSP, object detection/tracking, ROI-based intrusion, restricted-area and loitering events, evidence, and guard alerts.
- `admin`: administrator; manages cameras, ROIs, configuration revisions and alert channels.
- `user`: security guard; views live frames/events and handles events.
- Backend authorization is mandatory. Hiding controls is not authorization.
- The repository folder name is historical. This UI is residential security monitoring, not a traffic-fines/ALPR dashboard. Face, plate and voice recognition, drone and mobile-app screens are outside the approved scope.

### 1.2 Actual implemented scope

| Implemented | Not implemented as a functional screen |
|---|---|
| Login/logout/session restore; role guards | Overview statistics and account management screens |
| Latest JPEG plus object/ROI overlay | Role management through the dashboard |
| Event list, SSE updates, detail, snapshot, handling | Statistics, resource-health dashboard, reports, video archive, timeline player |
| Camera create/edit/enable/disable/soft removal | Browser upload/streaming of camera video |
| ROI create/edit/enable/disable/soft removal | User self-registration, password reset, password change, MFA |
| Scoped configuration revision editor | UI confirmation that an AI worker applied a revision |
| Alert-channel create/edit/test/history | Dark-mode switch, mobile app |
| VI/EN for login, shell, route errors, Live, Events and Settings editors | Support for additional interface languages |
| Backend APIs for additional functions exist | Task 8 annotation/evaluation UI does not exist yet |

Do not turn placeholders into fabricated dashboards. Backend user CRUD exists but the current UI does not call it. Whether to implement a complete account-management UI is UNKNOWN and outside this replacement's confirmed scope.

Task 8 decisions already approved: YOLOv10n only, separate event CSV/evaluation JSON, warm-up 30 seconds and benchmark 10 minutes. Video/labels are still awaited, and event matching thresholds are not final. These are future evaluation requirements, not existing frontend pages or endpoints.

### 1.3 Domain vocabulary

| API value | Meaning/UI wording |
|---|---|
| `intrusion` | Unwanted presence of watched groups; event label `Xâm nhập` |
| `restricted` | ROI-specific forbidden groups; event label `Vi phạm vùng cấm`; ROI editor label `Vùng cấm theo nhóm` |
| `loitering` | Presence duration, including moving objects; event label `Lảng vảng`; ROI editor label `Hiện diện quá lâu` |
| `people` | `Người` |
| `two_wheelers` | `Xe hai bánh` |
| `four_wheelers` | `Xe bốn bánh` |
| `LOW/MEDIUM/HIGH/CRITICAL` | `Thấp/Trung bình/Cao/Nghiêm trọng` |
| `active/ended` | AI lifecycle: `Đang diễn ra/Đã kết thúc` |
| `new/acknowledged/resolved/dismissed/false_alarm` | Human handling: `Chưa xử lý/Đã xác nhận/Đã xử lý/Đã bỏ qua/Báo nhầm` |

Model classes are fixed: `0:moto, 1:truck, 2:bus, 3:person, 4:car`.
`person_moto` is a derived semantic association, not a sixth detector class.
Risk bands are 0–24 LOW, 25–49 MEDIUM, 50–74 HIGH, 75–100 CRITICAL. Display the backend score; do not calculate risk in the frontend.

## 2. Stack, environment and immutable technical constraints

### 2.1 Allowed direct dependencies

Use the exact versions in Appendix A's package.json.

| Runtime dependency | Version |
|---|---|
| react, react-dom | 19.3.1 |
| react-router-dom | 7.18.5 |

| Development dependency | Version |
|---|---|
| vite | 8.3.5 |
| typescript | 7.0.2 |
| @vitejs/plugin-react | 6.2.1 |
| vitest, @vitest/coverage-v8 | 5.1.0 |
| jsdom | 29.1.1 |
| @testing-library/react | 16.3.3 |
| @testing-library/jest-dom | 7.0.1 |
| @testing-library/user-event | 14.6.8 |
| @types/react | 19.3.0 |
| @types/react-dom | 19.3.0 |
| @playwright/test | 1.58.2 |

Node: 24.x, verified 24.12.0. npm: 11.6.2.
TypeScript is strict, target ES2022, module ESNext, moduleResolution Bundler, JSX react-jsx.
Use React hooks/context, native fetch, canvas/SVG, ordinary CSS and browser APIs.
Do not add Next.js, Tailwind, component/icon libraries, Axios, a state library, chart libraries, mock-service libraries or CDN dependencies.

Backend: FastAPI, PostgreSQL and Redis. Browser accesses HTTP only, never database/Redis/model files. Docker builds static assets with Node and serves them using Nginx 1.28.0-alpine.

### 2.2 Communication and public configuration

| Variable | Existing meaning |
|---|---|
| `VITE_API_BASE_URL` | Public API base; trimmed value or `/api/v1`; client strips trailing slashes |
| `VITE_LIVE_FRAME_POLL_MS` | Poll delay; default 50 ms; finite values >=50 accepted, capped at 2147483647 |
| `DEV_API_PROXY_TARGET` | Vite dev/preview only; trimmed value or `http://127.0.0.1:8000`; proxies `/api` |

Vite variables are build-time values. Never place credentials in `VITE_*`. No existing mock-mode variable exists.

- Production uses same-origin `/api/v1` via Nginx; preserve `/api/` proxy and SPA deep-link fallback.
- Development and preview proxy `/api` with `changeOrigin:false`.
- Existing local deployments: port 18080 for Task 7.5 and port 18081 for Task 7.6. These are operational addresses, not hardcoded frontend origins.
- Production hostname, TLS URL and supported deployment base subdirectory: UNKNOWN. Current router assumes origin-root paths.
- Do not change CORS, Nginx, Dockerfiles, Compose, backend, database, Redis channels, model/config contracts or host ports as part of this frontend delivery.
- No WebSocket, HLS, WebRTC or native RTSP rendering exists. Live display is JPEG polling.

### 2.3 Authentication

- Login is JSON POST, not an OAuth form.
- Keep token in `sessionStorage["fa26ai42.access_token"]` only.
- Never move it to localStorage, query strings, cookies or logs.
- Login calls `login(username,password)`, writes token, then calls `getCurrentUser()` before declaring success.
- Initial stored-token restore calls `GET /auth/me`; any restore failure logs out in the current implementation.
- Anonymous protected route -> `/login` using replace. Successful login opens `/live`.
- Authenticated `/login` or `/` opens `/live` using replace.
- 401 through ApiClient invokes the unauthorized callback and clears the session.
- 403 does not clear the token; admin route guard sends a guard to `/forbidden`.
- Logout is local token/context clearing; no backend logout endpoint.
- No token-refresh endpoint or refresh loop. `expires_in` is returned by the server; default configured lifetime is 1800 seconds, but do not assume every deployment uses that value.
- Current role/active status is fetched from the backend, not inferred from a mock or a client-edited token.

## 3. Folder structure and conventions

Repository root on the owner's machine:
`D:/thinh/backup_code_bussiness/traffic-violation-detector`.

Replacement target:
`reuse_project/frontend`.

Existing structure:

~~~text
reuse_project/frontend/
  package.json
  package-lock.json
  index.html
  tsconfig.json
  vite.config.ts
  vite.config.test.ts
  playwright.config.mjs
  .env.example
  src/
    main.tsx
    App.tsx
    styles.css
    vite-env.d.ts
    api/client.ts
    api/eventStream.ts
    auth/storage.ts
    auth/AuthContext.tsx
    auth/RouteGuards.tsx
    layout/AppShell.tsx
    pages/LoginPage.tsx
    pages/Pages.tsx
    pages/LivePage.tsx
    pages/LiveOverlay.tsx
    pages/EventsPage.tsx
    pages/CameraManagementDialog.tsx
    pages/RoiAdminPage.tsx
    pages/RoiEditor.tsx
    pages/ConfigAdminPage.tsx
    pages/configFields.ts
    pages/AlertAdminPage.tsx
    test/setup.ts
    [existing *.test.ts / *.test.tsx files]
  e2e/dashboard.pw.mjs
~~~

There is no existing public-assets directory or bundled logo/font asset.
If new local assets are needed, add them under `src/assets/` and import them from source: the Dockerfile copies `frontend/src` but does not currently copy `frontend/public`.
New shared UI components may go under `src/components/`. These two directories are allowed additions, not claims that they already exist.

Conventions:

- Components/files: PascalCase `.tsx`; helpers: camelCase `.ts`; named exports as specified below.
- Variables/functions: English camelCase. API properties: exact backend snake_case.
- CSS: existing global stylesheet with kebab-case classes. Do not apply unscoped global resets that break forms, SVG or canvas.
- Do not rename source files to case variants; strict casing matters on Linux.
- React list keys use stable public IDs, event_id, delivery_ref or scoped revision numbers.
- All UUIDs/cursors are opaque strings. Never replace public UUIDs with internal numeric DB IDs.
- Add no references to legacy code outside `reuse_project`.
- Do not delete owner files. Obsolete files are handled by the integrator through `check2delete`; only the owner deletes files.
- Exact mutable/immutable boundaries are in Section 8.

## 4. Screens and interaction requirements

### 4.1 Shared authenticated shell

- Sticky header with FA26AI42, primary navigation, VI/EN control and a session menu. The session menu shows the username, role and sign-out action.
- Primary navigation links both roles to `Giám sát trực tiếp` / `Live monitoring` at `/live`, `Sự kiện` / `Events` at `/events`. Admins additionally see `Cài đặt` / `Settings` at `/admin/rois`.
- Settings exposes three links under a separately labeled navigation landmark: `/admin/rois`, `/admin/config` and `/admin/alerts`. Each route keeps its editor and requires admin access.
- Exactly one main landmark and one primary navigation landmark on authenticated pages. Settings adds its own navigation landmark.
- Keep `id="main-content"` and active NavLink semantics (`aria-current="page"`).
- AppShell must render `Outlet`. Do not create a nested second router or replace AuthProvider.

### 4.2 Route/page inventory

| Route | Export/file | Access | Required content/layout |
|---|---|---|---|
| `/login` | LoginPage | Public | Intro panel, VI/EN, labeled username/password, submit and localized errors |
| `/` | Route redirect | Both roles | Opens `/live` |
| `/live` | LivePage | Both | Full/1/4/8 view switch, camera/group selector, refresh, per-camera JPEG, capture time and canvas overlay. Admins can open Add camera and Manage cameras here. |
| `/events` | EventsPage | Both | Connection status, refresh, selectable list and detail panel |
| `/admin/users` | Route redirect | Admin | Old bookmark opens `/live` |
| `/admin/cameras` | Route redirect | Admin | Replaces the URL with `/live?manage=cameras` and opens Manage cameras. The existing admin guard runs before redirect. |
| `/admin/rois` | RoiAdminPage | Admin | Camera selector, ROI list, editor/drawing, removal confirmation |
| `/admin/config` | ConfigAdminPage | Admin | Scope/target selectors, history, grouped override editor |
| `/admin/alerts` | AlertAdminPage | Admin | Channel list, editor, test confirmation and delivery history |
| `/forbidden` | ForbiddenPage | Authenticated | `Bạn không có quyền truy cập`; retain session |
| Unmatched authenticated route | NotFoundPage | Authenticated | `Không tìm thấy trang` |

### 4.3 Login

Use heading `Đăng nhập hệ thống` / `Sign in`. Inputs:
`id/name="username"`, label `Tên đăng nhập`, autoComplete username;
`id/name="password"`, label `Mật khẩu`, type password, autoComplete current-password.
Both required. Keyboard order is VI -> EN -> username -> password -> submit. Enter submits. Switching locale preserves the draft and updates an active error.
The submit label changes to `Đang đăng nhập…` / `Signing in…` and is disabled while loading.
A login 401 shows the localized invalid-credentials message. Other failures show a generic message.
There is no remember-me, registration, password-reset or organization picker.

### 4.4 Live monitoring

1. Fetch cameras. Filter enabled entries in API order and use up to eight. Indicate how many additional enabled entries await capacity. Start in single view for 1–3 sources and Full view for 4–8. Full shows every active processing source together. Click a tile or its title to enter single-camera inspection, then use Full to return.
2. For every visible camera, independently load its ROI list and poll metadata and images. Single-camera inspection includes the camera-scoped alert groups and counts panel described in the grouped-alerts section. It refreshes every three seconds, links to Events for group detail and supports group handling from Live. In single view select a camera. In four-tile view choose group 1–4 or 5–8 if available. Eight-tile view shows all active sources. Each tile carries the saved camera name and the local capture date and time.
3. Metadata 204 means no frame; do not JSON-parse it.
4. Fetch image only when `camera_session_id` or `frame_sequence` differs from the displayed pair.
5. Fetch JPEG with Bearer authorization, turn Blob into object URL, and revoke superseded/unused URLs.
6. Commit metadata and image together. Frame sequence may reset after session changes.
7. Use recursive timeout after a poll completes; do not overlap setInterval requests.
8. A failed request with an existing image keeps that image and shows retry/stale notice; without an image show initial error. Retry automatically.
9. The existing "stale" indication means a refresh failed; it is not an age calculation from captured_at.
10. ROI-fetch failure must not hide a usable JPEG. Reload ROI metadata every two seconds using cancellable sequential requests. Keep the image DOM element mounted while changing its source.
11. `Làm mới ảnh` remounts all visible stages and reloads both ROI metadata and frame.
12. Camera change/unmount cancels requests and polling and releases Blob URLs.
13. Switching VI/EN while on Live updates controls, camera activity, alert handling text, capture time and overlay labels in place. Preserve the selected camera, alert filter, current frame, original timestamps, session and path history. Render local date and time with seconds; Today still uses the server's business-day window.

Overlay contract:

- Reserve a 16:9 viewport for every loading, empty, error, retained-image and ready state. Place status notices absolutely inside it with aria-live polite. Image and canvas both fill the same viewport using object-fit contain so portrait and landscape source coordinates remain aligned. Keep the camera title at 40px and the two metadata rows at 60px combined. Use Grid gap 0, zero tile margins, square corners and 1px separators. Status changes must preserve video rectangles and lower-row positions.
- JPEG alt `Khung hình mới nhất` / `Latest frame`.
- Canvas label `Khung theo dõi và vùng giám sát` / `Tracking boxes and monitoring zones`.
- Canvas intrinsic dimensions exactly equal `metadata.source.width/height`; CSS aligns it with the JPEG at any display scale.
- Preserve actual canvas rendering: existing tests inspect drawing calls and dimensions.
- Enabled ROIs only. For normalized polygons scale x by source width, y by source height. For pixel polygons scale by source width/coordinate_space.width and source height/coordinate_space.height.
- Draw bbox at x1,y1,width=x2-x1,height=y2-y1. Label with the localized semantic/class name and the unchanged suffix after the last colon of canonical_track_id, for example `Người · ID 8` or `Person · ID 8`. Keep trails keyed by the full canonical ID.
- Highlight uses the existing object.group and object.foot_point fields. Match enabled ROIs by watched groups for intrusion/loitering and forbidden groups for restricted, then test the foot point against the polygon including its boundary. Scale coordinates to the ROI coordinate space. Matching intrusion/restricted boxes are #c62839, matching loitering presence is #e0a800, ordinary boxes #67f5c2. Add `Trong ROI` / `Inside ROI` and the saved ROI name. This is a visual position indicator. Event confirmation uses the worker timing rules. Keep up to 20 foot-point positions per canonical_track_id, clear absent objects and reset history on a session change.
- Line width is max(2,width/480). Scale label font to target at least 13 CSS pixels with a source minimum of 14px. Draw a dark background and white text, clamp the label rectangle inside the source frame and fit text to its available width.
- Missing canvas 2D context does not break JPEG display.
- This screen has no event video player, audio stream or camera-control/PTZ actions.

### 4.5 Events

- Heading `Sự kiện` / `Events`. Use the camera and event type filters, the four alert chips, SSE connection state and the alert sound control. Render the cursor-paged grouped list, counts and selected detail described in the grouped-alerts sections. Reload REST to reconcile on SSE connection and reconnection. Keep the selected row through refresh.
- Arrange the group list and detail side by side on desktop and stack them on narrow screens. Use `Danh sách nhóm cảnh báo` / `Alert groups` for the list and preserve `aria-pressed`, keyboard shortcuts, focus and scroll anchoring.
- Group detail has **Overview**, **Occurrences** and **Evidence clip** tabs. Show group severity and its source, occurrence counts, timestamps, notification delivery history, and the actions permitted by group status. Use the Closed/Handled chip and the existing admin guard for group deletion and require confirmation with the original UUID and revision. Reconcile an uncertain DELETE through GET before allowing another attempt.
- Occurrence detail shows the stable SK event code, time with seconds, saved camera and ROI names, localized object class with canonical ID suffix, severity, AI lifecycle and handling status. Full IDs remain in `Thông tin kỹ thuật` / `Technical details`. The copy action uses the existing identifier payload.
- New occurrences offer acknowledge, resolve, false alarm and dismiss. Acknowledged occurrences can be resolved, flagged as a false alarm or dismissed. Resolved, dismissed and false-alarm occurrences are final. Submit trimmed notes or null, with a limit of 2000 characters. During save block the actions. For a conflict or uncertain write require a reload before another attempt. AI lifecycle is independent of human handling.
- Fetch evidence by original event ID through the bearer-authenticated client. Show the full frame with bounding box when capture metadata is available. Otherwise use the cropped snapshot when present. The clip tab supports playback, seeking, download and automatic retry. Notification history uses its own cursor and displays saved channel names and diagnostic codes.
- Switching VI/EN updates visible copy, dynamic status messages, accessible labels, dates and formatted values in place. Keep camera, event type, chip, group, occurrence, tab, draft note and evidence Blob URL. A loaded clip keeps its playback position. Stored values, raw IDs, UTC timestamps, filter keys and API payloads keep their original formats.

### 4.6 Camera management

- The Live header offers admins `+ Thêm camera` / `+ Add camera` and `Quản lý camera` / `Manage cameras`, including when no cameras have been configured. Direct add opens the form. Manage opens the camera list in a modal. The language switch controls the labels and errors in both dialogs.
- The Manage cameras dialog offers `Thêm camera` and `Tải lại danh sách`. Its list uses the same camera response as Live, including disabled cameras and cameras waiting for a slot. Show name, RTSP/`Tệp video`, enabled status and health when applicable.
- Health labels: unknown `Chưa rõ`, online `Trực tuyến`, offline `Ngoại tuyến`, degraded `Suy giảm`.
- Each row has accessible actions `Sửa {name}`, `Bật {name}` or `Tắt {name}`, and `Gỡ {name}`. The quick toggle PATCH contains only `enabled`.
- Form labels/names: `Tên camera/name`, `Loại nguồn/sourceType`, `Nguồn video/sourceUri`, `Tham chiếu bí mật/secretRef`, `Bật camera/enabled`.
- Default source type RTSP; default enabled true; the worker processes the first eight enabled cameras in creation order. Additional enabled cameras wait for a slot.
- Name trimmed/nonblank/max 200. URI max 2048. Secret reference max 200 and pattern `^[A-Z][A-Z0-9_]*$`.
- RTSP/RTSPS must have a hostname and no embedded username/password.
- File URI must be relative: reject colon, leading slash/backslash and `..` path segments in the UI.
- Browser file upload does not exist. For Docker, an operator places MP4 in `reuse_project/media/samples` and enters `samples/filename.mp4`, not a Windows path.
- Responses omit source_uri and secret_ref. Edit fields start blank. Blank means omit from PATCH and preserve existing stored values.
- Changing source_type requires a new source URI.
- Use `Tùy chọn nâng cao` for the secret-reference controls. Editing with `Bỏ tham chiếu bí mật hiện tại` sends `secret_ref: null`. Selecting it together with a new secret reference yields a validation error.
- `Lưu camera` and `Hủy` save or leave the form. The modal locks mutation actions and dismissal while a write is pending. When idle, Escape closes the modal and returns focus to the Live opening control. Removal confirmation initially focuses Cancel.
- HTTP 409 shows the duplicate-name message. HTTP 422 shows the invalid-change message. Both preserve the draft. If the write result is uncertain, reload the camera list before another write.
- Removal displays a separate confirmation view in the dialog. `Xác nhận gỡ` soft-deletes the camera and preserves event history.
- Use returned camera data to refresh Live and Manage cameras. Keep the selected source while it remains eligible. If it leaves the eligible set, open an eligible camera or show the empty state. A successful write confirms saved settings; health comes from camera data.
- Operational MP4 replay: disable camera, wait at least one exporter cycle (6 seconds with default 5-second poll), then enable. MP4 runs once.

### 4.7 ROI management and editor

- Heading `Quản lý vùng giám sát` / `Manage monitoring zones`. Select camera first; initial selection is first returned camera.
- No cameras: `Hãy thêm camera trước khi tạo vùng giám sát.`.
- List label `Danh sách vùng giám sát`, name, rule label, vertex count and enabled state.
- `Thêm vùng`, `Tải lại danh sách`, `Sửa {name}`, `Gỡ {name}`.
- Disable camera switching while editor/removal confirmation is open.
- RoiEditor props are specified in Section 8.
- Labels: `Tên vùng`, `Loại luật`, `Nhóm theo dõi` or `Nhóm bị cấm`, `Người`, `Xe hai bánh`, `Xe bốn bánh`, `Bật vùng`.
- At least one group selected. Switching rule clears group selections and dwell input.
- Loitering exposes `Thời gian hiện diện (giây)`, requiring a finite number >0; allow fractions.
- New ROI defaults: intrusion, enabled true, no selected groups, no vertices.
- Load reference metadata/JPEG once for editor. Missing/error JPEG falls back to a coordinate grid and still permits saving.
- New ROI is normalized. With a reference frame, record its width/height and mode normalized; without a frame use width=1,height=1,mode normalized.
- Existing ROI retains its coordinate_space and coordinate values, including pixel-mode ROIs.
- Drawing is an SVG with role img, label `Bản vẽ vùng giám sát`, viewBox `0 0 100 100`, preserveAspectRatio none and aspect ratio matching reference/source.
- Preserve SVG `image`, `polygon`/`polyline` and `circle` elements because tests inspect them.
- Click-to-add uses displayed bounding rect, rounds normalized coordinates to four decimals and converts to saved coordinate space.
- Keyboard-accessible alternative: `X (%)`, `Y (%)` inputs and `Thêm đỉnh`.
- Show `N đỉnh trong bản vẽ`; actions `Hoàn tác đỉnh cuối` and `Xóa các đỉnh trong bản vẽ`.
- A changed polygon needs >=3 distinct vertices, no repeated vertices and nonzero shoelace area. Existing code does not claim full self-intersection validation.
- Required trimmed name/max 200. Buttons `Lưu vùng` and `Hủy`.
- Payload behavior: intrusion uses watched groups and empty forbidden; restricted uses forbidden groups and preserves existing watched groups when editing same rule; loitering uses watched groups, positive dwell_seconds and preserves existing forbidden groups when editing same rule.
- Preserve other rule_parameters when rule_type is unchanged; changing type starts a new parameter object.
- On save success update list and close editor. 409 means duplicate ROI name within camera.
- Removal confirmation region `Xác nhận gỡ vùng`; DELETE disables/hides ROI and preserves event history.
- Reload and reopen saved ROI must reproduce its polygon exactly.
- Changing VI/EN in the editor keeps the selected camera, draft name, rule, object groups, dwell time, enabled state, reference frame and vertices. Localize the error currently shown and the drawing's accessible name.

### 4.8 Configuration revisions

- Heading `Quản lý cấu hình` / `Manage configuration`. Explain that saving confirms the database revision. Keep the worker-application status outside this view.
- `Phạm vi` selector: `Toàn hệ thống/global`, `Camera/camera`, `Vùng giám sát/roi`.
- Global target has scope_public_id:null. Camera scope requires camera UUID. ROI scope selects camera then ROI UUID.
- Target selectors include an explicit empty choice. Handle loading/error/empty target lists.
- Load latest 500 revisions; display filtered target history under `Lịch sử cấu hình` and list label `Lịch sử revision`.
- Show revision number, `Đang lưu`/`Đã thay thế` and config_version. Active revision is selected by is_active, not just timestamp.
- Only edit known fields in immutable configFields.ts (Appendix A). That file contains every supported field, label, type, constraint and buildOverrides behavior.
- Sections: `Thời gian sự kiện`, `Luật và điểm rủi ro`, `Bằng chứng`, `Phát hiện và theo dõi`, `Ghép người và xe máy`, `Kết nối video`.
- Current control structure uses details/summary, first section open.
- Form label `Form cấu hình`. Numeric inputs show concrete effective values; integer fields step=1, others step=any, all required. Boolean select values `true/false` display `Bật/Tắt`; no inherit option. This supersedes the older blank/inherit presentation as requested on 2026-11-26.
- Load existing `GET /config-revisions/effective?scope=global` and apply active camera/ROI overrides from revision history, with ROI > camera > global precedence. Preserve zero and false. Do not invent defaults or send unsupported camera/ROI query parameters to this global-only endpoint.
- Blank numeric input is an unfinished edit and cannot be saved; it must not silently remove an override. Loading, failed/incomplete effective values or unverifiable ancestor history block editing and provide retry/reload.
- Displaying effective values must not materialize all defaults into a revision: preserve unedited override keys and send only edited fields merged into the selected target's active override.
- Preserve unedited config keys and prune empty objects. Entire revision must still contain >=1 root.
- Check all helper constraints, including low<=high tracker threshold and reconnect initial<=maximum when both overridden.
- Do not expose arbitrary JSON editing, class/model paths, secret fields or unlisted risk bands as new controls.
- Track only changed fields; `Lưu revision` disabled without changes, while busy, or stale.
- Before POST, re-fetch revisions and compare active revision number AND checksum for the selected target. Changed/missing/unverifiable active revision -> stale; no POST.
- At 500 returned rows, if selected target has no active entry, block editing because history may be incomplete.
- 409 -> stale and `Tải lại revision`. Other errors show retry/reload message.
- POST uses config_version `2.0.0`, `expected_revision` for the selected target (0 if absent), target and full updated override object. The legacy `1.1.0` client method remains available but is not used by this form.
- On success mark older active revision for target inactive locally, prepend response, cap 500, clear edits and show `Đã lưu revision.`.
- Scope/target switches and edits are disabled during save. Reload resets the editor.
- Store edits by field path and keep section keys stable across languages. Changing VI/EN preserves the scope, open sections, decimal drafts, effective numbers, `true/false`, and selected severity codes. Use localized validation copy with the existing override builder and constraints in `configFields.ts`.
- Do not label a revision "applied to AI" based solely on HTTP success; no acknowledgement endpoint exists.

### 4.9 Alert channels and delivery history

- Heading `Quản lý kênh cảnh báo` / `Manage alert channels`. Explain recipient/credentials are configured in worker environment.
- `Thêm kênh`, `Tải lại danh sách`; list label `Danh sách kênh cảnh báo`.
- Types: dashboard `Dashboard`, telegram `Telegram`, email `Gmail SMTP`.
- Form: `Tên kênh`, `Loại kênh` only on creation, `Bật kênh` (default true), `Lưu kênh`, `Hủy`. Name trimmed/nonblank/max 200.
- Existing type is read-only. Current UI sends only name/enabled and type on creation, not credentials/settings.
- Actions `Sửa {name}`, `Gửi thử {name}`, `Lịch sử {name}`.
- Disabled channels cannot be test-sent from UI.
- No channel removal control in current UI; backend DELETE merely disables and is not called here.
- Test-send opens region `Xác nhận gửi thử`, then requires `Xác nhận gửi thử` or `Hủy`.
- POST has no body and returns 202 pending. Show `Đã đưa lần gửi thử vào hàng đợi.`, then history. Never interpret 202 as delivered.
- Every confirmed POST creates a separate delivery. Do not automatically retry a possibly committed test-send.
- History region `Lịch sử gửi cảnh báo`, heading `Lịch sử gửi của {name}`, list `Các lần gửi`.
- Row: public event ID or `Gửi thử` for null event_id; status, attempts, created date, normalized last_error_code if present.
- Status wording: pending `Chờ gửi`, sending `Đang gửi`, sent `Đã gửi`, failed `Gửi thất bại`, rate_limited `Đang chờ quota`.
- Preserve row status format such as `Đã gửi · 1 lần thử`.
- `Tải lịch sử mới nhất` resets cursor; `Trang cũ hơn` forwards next_cursor as before; `Đóng lịch sử` closes.
- History is manually refreshed, not live-polled. Each older page replaces displayed page in current UI.
- Changing VI/EN retains the channel form draft, open confirmation and history cursor/page. Translate loading, queue results and conflict messages in place. Keep channel names, wire type values, result codes and event IDs as supplied.
- Dashboard sent means backend delivery processing completed; it does not mean a guard acknowledged the event.
- Real Telegram/Gmail messages can reach configured recipients. Require confirmation and never invoke real external test-send during an unattended mock/demo test.

### 4.10 Business-logic setup: clarification for frontend design questionnaires

The setup area needs the four content groups below, with the precise editable/read-only boundaries. The current implementation distributes them across ROI, configuration and alert-channel routes. A design questionnaire that combines implemented and unsupported controls in one checkbox must not be treated as approval for every feature in that checkbox. Use its free-text/Other answer to communicate these boundaries.

| Content group | Existing supported scope | Unsupported behavior that must not be assumed |
|---|---|---|
| ROI on a camera frame | Add polygon vertices by click or percentage coordinates; undo/clear vertices; edit/reload/save; choose one intrusion/restricted/loitering rule; select watched/forbidden groups; set loitering dwell; enable/disable | Dragging existing vertices, translating a polygon and resizing it are not currently implemented. They are optional presentation enhancements requiring separate scope approval, not existing behavior. |
| Event and association thresholds | Loitering duration, debounce, end grace, cooldown and update interval; supported detector/tracker thresholds; person_moto enable, maximum distance, minimum overlap, confirmation and release frames | No editable event-deduplication key or arbitrary event-merging-rule editor exists. Deduplication remains based on camera_id, roi_id, event_type and canonical_track_id. Do not conflate event deduplication with person_moto association. |
| Risk points, 0–100 | Edit integer base scores for intrusion/restricted/loitering and the supported duration bonus parameters; render the score returned by the backend | These are point values, not arbitrary multiplicative coefficients. LOW/MEDIUM/HIGH/CRITICAL boundaries are fixed and are not draggable/editable frontend settings. Do not compute authoritative event risk in the browser. |
| Class reference and alert channels | Display the approved five-class/three-group mapping as read-only reference if needed; manage dashboard/Telegram/email channel name, type at creation, enabled state, test-send confirmation and delivery history | There are not six detector classes. No drag-to-remap class groups, risk-level-to-channel routing, recipient editor, token editor or SMTP-password editor is implemented. Current delivery enqueueing selects every enabled channel for a new start event, independently of risk level. |

Risk bands remain LOW 0–24, MEDIUM 25–49, HIGH 50–74 and CRITICAL 75–100. Editable risk field paths are risk.base_scores.intrusion, risk.base_scores.restricted, risk.base_scores.loitering, risk.duration_bonus.after_seconds and risk.duration_bonus.points. Do not add controls for risk.levels.

The immutable class reference is:

| ID | Class | Group |
|---|---|---|
| 0 | moto | two_wheelers |
| 1 | truck | four_wheelers |
| 2 | bus | four_wheelers |
| 3 | person | people |
| 4 | car | four_wheelers |

person_moto remains a derived rider/vehicle association, not a sixth model class. ROI group selections remain editable without changing this global mapping.

If a redesign adds sliders for already-supported numeric fields, keep the corresponding labeled numeric inputs and validation. Display the actual effective value, preserving the underlying override hierarchy; require a concrete number before saving. A slider must not create a new API field or silently convert an inherited setting to zero. Existing role-based tests still need their numeric inputs.

Include the existing evidence toggles/pre-roll/post-roll, reconnect settings, scope selectors and revision history/conflict checks described in 4.8. Provide navigation between the existing ROI/config/alert routes. A single combined configuration page is not an existing route requirement.

Only admin edits this setup. Guard permissions, POST config_version 1.1.0, omitted-field preservation, secret handling and DB-save-versus-worker-application wording remain as specified elsewhere in this document. New business rules outside this table require the owner's approval and an explicit integration design before implementation.

### 4.11 Readable identification

- Use person → Người, moto → Xe máy, car → Ô tô, truck → Xe tải, bus → Xe buýt and person_moto → Người trên xe máy. Unknown types use Đối tượng.
- Extract the tracking display ID directly from the suffix after the final colon in canonical_track_id. Preserve it across array reorder, classification changes, layout changes and camera inspection. Older IDs without a colon remain verbatim. Keep all full IDs for keys, state and requests.
- LivePage holds a per-camera session map across Full/1/4/8 view changes. After a successfully loaded image has a different camera_session_id, show Phiên tracking mới in the existing fixed status overlay for four seconds. A numeric ID change inside one session must visibly change its label.
- Resolve camera names with GET /cameras/{camera_id}. Resolve ROI names by matching public_id inside GET /cameras/{camera_id}/rois. Deduplicate reads per camera within the page. A missing ROI may use the recorded metadata.roi_name. Otherwise use Camera or Vùng plus the final eight characters of the identifier after removing hyphens.
- Lists and camera history show the SK code, camera name, ROI name and readable object/ID. Details use the same format. Start time is HH:mm:ss · dd/MM/yyyy in the browser local timezone.
- SK codes start with eight event_id characters. Extend the prefix until it differs from all other event IDs encountered in the current frontend runtime. A newly encountered collision can extend earlier displayed codes. This lookup survives route changes within that runtime.
- Technical information contains event_id, camera_id, roi_id, full canonical_track_id and the session prefix before the final colon. If unavailable in an old ID, display Không được cung cấp for session. Copy these values as JSON. Handle clipboard denial with a visible message.
- These presentation changes use the existing API and payload fields.

## 5. User flows

### 5.1 Access and session

1. Open route. Without a token -> anonymous -> login.
2. With stored token -> session-check status -> GET me.
3. Restore succeeds -> requested protected route; restore fails -> clear session/login.
4. Submit credentials -> token -> me -> overview. Failure -> error, form usable again.
5. Guard opens admin path -> forbidden, session retained.
6. Any authenticated request returns 401 -> logout/login.
7. Logout from header -> clear token and authenticated UI.

~~~mermaid
flowchart TD
  A[Open application] --> B{Stored token?}
  B -- No --> L[Login]
  B -- Yes --> C[GET auth/me]
  C -- Success --> D{Admin-only route?}
  C -- Failure --> L
  D -- No --> P[Render requested page]
  D -- Yes --> R{role admin?}
  R -- Yes --> P
  R -- No --> F[Forbidden; keep session]
  L --> T[POST auth/token then GET auth/me]
  T -- Success --> O[Live monitoring]
  T -- Failure --> E[Show login error]
~~~

### 5.2 Live monitoring

Open Live -> load enabled cameras -> choose Full or a 1, 4 or 8 camera layout -> load ROI and metadata for each visible camera.
No cameras -> empty state. 204 -> no-frame state and keep polling.
Metadata exists -> fetch matching JPEG -> display paired overlay.
Unchanged session/sequence -> reuse image. Error -> initial error or retained-image notice -> retry.
Refresh/camera switch -> cancel old work -> reload required resources.

### 5.3 Event handling

Open events -> REST + SSE -> select event -> GET detail -> optionally fetch snapshot.
Enter optional note -> choose allowed handling action -> PATCH.
Success -> update detail/list. 409/uncertain write -> stop mutations -> reload detail -> choose from returned allowed actions.
Terminal handling state -> no further actions. AI active/ended remains independent.

### 5.4 Camera setup/removal

1. Sign in as an admin and open Live. Select **Add camera** to enter a camera directly or **Manage cameras** to see the list and row actions.
2. For new cameras, enter name and video source, choose enabled status, and optionally enter a secret reference. Validate and send POST. Show the updated list on Live and in the manager.
3. Use **Edit** for other changes. A blank source or reference preserves the saved value. Enter a new source when changing type. **Enable** and **Disable** send a PATCH containing the enabled flag and refresh the list. At capacity, disabling a camera frees the slot for the next enabled source in creation order.
4. Select **Remove** and confirm to send DELETE. The removed camera disappears from Live and the manager. Event history remains.
5. A validation or duplicate-name response leaves the form open with the draft. If the server response does not establish whether a mutation happened, reload the list through the manager before trying another.
6. For existing camera bookmarks, an admin opens `/admin/cameras` and arrives at the manager on Live. A guard gets the Forbidden screen. The backend returns 403 for a guard's camera writes.

### 5.5 ROI setup/removal

Admin -> ROIs -> camera -> Add/Edit -> choose name/rule/groups/dwell -> draw or enter vertices -> validate -> save -> update list -> reload/reopen to verify.
Reference-image failure -> draw on grid instead.
Remove -> confirm -> soft deletion.
Cancel -> discard draft, restore camera selection controls.

### 5.6 Config revision

Admin -> Config -> scope -> required target -> load history/active override -> edit fields.
No valid change -> do not save. Save -> validate -> GET revisions again.
Mismatch/incomplete history -> reload and re-enter edits.
Unchanged baseline -> POST revision -> show DB-save success, not worker-application success.

### 5.7 Alert management

Admin -> Alert channels -> Add/Edit -> save.
Enabled channel -> Test -> confirm -> queued delivery -> history pending.
After worker processes -> manually reload history -> sent/failed/quota status.
Older records -> before cursor -> previous page; newest reload clears cursor.
Guard attempting any management route -> forbidden.

## 6. UI state matrix

All pages additionally obey global session-loading, 401 logout and role guards.
Use role=status for progress/empty notices where current behavior does, role=alert for actionable errors and aria-live=polite for SSE state. Preserve Vietnamese labels from Section 4.

| Screen | Loading/busy | Success | Empty | Error/recovery |
|---|---|---|---|---|
| Login | Disable submit; Đang đăng nhập… | Open Live after the user profile succeeds | Required blank inputs | Localized error; remain on login |
| Live cameras | Đang tải danh sách camera… | 1, 4 or 8 tiles according to the enabled-camera count | Chưa có camera để giám sát. | Không tải được danh sách camera.; Thử lại |
| Live frame | Đang tải khung hình… | Paired JPEG/canvas | Camera chưa có khung hình. | Initial retry error or retained image; auto retry |
| Live ROI | Independent request | Draw enabled ROIs | Draw none | Warn but keep JPEG; refresh reloads ROIs |
| Event groups | Localized list loading and SSE connection state | Cursor-paged groups and counts, with selection preserved | No groups for the active filter | Retain results when possible and retry or refresh |
| Event detail | Đang tải chi tiết sự kiện… / Đang lưu trạng thái… | Returned event and saved note | No selection: no detail | Alert + Tải lại chi tiết; block actions after uncertain write |
| Snapshot | Đang tải ảnh bằng chứng… | Blob image | Chưa có ảnh bằng chứng. | 404/load error -> Ảnh bằng chứng không khả dụng. |
| Evidence clip | Localized loading message | Video and download link | 404 means the clip is not ready | Localized transport or decode error, with retry or download as appropriate |
| Live camera management (admin) | `Đang tải danh sách camera…` or `Đang lưu thay đổi…`; writes disabled | Updated list and focus restored after dismissal | `Chưa có camera.`; Add remains available after load | Retry load. Preserve draft on 409/422. Require reload before more writes when the outcome is uncertain. |
| ROI camera/list | Independent loading | List/editor | Add-camera guidance or camera has no ROIs | Retry camera list/reload ROI list |
| ROI editor | Reference load; saving disables controls | Returned ROI; close | Grid when reference missing | Validation/409/save error; keep draft; allow cancel |
| Config targets/history | Loading rows/targets | History + active override | No target options or no target history | Retry; incomplete history blocks editor |
| Config save | Disable controls | Đã lưu revision. | Empty whole override invalid | Field error/stale conflict/reload |
| Channels | Loading / Đang xử lý yêu cầu… | List updated, queued notice | Chưa có kênh cảnh báo. | Reload; 409 detail; uncertain result requires inspection |
| Delivery history | Đang tải lịch sử… | Status/attempt/code rows | Chưa có lần gửi. | Không tải được lịch sử gửi.; reload newest |
| Forbidden | None after auth | 403 explanation | N/A | Keep session |
| Not found | None after auth | 404 explanation | N/A | Navigation remains available |

SSE states: connecting `Đang kết nối luồng sự kiện…`; connected `Đã kết nối luồng sự kiện.`; reconnecting `Đang kết nối lại luồng sự kiện…`; stopped `Luồng sự kiện cần xác thực lại.`.

## 7. API contract and independent mock data

### 7.1 Common HTTP rules

All paths below are relative to `/api/v1`.
All require Bearer authorization except POST /auth/token.
Mutation bodies are JSON; set Content-Type application/json only when a body exists.
Normal JSON calls use Accept application/json; images use image/jpeg; SSE uses text/event-stream.
Encode UUID path segments and cursor values with encodeURIComponent.
Never JSON-parse a 204, JPEG or streaming response.

Global errors:

| Status | Actual behavior |
|---|---|
| 401 | Missing/invalid/expired/deactivated session; clear session; WWW-Authenticate Bearer |
| 403 | Admin-only action denied; retain session |
| 404 | Missing resource/media |
| 409 | Business conflict; inspect/reload state as described per operation |
| 422 | Request validation: detail can be an array, not just a string |
| 500 | Generic unexpected exception: {"detail":"Đã xảy ra lỗi nội bộ"} |
| 502/non-JSON/network failure | Proxy/transport failure; ApiClient supplies safe fallback or fetch rejects |
| 503 | Live service unavailable or handling notification failure; handling may already be committed |

Typical errors:

~~~json
{"detail":"Thông tin xác thực không hợp lệ"}
~~~
~~~json
{"detail":"Bạn không có quyền thực hiện thao tác này"}
~~~
~~~json
{"detail":[{"type":"missing","loc":["body","name"],"msg":"Field required","input":{}}]}
~~~

The exact full Pydantic error object may contain additional fields. Do not render detail arrays as raw HTML.
ApiError exposes `status` and `message`. ApiClient uses a nonblank string detail, otherwise `Yêu cầu không thành công (STATUS)`.
PATCH merged-object validation can also reach the generic 500 handler in the current backend; never assume all invalid merged combinations necessarily return 422. Do not change backend validation in this UI project.

### 7.2 Complete sample response fixtures

The following is JSON mock data, not real credentials, production records or measured performance.
These full objects also document backend fields omitted by the narrower frontend TypeScript interfaces.
Fixture names in the endpoint tables are references to the exact JSON objects below:
`camera` means that object; `[camera]` means a JSON array containing it; `event with patch fields replaced` means the same complete event with those stated values replaced. No undefined template variables are intended.

~~~json
{
  "token": {
    "access_token": "mock-admin-token",
    "token_type": "bearer",
    "expires_in": 1800
  },
  "admin": {
    "public_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    "username": "mock-admin",
    "role": "admin",
    "is_active": true
  },
  "guard": {
    "public_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
    "username": "mock-guard",
    "role": "user",
    "is_active": true
  },
  "camera": {
    "public_id": "11111111-1111-4111-8111-111111111111",
    "name": "Cổng mẫu",
    "source_type": "file",
    "enabled": true,
    "health_status": "unknown",
    "last_seen_at": null,
    "created_at": "2026-11-21T09:00:00Z",
    "updated_at": "2026-11-21T09:00:00Z"
  },
  "roi": {
    "public_id": "22222222-2222-4222-8222-222222222222",
    "camera_public_id": "11111111-1111-4111-8111-111111111111",
    "name": "Cổng sau",
    "rule_type": "intrusion",
    "polygon": [[0.1,0.1],[0.9,0.1],[0.9,0.9],[0.1,0.9]],
    "coordinate_space": {"width":16,"height":9,"mode":"normalized"},
    "groups_watched": ["people","two_wheelers"],
    "groups_forbidden": [],
    "rule_parameters": {},
    "enabled": true,
    "revision": 1,
    "created_at": "2026-11-21T09:00:00Z",
    "updated_at": "2026-11-21T09:00:00Z"
  },
  "event": {
    "event_id": "33333333-3333-4333-8333-333333333333",
    "schema_version": "1.0.0",
    "camera_id": "11111111-1111-4111-8111-111111111111",
    "roi_id": "22222222-2222-4222-8222-222222222222",
    "canonical_track_id": "44444444-4444-4444-8444-444444444444:1",
    "event_type": "intrusion",
    "status": "ended",
    "handling_status": "new",
    "handled_by_user_public_id": null,
    "handled_at": null,
    "handling_note": null,
    "object_class": "person",
    "object_group": "people",
    "confidence": 0.9,
    "bbox": {"x1":2,"y1":1,"x2":8,"y2":8},
    "foot_point": {"x":5,"y":8},
    "risk_score": 70,
    "risk_level": "HIGH",
    "dedup_key": "11111111-1111-4111-8111-111111111111:22222222-2222-4222-8222-222222222222:intrusion:44444444-4444-4444-8444-444444444444:1",
    "started_at": "2026-11-21T09:00:01Z",
    "last_observed_at": "2026-11-21T09:00:04Z",
    "ended_at": "2026-11-21T09:00:06Z",
    "snapshot_path": "events/33333333-3333-4333-8333-333333333333/snapshot.jpg",
    "clip_path": "events/33333333-3333-4333-8333-333333333333/clip.mp4",
    "metadata": {"attributes":{"semantic_class":"person"},"risk_factors":{"base":70,"duration_bonus":0}}
  },
  "liveFrame": {
    "schema_version": "1.0.0",
    "camera_id": "11111111-1111-4111-8111-111111111111",
    "camera_session_id": "44444444-4444-4444-8444-444444444444",
    "frame_sequence": 1,
    "captured_at": "2026-11-21T09:00:04Z",
    "source": {"width":16,"height":9},
    "image_path": "live/11111111-1111-4111-8111-111111111111/latest.jpg",
    "objects": [{
      "canonical_track_id": "44444444-4444-4444-8444-444444444444:1",
      "class_id": 3,
      "class_name": "person",
      "group": "people",
      "semantic_class": null,
      "confidence": 0.9,
      "bbox": {"x1":2,"y1":1,"x2":8,"y2":8},
      "foot_point": {"x":5,"y":8}
    }]
  },
  "revision": {
    "scope": "global",
    "scope_public_id": null,
    "revision": 1,
    "config_version": "1.1.0",
    "config": {"timing":{"debounce_seconds":1}},
    "checksum": "0000000000000000000000000000000000000000000000000000000000000001",
    "is_active": true,
    "created_by_user_public_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    "created_at": "2026-11-21T09:00:00Z"
  },
  "channel": {
    "public_id": "55555555-5555-4555-8555-555555555555",
    "name": "Dashboard mẫu",
    "channel_type": "dashboard",
    "enabled": true,
    "settings": {},
    "secret_ref": null,
    "created_at": "2026-11-21T09:00:00Z",
    "updated_at": "2026-11-21T09:00:00Z"
  },
  "queuedDelivery": {
    "delivery_ref": "66666666-6666-4666-8666-666666666666",
    "event_id": null,
    "status": "pending",
    "attempt_count": 0,
    "created_at": "2026-11-21T09:00:07Z",
    "next_attempt_at": null,
    "sent_at": null,
    "last_error_code": null
  },
  "deliveryPage": {
    "items": [{
      "delivery_ref": "66666666-6666-4666-8666-666666666666",
      "event_id": null,
      "status": "sent",
      "attempt_count": 1,
      "created_at": "2026-11-21T09:00:07Z",
      "next_attempt_at": null,
      "sent_at": "2026-11-21T09:00:08Z",
      "last_error_code": null
    }],
    "next_cursor": null
  }
}
~~~

The mock checksum above is deliberately synthetic; the real backend computes SHA-256 of canonical config JSON. Mock tokens must never be sent to a real backend.

### 7.3 Authentication endpoints

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| POST `/auth/token` | `{"username":"mock-admin","password":"mock-password-only"}` | 200 `token` | 401 invalid credentials; 422 username length 3–64 or password 8–1024 invalid |
| GET `/auth/me` | No body; Bearer | 200 `admin` or `guard` | 401 |

Backend login trims/lowercases username. No user ID/password hash is returned.

### 7.4 Camera endpoints called by UI

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| GET `/cameras` | No body | 200 `[camera]`, or `[]` | Common errors |
| GET `/cameras/{public_id}` | No body; read the event camera by its public_id | 200 `camera` | 404 |
| POST `/cameras` | `{"name":"Cổng mẫu","source_type":"file","source_uri":"samples/demo.mp4","secret_ref":null,"enabled":false}` | 201 `camera` with submitted enabled value | 403, 409 duplicate name, 422 |
| PATCH `/cameras/{public_id}` | `{"name":"Cổng mẫu","enabled":true}` | 200 complete `camera` | 403, 404, 409, 422/common 500 |
| DELETE `/cameras/{public_id}` | No body | 204, empty body | 403, 404 |

List is ordered by internal creation ID ascending, limited to 200, no list pagination.
Camera public responses never expose source_uri or secret_ref, including to admin.
PATCH omitted fields stay unchanged; secret_ref:null explicitly clears. Create requires source_type/source_uri.
Do not send health_status, timestamps, public_id or returned response objects back as mutation bodies.

### 7.5 ROI endpoints called by UI

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| GET `/cameras/{camera_public_id}/rois` | No body | 200 `[roi]` or `[]` | 404 camera missing |
| POST `/cameras/{camera_public_id}/rois` | JSON below | 201 complete `roi` | 403, 404, 409 duplicate within camera, 422 |
| PATCH `/rois/{public_id}` | Same editable fields below, or valid partial update | 200 complete `roi` with incremented revision | 403, 404, 409, 422/common 500 |
| DELETE `/rois/{public_id}` | No body | 204, empty body | 403, 404 |

~~~json
{
  "name": "Cổng sau",
  "rule_type": "intrusion",
  "polygon": [[0.1,0.1],[0.9,0.1],[0.9,0.9],[0.1,0.9]],
  "coordinate_space": {"width":16,"height":9,"mode":"normalized"},
  "groups_watched": ["people","two_wheelers"],
  "groups_forbidden": [],
  "rule_parameters": {},
  "enabled": true
}
~~~

List ordered by ID, limited to 200, includes enabled and disabled nondeleted ROIs.
Coordinates are numeric pairs; normalized coordinates bounded 0–1, pixel coordinates bounded by positive space width/height.
Intrusion needs watched groups and empty forbidden; restricted needs forbidden; loitering needs watched groups and positive numeric dwell_seconds.
Group arrays may not contain duplicates. Do not send camera_public_id, revision or timestamps in mutation bodies.

### 7.6 Configuration endpoints called by UI

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| GET `/config-revisions` | No body | 200 `[revision]` or `[]` | 403 |
| POST `/config-revisions` | JSON below | 201 complete `revision` with next revision number/checksum | 403, 404 target missing, 409 concurrent conflict, 422 |

~~~json
{
  "scope": "global",
  "scope_public_id": null,
  "config_version": "1.1.0",
  "config": {"timing":{"debounce_seconds":1}}
}
~~~

Camera target example:
`{"scope":"camera","scope_public_id":"11111111-1111-4111-8111-111111111111","config_version":"1.1.0","config":{"detector":{"confidence_threshold":0.4}}}`.

ROI target example:
`{"scope":"roi","scope_public_id":"22222222-2222-4222-8222-222222222222","config_version":"1.1.0","config":{"timing":{"debounce_seconds":2}}}`.

Allowed config roots: detector, tracker, association, video, rules, timing, risk, media.
Reject secrets anywhere in config. Root object nonempty.
List is newest creation ID first, max 500, no pagination.
Revision numbers are per scope/target. There is no revision public UUID, PATCH, DELETE, If-Match or expected_revision body field.
Preflight comparison is frontend conflict protection; backend returns 409 when its insert conflicts.
Backend accepts config_version 1.0.0 and 1.1.0; current frontend always sends 1.1.0.

### 7.7 Events endpoints called by UI

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| GET `/events` | No body, current client sends no filters | 200 `[event]` or `[]` | Common |
| GET `/events/{event_id}` | No body | 200 `event` | 404 |
| PATCH `/events/{event_id}/handling` | `{"handling_status":"acknowledged","note":"Đã kiểm tra tại chỗ"}` | 200 complete `event` with handling_status acknowledged, supplied handling_note, handler UUID and handled_at | 404, 409 invalid transition, 422, 503 notification failed |
| GET `/events/{event_id}/snapshot` | Accept image/jpeg, Bearer | 200 JPEG binary; Cache-Control private, no-store | 404 missing event/snapshot/file; 422 invalid UUID |

GET events backend supports status active/ended, event_type, risk_level, camera_id UUID and limit 1–200 (default 100), but these filters are not wired by current listEvents.
There is no events next_cursor/offset pagination. Current UI merges/caps latest 100.
EventResponse is the flattened dashboard form above, not the Redis event-start/event-end JSON shape.
snapshot_path/clip_path are relative storage references, not unauthenticated links.
No frontend callback may call a filesystem path directly.

### 7.8 SSE

GET `/events/stream` with Bearer, Accept text/event-stream, optional `Last-Event-ID` header.
Success: HTTP 200 text/event-stream with Cache-Control no-cache and X-Accel-Buffering no.

Example frame; the data object is the complete `event` JSON fixture serialized on one line:

~~~text
id: 1795251601000-0
event: security-event
data: {"event_id":"33333333-3333-4333-8333-333333333333","schema_version":"1.0.0","camera_id":"11111111-1111-4111-8111-111111111111","roi_id":"22222222-2222-4222-8222-222222222222","canonical_track_id":"44444444-4444-4444-8444-444444444444:1","event_type":"intrusion","status":"ended","handling_status":"new","handled_by_user_public_id":null,"handled_at":null,"handling_note":null,"object_class":"person","object_group":"people","confidence":0.9,"bbox":{"x1":2,"y1":1,"x2":8,"y2":8},"foot_point":{"x":5,"y":8},"risk_score":70,"risk_level":"HIGH","dedup_key":"11111111-1111-4111-8111-111111111111:22222222-2222-4222-8222-222222222222:intrusion:44444444-4444-4444-8444-444444444444:1","started_at":"2026-11-21T09:00:01Z","last_observed_at":"2026-11-21T09:00:04Z","ended_at":"2026-11-21T09:00:06Z","snapshot_path":"events/33333333-3333-4333-8333-333333333333/snapshot.jpg","clip_path":"events/33333333-3333-4333-8333-333333333333/clip.mp4","metadata":{"attributes":{"semantic_class":"person"},"risk_factors":{"base":70,"duration_bonus":0}}}

: heartbeat

event: service-error
data: {}

~~~

- Preserve blank-line frame delimiters, UTF-8 and LF/CRLF handling.
- Heartbeats are comments, not events; default broker idle block is 15000 ms, configurable.
- Preserve cursor exactly; it is not an event UUID.
- Current stream starts from new updates without a cursor. REST supplies initial data.
- service-error, malformed stream, connection close or wrong MIME -> reconnect after 1000 ms.
- 401/403 -> stop reconnect attempts; 401 also invokes global logout.
- Use fetch streaming with TextDecoder, AbortController and reader cleanup. Native EventSource cannot supply the required authorization header.
- Use unchanged subscribeEventStream from Appendix A.

### 7.9 Live endpoints called by UI and ROI reference preview

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| GET `/cameras/{camera_id}/live-frame` | No body | 200 complete `liveFrame` or 204 empty | 404 camera missing, 503 invalid/unavailable metadata |
| GET `/cameras/{camera_id}/live-frame/image?frame_sequence=1` | Bearer; Accept image/jpeg; required nonnegative integer frame_sequence | 200 JPEG binary; Cache-Control no-store | 404 sequence changed/no frame/file absent; 422 missing/invalid sequence; 503 unavailable service/path |

A 404 image race can occur between metadata and image calls. Retry through the normal next poll, not a fabricated success.
image_path must not become an img src. Use authenticated Blob fetching.
No session parameter is accepted by the image endpoint; session ID still belongs in the frontend cache key.

### 7.10 Alert endpoints called by UI

| Method/path | Request sample | Success sample | Additional errors |
|---|---|---|---|
| GET `/alert-channels` | No body | 200 `[channel]` or `[]` | 403 |
| POST `/alert-channels` | `{"name":"Dashboard mẫu","channel_type":"dashboard","enabled":true}` | 201 complete `channel` | 403, 409 duplicate, 422 |
| PATCH `/alert-channels/{public_id}` | `{"name":"Dashboard mẫu","enabled":false}` | 200 complete `channel` with enabled false | 403, 404, 409, 422 |
| POST `/alert-channels/{public_id}/test-send` | No body | 202 `queuedDelivery` | 403, 404, 409 disabled, 422 invalid stored secret reference |
| GET `/alert-channels/{public_id}/deliveries` | No body; optional `?before=42` | 200 `deliveryPage` | 403, 404, 422 invalid pagination |

Channel list is max 200 in creation order. Channel type cannot be changed by PATCH.
Backend also supports non-secret settings/secret_ref, but the current editor does not send them. Preserve existing server settings by omission.
Server allowed references: dashboard null; telegram null or TELEGRAM_BOT_TOKEN; email null or GMAIL_SMTP_APP_PASSWORD. Actual secret values are never UI fields.
Delivery pagination: default limit=25, allowed 1–100; before is a positive signed-64-bit ID cursor represented as a string in next_cursor. Preserve it as a string.
delivery_ref is a public UUID and is not the before cursor.
Normalized last_error_code is display-only; no list of translated code meanings is established in frontend code. Unknown meanings: UNKNOWN.
No cancel-delivery, retry-delivery, send-to-custom-recipient or automatic history polling API is wired.

### 7.11 Backend-only capabilities, explicitly outside current UI calls

- GET/POST `/users`, PATCH/DELETE `/users/{public_id}`.
- GET `/events/{event_id}/transitions` and `/handling-transitions`.
- DELETE `/alert-channels/{public_id}` (disable).
- Backend `/health` and `/api/v1/openapi.json` / docs.
- No current UI health/statistics/report/annotation/upload API exists.
Do not add calls to these just to populate placeholders without owner scope approval.

### 7.12 Offline preview requirements

The receiving AI must provide a preview-only mock fetch adapter and a way to start it before importing main.tsx in its isolated preview workspace. Do not install mocks into the production entry or change ApiClient.

Use the complete fixtures in 7.2. Mock credentials:
`mock-admin / mock-password-only` -> mock-admin-token;
`mock-guard / mock-password-only` -> mock-guard-token.
Wrong credentials -> actual 401 JSON above; missing/unknown token -> 401; guard accessing admin resources -> 403.

The adapter must implement all 25 method/path combinations above, matching exact URL/HTTP methods:
- Maintain in-memory camera/ROI/channel lists, config revisions, events and deliveries.
- Return complete fixture-shaped responses; support array empty states.
- POST create assigns fresh public UUIDs; PATCH updates editable fields only.
- Camera/ROI DELETE removes list visibility while retaining event fixture/history.
- Event handling follows exact allowed transitions; notify active SSE subscribers after update.
- Config POST deactivates only the matching scope/target's older active revision, increments its revision and changes its mock checksum. Preserve unrelated targets.
- Test-send returns pending immediately; advance to sent asynchronously; history stays pending until the simulated worker runs, then manual UI refresh exposes sent.
- SSE uses ReadableStream<Uint8Array>, proper frames and heartbeat; cancellation must stop timers. Reconnection must accept Last-Event-ID.
- Image endpoints return a real decodable JPEG with image/jpeg, not a JSON object/string labeled as JPEG.
- Provide fixture scenarios for 204 frame, initial image failure, failure after a good image, image-sequence 404, failed ROI load, duplicate-name 409, stale config revision, uncertain handling 503, expired session and failed delivery.
- Unknown method/path -> visible mock 404, not silent fabricated data.
- Mock errors, timers, network adapter and test credentials must remain preview/test-only and must not be integrated into production.

This is a requirement for a new mock preview, not a claim that a mock server already exists.

A valid synthetic 16x9 gray JPEG for the fixture can be decoded from this base64. Metadata dimensions above match it:

~~~text
/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAIBAQEBAQIBAQECAgICAgQDAgICAgUEBAMEBgUGBgYFBgYGBwkIBgcJBwYGCAsICQoKCgoKBggLDAsKDAkKCgr/2wBDAQICAgICAgUDAwUKBwYHCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgr/wAARCAAJABADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwAooooA/9k=
~~~

Decode with `Uint8Array.from(atob(base64), c => c.charCodeAt(0))` and return a Response with Content-Type image/jpeg. The image is synthetic and supplies no evaluation evidence.

## 8. Integration points

### 8.1 MUST KEEP UNCHANGED

**Infrastructure files and public contracts**

- package.json/lock, tsconfig, vite config, index.html, src/main.tsx, src/App.tsx, vite-env.d.ts.
- src/api/client.ts; src/api/eventStream.ts.
- src/auth/storage.ts; src/auth/AuthContext.tsx; src/auth/RouteGuards.tsx.
- src/pages/configFields.ts.
- Existing tests, E2E server/harness and scripts; do not weaken assertions or coverage thresholds.
- Appendix A includes the frozen source needed by an AI without code access. Use those source files as compatibility scaffolding, not replacement backend design.
- API paths, verbs, field names, UUID/cursor meanings, roles/enums, session key, environment names, cancellation and authorization behavior.
- Existing public page/component named exports and filenames. App imports them directly.

**Signatures**

The complete ApiClient/type definitions are in Appendix A. Keep every method signature, including positional argument order and AbortSignal.
Do not rename apiClient, ApiClient, ApiError, resolveApiBaseUrl, AuthProvider, useAuth, ProtectedRoute, AdminRoute, subscribeEventStream or token-storage functions.

Presentation public signatures:

~~~ts
import type { JSX } from "react";
import type { LiveFrameMetadata, CameraRoi, ManagedRoi, RoiRule } from "./api/client";

export declare function AppShell(): JSX.Element;
export declare function LoginPage(): JSX.Element;
export declare function LivePage(): JSX.Element;
export declare function EventsPage(): JSX.Element;
export declare function RoiAdminPage(): JSX.Element;
export declare function ConfigAdminPage(): JSX.Element;
export declare function AlertAdminPage(): JSX.Element;
export declare function ForbiddenPage(): JSX.Element;
export declare function NotFoundPage(): JSX.Element;
export declare function LiveOverlay(props: { metadata: LiveFrameMetadata; rois: CameraRoi[] }): JSX.Element;
export declare function RoiEditor(props: {
  cameraId: string;
  roi?: ManagedRoi;
  onSaved: (roi: ManagedRoi) => void;
  onCancel: () => void;
}): JSX.Element;
export declare function resolveLivePollMs(value: string | undefined): number;
export declare const ruleLabels: Record<RoiRule, string>;
~~~

The signatures describe contracts; use inferred return types or React.JSX.Element with the installed React typings rather than assuming a global JSX namespace.
Internal nonexported components can be refactored while preserving behavior.

**DOM/accessibility/test integration**

- #root, #login-title, #username, #password, #main-content and input name/label associations.
- Exact page headings, navigation labels, form labels, button/region/list accessible names and status/error strings documented above.
- Current tests use roles/text, not data-testid. No data-testid convention is established.
- ROI SVG image/polygon/polyline/points and percentage coordinates.
- Live canvas dimensions and drawing semantics.
- Input form names name, sourceType, sourceUri, secretRef, clearSecret, enabled and alert type.
- Handling transition values, note maxLength, source and ROI validation, config inheritance/conflict handling.
- Blob URL revocation and abort/timer cleanup.

No backend function depends on a CSS class or DOM ID. IDs and accessibility names are frontend/test contracts. CSS class renaming is allowed only when selectors/styles stay consistent and no existing tests break.

### 8.2 FREE TO CHANGE within those constraints

- Visual JSX structure and styling inside existing page/layout components.
- Spacing, grid arrangement, border treatment and presentational composition, while preserving functionality, semantic roles, baseline identity and responsive requirements.
- New local presentational components/assets in src/components and src/assets.
- Internal hook/helper names that are not exported integration points.
- CSS implementation/class names if updated consistently; accessible control names are not CSS freedom.
- Supplemental presentational icons using local inline SVG, not new packages.
- Additional tests for new UI. Existing tests must remain.

Not free to change: product scope, API/schema, runtime configuration, auth model, dependencies, mocks entering production, destructive behavior or backend files.

## 9. Visual, language, responsive and accessibility requirements

### 9.1 Visual baseline from the supplied HTML reference

Use a navy header, white navigation and white content panels on a cool gray background. Retain each existing route. Use the same font stack across navigation, headings, forms and tables.

| Element | Implemented value |
|---|---|
| Background / surface / secondary surface | #F3F4F6 / #FFFFFF / #F8F9FA |
| Text / secondary text / muted text | #18202D / #465165 / #667286 |
| Border / strong border | #DADFE5 / #BCC4CE |
| Primary button / hover / selected navigation | #1D2B47 / #2A3C61 / #E9EEF8 |
| Keyboard focus | 2px #3A6FD8, offset 3px |
| Risk badge foreground by LOW / MEDIUM / HIGH / CRITICAL | #1D6A3E / #76580A / #A24504 / #9B1B2B, with text and tinted background |
| ROI intrusion / restricted / loitering | #2B7BD8 / #B5307A / #12857F |
| Object overlay | #67F5C2 |
| Font | Locally installed Be Vietnam Pro, then Segoe UI, system-ui, sans-serif. No external font request. Body 14px/1.5, headings weight 600. |
| Content / controls | Max content width 1320px, panel corner radius 10px, inputs/buttons 6px |
| Camera wall | Full view shows all active cameras, three columns from 1100px and four from 1600px. Tile activation opens large camera plus its activity panel, stacked at 1050px or narrower. Single view one column. Four view up to two columns. Eight view four columns from 1250px, two below it, one at 520px or narrower. |

No supplied logo image, brand illustration, sound, notification audio or icon library exists.
No dark-mode implementation exists; dark-mode product requirements are UNKNOWN. Do not add it as if specified.

### 9.2 Language and responsiveness

- Vietnamese is the default. Login, shell, route errors, Live, Events and the three Settings editors switch between VI and EN. Saved names, user notes and identifiers are displayed as stored.
- `LocaleProvider` stores only the chosen locale in `localStorage["fa26ai42.ui.locale"]`. It updates the document language and tab title. The locale switch works on the current page even when storage is blocked.
- Date formatting currently uses Intl.DateTimeFormat("vi-VN"), browser-local timezone; explicit forced timezone is not configured. Use ISO timestamps as Date inputs; do not assume all displays must force UTC.
- Primary navigation is in the sticky header. At <=720px it wraps under the brand and session controls. Login columns and event list/detail also stack on narrow screens.
- Verified narrow viewport target: 375x812. No horizontal document overflow; long UUIDs wrap.
- Keep camera stage/aspect ratio, image and overlay aligned; forms and confirmations usable without horizontal scrolling.
- This is responsive web, not a separate mobile application.

### 9.3 Accessibility

- One main and one labeled primary navigation landmark on authenticated views. Settings adds a separately labeled navigation landmark for its three sections.
- Visible keyboard focus on links, buttons, inputs and any newly styled interactive controls.
- Programmatic labels and correct input/button types; no clickable div replacing real form controls.
- Header logout always accessible on narrow screens.
- Preserve login keyboard flow and Enter submission.
- Disabled/busy states must prevent duplicate writes.
- Keep errors/notices in accessible alert/status/live regions.
- Numeric coordinate entry is the accessible alternative to pointer-only ROI drawing.
- Preserve meaningful image alt text and canvas/SVG labels.
- Show status text as well as color.
- Existing tests cover concrete accessibility behaviors; a full WCAG audit has not been established. Its certification status is UNKNOWN.

## 10. Delivery rules for the receiving AI

1. Deliver a frontend-only patch, with an exact manifest of added/modified paths relative to reuse_project/frontend.
2. Mutable existing files: src/styles.css, src/layout/AppShell.tsx, and the presentation modules under src/pages listed in Section 4, except immutable configFields.ts.
3. Allowed additions: src/components/**, src/assets/** and new tests for the added UI. No overwrites of existing tests.
4. Do not return replacements for immutable foundation files. Appendix A copies may be used unchanged in an isolated preview workspace.
5. To run independently without the repository, reconstruct the frozen scaffolding from Appendix A, implement all page files with the specified exports, and add a preview-only mock bootstrap/adapter using 7.12. Label that scaffolding and mock bootstrap clearly as preview-only, excluded from the integration patch.
6. The host's package-lock.json is authoritative. Its complete transitive contents are not reproduced here: UNKNOWN to the receiving AI. For an isolated preview it may install only the exact package.json dependencies; do not deliver that regenerated lock over the host lock. Final integration must be validated against the host lock.
7. Do not add libraries or change versions/scripts/build config. No remote fonts/assets/services or fake production environment variables.
8. Do not call /_e2e endpoints from product code. They exist only in the owner's E2E harness.
9. Do not introduce TODO stubs, missing imports, placeholder handlers, fake success messages or invented API fields for implemented flows.
10. Preserve unknown/unimplemented product areas honestly. Do not fabricate user-management functionality or Task 8 screens.
11. Preserve everything in MUST KEEP UNCHANGED. Any required exception must be raised before delivery, not silently implemented.
12. No changes to backend, ai-worker, config, contracts, infra, Compose, .env secrets, model/media files or other project directories.
13. Include exact run/test commands and their actual results, browser screenshots from the mock preview, and known unverified items. Never claim real-backend tests passed if only mocks were available.
14. Do not remove old project files. Supply the patch for integrator review; owner-only deletion policy remains.
15. The intended final code must build/run without corrective edits. That is accepted only after the Section 11 gates, not by a promise in the delivery note.

## 11. Acceptance checklist

### 11.1 Static integration and build

- [ ] Every returned path is in allowed scope; no immutable source/config/test/dependency file is replaced.
- [ ] All exact named exports, props, routes and imports resolve on Windows and Linux.
- [ ] No new dependency, remote service, production mock import or invented environment variable.
- [ ] Strict TypeScript passes.
- [ ] Existing package-lock remains unchanged and dependency tree matches.
- [ ] Every source-imported asset is under a directory copied by the existing Dockerfile.
- [ ] Backend/AI/DB/contracts and current data remain untouched.
- [ ] No real credentials, filesystem video paths, token query strings or secrets are embedded in UI/assets/logs.

Run from reuse_project/frontend with the existing installed environment:

~~~powershell
npm ls --depth=0
npm run typecheck
npm run test:coverage -- --maxWorkers=2
npm run build
~~~

The existing coverage gates are 100% statements/branches/functions/lines for configured frontend source scope. Do not lower thresholds, exclude new business code or weaken existing tests to pass.
Current baseline: 150 frontend tests, 7 browser E2E tests. Added tests may increase counts.

### 11.2 Behavioral compatibility

- [ ] Login success/failure, keyboard flow, restore after reload and logout work.
- [ ] Expired token clears session; guard admin route -> forbidden without logout.
- [ ] All roles see only their navigation and authorized actions.
- [ ] All 25 UI-called HTTP combinations match Section 7 and unknown calls fail visibly.
- [ ] Live 204/image races/errors/session resets/ROI fallback/canvas scaling/cleanup work.
- [ ] SSE handles chunk boundaries/heartbeats/reconnect cursor/service-error and REST recovery.
- [ ] Concurrent SSE and REST cannot erase newer event updates.
- [ ] Event detail/snapshot loads; note/action transitions, terminal state and uncertain-write recovery work.
- [ ] Camera source validation, blank-edit preservation, secret clearing and soft removal work.
- [ ] ROI pointer/numeric drawing, coordinate-space preservation, rule switching, persistence and soft removal work.
- [ ] Config fields show concrete effective numbers/Bật-Tắt; zero/false, changed-only persistence, hierarchy, history limit, preflight checksum and stale conflict work.
- [ ] Alert create/edit/disabled test-send/confirmation/202/history/cursor flows work.
- [ ] No external provider is contacted during mock-only validation.
- [ ] Placeholder routes remain honest.
- [ ] Vietnamese accessible names and required DOM/SVG/canvas semantics remain compatible.
- [ ] 375px page has no horizontal overflow; all primary controls keyboard reachable.

### 11.3 Real-system verification by integrator

With TEST_DATABASE_URL and TEST_REDIS_URL configured for the owner's isolated test services, from repository root:

~~~powershell
& './reuse_project/tools/validate_task_06.ps1'
~~~

This includes migration round-trip on the dedicated test database; never point it at deployment data.

For the running dedicated local deployment, from reuse_project:

~~~powershell
& './tools/validate_task_07.ps1'
~~~

- [ ] Existing Playwright scenarios pass against the real test API/DB/Redis.
- [ ] New static frontend is built into the existing Nginx image by the integrator; changing src on disk alone does not update a running image.
- [ ] Deep links load through Nginx; auth, image Blobs and SSE work same-origin.
- [ ] Confirm required real-system checks using only the dedicated test deployment/dashboard channel.
- [ ] No integration acceptance is declared until actual returned code passes these gates.

## Appendix A. Frozen foundation source for the standalone receiving AI

The following copies are the actual current files. They are supplied to remove ambiguity for an AI that cannot inspect the repository. They remain unchanged in the integration patch. Implement the replaceable page/layout/style files around these contracts.

### A.1 frontend/package.json

~~~json
{
  "name": "fa26ai42-frontend",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "packageManager": "npm@11.6.2",
  "engines": {
    "node": ">=24.0.0 <25"
  },
  "scripts": {
    "dev": "vite --host 0.0.0.0",
    "build": "tsc --noEmit && vite build",
    "preview": "vite preview --host 0.0.0.0",
    "test": "vitest run",
    "test:coverage": "vitest run --coverage",
    "test:e2e": "playwright test",
    "typecheck": "tsc --noEmit"
  },
  "dependencies": {
    "react": "19.3.1",
    "react-dom": "19.3.1",
    "react-router-dom": "7.18.5"
  },
  "devDependencies": {
    "@playwright/test": "1.58.2",
    "@testing-library/jest-dom": "7.0.1",
    "@testing-library/react": "16.3.3",
    "@testing-library/user-event": "14.6.8",
    "@types/react": "19.3.0",
    "@types/react-dom": "19.3.0",
    "@vitejs/plugin-react": "6.2.1",
    "@vitest/coverage-v8": "5.1.0",
    "jsdom": "29.1.1",
    "typescript": "7.0.2",
    "vite": "8.3.5",
    "vitest": "5.1.0"
  }
}
~~~

### A.2 frontend/index.html

~~~html
<!doctype html>
<html lang="vi">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="theme-color" content="#1d2b47" />
    <title>FA26AI42 | Giám sát an ninh</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
~~~

### A.3 frontend/tsconfig.json

~~~json
{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "allowJs": false,
    "skipLibCheck": true,
    "esModuleInterop": true,
    "allowSyntheticDefaultImports": true,
    "strict": true,
    "forceConsistentCasingInFileNames": true,
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "types": ["vite/client", "vitest/globals", "@testing-library/jest-dom"]
  },
  "include": ["src", "vite.config.ts", "vite.config.test.ts"]
}
~~~

### A.4 frontend/vite.config.ts

~~~ts
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const apiProxyTarget = env.DEV_API_PROXY_TARGET?.trim() || "http://127.0.0.1:8000";

  return {
    plugins: [react()],
    server: {
      proxy: {
        "/api": {
          target: apiProxyTarget,
          changeOrigin: false
        }
      }
    },
    preview: {
      proxy: {
        "/api": {
          target: apiProxyTarget,
          changeOrigin: false
        }
      }
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      coverage: {
        provider: "v8",
        include: ["src/**/*.{ts,tsx}"],
        exclude: ["src/main.tsx", "src/test/**", "src/vite-env.d.ts"],
        thresholds: {
          statements: 100,
          branches: 100,
          functions: 100,
          lines: 100
        }
      }
    }
  };
});
~~~

### A.5 frontend/src/vite-env.d.ts

~~~ts
/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_LIVE_FRAME_POLL_MS?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
~~~

### A.6 frontend/src/main.tsx

~~~tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import "./styles.css";

const root = document.getElementById("root");
if (root === null) {
  throw new Error("Không tìm thấy phần tử root");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>
);
~~~

### A.7 frontend/src/App.tsx

~~~tsx
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { apiClient } from "./api/client";
import { AuthProvider } from "./auth/AuthContext";
import { AdminRoute, ProtectedRoute } from "./auth/RouteGuards";
import { LocaleProvider } from "./i18n/LocaleContext";
import { AppShell } from "./layout/AppShell";
import { SettingsLayout } from "./layout/SettingsLayout";
import { LoginPage } from "./pages/LoginPage";
import { LivePage } from "./pages/LivePage";
import { EventsPage } from "./pages/EventsPage";
import { RoiAdminPage } from "./pages/RoiAdminPage";
import { ConfigAdminPage } from "./pages/ConfigAdminPage";
import { AlertAdminPage } from "./pages/AlertAdminPage";
import { ForbiddenPage, NotFoundPage } from "./pages/Pages";

export const AppRoutes = () => (
  <LocaleProvider>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/live" replace />} />
          <Route path="live" element={<LivePage />} />
          <Route path="events" element={<EventsPage />} />
          <Route path="forbidden" element={<ForbiddenPage />} />
          <Route element={<AdminRoute />}>
            <Route path="admin/users" element={<Navigate to="/live" replace />} />
            <Route path="admin/cameras" element={<Navigate to="/live?manage=cameras" replace />} />
            <Route element={<SettingsLayout />}>
              <Route path="admin/rois" element={<RoiAdminPage />} />
              <Route path="admin/config" element={<ConfigAdminPage />} />
              <Route path="admin/alerts" element={<AlertAdminPage />} />
            </Route>
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  </LocaleProvider>
);

export const App = () => (
  <AuthProvider api={apiClient}>
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  </AuthProvider>
);
~~~

### A.8 frontend/src/api/client.ts

~~~ts
import { readAccessToken } from "../auth/storage";
import type { CaptureEvidence, EventDeliveryPage, GroupCounts, GroupDetail, GroupFilters, GroupHandlingRequest, GroupHandlingResult, GroupPage, OccurrencePage, RiskPolicy } from "../alerts/types";

export type UserRole = "admin" | "user";

export interface CurrentUser {
  public_id: string;
  username: string;
  role: UserRole;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface CameraSummary {
  public_id: string;
  name: string;
}

export interface ManagedCamera extends CameraSummary {
  source_type: "rtsp" | "file";
  enabled: boolean;
  health_status: "unknown" | "online" | "offline" | "degraded";
}

export interface CameraChange {
  name: string;
  enabled: boolean;
  source_type?: ManagedCamera["source_type"];
  source_uri?: string;
  secret_ref?: string | null;
}

export type AlertChannelType = "dashboard" | "telegram" | "email";
export interface AlertChannel {
  public_id: string;
  name: string;
  channel_type: AlertChannelType;
  enabled: boolean;
}
export interface AlertChannelChange {
  name: string;
  enabled: boolean;
  channel_type?: AlertChannelType;
}
export interface AlertDelivery {
  delivery_ref: string;
  event_id: string | null;
  status: "pending" | "sending" | "sent" | "failed" | "rate_limited";
  attempt_count: number;
  created_at: string;
  next_attempt_at: string | null;
  sent_at: string | null;
  last_error_code: string | null;
}
export interface AlertDeliveryPage {
  items: AlertDelivery[];
  next_cursor: string | null;
}

export type HandlingStatus = "new" | "acknowledged" | "resolved" | "dismissed" | "false_alarm";
export type HandlingAction = Exclude<HandlingStatus, "new">;

export interface SecurityEvent {
  event_id: string;
  event_type: "intrusion" | "restricted" | "loitering";
  status: "active" | "ended";
  handling_status: HandlingStatus;
  handling_note: string | null;
  camera_id: string;
  roi_id: string;
  canonical_track_id: string;
  object_class: string;
  risk_score: number;
  risk_level: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  started_at: string;
  snapshot_path: string | null;
  clip_path?: string | null;
  bbox?: {x1:number;y1:number;x2:number;y2:number};
  last_observed_at?: string;
  ended_at?: string|null;
  metadata?: {
    roi_name?: string; semantic_class?: string | null;
    attributes?: {roi_name?:string;semantic_class?:string|null;evidence?:CaptureEvidence;risk_policy?:RiskPolicy};
    risk_factors?: Record<string,number>;
  };
}

export interface LiveFrameMetadata {
  schema_version?: "1.0.0" | "2.0.0";
  behaviors?: import("../behaviors/types").LiveBehavior[];
  camera_session_id: string;
  frame_sequence: number;
  captured_at: string;
  source: { width: number; height: number };
  objects: Array<{
    canonical_track_id: string;
    class_name: string;
    group: ObjectGroup;
    foot_point: { x: number; y: number };
    semantic_class: "person_moto" | null;
    bbox: { x1: number; y1: number; x2: number; y2: number };
  }>;
}

export interface CameraRoi {
  name: string;
  enabled: boolean;
  coordinate_space: { width: number; height: number; mode: "pixel" | "normalized" };
  polygon: Array<[number, number]>;
}

export type RoiRule = SecurityEvent["event_type"];
export type ObjectGroup = "people" | "two_wheelers" | "four_wheelers";

export interface RoiChange extends CameraRoi {
  rule_type: RoiRule;
  groups_watched: ObjectGroup[];
  groups_forbidden: ObjectGroup[];
  rule_parameters: Record<string, unknown>;
}

export interface ManagedRoi extends RoiChange {
  public_id: string;
}

export type ConfigScope = "global" | "camera" | "roi";
export type ConfigOverrides = Record<string, unknown>;
export interface EffectiveConfig {
  current_revision:number;config_version:"2.0.0";active_override:ConfigOverrides;effective_config:ConfigOverrides;checksum:string;
}

export interface ConfigTarget {
  scope: ConfigScope;
  scope_public_id: string | null;
}

export interface ConfigRevision extends ConfigTarget {
  config: ConfigOverrides;
  config_version: string;
  revision: number;
  checksum: string;
  is_active: boolean;
}

export interface AuthApi {
  login: (username: string, password: string) => Promise<TokenResponse>;
  getCurrentUser: () => Promise<CurrentUser>;
  setUnauthorizedHandler: (handler: () => void) => void;
}

interface ApiClientOptions {
  baseUrl: string;
  getAccessToken: () => string | null;
  onUnauthorized?: () => void;
}

interface ErrorPayload {
  detail?: unknown;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export class ApiClient implements AuthApi {
  private readonly baseUrl: string;
  private readonly getAccessToken: () => string | null;
  private onUnauthorized: () => void;

  constructor({ baseUrl, getAccessToken, onUnauthorized = () => undefined }: ApiClientOptions) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.getAccessToken = getAccessToken;
    this.onUnauthorized = onUnauthorized;
  }

  setUnauthorizedHandler(handler: () => void): void {
    this.onUnauthorized = handler;
  }

  async login(username: string, password: string): Promise<TokenResponse> {
    return this.request<TokenResponse>(
      "/auth/token",
      {
        method: "POST",
        body: JSON.stringify({ username, password })
      },
      false
    );
  }

  async getCurrentUser(): Promise<CurrentUser> {
    return this.request<CurrentUser>("/auth/me");
  }

  async listCameras(signal: AbortSignal): Promise<ManagedCamera[]> {
    return this.request<ManagedCamera[]>("/cameras", { signal, cache: "no-store" });
  }

  getCamera(id: string, signal: AbortSignal): Promise<ManagedCamera> {
    return this.request(`/cameras/${encodeURIComponent(id)}`, { signal, cache: "no-store" });
  }

  saveCamera(id: undefined, change: CameraChange, signal: AbortSignal): Promise<ManagedCamera>;
  saveCamera(id: string, change: Partial<CameraChange>, signal: AbortSignal): Promise<ManagedCamera>;
  saveCamera(id: string | undefined, change: Partial<CameraChange>, signal: AbortSignal): Promise<ManagedCamera> {
    const path = id ? `/cameras/${encodeURIComponent(id)}` : "/cameras";
    return this.request(path, { method: id ? "PATCH" : "POST", signal, body: JSON.stringify(change) });
  }

  async removeCamera(id: string, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/cameras/${encodeURIComponent(id)}`, { method: "DELETE", signal });
  }

  listEvents(signal: AbortSignal): Promise<SecurityEvent[]> {
    return this.request("/events", { signal, cache: "no-store" });
  }

  listEventGroups(filters: GroupFilters, cursor: string | null, signal: AbortSignal): Promise<GroupPage> {
    return this.request(`/events/groups${this.groupQuery(filters, cursor, true)}`, {signal,cache:"no-store"});
  }

  getEventGroupCounts(filters: GroupFilters, signal: AbortSignal): Promise<GroupCounts> {
    return this.request(`/events/counts${this.groupQuery(filters, null, false)}`, {signal,cache:"no-store"});
  }

  getEventGroup(id: string, signal: AbortSignal): Promise<GroupDetail> {
    return this.request(`/events/groups/${encodeURIComponent(id)}`, {signal,cache:"no-store"});
  }

  async deleteEventGroup(id: string, revision: number, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/events/groups/${encodeURIComponent(id)}`, {
      method:"DELETE",signal,headers:{"If-Match":`"${revision}"`}
    });
  }

  listEventGroupOccurrences(id: string, cursor: string | null, signal: AbortSignal): Promise<OccurrencePage> {
    const query = new URLSearchParams({limit:"50"});
    if (cursor) query.set("cursor",cursor);
    return this.request(`/events/groups/${encodeURIComponent(id)}/events?${query}`, {signal,cache:"no-store"});
  }

  updateEventGroup(id: string, body: GroupHandlingRequest, signal: AbortSignal): Promise<GroupHandlingResult> {
    return this.request(`/events/groups/${encodeURIComponent(id)}`, {method:"PATCH",signal,body:JSON.stringify(body)});
  }

  async getEventFullSnapshot(id: string, signal: AbortSignal): Promise<Blob> {
    return (await this.fetchResponse(`/events/${encodeURIComponent(id)}/full-snapshot`, {
      signal,cache:"no-store",headers:{Accept:"image/jpeg"}
    })).blob();
  }

  async getEventClip(id: string, signal: AbortSignal): Promise<Blob> {
    return (await this.fetchResponse(`/events/${encodeURIComponent(id)}/clip`, {
      signal,cache:"no-store",headers:{Accept:"video/mp4"}
    })).blob();
  }

  listEventDeliveries(id: string, cursor: string | null, signal: AbortSignal): Promise<EventDeliveryPage> {
    const query = new URLSearchParams({limit:"50"});
    if (cursor) query.set("cursor",cursor);
    return this.request(`/events/${encodeURIComponent(id)}/deliveries?${query}`, {signal,cache:"no-store"});
  }

  private groupQuery(filters: GroupFilters, cursor: string | null, list: boolean): string {
    const query = new URLSearchParams();
    for (const key of ["camera_id","roi_id","event_type"] as const) {
      if (filters[key]) query.set(key,filters[key]);
    }
    if (list) {
      if (filters.chip) query.set("chip",filters.chip);
      query.set("limit","50");
      if (cursor) query.set("cursor",cursor);
    }
    return query.size ? `?${query}` : "";
  }

  listCameraEvents(cameraId: string, signal: AbortSignal): Promise<SecurityEvent[]> {
    return this.request(`/events?camera_id=${encodeURIComponent(cameraId)}&limit=100`, { signal, cache: "no-store" });
  }

  openEventStream(cursor: string, signal: AbortSignal): Promise<Response> {
    const headers = new Headers({ Accept: "text/event-stream" });
    if (cursor) headers.set("Last-Event-ID", cursor);
    return this.fetchResponse("/events/stream", { signal, headers, cache: "no-store" });
  }

  getEvent(eventId: string, signal: AbortSignal): Promise<SecurityEvent> {
    return this.request(`/events/${encodeURIComponent(eventId)}`, { signal, cache: "no-store" });
  }

  async getEventSnapshot(eventId: string, signal: AbortSignal): Promise<Blob> {
    const response = await this.fetchResponse(`/events/${encodeURIComponent(eventId)}/snapshot`, {
      signal, cache: "no-store", headers: { Accept: "image/jpeg" }
    });
    return response.blob();
  }

  updateEventHandling(eventId: string, status: HandlingAction, note: string | null,
    signal: AbortSignal): Promise<SecurityEvent> {
    return this.request(`/events/${encodeURIComponent(eventId)}/handling`, {
      method: "PATCH", signal, body: JSON.stringify({ handling_status: status, note })
    });
  }

  listCameraRois(cameraId: string, signal: AbortSignal): Promise<ManagedRoi[]> {
    return this.request(`/cameras/${encodeURIComponent(cameraId)}/rois`, { signal, cache: "no-store" });
  }

  saveRoi(cameraId: string, roiId: string | undefined, change: RoiChange, signal: AbortSignal): Promise<ManagedRoi> {
    const path = roiId ? `/rois/${encodeURIComponent(roiId)}` : `/cameras/${encodeURIComponent(cameraId)}/rois`;
    return this.request(path, { method: roiId ? "PATCH" : "POST", signal, body: JSON.stringify(change) });
  }

  async removeRoi(roiId: string, signal: AbortSignal): Promise<void> {
    await this.fetchResponse(`/rois/${encodeURIComponent(roiId)}`, { method: "DELETE", signal });
  }

  listConfigRevisions(signal: AbortSignal): Promise<ConfigRevision[]> {
    return this.request("/config-revisions", { signal, cache: "no-store" });
  }

  createConfigRevision(target: ConfigTarget, config: ConfigOverrides, signal: AbortSignal): Promise<ConfigRevision> {
    return this.request("/config-revisions", {
      method: "POST", signal, body: JSON.stringify({ ...target, config_version: "1.1.0", config })
    });
  }

  getEffectiveConfig(signal:AbortSignal):Promise<EffectiveConfig> {
    return this.request("/config-revisions/effective?scope=global",{signal,cache:"no-store"});
  }

  createConfigRevisionV2(target:ConfigTarget,config:ConfigOverrides,expectedRevision:number,signal:AbortSignal):Promise<ConfigRevision> {
    return this.request("/config-revisions",{method:"POST",signal,body:JSON.stringify({...target,config_version:"2.0.0",expected_revision:expectedRevision,config})});
  }

  listAlertChannels(signal: AbortSignal): Promise<AlertChannel[]> {
    return this.request("/alert-channels", { signal, cache: "no-store" });
  }

  saveAlertChannel(id: string | undefined, change: AlertChannelChange, signal: AbortSignal): Promise<AlertChannel> {
    const path = id ? `/alert-channels/${encodeURIComponent(id)}` : "/alert-channels";
    return this.request(path, { method: id ? "PATCH" : "POST", signal, body: JSON.stringify(change) });
  }

  queueAlertTest(id: string, signal: AbortSignal): Promise<AlertDelivery> {
    return this.request(`/alert-channels/${encodeURIComponent(id)}/test-send`, { method: "POST", signal });
  }

  listAlertDeliveries(id: string, before: string | null, signal: AbortSignal): Promise<AlertDeliveryPage> {
    const suffix = before === null ? "" : `?before=${encodeURIComponent(before)}`;
    return this.request(`/alert-channels/${encodeURIComponent(id)}/deliveries${suffix}`, { signal, cache: "no-store" });
  }

  async getLiveFrame(cameraId: string, signal: AbortSignal): Promise<LiveFrameMetadata | null> {
    const response = await this.fetchResponse(
      `/cameras/${encodeURIComponent(cameraId)}/live-frame`,
      { signal, cache: "no-store" }
    );
    return response.status === 204 ? null : (await response.json()) as LiveFrameMetadata;
  }

  async getBehaviorLiveFrame(cameraId: string, signal: AbortSignal): Promise<LiveFrameMetadata | null> {
    try {
      const response = await this.fetchResponse(`/cameras/${encodeURIComponent(cameraId)}/live-frame-v2`, {signal, cache:"no-store"});
      if (response.status !== 204) return await response.json() as LiveFrameMetadata;
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error;
    }
    return this.getLiveFrame(cameraId, signal);
  }

  async getBehaviorLiveImage(cameraId: string, frame: LiveFrameMetadata, signal: AbortSignal): Promise<Blob> {
    const query = new URLSearchParams({camera_session_id:frame.camera_session_id, frame_sequence:String(frame.frame_sequence)});
    const response = await this.fetchResponse(`/cameras/${encodeURIComponent(cameraId)}/live-frame-v2/image?${query}`,
      {signal, cache:"no-store", headers:{Accept:"image/jpeg"}});
    return response.blob();
  }

  listBehaviors(params: URLSearchParams, signal: AbortSignal): Promise<import("../behaviors/types").BehaviorPage> {
    return this.request(`/behavior-occurrences?${params}`, {signal, cache:"no-store"});
  }

  getBehavior(id:string, signal: AbortSignal): Promise<import("../behaviors/types").BehaviorOccurrence> {
    return this.request(`/behavior-occurrences/${encodeURIComponent(id)}`, {signal, cache:"no-store"});
  }

  handleBehavior(id:string, state: import("../behaviors/types").BehaviorHandling, signal:AbortSignal): Promise<import("../behaviors/types").BehaviorOccurrence> {
    return this.request(`/behavior-occurrences/${encodeURIComponent(id)}/handling`, {method:"PATCH", signal,
      body:JSON.stringify({handling_status:state,note:null})});
  }

  async getBehaviorMedia(id:string, kind:"snapshot"|"clip", signal:AbortSignal):Promise<Blob> {
    const result = await this.fetchResponse(`/behavior-occurrences/${encodeURIComponent(id)}/media/${kind}`,
      {signal, cache:"no-store", headers:{Accept:kind === "clip" ? "video/mp4" : "image/jpeg"}});
    return result.blob();
  }

  getBehaviorConfig(target:ConfigTarget, signal:AbortSignal):Promise<import("../behaviors/types").BehaviorEffective> {
    const params = new URLSearchParams({scope:target.scope});
    if (target.scope_public_id) params.set("scope_public_id",target.scope_public_id);
    return this.request(`/config-revisions/behaviors?${params}`,{signal,cache:"no-store"});
  }

  saveBehaviorConfig(target:ConfigTarget, changes:ConfigOverrides, expected_revision:number, signal:AbortSignal):Promise<ConfigRevision> {
    return this.request("/config-revisions", {method:"POST",signal,
      body:JSON.stringify({...target,expected_revision,config_version:"2.1.0",config:{behaviors:changes}})});
  }

  async getLiveImage(cameraId: string, sequence: number, signal: AbortSignal): Promise<Blob> {
    const response = await this.fetchResponse(
      `/cameras/${encodeURIComponent(cameraId)}/live-frame/image?frame_sequence=${sequence}`,
      { headers: { Accept: "image/jpeg" }, signal, cache: "no-store" }
    );
    return response.blob();
  }

  private async request<T>(path: string, init: RequestInit = {}, authenticated = true): Promise<T> {
    const response = await this.fetchResponse(path, init, authenticated);
    return (await response.json()) as T;
  }

  private async fetchResponse(path: string, init: RequestInit, authenticated = true): Promise<Response> {
    const headers = new Headers(init.headers);
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    if (init.body !== undefined) {
      headers.set("Content-Type", "application/json");
    }
    const token = authenticated ? this.getAccessToken() : null;
    if (token !== null) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      const error = await this.createError(response);
      if (response.status === 401) {
        this.onUnauthorized();
      }
      throw error;
    }
    return response;
  }

  private async createError(response: Response): Promise<ApiError> {
    let message = `Yêu cầu không thành công (${response.status})`;
    try {
      const body = (await response.json()) as ErrorPayload;
      if (typeof body.detail === "string" && body.detail.trim()) {
        message = body.detail;
      }
    } catch {
      // Public fallback above intentionally hides non-JSON upstream content.
    }
    return new ApiError(response.status, message);
  }
}

export const resolveApiBaseUrl = (configuredValue: string | undefined): string =>
  configuredValue?.trim() || "/api/v1";

export const apiClient = new ApiClient({
  baseUrl: resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL),
  getAccessToken: readAccessToken
});
~~~

### A.9 frontend/src/api/eventStream.ts

~~~ts
import { ApiError, apiClient, type SecurityEvent } from "./client";

export type EventStreamStatus = "connecting" | "connected" | "reconnecting" | "stopped";

const reconnectDelayMs = 1000;
const frameSeparator = /\r?\n\r?\n/;
const ignoreClosedReader = () => {};

function readMessage(frame: string) {
  let type = "";
  let cursor = "";
  const data: string[] = [];
  for (const line of frame.split(/\r?\n/)) {
    if (line.startsWith("event:")) type = line.slice(6).trimStart();
    if (line.startsWith("id:")) cursor = line.slice(3).trimStart();
    if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }
  if (type === "service-error") throw new Error("SSE upstream unavailable");
  if (type !== "security-event") return;
  const payload: SecurityEvent = JSON.parse(data.join("\n"));
  if (!cursor || typeof payload?.event_id !== "string") throw new Error("Invalid security event");
  return { cursor, payload };
}

export function subscribeEventStream({
  onOpen, onEvent, onStatus
}: {
  onOpen: () => void;
  onEvent: (event: SecurityEvent) => void;
  onStatus: (status: EventStreamStatus) => void;
}): () => void {
  const controller = new AbortController();
  const { signal } = controller;
  let cursor = "";
  let timer: number | undefined;
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;

  async function connect() {
    try {
      const response = await apiClient.openEventStream(cursor, signal);
      if (!response.body || response.headers.get("Content-Type")?.split(";")[0] !== "text/event-stream") {
        throw new Error("Expected an SSE response");
      }
      reader = response.body.getReader();
      if (signal.aborted) return;
      onStatus("connected");
      onOpen();
      const decoder = new TextDecoder();
      let buffer = "";
      while (!signal.aborted) {
        const chunk = await reader.read();
        if (signal.aborted || chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        const frames = buffer.split(frameSeparator);
        buffer = frames.pop()!;
        for (const frame of frames) {
          const message = readMessage(frame);
          if (message) {
            onEvent(message.payload);
            cursor = message.cursor;
          }
        }
      }
    } catch (error) {
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        if (!signal.aborted) onStatus("stopped");
        return;
      }
    } finally {
      void reader?.cancel().catch(ignoreClosedReader);
      reader = undefined;
    }
    if (!signal.aborted) {
      onStatus("reconnecting");
      timer = window.setTimeout(() => void connect(), reconnectDelayMs);
    }
  }

  void connect();
  return () => {
    controller.abort();
    window.clearTimeout(timer);
    void reader?.cancel().catch(ignoreClosedReader);
  };
}
~~~

### A.10 frontend/src/auth/storage.ts

~~~ts
export const ACCESS_TOKEN_STORAGE_KEY = "fa26ai42.access_token";

export const readAccessToken = (): string | null => {
  const token = sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY);
  return token?.trim() ? token : null;
};

export const writeAccessToken = (token: string): void => {
  if (!token.trim()) {
    throw new Error("Token không được để trống");
  }
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, token);
};

export const clearAccessToken = (): void => {
  sessionStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
};
~~~

### A.11 frontend/src/auth/AuthContext.tsx

~~~tsx
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState
} from "react";

import type { AuthApi, CurrentUser } from "../api/client";
import { clearAccessToken, readAccessToken, writeAccessToken } from "./storage";

export type AuthStatus = "loading" | "anonymous" | "authenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: CurrentUser | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

interface AuthProviderProps {
  api: AuthApi;
  children: ReactNode;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider = ({ api, children }: AuthProviderProps) => {
  const initialToken = useRef(readAccessToken());
  const [status, setStatus] = useState<AuthStatus>(initialToken.current ? "loading" : "anonymous");
  const [user, setUser] = useState<CurrentUser | null>(null);

  const logout = useCallback(() => {
    clearAccessToken();
    setUser(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    api.setUnauthorizedHandler(logout);
    return () => api.setUnauthorizedHandler(() => undefined);
  }, [api, logout]);

  useEffect(() => {
    if (initialToken.current === null) {
      return;
    }
    let active = true;
    void api
      .getCurrentUser()
      .then((currentUser) => {
        if (active) {
          setUser(currentUser);
          setStatus("authenticated");
        }
      })
      .catch(() => {
        if (active) {
          logout();
        }
      });
    return () => {
      active = false;
    };
  }, [api, logout]);

  const login = useCallback(
    async (username: string, password: string) => {
      setStatus("loading");
      try {
        const token = await api.login(username, password);
        writeAccessToken(token.access_token);
        const currentUser = await api.getCurrentUser();
        setUser(currentUser);
        setStatus("authenticated");
      } catch (error) {
        logout();
        throw error;
      }
    },
    [api, logout]
  );

  const value = useMemo(
    () => ({ status, user, login, logout }),
    [status, user, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = (): AuthContextValue => {
  const context = useContext(AuthContext);
  if (context === null) {
    throw new Error("useAuth phải được dùng bên trong AuthProvider");
  }
  return context;
};
~~~

### A.12 frontend/src/auth/RouteGuards.tsx

~~~tsx
import { Navigate, Outlet } from "react-router-dom";

import { useLocale } from "../i18n/LocaleContext";
import { useAuth } from "./AuthContext";

export const ProtectedRoute = () => {
  const { status } = useAuth();
  const { text } = useLocale();
  if (status === "loading") {
    return <p className="route-status" role="status">{text.checkingSession}</p>;
  }
  if (status === "anonymous") {
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
};

export const AdminRoute = () => {
  const { user } = useAuth();
  return user?.role === "admin" ? <Outlet /> : <Navigate to="/forbidden" replace />;
};
~~~

### A.13 frontend/src/pages/configFields.ts

~~~ts
import type { ConfigOverrides } from "../api/client";

type NumberField = {
  kind: "number"; path: string; label: string; min: number; max?: number; integer?: boolean; positive?: boolean;
};
type BooleanField = { kind: "boolean"; path: string; label: string };
type Field = NumberField | BooleanField;

function numeric(path: string, label: string, options: Partial<Omit<NumberField, "kind" | "path" | "label">> = {}): NumberField {
  return { path, label, kind: "number", min: 0, ...options };
}

function toggle(path: string, label: string): BooleanField {
  return { path, label, kind: "boolean" };
}

const ratio = { max: 1 };
const points = { integer: true, max: 100 };
const frames = { integer: true, min: 1 };
const positive = { positive: true };
const orderedPairs = [
  ["tracker.track_low_threshold", "tracker.track_high_threshold", "Ngưỡng theo dõi thấp không được vượt ngưỡng cao."],
  ["video.reconnect_initial_delay_seconds", "video.reconnect_max_delay_seconds",
    "Độ trễ kết nối ban đầu không được vượt độ trễ tối đa."]
] as const;

export const configSections: Array<{ label: string; fields: Field[] }> = [
  { label: "Thời gian sự kiện", fields: [
    numeric("timing.debounce_seconds", "Chống nhiễu (giây)"),
    numeric("timing.end_grace_seconds", "Chờ trước khi kết thúc (giây)"),
    numeric("timing.cooldown_seconds", "Chờ trước sự kiện tiếp theo (giây)"),
    numeric("timing.update_interval_seconds", "Khoảng cập nhật sự kiện (giây)", positive)
  ] },
  { label: "Luật và điểm rủi ro", fields: [
    numeric("rules.loitering.duration_seconds", "Thời gian hiện diện mặc định (giây)", positive),
    numeric("risk.base_scores.intrusion", "Điểm xâm nhập", points),
    numeric("risk.base_scores.restricted", "Điểm vi phạm vùng cấm", points),
    numeric("risk.base_scores.loitering", "Điểm hiện diện quá lâu", points),
    numeric("risk.duration_bonus.after_seconds", "Thời gian bắt đầu cộng điểm (giây)"),
    numeric("risk.duration_bonus.points", "Điểm cộng theo thời lượng", points)
  ] },
  { label: "Bằng chứng", fields: [
    toggle("media.snapshot_enabled", "Lưu ảnh bằng chứng"),
    toggle("media.clip_enabled", "Lưu video bằng chứng"),
    numeric("media.pre_event_seconds", "Thời lượng trước sự kiện (giây)"),
    numeric("media.post_event_seconds", "Thời lượng sau sự kiện (giây)")
  ] },
  { label: "Phát hiện và theo dõi", fields: [
    numeric("detector.confidence_threshold", "Ngưỡng độ tin cậy", ratio),
    numeric("detector.iou_threshold", "Ngưỡng IoU phát hiện", ratio),
    numeric("tracker.track_high_threshold", "Ngưỡng theo dõi cao", ratio),
    numeric("tracker.track_low_threshold", "Ngưỡng theo dõi thấp", ratio),
    numeric("tracker.new_track_threshold", "Ngưỡng tạo track mới", ratio),
    numeric("tracker.match_threshold", "Ngưỡng ghép track", ratio),
    numeric("tracker.track_buffer_frames", "Bộ đệm track (khung hình)", frames),
    numeric("tracker.class_vote_window", "Cửa sổ bỏ phiếu lớp (khung hình)", frames),
    numeric("tracker.id_recovery_window_frames", "Cửa sổ khôi phục ID (khung hình)", { integer: true }),
    numeric("tracker.id_recovery_iou_threshold", "Ngưỡng IoU khôi phục ID", ratio),
    numeric("tracker.id_recovery_distance_pixels", "Khoảng cách khôi phục ID (pixel)")
  ] },
  { label: "Ghép người và xe máy", fields: [
    toggle("association.person_moto.enabled", "Ghép người và xe máy"),
    numeric("association.person_moto.max_distance_pixels", "Khoảng cách ghép tối đa (pixel)"),
    numeric("association.person_moto.minimum_overlap_ratio", "Tỷ lệ chồng lấp tối thiểu", ratio),
    numeric("association.person_moto.confirmation_frames", "Xác nhận ghép (khung hình)", frames),
    numeric("association.person_moto.release_frames", "Chờ tách (khung hình)", frames)
  ] },
  { label: "Kết nối video", fields: [
    toggle("video.reconnect_enabled", "Tự kết nối lại"),
    numeric("video.reconnect_initial_delay_seconds", "Độ trễ kết nối lại ban đầu (giây)", positive),
    numeric("video.reconnect_max_delay_seconds", "Độ trễ kết nối lại tối đa (giây)", positive),
    numeric("video.reconnect_backoff_multiplier", "Hệ số tăng độ trễ", { min: 1 })
  ] }
];

function asRecord(value: unknown): ConfigOverrides {
  return value && typeof value === "object" && !Array.isArray(value) ? value as ConfigOverrides : {};
}

function readValue(config: ConfigOverrides, path: string): unknown {
  return path.split(".").reduce<unknown>((parent, part) => asRecord(parent)[part], config);
}

export function fieldValue(config: ConfigOverrides, field: Field): string {
  const value = readValue(config, field.path);
  return typeof value === field.kind ? String(value) : "";
}

function updateValue(config: ConfigOverrides, [key, ...rest]: string[], value: number | boolean | undefined) {
  if (rest.length) {
    const child = asRecord(config[key]);
    const next = { ...child };
    updateValue(next, rest, value);
    if (Object.keys(next).length) config[key] = next;
    else delete config[key];
  } else if (value === undefined) {
    delete config[key];
  } else {
    config[key] = value;
  }
}

export function buildOverrides(base: ConfigOverrides, changes: Record<string, string>):
  { config: ConfigOverrides } | { error: string } {
  const config = { ...base };
  for (const { fields } of configSections) {
    for (const field of fields) {
      const raw = changes[field.path];
      if (raw === undefined) continue;
      let value: number | boolean | undefined;
      if (raw !== "") {
        if (field.kind === "boolean") {
          value = raw === "true";
        } else {
          value = Number(raw);
          if (!Number.isFinite(value) || value < field.min || (field.positive && value === 0) ||
              (field.max !== undefined && value > field.max) || (field.integer && !Number.isSafeInteger(value))) {
            return { error: `Giá trị không hợp lệ cho “${field.label}”.` };
          }
        }
      }
      updateValue(config, field.path.split("."), value);
    }
  }
  if (Object.keys(config).length === 0) return { error: "Revision cần ít nhất một mục ghi đè." };
  for (const [lowerPath, upperPath, error] of orderedPairs) {
    const lower = readValue(config, lowerPath);
    const upper = readValue(config, upperPath);
    if (typeof lower === "number" && typeof upper === "number" && lower > upper) return { error };
  }
  return { config };
}
~~~

### A.14 frontend/src/test/setup.ts

~~~ts
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
~~~


## Appendix B. Exact validation and mutation-error copy

Keep these existing strings where the corresponding branch is rendered. They supplement Section 6 and the immutable configFields helper; they are not new backend error codes.

| Context | Exact text |
|---|---|
| Camera blank name | Nhập tên camera. |
| Missing source after type selection/change | Nhập nguồn video cho loại nguồn đã chọn. |
| Invalid file source | Nguồn file phải là đường dẫn tương đối trong thư mục video. |
| Invalid RTSP | Nhập địa chỉ RTSP hoặc RTSPS hợp lệ. |
| RTSP contains credentials | Nguồn RTSP không được chứa thông tin đăng nhập. |
| Invalid camera secret reference | Nhập tên biến môi trường hợp lệ. |
| Clear and replace reference together | Chỉ chọn một cách cập nhật tham chiếu bí mật. |
| Camera duplicate | Tên camera đã tồn tại. |
| Camera uncertain mutation | Không xác nhận được thay đổi. Hãy tải lại danh sách để kiểm tra. |
| ROI invalid coordinate | Nhập tọa độ X và Y từ 0 đến 100%. |
| ROI blank name | Nhập tên vùng. |
| ROI polygon validation | Vẽ ít nhất 3 đỉnh khác nhau tạo thành một vùng có diện tích. |
| ROI group validation | Chọn ít nhất một nhóm đối tượng. |
| ROI dwell validation | Thời gian hiện diện phải lớn hơn 0 giây. |
| ROI duplicate | Tên vùng đã tồn tại trong camera. |
| ROI save failure | Không lưu được vùng. Hãy thử lại hoặc tải lại danh sách. |
| ROI remove failure | Không gỡ được vùng. Hãy thử lại hoặc tải lại danh sách. |
| Config preflight mismatch | Có revision mới hoặc chưa xác minh được bản đang lưu. Hãy tải lại revision. |
| Config 409 | Có revision mới. Hãy tải lại revision. |
| Config save failure | Không lưu được revision. Hãy thử lại hoặc tải lại revision. |
| Config incomplete history | Lịch sử đã đạt giới hạn. Chưa xác minh được bản đang lưu cho phạm vi này. |
| Channel blank name | Nhập tên kênh. |
| Channel uncertain mutation | Không xác nhận được thay đổi. Hãy tải lại danh sách hoặc lịch sử để kiểm tra. |
| Event detail initial failure | Không tải được chi tiết sự kiện. |
| Event handling 409 | Trạng thái đã thay đổi. Hãy tải lại chi tiết. |
| Event handling uncertain write | Không xác nhận được kết quả lưu. Hãy tải lại chi tiết trước khi thử lại. |

Specification authoring checks: all 11 complete JSON response fixtures were validated against actual backend Pydantic response schemas; all 25 UI HTTP method/path combinations were counted; all 14 frozen source copies were checked against their source files; the synthetic JPEG was decoded and verified as 16x9. These checks validate this document, not a future frontend implementation.

## Approved alert API extension — 25 November 2026

Backend Task 1B adds the five group/count endpoints documented in `docs/contracts/dashboard-api-v2.md` and exported OpenAPI. Current pages still use their existing event APIs. Preserve `false_alarm` as a distinct terminal handling status in all event and SSE readers; never render it as `dismissed`. The new grouped screens and four-level admin form have not been implemented in Task 1B. Events config 2.0.0 and optional evidence metadata are approved contracts; the current worker still uses config 1.0.0 until its separate runtime task.

## Implemented event evidence API extension — 25 November 2026

Dashboard API contract is now 2.1.0. The following backend capabilities are implemented and verified; Task 3 page components now use them. The older application preview deployment has not been upgraded. Existing frozen client methods remain unchanged.

| Method and path | Request | Response | Access |
|---|---|---|---|
| GET /api/v1/events/{event_id}/full-snapshot | Bearer, no body | image/jpeg; 404 if absent/unsafe | admin/user |
| GET /api/v1/events/{event_id}/clip | Bearer, optional Range | video/mp4; 200/206; 416 invalid Range; 404 absent/not finalized | admin/user |
| GET /api/v1/events/{event_id}/deliveries | Bearer; limit 1–200 default 50, optional opaque cursor | items/next_cursor | admin/user |

The full image descriptor is `event.metadata.attributes.evidence`: version `1.0.0`, full_snapshot_path, bbox_at_capture {x1,y1,x2,y2}, source_width, source_height and captured_at. Bbox coordinates refer to the original JPEG pixels; map with the same contain scaling as the image. They are frozen at capture and must not be replaced with the current event.bbox. Legacy events may have no descriptor; show an unavailable state. Saved camera/ROI UUIDs and canonical IDs remain unchanged.

Delivery items contain delivery_ref, event_id, channel_type (dashboard/telegram/email), channel_name, status (pending/sending/sent/failed/rate_limited), attempt_count, created_at, next_attempt_at, sent_at and last_error_code. Sort created_at DESC, delivery_ref DESC. An empty page is {"items":[],"next_cursor":null}; it does not imply a notification was sent. Never read private channel configuration to display event delivery history.

Fetch media with Authorization and create/revoke object URLs; never put JWT in a query string. New clips use H.264/yuv420p in MP4. Full-clip Blob playback and seeking are verified on Chrome; long-clip memory is not benchmarked. A planned clip_path can precede file completion, so 404 means unavailable, without proof that an encoder is still running. Existing mp4v clips have not been converted. These API additions do not introduce new user-facing pages in Task 2; the approved grouped UI is the next task.


## Implemented Task 3 grouped-alert UI — 25 November 2026

This extension supersedes the older individual-event list presentation on Live and Events. The admin severity form is explicitly deferred to Task 4 with config/API 2.0. No database, Event JSON or runtime configuration structure changed in Task 3. Main business UI shows the four severity names; compatibility risk_score appears only in the collapsed technical section. Historical events retain their stored risk level and are not relabelled as manually configured when risk_policy is absent.

### Screens and flows

1. `/live`: preserve Full/1/4/8 modes, contiguous tiles, fixed 16:9 image/canvas, status overlays, canonical tracking labels and session notices. Single-camera mode includes the shared alert panel scoped to that camera's full UUID. A row navigates to `/events?group=<encoded group_id>`. “Xem N lần” adds `&tab=occurrences`. `/live?camera=<encoded camera_id>` selects that enabled camera in single mode. An unavailable camera falls back to the existing default.
2. `/events`: camera/type filters above a two-column workspace; the same group list on the left, selected group details on the right. Pending is the default chip. Auto-select the first server-ordered group once initial data arrives. Keep the selected group and its drafts during polling/filter changes, including when the group is outside the current list. Load details by UUID independently. A canonical alias response updates the selected group ID.
3. Shared panel: heading, scope/cadence, four count chips, reserved status line, one scrollable group list, fixed footer and cursor-based Load more. Group counts come from the counts API, never the length of loaded rows. The four chips are pending/high/today/closed; high means pending HIGH/CRITICAL, today uses Asia/Saigon. Closed includes resolved, dismissed and false_alarm; their individual labels remain distinct. Row content: full-frame thumbnail/bbox when available, event type, current ROI/camera names, multiplier, last started time and severity name. No long UUID or tracking ID in the group row. Saved names are resolved by record ID; fallback labels remain short/stable.
4. Group overview: camera/ROI, full count, pending count, latest time, maximum historical severity; full image and capture bbox of the representative event; explanation of manual risk_policy versus legacy formula; real delivery history. A group's maximum severity can differ from its representative event's severity. Do not fabricate a current admin setting for legacy history.
5. Occurrences: cursor-paginated list with deduplication by full event_id; show SK code, saved camera/ROI names, class plus canonical tracking suffix, time and handling status. Selecting a member opens its individual detail, full capture image when available, technical IDs/copy and existing per-event actions. New/acknowledged members support false_alarm in addition to acknowledged/resolved/dismissed as appropriate. Terminal members cannot be mutated. Preserve AI lifecycle during handling. Clip tab uses the selected member or otherwise the representative member.
6. Clip: authenticated Blob, native video controls, pause/play/seek and Blob download. Planned/absent clip 404 displays unavailable and retries; it does not prove an encoder is running. Network failures retry with bounded 3/6/12/24/30-second backoff and manual retry. A decode error offers download; existing mp4v files are not converted by the FE.
7. Group action: “Xử lý cả nhóm” or “Báo nhầm cả nhóm” opens an accessible confirmation dialog showing the exact pending_count and optional note. Cancel keeps the group-specific draft. First confirmation freezes group revision, pending count, note and a crypto.randomUUID operation_id. Retry an uncertain write with the identical request. 409 disables confirmation and requires closing/reviewing fresh group data. Only pending members change; already closed members are retained by the backend. Do not silently replay with a new operation ID. Restore focus when closing and trap focus while open.

### API additions and exact client signatures

All paths use `/api/v1`, Bearer JWT, same-origin proxy, no-store. Original client methods remain available. Type definitions are exact in Appendix A.15, and the refreshed Appendix A.8 includes these methods. Details of error bodies/transactions/pagination are in the approved Dashboard API 2.1.0 contract; ordinary 401/403 session behavior remains unchanged.

| Method/path | ApiClient signature | Response |
|---|---|---|
| GET `/events/groups` | `listEventGroups(filters, cursor, signal)` | GroupPage |
| GET `/events/counts` | `getEventGroupCounts(filters, signal)` | GroupCounts |
| GET `/events/groups/{id}` | `getEventGroup(id, signal)` | GroupDetail |
| GET `/events/groups/{id}/events` | `listEventGroupOccurrences(id, cursor, signal)` | OccurrencePage |
| PATCH `/events/groups/{id}` | `updateEventGroup(id, body, signal)` | GroupHandlingResult |
| GET `/events/{id}/full-snapshot` | `getEventFullSnapshot(id, signal)` | JPEG Blob |
| GET `/events/{id}/clip` | `getEventClip(id, signal)` | MP4 Blob |
| GET `/events/{id}/deliveries` | `listEventDeliveries(id, cursor, signal)` | EventDeliveryPage |

List groups sends optional camera_id/roi_id/event_type/chip and limit=50; counts sends only camera_id/roi_id/event_type. Member/delivery lists send limit=50 and optional opaque cursor. All ID path segments are URI-encoded. Never send only a short SK code or displayed tracking suffix to an API. Preserve the full identifiers in copied technical data and mutation payloads.

Example PATCH request:

~~~json
{"operation_id":"8f44bac8-8125-4839-8673-ea14ef7bc691","expected_revision":4,"expected_pending_count":100,"handling_status":"false_alarm","note":"Verified on site"}
~~~

Example result:

~~~json
{"operation_id":"8f44bac8-8125-4839-8673-ea14ef7bc691","group_id":"41389a01-3a55-49f1-a166-a737ca9b90bf","revision":5,"updated_event_count":100,"remaining_pending_count":0,"handling_status":"false_alarm","handled_at":"2026-11-25T12:00:00Z","replayed":false,"stream_sync":"published"}
~~~

Counts fields are pending/high/today/closed/ongoing, each `{group_count,event_count}`, plus as_of/timezone/today_start/today_end/top_ongoing_group_id. Group list order comes from the backend. Do not locally sort by thumbnail readiness or array index. Refetch loaded pages from page 1 with fresh cursors every three seconds and on matching SSE invalidations; deduplicate by group_id/revision. Counts and list refresh together. Abort requests on scope change/unmount; keep last successful data through transient errors and show a readable retry state. Paginated rows are not a transactionally frozen snapshot.

### Media and display constraints

- Metadata lives under `event.metadata.attributes`, including roi_name, semantic_class, evidence and risk_policy. Support older direct roi_name/semantic_class fields only as compatibility fallbacks. Prefer current names returned by record lookup.
- Map evidence.bbox_at_capture with evidence.source_width/source_height and the same contain geometry as the full image. Never use current event.bbox for a historical snapshot. Legacy crop images have no full-frame overlay and are labelled as crops.
- Request thumbnail metadata/media only when rows become visible; keep the representative event UUID as identity. No new image service, CDN, fonts or libraries.
- Severity stripe colors: CRITICAL #E24B4A, HIGH #EF9F27, MEDIUM #378ADD, LOW #888780. Text uses darker accessible tones, not those stripe colors directly on white. Do not apply the old global data-risk background rules to entire rows. Closed thumbnails are muted; text remains readable.
- At 1600×1080 at least eight complete group rows fit. Panel header/chips/status/footer remain outside its list scroll area. Below 1100px, stack list/detail and Live video/panel at full width; no horizontal overflow at 375px.
- Keep `CameraActivity({cameraId,cameraName?})`, exported `EventsPage`, `LivePage`, and re-exported `EventDetail` from EventsPage. Preserve all existing route/auth/client/tracking integration points. New presentation modules are under `frontend/src/alerts/`; tests/fixtures under `frontend/src/test/` or `*.test.tsx`; no new dependencies.

### Independent preview and acceptance additions

Use typed fixture helpers in frontend/src/test/alertFixtures.ts and the API-shaped mocks in frontend/e2e/grouped-alerts.pw.mjs for a labelled standalone mock. Screenshot files ending `-fixtures.png` deliberately use UI fixture counts and synthetic media, not measured system results. Never bundle these mocks into the delivered application.

Run `reuse_project/tools/validate_task03_alert_ui.ps1` from any PowerShell directory using its absolute path. It validates all frontend coverage gates at 100%, builds to `.runtime/task03-dist`, checks contracts and runs Chrome against an isolated test backend. It does not overwrite the dist mounted by the old 18082 application preview. `-BrowserOnly` reruns Chrome against the already built test artifact; it is not a substitute for a full validation after source changes. `start_task03_preview.ps1` starts a local synthetic-data review preview on 15183/API 18003 using the existing test containers and a separate schema; test login/process IDs are in its runtime manifest. No external alerts are sent.

Accept only if: group ×100 occupies one row; counts reflect API scope; filters/cursors/empty/error/recovery work; group actions preserve operation/revision semantics and original UUIDs; every member detail keeps canonical ID; photo bbox matches capture pixels; clip plays and seeks; delivery labels reflect actual returned statuses; Full/1/4/8 and video layout stability still pass; page/keyboard focus remain usable; no change outside the approved frontend/tests/docs/tooling scope.

### A.15 frontend/src/alerts/types.ts

~~~ts
import type { AlertDelivery, HandlingStatus, SecurityEvent } from "../api/client";

export type EventType = SecurityEvent["event_type"];
export type RiskLevel = SecurityEvent["risk_level"];
export type AlertChip = "pending" | "high" | "today" | "closed" | "all";
export interface GroupFilters { camera_id?: string; roi_id?: string; event_type?: EventType; chip?: AlertChip }
export interface CaptureEvidence {
  version: string; full_snapshot_path: string;
  bbox_at_capture: {x1:number;y1:number;x2:number;y2:number};
  source_width: number; source_height: number; captured_at: string;
}
export interface RiskPolicy {
  version: string; mode: "manual_per_type"; event_type: EventType; level: RiskLevel; configuration_checksum: string;
}
export interface EventGroup {
  group_id: string; revision: number; camera_id: string; camera_name: string; roi_id: string; roi_name: string;
  event_type: EventType; risk_level: RiskLevel; event_count: number; pending_count: number;
  handling_counts: Record<HandlingStatus,number>; active_count: number; fresh_active_count: number;
  ongoing_risk_level: RiskLevel | null; first_started_at: string; last_started_at: string;
  today_event_count: number; representative_event_id: string;
}
export interface GroupDetail extends EventGroup {
  requested_group_id: string; representative_event: SecurityEvent; evidence: CaptureEvidence | null;
}
export interface GroupPage { items: EventGroup[]; next_cursor: string | null; as_of: string; timezone: string }
export interface ScopeCount {group_count:number;event_count:number}
export interface GroupCounts {
  as_of:string;timezone:string;today_start:string;today_end:string;
  pending:ScopeCount;high:ScopeCount;today:ScopeCount;closed:ScopeCount;ongoing:ScopeCount;
  top_ongoing_group_id:string|null;
}
export interface OccurrencePage { group_id:string;group_revision:number;items:SecurityEvent[];next_cursor:string|null;as_of:string }
export type GroupAction = "resolved" | "false_alarm";
export interface GroupHandlingRequest {
  operation_id:string;expected_revision:number;expected_pending_count:number;handling_status:GroupAction;note:string|null;
}
export interface GroupHandlingResult {
  operation_id:string;group_id:string;revision:number;updated_event_count:number;remaining_pending_count:number;
  handling_status:GroupAction;handled_at:string;replayed:boolean;stream_sync:"published"|"pending";
}
export interface EventDelivery extends AlertDelivery {channel_type:string;channel_name:string}
export interface EventDeliveryPage {items:EventDelivery[];next_cursor:string|null}

export const eventLabels: Record<EventType,string> = {intrusion:"Xâm nhập",restricted:"Vi phạm vùng cấm",loitering:"Lảng vảng"};
export const riskLabels: Record<RiskLevel,string> = {LOW:"Thấp",MEDIUM:"Trung bình",HIGH:"Cao",CRITICAL:"Nghiêm trọng"};
export const handlingLabels: Record<HandlingStatus,string> = {
  new:"Chưa xử lý",acknowledged:"Đã xác nhận",resolved:"Đã xử lý",dismissed:"Bỏ qua",false_alarm:"Báo nhầm"
};
~~~

## Implemented Task 4 policy and configuration UI — 26 November 2026

This section supersedes older statements that the severity form/config 2.0/banner are deferred and supersedes the old numeric-risk controls in the admin UI. Source now uses events config 2.0.0, Dashboard API 2.2.0; DB schema 1.3.0 and top-level Event JSON 1.0.0 are unchanged. The older five-video application deployment on 18082 has not been upgraded. No new JS/Python library was installed.

### Admin screen and user flow

1. Open `/admin/config` as admin. Global scope includes `SeveritySettings` above the existing scope/revision/parameter sections. User-role access remains forbidden by both backend and route guard.
2. Fetch `GET /api/v1/config-revisions/effective?scope=global` using Bearer/no-store. While loading, show the loading state; on failure show a retry and do not invent defaults in place of an unavailable response. Valid defaults from the server are HIGH for intrusion, restricted and loitering.
3. Display exactly three labelled selects: `Mức độ Xâm nhập`, `Mức độ Vi phạm vùng cấm`, `Mức độ Lảng vảng`. Options LOW/Thấp, MEDIUM/Trung bình, HIGH/Cao, CRITICAL/Nghiêm trọng. Display names are Vietnamese; submitted values are the enums. No numeric-score or duration-bonus fields on the product form.
4. Save with `createConfigRevisionV2({scope:"global",scope_public_id:null}, config, current_revision, signal)`. `config` is a full replacement of active_override: preserve every untouched root/field and set risk.levels_by_event_type to all three selected values. Do not fetch a truncated revision-history page to derive the severity form's active configuration.
5. Disable controls while saving. A confirmed response updates the revision/history while preserving any draft in the separate parameter editor. Cancel/abort stale history requests before their late response can overwrite a newly saved revision.
6. On 409 keep the selected draft, disable Save, and require explicit `Tải lại mức độ`. An uncertain network/server write also requires reload to verify server state before resubmission. Do not silently overwrite or automatically retry with a newer expected_revision. Reload replaces the form with current server values.
7. Show that saving affects new events after worker reload; do not claim the worker has applied the change. This form has no worker acknowledgement/telemetry API. Existing events keep their original level, including old formula history. A runtime reload can end a session and create a new canonical tracking session; preserve the existing session notice UI.
8. The old parameter editor stays in its own section. It also writes v2 with the expected scope revision and keeps untouched overrides. Hide fields whose paths start `risk.` from the legacy configSections rendering; keep the frozen configFields helpers as compatibility scaffolding. For ROI, render only rules/timing/media fields. Camera/ROI do not have per-type severity or grouping overrides. A legacy unsupported override requires the reviewed conversion tool; never silently discard fields to make Save succeed.

### Exact API additions and constraints

| Endpoint | Access/request | Response/errors |
|---|---|---|
| GET `/api/v1/config-revisions/effective?scope=global` | admin, Bearer, no body | EffectiveConfig; 401/403; 409 incompatible legacy active config; 422 unsupported scope |
| POST `/api/v1/config-revisions` | admin; existing scope/scope_public_id/config plus config_version `2.0.0` and required integer expected_revision >=0 | Existing ConfigRevisionResponse, 201; 409 stale/downgrade; 422 invalid values/scope/cross-scope conflict |

Exact new ApiClient signatures are included in refreshed Appendix A.8: `getEffectiveConfig(signal)` and `createConfigRevisionV2(target, config, expectedRevision, signal)`. The old `createConfigRevision(target, config, signal)` signature remains available for legacy compatibility, but the new UI must call the v2 method. A 1.x client cannot overwrite an already-v2 scope.

EffectiveConfig has current_revision, config_version, active_override, effective_config and checksum. effective_config combines AI and events defaults at the global scope, not the effective configuration of every camera/ROI. checksum is canonical SHA-256 for that response's effective global data; do not assume it equals an individual event's configuration_checksum. Runtime risk_policy identifies the full archived effective camera-session snapshot at event start.

Allowed v2 roots: global detector/tracker/association/video/rules/timing/risk/media/grouping; camera excludes risk/grouping; ROI only rules/timing/media. risk overrides accept only levels_by_event_type; the score constants/boundaries remain locked in the approved schema. Reject unknown fields, nonfinite numbers, invalid enums/ranges and inherited threshold conflicts. Config writes serialize through a transaction lock, including first writes with no existing row.

### Ongoing banner

The shared GroupList includes a fixed-height `OngoingBanner` outside its scrollable rows. Keep video viewport geometry independent of banner/connection state.

- Fetch counts for the exact scope without the active chip. If top_ongoing_group_id is set, fetch that group even if outside the currently loaded rows/chip. Use `ongoing_risk_level` and `fresh_active_count`, never maximum historical group severity, for the banner.
- Freshness is evaluated by backend UTC against grouping.active_freshness_seconds, default 15. Future last_observed_at is not fresh. Display the server update time and `+N nhóm khác` from ongoing.group_count minus the shown group, not the loaded row count.
- While checking or on failed transport/missing priority detail, show verification/connection wording and do not claim ongoing presence. With zero fresh groups say `Không có hiện diện mới được xác nhận.` An active DB record can still be stale; do not equate active_count with fresh presence.
- `Xem camera` navigates by original camera UUID. `Xem cảnh báo` selects the priority group on Events or links to its UUID from Live. Full/1/4/8, canonical IDs, bbox/ROI/trails and session notices stay unchanged.
- Keep at least eight complete rows inside the actual 1080px-high viewport at the checked 1600px desktop width; the test clamps geometry to innerHeight, not merely the list's own bounds. Stack panels below 1100px and keep 375px pages free of horizontal overflow.

### Runtime behavior the UI must explain accurately

Manual levels default to HIGH for all three types. Compatibility score values remain LOW20/MEDIUM40/HIGH70/CRITICAL90 in API data, not confidence/probability. Pin level/score/configuration checksum at start; update/end do not add duration/confidence/count bonuses. Historical levels remain unchanged.

The region cooldown defaults to 10 seconds after an accepted start for camera + ROI + event_type. It can suppress another track's new start while allowing existing update/end. Candidates keep qualifying/debounce time while waiting; ties are first-qualified time then canonical ID. A process-owned cache survives EOF/reconnect/config reload but not process restart. No tracking algorithm/ID smoothing was changed.

### Integration and delivery additions

Preserve `ConfigAdminPage`, `SeveritySettings({onSaved})` (onSaved receives the created ConfigRevision), existing route/auth exports, both old and new client signatures, original UUID/canonical IDs, and server enum values. Internal CSS/layout may change while meeting the flows, stable video geometry, roles/labels and test contracts. Do not add dependencies. Do not bundle E2E endpoints/mock data into a production backend/frontend.

`tools/validate_task04.ps1` runs native AI/critical coverage, backend/full coverage, frontend/full coverage/typecheck/build/contracts/frozen-source checks, offline Linux policy/media checks and Chrome. The built UI is `.runtime/task04-dist`; the mounted 18082 dist is preserved. `-BrowserOnly` reruns Chrome against that artifact; it does not replace full validation after source changes.

`tools/start_task04_preview.ps1` starts a separate synthetic-data review app at 15184/API 18004 with a fresh test schema/Redis prefix. Its runtime manifest contains test guard/admin login details and process IDs. `tools/demo_task04_policy.ps1` reads the current saved global policy and runs the actual AI event engine against this isolated test API; it does not run YOLO or contact the real deployment. It creates an active test event to inspect the banner; without new observations, the server stops confirming its presence after freshness expires. No external alert worker/sender is running.

The E2E policy test exercises UI Save -> actual Python engine -> real backend ingestion -> per-event UI, verifies old levels after another config revision, and waits for server freshness to expire. This is integration evidence, not a model-accuracy/FPS benchmark. Task 5 advanced attention/audio/global notifications remains deferred.

### Generated default effective-config fixture

The following is generated from the actual backend defaults/response model for an empty global scope. It is standalone mock data, not live deployment state. Fetch fresh revision/checksum when saving.

~~~json
{
  "current_revision": 0,
  "config_version": "2.0.0",
  "active_override": {},
  "effective_config": {
    "schema_version": "2.0.0",
    "model_chain": [
      {
        "name": "yolov10n",
        "path": "models/yolov10n.pt",
        "enabled": true,
        "verified": true
      },
      {
        "name": "yolov11n",
        "path": null,
        "enabled": false,
        "verified": false
      },
      {
        "name": "yolov8n",
        "path": null,
        "enabled": false,
        "verified": false
      }
    ],
    "classes": [
      {
        "id": 0,
        "name": "moto",
        "group": "two_wheelers"
      },
      {
        "id": 1,
        "name": "truck",
        "group": "four_wheelers"
      },
      {
        "id": 2,
        "name": "bus",
        "group": "four_wheelers"
      },
      {
        "id": 3,
        "name": "person",
        "group": "people"
      },
      {
        "id": 4,
        "name": "car",
        "group": "four_wheelers"
      }
    ],
    "detector": {
      "confidence_threshold": 0.25,
      "iou_threshold": 0.45,
      "device": "auto"
    },
    "tracker": {
      "type": "bytetrack",
      "track_high_threshold": 0.5,
      "track_low_threshold": 0.1,
      "new_track_threshold": 0.6,
      "track_buffer_frames": 30,
      "match_threshold": 0.8,
      "class_vote_window": 15,
      "id_recovery_window_frames": 30,
      "id_recovery_iou_threshold": 0.3,
      "id_recovery_distance_pixels": 80
    },
    "association": {
      "person_moto": {
        "enabled": true,
        "max_distance_pixels": 80,
        "minimum_overlap_ratio": 0.3,
        "confirmation_frames": 5,
        "release_frames": 10
      }
    },
    "video": {
      "latest_frame_only": true,
      "reconnect_enabled": true,
      "reconnect_initial_delay_seconds": 1,
      "reconnect_max_delay_seconds": 30,
      "reconnect_backoff_multiplier": 2
    },
    "object_groups": {
      "people": [
        "person"
      ],
      "two_wheelers": [
        "moto"
      ],
      "four_wheelers": [
        "truck",
        "bus",
        "car"
      ]
    },
    "rules": {
      "intrusion": {
        "default_groups_watched": [
          "people",
          "two_wheelers"
        ]
      },
      "restricted": {
        "default_groups_forbidden": []
      },
      "loitering": {
        "default_groups_watched": [
          "people"
        ],
        "duration_seconds": 30,
        "movement_allowed": true
      }
    },
    "timing": {
      "debounce_seconds": 1,
      "end_grace_seconds": 2,
      "cooldown_seconds": 10,
      "update_interval_seconds": 5,
      "cooldown_scope": "camera_roi_event_type"
    },
    "dedup": {
      "fields": [
        "camera_id",
        "roi_id",
        "event_type",
        "canonical_track_id"
      ]
    },
    "risk": {
      "mode": "manual_per_type",
      "levels_by_event_type": {
        "intrusion": "HIGH",
        "restricted": "HIGH",
        "loitering": "HIGH"
      },
      "compatibility_scores": {
        "LOW": 20,
        "MEDIUM": 40,
        "HIGH": 70,
        "CRITICAL": 90
      },
      "levels": [
        {
          "name": "LOW",
          "minimum": 0,
          "maximum": 24
        },
        {
          "name": "MEDIUM",
          "minimum": 25,
          "maximum": 49
        },
        {
          "name": "HIGH",
          "minimum": 50,
          "maximum": 74
        },
        {
          "name": "CRITICAL",
          "minimum": 75,
          "maximum": 100
        }
      ]
    },
    "media": {
      "snapshot_enabled": true,
      "clip_enabled": true,
      "pre_event_seconds": 5,
      "post_event_seconds": 5,
      "relative_root": "media/events",
      "full_snapshot_enabled": true
    },
    "grouping": {
      "window_seconds": 600,
      "active_freshness_seconds": 15
    }
  },
  "checksum": "44640ceb77d3a44b6f274f2efb6230087b3ec4b18b270d5d8fe534313897fa66"
}
~~~

Task 4 final validation guard: legacy 1.x writes before a scope becomes v2 may only use safe non-risk fields understood by the new runtime. Reject legacy risk formula/unknown fields with 422. Nonfinite HTTP input returns a safe JSON 422 without echoing invalid numbers; ordinary validation responses remain unchanged. This does not change the DTO shape or the v2 UI flow.

## Task 5 integration addendum — page-local attention (26 November 2026)

This addendum describes implemented frontend behavior. DB 1.3.0, Event JSON 1.0.0, Dashboard API 2.2.0 and runtime configuration 2.0.0 remain unchanged. The fifteen frozen source appendices remain exact. No additional npm package, media file, backend endpoint or migration is needed.

1. **Scope:** mount attention only in `LivePage` and `EventsPage`. Do not add menu badges, tab-title changes, admin toasts or global sound. Release the stream subscription, timers and AudioContext on exit.
2. **Timing configuration:** preserve `frontend/src/alerts/attentionConfig.ts` with `flashMs: 600`, `soundMinIntervalMs: 5000`, `reconcileMs: 3000`, `refreshDebounceMs: 100`. These approved UI timings are separate from AI rules.
3. **Synchronization:** `alerts/eventBus.ts` ref-counts the existing authenticated `subscribeEventStream`. Share one connection across mounted consumers, preserve cursor/reconnect/auth behavior. `useGroups(filters, allPages=false)` coalesces invalidations without aborting a running reconciliation; queue one trailing refresh. Scope changes/unmount abort stale work. REST runs again 3000 ms after completion. The attention monitor uses `allPages=true` with chip `high`, scans every cursor, and uses the same existing group/count/occurrence/event API methods. Do not derive global counts from loaded UI rows.
4. **New-event semantics:** initial server `as_of` is a quiet baseline. Deduplicate exact event UUIDs; lifecycle/handling/replayed updates do not create repeat attention. On a group count increase, read new occurrences after baseline through the existing occurrence cursor. Resolve their current server event, actual occurrence risk and canonical group UUID; the group's historical maximum must not substitute for the new event's risk. A failed lookup remains retryable. Ignore handled events and stale asynchronous results. This is page-lifetime attention, not a persisted notification inbox.
5. **Rows:** preserve `group_id` React keys and `data-group-id`, selected group, handling draft/nonce/revision and full identifiers. Capture visible row offsets before refresh; restore the surviving anchor afterward. Keep focus on the same row DOM node; if removed, focus the list without scrolling. Scope identity includes camera UUID, type and chip, even when cameras share a name. Flash changed revisions or newly occurring groups for 600 ms using an absolute, pointer-transparent overlay. Historical cursor-loaded groups must stay quiet. Respect reduced motion with a static indicator until expiry.
6. **Camera cue:** absolute inset ring for a new HIGH/CRITICAL occurrence, keyed to the original camera UUID. Do not change tile, viewport, image, canvas or overlay geometry. Preserve Full/1/4/8, ROI/bbox/trails/canonical IDs and existing error overlays.
7. **Critical navigation:** reserve fixed toolbar space for a polite live region. A new CRITICAL occurrence produces `Nghiêm trọng mới · Xem ngay`, even outside current filters. Events opens the full group UUID in overview and keeps filters. Live opens the original camera in layout 1. Opening clears only the local cue; it does not handle the event. Keep the latest critical cue until opened or the server confirms its event was handled. Tooltip contains saved camera/ROI names.
8. **Sound:** off by default; only create/resume Web Audio after `Bật âm báo`. HIGH/CRITICAL only; at most one tone per full group UUID per 5000 ms within this tab. Keep the localStorage key `fa26ai42.alertSound` with values `on`/`off`; storage failure must not break the page. Remember the choice, but request explicit activation again after page navigation/reload to satisfy browser audio policy. Show the saved-choice or blocked-audio hint. Do not replay historical events when sound is enabled. Closing the page closes audio; Telegram/email remain independent.
9. **UI component seam:** `AttentionControls` receives the return value of `useAlertAttention(cameraIds?)` plus `onOpen(AttentionSignal)`. An `AttentionSignal` contains the original `group` and `event`. Events monitors all accessible cameras; Live accepts the enabled camera UUIDs currently loaded, up to eight. Layout/filter changes must not restart the page attention baseline. `GroupList.scopeKey` is the stable raw filter identity, distinct from display `scopeLabel`. Internal layout/CSS may change while these behaviors and existing API integration points remain intact.
10. **Verification and delivery:** preserve all existing flows and tests, plus `realtime-attention.pw.mjs`. Validate with `tools/validate_task05.ps1`; isolated output is `frontend/.runtime/task05-dist`. Never overwrite application dist mounted at 18082 or Task 3/4 bundles as part of this task. Preview 15185/API 18005 is synthetic test data, not a deployed upgrade. See `docs/testing/alerts-task-05-attention.md` for limitations and exact commands.

## Task 6 integration addendum — focused-list keyboard and scale checks (26 November 2026)

- Preserve all Task 1–5 contracts and fifteen frozen source appendices. No dependency, database, Event JSON, API or runtime-config change is required. Application 18082 remains a separate deployment.
- `GroupList` is focusable with Tab (`tabIndex=0`), retains role=list semantics and existing row buttons/links, and exposes `aria-keyshortcuts` plus a described keyboard hint. Character shortcuts apply only while focus is within this list; never install a document-wide listener.
- J/K focus the next/previous loaded row, clamped at boundaries, without opening details. At list-root focus use the selected full group UUID as the starting point; without selection J starts at the first row and K at the last. Enter activates the existing row opener/href exactly once. Keep native Enter behavior on row action buttons and other controls.
- A/F invoke the existing resolved/false_alarm confirmation flow for the focused group. They must not write before explicit confirmation or bypass pending count, CAS revision, operation_id, note, retry, authorization or audit. Ignore key repeat for A/F and ignore closed groups.
- Ignore editable input/textarea/select/contenteditable/textbox/combobox targets, IME composition, Ctrl/Alt/Meta combinations and already-prevented events. Do not capture typing inside the confirmation portal. Cancel/Escape preserve draft and restore focus through the existing confirmation component.
- Navigation uses original group UUIDs and DOM keys, never display order as identity. Focus without scrolling the page; adjust only list scroll to expose the destination row. Prefer a visible focused row as the reconciliation anchor, then surviving visible rows; preserve focus and viewport position when neighbors reorder. Keep removal/scope-reset behavior from Task 5.
- Retain cursor page size 50, deduplication by group UUID and highest revision, server counts and cursor reset on scope changes. Do not replace authoritative counts with loaded-row counts. No virtualization was added: measured 200/500/1000-row desktop fixture lists had no observed >50ms long tasks; keep this as a measured decision, not a guarantee for all datasets/devices. Do not silently add a virtualization package.
- Preserve tests `GroupShortcuts.test.tsx`, `LargeGroups.test.ts`, focused-anchor cases and `z-keyboard-groups.pw.mjs`, plus previous regression tests. Validate with `tools/validate_task06.ps1` into `frontend/.runtime/task06-dist`. Preview 15186/API 18006 and its test credentials/schema are isolated; they are not application deployment settings.
- Delivery must include the current keyboard helper `alerts/groupShortcuts.ts`, GroupList/ListContinuity behavior, CSS, regression tests and updated documentation. Internal implementation may change while these behaviors and the existing integration contracts remain intact. Read `docs/testing/alerts-task-06-acceptance.md` for exact commands, evidence and limitations.

## Group soft-delete D3 UI — 26 November 2026 (source/test, not deployed to 18082)

The approved backend contract is Dashboard API 2.3.0 / DB 1.4.0. Event JSON and runtime config do not change. The UI implements the following. D3/D4 were isolated source/test stages; the five-video application on18082 now runs the coordinated D5 release described below.

- On `/events`, use the existing authenticated `useAuth().user.role`. Only admin, in chip `closed` (`Đã xử lý`), for a selected group present in that filtered list, receives the `Xóa nhóm` action in `GroupDetailPanel`. Disable it when the detail reports pending_count>0 or fresh_active_count>0. Ordinary users do not receive the action. Backend remains authoritative.
- `GroupDetailPanel` retains all existing props and adds optional `onDelete(group:GroupDetail)` and `onMissing(id:string)`. A 404 detail calls onMissing when provided; other failures retain the existing retry state.
- `GroupDeleteConfirmation({group,onClose,onDone})` uses the original full UUID, revision and count captured when opening. `onDone` receives `deleted` after DELETE204, or `missing` only after an uncertain operation is reconciled by GET404. Never silently switch to a new canonical UUID/revision/count.
- Confirmation copy: `Xóa nhóm cảnh báo?`, saved camera/ROI/type and formatted event count; explain that the group is hidden while history and evidence remain. Initial focus is `Hủy`, not the destructive action. Trap Tab, support Escape when not busy, lock background scroll and restore focus/scroll on cancellation; if the trigger became disabled, focus the event list. Block cancellation/double submit while a request is in flight.
- Preserve `ApiClient.deleteEventGroup(id:string,revision:number,signal:AbortSignal):Promise<void>` (frozen Appendix A client source): DELETE `/events/groups/{encoded UUID}`, If-Match containing quoted revision, no request body, consume204 without parsing JSON. Bearer/401 handling remains shared.
- A 409 or another definitive client rejection blocks retry and requires closing/reviewing. Network/5xx errors show `Kiểm tra trạng thái`; do not automatically resend DELETE. GET200 with the same UUID/revision/count and zero pending/fresh active permits a new explicit confirmation. A changed group blocks retry. GET404 confirms disappearance; a failed GET remains uncertain and can be checked again.
- After confirmed disappearance, keep a page-local set of original deleted UUIDs to prevent an old list response from making the row visible again. Clear the matching selection, choose another available row, and refresh counts from the server. Do not subtract cached counts as if authoritative. Return focus to `Danh sách nhóm cảnh báo` after completion, and do not move focus out of an open modal during SSE refresh.
- Danger action color is `#b42318` with white text (`#912018` hover); use existing dialog/workspace styling. Status messages remain on Events, not global navigation/admin toasts. Do not add a delete hotkey, bulk deletion, restore UI, permanent deletion or media deletion.
- D3 test bundle is `frontend/.runtime/group-delete-d3-dist-20261126`. Manual synthetic preview is 15187/API18007, isolated from 18082. It remains the D3 preview; see the D4 candidate status below before integrating or deploying.

### D4 regression amendment — 26 November 2026

`GroupList` adds optional `notice?: string`. Events passes the deletion outcome through this prop into the existing fixed-height `.alert-panel-status` with `aria-live="polite"`; do not add an extra status row above `.alert-workspace`. Preserve at least eight fully visible alert rows at1600×1080 and identical list geometry before/after deletion feedback. Keep the existing focus return, UUID/revision and reconciliation behavior.

D4 passed236 backend tests and303 frontend tests at100% coverage, typecheck/build/contracts/15 frozen sources, and all20 Chrome tests without retries or skips. Tests select the original evidence fixture explicitly and wait for a valid decoded-image measurement while retaining exact image/canvas alignment and bbox color assertions. The verified candidate is `frontend/.runtime/group-delete-d4-dist-20261126`, index SHA256 `500097f41342375b63e9ae43225f4b3f9e5792136216f047f6181e4f24412a6b`. D5 subsequently deployed a separate copy of that artifact; the D4 guide retains its historical predeployment status.

### Current deployment — D5, 27 November 2026

The application at `http://127.0.0.1:18082` now runs DB1.4.0 (`d14e20261126`) and Dashboard API2.3.0. Its frontend mount is `frontend/.runtime/group-delete-release-20261126172300_e9d49f25`, with the same D4 index and asset hashes. Do not build into that release directory. Keep the active `infra/alerts-release.yaml` overlay with both base Compose files. Runtime config2.0/Event JSON1.0.0/attributes profile1.1 and the API client/Auth/CSS integration points above are unchanged.

The authenticated real UI passed read-only checks for the closed-chip delete action, default Cancel focus, desktop/mobile, concrete configuration values, five JPEG feeds, Full/1/4/8, single-camera detail, full-frame bbox/track ID and evidence MP4 playback/seek. Only opening and cancelling deletion was performed on the real application. Destructive confirmation and error branches remain covered by isolated D2–D4 tests; never use production event deletion as a smoke test. Evidence end metadata can precede clip readiness, so preserve the existing404 retry behavior and keep retries on the same original event UUID.

A fresh5372-event backup was independently restored before migration; every original row/column in all12 application tables was preserved. Existing credentials, model and media volume remain; there is no complete separate media backup. Read `docs/testing/group-delete-d5-20261127.md` for deployment, safe verification and recovery limits. The15187/API18007 preview remains D3 and must not be mistaken for the production release.

## Optional behavior pilot

Build with `VITE_ENABLE_BEHAVIORS=1` to show clip-linked behavior signals on Live, the Behavior history tab at `/events?view=behaviors`, and the scoped behavior form under configuration. The flag defaults to `0`. The Live image request uses the same `camera_session_id` and `frame_sequence` as its metadata. The history deep link uses the full `occurrence` UUID. Keep the `frontend/src/behaviors/types.ts` import path used in A.8. Browser-facing contracts and feature flags are documented in [Behavior integration contracts](docs/contracts/behavior-integration-v1.md).
