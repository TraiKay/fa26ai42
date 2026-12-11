import type { ObjectGroup } from "../api/client";
import type { DetectionRuleKey, WorkerApplyStatus } from "../detection/types";
import type { Locale } from "./messages";

export interface DetectionLocaleMessages {
  dialogTitle: (cameraName: string) => string;
  loadingStatus: string;
  savedRevision: (revision: number) => string;
  readOnlyPill: string;
  closeAriaLabel: string;
  tabsAriaLabel: string;
  tabRules: string;
  tabDisplay: string;
  loadingRules: string;
  loadFailedDefault: string;
  reload: string;
  readOnlyBanner: string;
  switchAriaLabel: (ruleLabel: string) => string;
  on: string;
  off: string;
  configureScope: string;
  thresholdLabel: string;
  thresholdInputAria: (ruleLabel: string) => string;
  thresholdInvalidError: string;
  workerStatus: Record<WorkerApplyStatus, string>;
  ruleLabels: Record<DetectionRuleKey, string>;
  groupLabels: Record<ObjectGroup, string>;
  dayOptions: ReadonlyArray<{ day: number; label: string }>;
  ruleStatusLabels: {
    active: string;
    disabled: string;
    unconfigured: string;
    outside_schedule: string;
  };
  scopeCameraWide: (thresholdSeconds: number | null) => string;
  scopeFullFrame: string;
  scopeNearMotoFullFrame: (confirmSeconds: number | null, alwaysOn: boolean) => string;
  scopeSelectedRois: (count: number) => string;
  reasonCodes: {
    roi_none_selected: string;
    roi_missing_or_disabled: string;
    restricted_roi_missing_groups: string;
    near_moto_roi_unconfigured: string;
    restricted_full_frame_missing_groups: string;
    near_moto_full_frame_unconfigured: string;
    outside_schedule: string;
  };
  clientReasons: {
    intrusionFullFrameMissingGroups: string;
    loiteringFullFrameInvalid: string;
  };
  discardPrompt: string;
  continueEditing: string;
  discardChanges: string;
  discardedNotice: string;
  footerSaving: string;
  footerInvalidThreshold: string;
  footerInvalidSchedule: string;
  nearMotoInvalidError: string;
  footerDirty: string;
  footerClean: string;
  cancelChanges: string;
  saveDisplay: string;
  saveCamera: string;
  displaySavedNotice: string;
  cameraSavedNotice: (revision: number) => string;
  conflictError: string;
  networkError: string;
  reconcileUpdated: (revision: number) => string;
  reconcileUnchanged: (revision: number) => string;
  reconcileFailed: (message: string) => string;
  scope: {
    ariaLabel: (ruleLabel: string) => string;
    backToList: string;
    drawEditRoi: string;
    modesAria: string;
    fullFrameTitle: string;
    fullFrameDesc: string;
    selectedRoisTitle: string;
    selectedRoisDesc: string;
    searchRoiAria: string;
    searchRoiPlaceholder: string;
    emptyRoiList: string;
    noMatchingRoi: (query: string) => string;
    roiDisabledSuffix: string;
    editRoi: string;
    watchedGroups: string;
    forbiddenGroups: string;
    restrictedWarning: string;
    loiteringTitle: string;
    loiteringDwell: string;
    nearMotoTitle: string;
    nearMotoRoiTitle: string;
    nearMotoWarning: string;
    nearMotoRoiWarning: string;
    nearMotoEnable: string;
    nearMotoRoiEnable: string;
    nearMotoAlwaysOn: string;
    nearMotoAlwaysOnNote: string;
    nearMotoConfirmLabel: string;
    nearMotoConfirmAria: (scopeLabel: string) => string;
    invalidScheduleSlot: string;
    scheduleFrom: string;
    scheduleTo: string;
    scheduleStartAria: (index: number) => string;
    scheduleEndAria: (index: number) => string;
    removeSchedule: string;
    addSchedule: string;
  };
  display: {
    sampleRoiName: string;
    showTrackLabel: string;
    showBoundingBoxes: string;
    fontSizeTitle: string;
    fontAuto: string;
    fontFixed: string;
    fontValueLabel: string;
    banner: string;
    previewTitle: string;
    previewAria: string;
    previewAlt: string;
    previewNote: string;
    legendAria: string;
    legendNormal: string;
    legendWarning: string;
    legendViolation: string;
  };
}

const vi: DetectionLocaleMessages = {
  dialogTitle: (cameraName) => `Cấu hình camera · ${cameraName}`,
  loadingStatus: "Đang tải trạng thái...",
  savedRevision: (revision) => `Đã lưu · rev ${revision}`,
  readOnlyPill: "Chỉ xem luật",
  closeAriaLabel: "Đóng hộp thoại cấu hình",
  tabsAriaLabel: "Nhóm cấu hình camera",
  tabRules: "Luật phát hiện",
  tabDisplay: "Hiển thị",
  loadingRules: "Đang tải cấu hình luật của camera...",
  loadFailedDefault: "Không thể tải cấu hình phát hiện của camera.",
  reload: "Tải lại",
  readOnlyBanner:
    "Tài khoản vận hành chỉ được xem trạng thái luật và tùy chỉnh hiển thị cục bộ. Quản trị viên có quyền bật/tắt và lưu luật phát hiện.",
  switchAriaLabel: (ruleLabel) => `Bật/tắt ${ruleLabel}`,
  on: "Bật",
  off: "Tắt",
  configureScope: "Thiết lập phạm vi",
  thresholdLabel: "Ngưỡng (giây)",
  thresholdInputAria: (ruleLabel) => `Ngưỡng thời gian cho ${ruleLabel}`,
  thresholdInvalidError: "Ngưỡng thời gian phải > 0 và ≤ 86400 giây.",
  workerStatus: {
    applied: "AI đã áp dụng",
    pending: "Chờ AI áp dụng",
    stale: "AI chưa đồng bộ (quá hạn nhịp)",
    failed: "AI từ chối cấu hình",
    unknown: "Trạng thái AI: chưa rõ",
  },
  ruleLabels: {
    intrusion: "Xâm nhập",
    restricted: "Vi phạm vùng cấm",
    loitering: "Lảng vảng trong ROI",
    long_presence: "Hiện diện lâu",
    person_near_moto: "Người ở gần xe máy",
    gathering: "Tụ tập tại chỗ",
  },
  groupLabels: {
    people: "Người",
    two_wheelers: "Xe 2 bánh",
    four_wheelers: "Xe 4 bánh",
  },
  dayOptions: [
    { day: 1, label: "T2" },
    { day: 2, label: "T3" },
    { day: 3, label: "T4" },
    { day: 4, label: "T5" },
    { day: 5, label: "T6" },
    { day: 6, label: "T7" },
    { day: 7, label: "CN" },
  ],
  ruleStatusLabels: {
    active: "Đang bật",
    disabled: "Đang tắt",
    unconfigured: "Chưa cấu hình",
    outside_schedule: "Ngoài khung giờ",
  },
  scopeCameraWide: (thresholdSeconds) =>
    thresholdSeconds !== null ? `Toàn camera · ${thresholdSeconds}s` : "Toàn camera",
  scopeFullFrame: "Toàn khung hình",
  scopeNearMotoFullFrame: (confirmSeconds, alwaysOn) => {
    const timePart =
      confirmSeconds !== null && Number.isFinite(confirmSeconds) && confirmSeconds > 0
        ? ` · ${confirmSeconds}s`
        : "";
    return `Toàn khung hình${timePart}${alwaysOn ? " · 24/7" : ""}`;
  },
  scopeSelectedRois: (count) => `${count} ROI đã chọn`,
  reasonCodes: {
    roi_none_selected: "Chưa chọn ROI đang bật cho luật này.",
    roi_missing_or_disabled: "Có ROI đã chọn không còn tồn tại hoặc đang tắt.",
    restricted_roi_missing_groups: "ROI vùng cấm đã chọn chưa có nhóm bị cấm.",
    near_moto_roi_unconfigured: "ROI đã chọn chưa bật gần xe hoặc thiếu lịch hoạt động.",
    restricted_full_frame_missing_groups: "Vùng cấm toàn khung chưa chọn nhóm bị cấm.",
    near_moto_full_frame_unconfigured: "Gần xe toàn khung chưa bật điều kiện và có lịch hoạt động.",
    outside_schedule: "Đang ngoài khung giờ hoạt động.",
  },
  clientReasons: {
    intrusionFullFrameMissingGroups: "Cần chọn ít nhất 1 nhóm theo dõi toàn khung.",
    loiteringFullFrameInvalid: "Lảng vảng toàn khung cần nhóm theo dõi và ngưỡng > 0 giây.",
  },
  discardPrompt: "Bạn có thay đổi chưa lưu. Bỏ thay đổi hay tiếp tục chỉnh sửa?",
  continueEditing: "Tiếp tục chỉnh",
  discardChanges: "Bỏ thay đổi",
  discardedNotice: "Đã hoàn tác các thay đổi chưa lưu.",
  footerSaving: "Đang lưu cấu hình camera...",
  footerInvalidThreshold: "Kiểm tra ngưỡng thời gian (> 0 và ≤ 86400 giây).",
  footerInvalidSchedule: "Kiểm tra khung giờ gần xe (ít nhất 1 ngày, giờ bắt đầu khác kết thúc).",
  nearMotoInvalidError:
    "Thời gian tiếp cận phải > 0 và ≤ 86400 giây; mỗi khung giờ cần ít nhất 1 ngày và giờ bắt đầu khác kết thúc.",
  footerDirty: "Có thay đổi chưa lưu.",
  footerClean: "Chưa có thay đổi mới.",
  cancelChanges: "Hủy thay đổi",
  saveDisplay: "Lưu hiển thị",
  saveCamera: "Lưu cấu hình camera",
  displaySavedNotice: "Đã lưu tùy chọn hiển thị cho camera này.",
  cameraSavedNotice: (revision) => `Đã lưu cấu hình camera (rev ${revision}).`,
  conflictError: "Cấu hình camera hoặc danh sách ROI vừa thay đổi trên máy chủ.",
  networkError: "Lỗi kết nối khi lưu cấu hình camera.",
  reconcileUpdated: (revision) => `Đã đối soát và tải lại revision mới nhất (rev ${revision}).`,
  reconcileUnchanged: (revision) =>
    `Đã đối soát với máy chủ (rev ${revision}): thay đổi trước đó chưa được ghi.`,
  reconcileFailed: (message) => `${message} Không thể tự đối soát trạng thái máy chủ.`,
  scope: {
    ariaLabel: (ruleLabel) => `Phạm vi ${ruleLabel}`,
    backToList: "← Quay lại danh sách",
    drawEditRoi: "Vẽ/Chỉnh ROI ↗",
    modesAria: "Chế độ phạm vi",
    fullFrameTitle: "Toàn khung hình",
    fullFrameDesc: "Áp dụng trực tiếp toàn bộ khung hình (không dùng cùng lúc ROI riêng).",
    selectedRoisTitle: "ROI đã vẽ",
    selectedRoisDesc: "Chọn một hoặc nhiều vùng đã vẽ sẵn trên camera này.",
    searchRoiAria: "Tìm ROI",
    searchRoiPlaceholder: "Tìm nhanh theo tên ROI...",
    emptyRoiList:
      "Camera chưa có ROI hợp lệ cho luật này. Hãy dùng “Vẽ/Chỉnh ROI ↗” hoặc chọn Toàn khung hình.",
    noMatchingRoi: (query) => `Không tìm thấy ROI khớp “${query}”.`,
    roiDisabledSuffix: " (Đang tắt)",
    editRoi: "Sửa",
    watchedGroups: "Nhóm đối tượng theo dõi",
    forbiddenGroups: "Nhóm bị cấm vào toàn khung",
    restrictedWarning:
      "Vùng cấm toàn khung đang bật nhưng chưa chọn nhóm bị cấm. Trạng thái sẽ báo chưa cấu hình cho tới khi chọn ít nhất một nhóm.",
    loiteringTitle: "Tham số lảng vảng toàn khung",
    loiteringDwell: "Ngưỡng thời gian đứng yên (giây)",
    nearMotoTitle: "Lịch hoạt động người ở gần xe toàn khung",
    nearMotoRoiTitle: "Cấu hình gần xe tại ROI đã chọn",
    nearMotoWarning:
      "Luật gần xe toàn khung cần bật điều kiện và chọn Bật suốt (24/7) hoặc ít nhất một khung giờ hoạt động (hệ thống không tự bật cả ngày).",
    nearMotoRoiWarning:
      "ROI này cần bật điều kiện gần xe và bật suốt (24/7) hoặc có ít nhất một khung giờ hoạt động.",
    nearMotoEnable: "Bật điều kiện gần xe máy toàn khung",
    nearMotoRoiEnable: "Bật gần xe tại ROI này",
    nearMotoAlwaysOn: "Bật suốt (24/7)",
    nearMotoAlwaysOnNote:
      "Đang bật suốt 24/7 — bỏ chọn để chỉnh khung giờ bên dưới (khung giờ đã lưu vẫn được giữ nguyên).",
    nearMotoConfirmLabel: "Thời gian tiếp cận trước khi bắt (giây)",
    nearMotoConfirmAria: (scopeLabel) => `Thời gian tiếp cận trước khi bắt cho ${scopeLabel}`,
    invalidScheduleSlot: "Chọn ít nhất 1 ngày và giờ bắt đầu khác giờ kết thúc.",
    scheduleFrom: "Từ",
    scheduleTo: "Đến",
    scheduleStartAria: (index) => `Giờ bắt đầu khung ${index}`,
    scheduleEndAria: (index) => `Giờ kết thúc khung ${index}`,
    removeSchedule: "Xóa khung giờ",
    addSchedule: "+ Thêm khung giờ",
  },
  display: {
    sampleRoiName: "Cổng mẫu",
    showTrackLabel: "Hiện nhãn loại đối tượng / ID",
    showBoundingBoxes: "Hiện bounding box",
    fontSizeTitle: "Cỡ chữ nhãn đối tượng (CSS px)",
    fontAuto: "Tự động theo kích thước khung hình",
    fontFixed: "Cố định theo CSS px (tối thiểu 10 px)",
    fontValueLabel: "Giá trị cỡ chữ (px)",
    banner:
      "Tùy chọn hiển thị chỉ áp dụng cho trình duyệt hiện tại trên từng camera; không gửi cấu hình AI và không ngắt phiên tracking.",
    previewTitle: "Xem trước lớp phủ trực tiếp",
    previewAria: "Xem trước nhãn và bounding box",
    previewAlt: "Khung hình xem trước",
    previewNote: "Vệt tracking, ROI và nhãn hành vi luôn được giữ nguyên.",
    legendAria: "Chú thích màu trạng thái",
    legendNormal: "Chưa vi phạm",
    legendWarning: "Lảng vảng / Gần xe / Hiện diện",
    legendViolation: "Xâm nhập / Vùng cấm",
  },
};

const en: DetectionLocaleMessages = {
  dialogTitle: (cameraName) => `Camera config · ${cameraName}`,
  loadingStatus: "Loading status...",
  savedRevision: (revision) => `Saved · rev ${revision}`,
  readOnlyPill: "Read-only rules",
  closeAriaLabel: "Close configuration dialog",
  tabsAriaLabel: "Camera configuration tabs",
  tabRules: "Detection rules",
  tabDisplay: "Display",
  loadingRules: "Loading camera detection rules...",
  loadFailedDefault: "Could not load camera detection settings.",
  reload: "Reload",
  readOnlyBanner:
    "Operators can inspect rule statuses and adjust local display preferences only. Administrators can modify and save detection rules.",
  switchAriaLabel: (ruleLabel) => `Toggle ${ruleLabel}`,
  on: "On",
  off: "Off",
  configureScope: "Configure scope",
  thresholdLabel: "Threshold (s)",
  thresholdInputAria: (ruleLabel) => `Threshold seconds for ${ruleLabel}`,
  thresholdInvalidError: "Threshold must be > 0 and <= 86400 seconds.",
  workerStatus: {
    applied: "AI applied",
    pending: "Pending AI apply",
    stale: "AI out of sync (heartbeat stale)",
    failed: "AI rejected config",
    unknown: "AI status: unknown",
  },
  ruleLabels: {
    intrusion: "Intrusion",
    restricted: "Restricted area",
    loitering: "Loitering in ROI",
    long_presence: "Long presence",
    person_near_moto: "Person near motorbike",
    gathering: "Gathering",
  },
  groupLabels: {
    people: "People",
    two_wheelers: "Two-wheelers",
    four_wheelers: "Four-wheelers",
  },
  dayOptions: [
    { day: 1, label: "Mon" },
    { day: 2, label: "Tue" },
    { day: 3, label: "Wed" },
    { day: 4, label: "Thu" },
    { day: 5, label: "Fri" },
    { day: 6, label: "Sat" },
    { day: 7, label: "Sun" },
  ],
  ruleStatusLabels: {
    active: "Active",
    disabled: "Disabled",
    unconfigured: "Unconfigured",
    outside_schedule: "Outside schedule",
  },
  scopeCameraWide: (thresholdSeconds) =>
    thresholdSeconds !== null ? `Camera-wide · ${thresholdSeconds}s` : "Camera-wide",
  scopeFullFrame: "Full frame",
  scopeNearMotoFullFrame: (confirmSeconds, alwaysOn) => {
    const timePart =
      confirmSeconds !== null && Number.isFinite(confirmSeconds) && confirmSeconds > 0
        ? ` · ${confirmSeconds}s`
        : "";
    return `Full frame${timePart}${alwaysOn ? " · 24/7" : ""}`;
  },
  scopeSelectedRois: (count) => `${count} ${count === 1 ? "ROI" : "ROIs"} selected`,
  reasonCodes: {
    roi_none_selected: "No enabled ROI selected for this rule.",
    roi_missing_or_disabled: "A selected ROI no longer exists or is disabled.",
    restricted_roi_missing_groups: "A selected restricted ROI has no forbidden groups.",
    near_moto_roi_unconfigured: "A selected ROI lacks near-motorbike activation or schedules.",
    restricted_full_frame_missing_groups: "Full-frame restricted area requires forbidden groups.",
    near_moto_full_frame_unconfigured:
      "Full-frame near-motorbike rule requires activation and at least one schedule.",
    outside_schedule: "Currently outside active schedule windows.",
  },
  clientReasons: {
    intrusionFullFrameMissingGroups: "Select at least 1 watched object group for full frame.",
    loiteringFullFrameInvalid: "Full-frame loitering requires watched groups and threshold > 0s.",
  },
  discardPrompt: "You have unsaved changes. Discard changes or continue editing?",
  continueEditing: "Keep editing",
  discardChanges: "Discard changes",
  discardedNotice: "Discarded unsaved changes.",
  footerSaving: "Saving camera configuration...",
  footerInvalidThreshold: "Check time threshold (> 0 and <= 86400s).",
  footerInvalidSchedule: "Check near-motorbike schedule windows (at least 1 day and distinct start/end times).",
  nearMotoInvalidError:
    "Approach wait time must be > 0 and <= 86400s; each schedule needs at least 1 day and distinct start/end times.",
  footerDirty: "Unsaved changes.",
  footerClean: "No unsaved changes.",
  cancelChanges: "Discard changes",
  saveDisplay: "Save display",
  saveCamera: "Save camera config",
  displaySavedNotice: "Saved display preferences for this camera.",
  cameraSavedNotice: (revision) => `Saved camera configuration (rev ${revision}).`,
  conflictError: "Camera configuration or ROI list changed on the server.",
  networkError: "Connection error while saving camera configuration.",
  reconcileUpdated: (revision) => `Reconciled and reloaded latest revision (rev ${revision}).`,
  reconcileUnchanged: (revision) =>
    `Reconciled with server (rev ${revision}): previous changes were not recorded.`,
  reconcileFailed: (message) => `${message} Could not reconcile server state automatically.`,
  scope: {
    ariaLabel: (ruleLabel) => `Scope for ${ruleLabel}`,
    backToList: "← Back to rules",
    drawEditRoi: "Draw/Edit ROIs ↗",
    modesAria: "Scope mode",
    fullFrameTitle: "Full frame",
    fullFrameDesc: "Apply across the entire frame (cannot run simultaneously with drawn ROIs).",
    selectedRoisTitle: "Drawn ROIs",
    selectedRoisDesc: "Choose one or more existing ROIs drawn on this camera.",
    searchRoiAria: "Search ROIs",
    searchRoiPlaceholder: "Filter by ROI name...",
    emptyRoiList:
      "This camera has no eligible ROIs for this rule. Use “Draw/Edit ROIs ↗” or switch to Full frame.",
    noMatchingRoi: (query) => `No ROIs match “${query}”.`,
    roiDisabledSuffix: " (Disabled)",
    editRoi: "Edit",
    watchedGroups: "Watched object groups",
    forbiddenGroups: "Forbidden object groups (full frame)",
    restrictedWarning:
      "Full-frame restricted area is enabled with no forbidden groups selected. It remains unconfigured until at least one group is chosen.",
    loiteringTitle: "Full-frame loitering parameters",
    loiteringDwell: "Dwell threshold (seconds)",
    nearMotoTitle: "Full-frame person near motorbike schedule",
    nearMotoRoiTitle: "Per-ROI near-motorbike settings",
    nearMotoWarning:
      "Full-frame near-motorbike requires activation plus Always on (24/7) or at least one schedule window.",
    nearMotoRoiWarning:
      "This ROI requires near-motorbike activation plus Always on (24/7) or at least one schedule window.",
    nearMotoEnable: "Enable full-frame person-near-motorbike condition",
    nearMotoRoiEnable: "Enable near-motorbike in this ROI",
    nearMotoAlwaysOn: "Always on (24/7)",
    nearMotoAlwaysOnNote:
      "Always-on 24/7 is enabled — uncheck to edit schedule windows below (saved windows are preserved).",
    nearMotoConfirmLabel: "Approach wait time before alert (s)",
    nearMotoConfirmAria: (scopeLabel) => `Approach wait time before alert for ${scopeLabel}`,
    invalidScheduleSlot: "Select at least 1 day and distinct start/end times.",
    scheduleFrom: "From",
    scheduleTo: "To",
    scheduleStartAria: (index) => `Start time for window ${index}`,
    scheduleEndAria: (index) => `End time for window ${index}`,
    removeSchedule: "Remove window",
    addSchedule: "+ Add window",
  },
  display: {
    sampleRoiName: "Sample gate",
    showTrackLabel: "Show object type / track ID labels",
    showBoundingBoxes: "Show bounding boxes",
    fontSizeTitle: "Object label font size (CSS px)",
    fontAuto: "Auto (scaled to frame size)",
    fontFixed: "Fixed CSS px (minimum 10 px)",
    fontValueLabel: "Font size (px)",
    banner:
      "Display options are saved locally in this browser per camera; they do not alter AI settings or restart tracking.",
    previewTitle: "Live overlay preview",
    previewAria: "Preview track labels and bounding boxes",
    previewAlt: "Preview frame",
    previewNote: "Tracking trails, ROIs, and behavior badges remain visible.",
    legendAria: "Status color legend",
    legendNormal: "Normal",
    legendWarning: "Loitering / Near bike / Presence",
    legendViolation: "Intrusion / Restricted",
  },
};

export const detectionMessages: Record<Locale, DetectionLocaleMessages> = { vi, en };

