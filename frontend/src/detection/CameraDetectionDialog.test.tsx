import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";
import { CameraDetectionDialog } from "./CameraDetectionDialog";
import * as detectionApi from "./detectionApi";
import { DEFAULT_DISPLAY_PREFS } from "./displayPrefs";
import { sampleDetectionSettings } from "./detectionDraft.test";
import type { LiveDisplayPrefs } from "./types";

const drawing = Object.fromEntries(
  ["clearRect", "strokeRect", "fillRect", "fillText", "beginPath", "moveTo", "lineTo", "closePath", "stroke"]
    .map((name) => [name, vi.fn()]),
);
drawing.measureText = vi.fn((text: string) => ({ width: text.length * 7 }));

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
  document.body.style.overflow = "";
});

function renderDialog(
  props: Partial<React.ComponentProps<typeof CameraDetectionDialog>> = {},
) {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    drawing as unknown as CanvasRenderingContext2D,
  );
  const trigger = document.createElement("button");
  trigger.textContent = "Cấu hình camera";
  document.body.appendChild(trigger);

  const onClose = vi.fn();
  const onSaved = vi.fn();
  const onDisplayPrefsCommit = vi.fn();
  const onNavigateToRois = vi.fn();

  const view = render(
    <LocaleProvider>
      <LanguageSwitch />
      <CameraDetectionDialog
        open={true}
        cameraId="cam-1"
        cameraName="Cổng chính"
        userRole="admin"
        displayPrefs={DEFAULT_DISPLAY_PREFS}
        triggerElement={trigger}
        onClose={onClose}
        onSaved={onSaved}
        onDisplayPrefsCommit={onDisplayPrefsCommit}
        onNavigateToRois={onNavigateToRois}
        {...props}
      />
    </LocaleProvider>,
  );

  return {
    ...view,
    trigger,
    onClose,
    onSaved,
    onDisplayPrefsCommit,
    onNavigateToRois,
    user: userEvent.setup(),
  };
}

describe("CameraDetectionDialog", () => {
  it("loads settings, retries on initial error, locks body scroll and restores focus on close", async () => {
    const getSpy = vi
      .spyOn(detectionApi, "getCameraDetectionSettings")
      .mockRejectedValueOnce(new Error("boom"))
      .mockResolvedValueOnce(sampleDetectionSettings());

    const { rerender, trigger, onClose, user } = renderDialog();
    expect(document.body.style.overflow).toBe("hidden");
    expect(await screen.findByText(/Không thể tải cấu hình/)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Tải lại" }));
    expect(await screen.findByText("Đã lưu · rev 3")).toBeVisible();
    expect(screen.getByText("AI đã áp dụng")).toBeVisible();
    expect(getSpy).toHaveBeenCalledTimes(2);

    // Focus trap Tab / Shift+Tab cycling (hidden gathering leaves near_moto switch last in DOM query)
    const dialog = screen.getByRole("dialog");
    expect(screen.queryByRole("heading", { name: "Tụ tập tại chỗ" })).toBeNull();
    dialog.focus();
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(
      screen.getByRole("switch", { name: "Bật/tắt Người ở gần xe máy" }),
    );

    (document.activeElement as HTMLElement).focus();
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: false });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Đóng hộp thoại cấu hình" }));

    await user.click(screen.getByRole("button", { name: "Đóng hộp thoại cấu hình" }));
    expect(onClose).toHaveBeenCalledTimes(1);

    rerender(
      <LocaleProvider>
        <LanguageSwitch />
        <CameraDetectionDialog
          open={false}
          cameraId="cam-1"
          cameraName="Cổng chính"
          userRole="admin"
          displayPrefs={DEFAULT_DISPLAY_PREFS}
          triggerElement={trigger}
          onClose={onClose}
          onSaved={vi.fn()}
          onDisplayPrefsCommit={vi.fn()}
          onNavigateToRois={vi.fn()}
        />
      </LocaleProvider>,
    );
    expect(document.body.style.overflow).toBe("");
    expect(document.activeElement).toBe(trigger);
    trigger.remove();
  });

  it("preserves unsaved drafts across tabs and scope subviews, handles ROI search, schedules and saves", async () => {
    const base = sampleDetectionSettings();
    vi.spyOn(detectionApi, "getCameraDetectionSettings").mockResolvedValue(base);
    const updated = sampleDetectionSettings({ current_revision: 4 });
    const patchSpy = vi.spyOn(detectionApi, "patchCameraDetectionSettings").mockResolvedValue(updated);

    const { onSaved, onDisplayPrefsCommit, onNavigateToRois, onClose, user } = renderDialog();
    await screen.findByText("Đã lưu · rev 3");

    // Toggle long_presence rule on main grid
    await user.click(screen.getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }));

    // Enter scope subview for intrusion (selected_rois search + edit navigation + toggle ROI)
    const intrusionCard = screen.getByRole("heading", { name: "Xâm nhập" }).closest("article")!;
    await user.click(within(intrusionCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    const search = screen.getByLabelText("Tìm ROI");
    await user.type(search, "khong-khop");
    expect(screen.getByText(/Không tìm thấy ROI khớp/)).toBeVisible();
    await user.clear(search);
    expect(screen.getByText("Vùng r1")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Sửa" }));
    expect(onNavigateToRois).toHaveBeenCalledWith(expect.stringContaining("roi=r1"));

    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));

    // Switch to restricted full-frame & check groups_forbidden
    const restrictedCard = screen.getByRole("heading", { name: "Vi phạm vùng cấm" }).closest("article")!;
    await user.click(within(restrictedCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    expect(screen.getByText(/Vùng cấm toàn khung đang bật nhưng chưa chọn nhóm bị cấm/)).toBeVisible();
    await user.click(screen.getByLabelText("Xe 4 bánh"));
    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));

    // Switch to loitering full-frame & change dwell
    const loiterCard = screen.getByRole("heading", { name: "Lảng vảng trong ROI" }).closest("article")!;
    await user.click(within(loiterCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    const dwellInput = screen.getByLabelText(/Ngưỡng thời gian đứng yên/);
    await user.clear(dwellInput);
    await user.type(dwellInput, "45");
    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));

    // Switch to person_near_moto full-frame & add/edit schedule
    const nearCard = screen.getByRole("heading", { name: "Người ở gần xe máy" }).closest("article")!;
    await user.click(within(nearCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    await user.click(screen.getByRole("button", { name: "Vẽ/Chỉnh ROI ↗" }));
    expect(onNavigateToRois).toHaveBeenCalledWith(expect.stringContaining("camera=cam-1"));

    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    expect(screen.getByText(/không tự bật cả ngày/)).toBeVisible();
    await user.click(screen.getByLabelText(/Bật điều kiện gần xe máy toàn khung/));
    await user.click(screen.getByRole("button", { name: "+ Thêm khung giờ" }));
    await user.click(screen.getByLabelText("CN"));
    fireEvent.change(screen.getByLabelText("Giờ bắt đầu khung 1"), { target: { value: "09:00" } });
    fireEvent.change(screen.getByLabelText("Giờ kết thúc khung 1"), { target: { value: "18:00" } });
    await user.click(screen.getByRole("button", { name: "+ Thêm khung giờ" }));
    const removeButtons = screen.getAllByRole("button", { name: "Xóa khung giờ" });
    await user.click(removeButtons[1]);

    // Switch to Display tab and change prefs without saving yet (no API call!)
    await user.click(screen.getByRole("tab", { name: "Hiển thị" }));
    expect(patchSpy).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Chú thích màu trạng thái")).toBeVisible();
    await user.click(screen.getByLabelText("Hiện bounding box"));
    await user.click(screen.getByLabelText(/Cố định theo CSS px/));
    fireEvent.change(screen.getByLabelText(/Giá trị cỡ chữ/), { target: { value: "16" } });

    // Switch back to Rules tab: subview & draft are preserved!
    await user.click(screen.getByRole("tab", { name: "Luật phát hiện" }));
    expect(screen.getByLabelText("Giờ bắt đầu khung 1")).toHaveValue("09:00");
    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));
    expect(screen.getByRole("heading", { name: "Người ở gần xe máy" })).toBeVisible();

    // Closing via Escape shows inline discard confirmation, "Tiếp tục chỉnh" keeps modal open
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(screen.getByText(/Bạn có thay đổi chưa lưu/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Tiếp tục chỉnh" }));
    expect(onClose).not.toHaveBeenCalled();

    // Save commits both rules PATCH and local displayPrefs
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    await waitFor(() => expect(patchSpy).toHaveBeenCalledTimes(1));
    expect(onSaved).toHaveBeenCalledWith(updated);
    expect(onDisplayPrefsCommit).toHaveBeenCalledWith({
      show_track_label: true,
      show_bounding_boxes: false,
      font_size_css_px: 16,
    } satisfies LiveDisplayPrefs);
    expect(await screen.findByText(/Đã lưu cấu hình camera \(rev 4\)/)).toBeVisible();
  }, 15000);

  it("handles 409 conflict reconciliation, 422 validation error, uncertainty reconciliation, and discard", async () => {
    const rev3 = sampleDetectionSettings({ current_revision: 3 });
    const rev5 = sampleDetectionSettings({ current_revision: 5 });
    const getSpy = vi
      .spyOn(detectionApi, "getCameraDetectionSettings")
      .mockResolvedValueOnce(rev3)
      .mockResolvedValueOnce(rev5) // 409 reconciliation
      .mockResolvedValueOnce(rev5) // uncertainty unchanged
      .mockRejectedValueOnce(new Error("offline")); // failed reconciliation

    const patchSpy = vi
      .spyOn(detectionApi, "patchCameraDetectionSettings")
      .mockRejectedValueOnce(new ApiError(422, "Vùng cấm toàn khung chưa có nhóm bị cấm"))
      .mockRejectedValueOnce(new ApiError(409, "stale"))
      .mockRejectedValueOnce(new Error("timeout"))
      .mockRejectedValueOnce(new ApiError(500, "server error"));

    const { onClose, user } = renderDialog();
    await screen.findByText("Đã lưu · rev 3");

    await user.click(screen.getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }));
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(await screen.findByText("Vùng cấm toàn khung chưa có nhóm bị cấm")).toBeVisible();

    // 409 conflict triggers GET reconciliation and reloads rev 5
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(await screen.findByText(/Đã lưu · rev 5/)).toBeVisible();
    expect(screen.getByText(/Đã đối soát và tải lại revision mới nhất/)).toBeVisible();

    // Make dirty again, network failure reconciles rev 5 unchanged
    await user.click(screen.getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }));
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(await screen.findByText(/thay đổi trước đó chưa được ghi/)).toBeVisible();

    // Trigger reconciliation error path
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(await screen.findByText(/Không thể tự đối soát trạng thái máy chủ/)).toBeVisible();

    // Backdrop mousedown when dirty triggers inline confirm -> Bỏ thay đổi closes dialog
    fireEvent.mouseDown(document.querySelector(".det-modal-backdrop")!);
    expect(screen.getByText(/Bạn có thay đổi chưa lưu/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Bỏ thay đổi" }));
    expect(onClose).toHaveBeenCalled();
    expect(patchSpy).toHaveBeenCalledTimes(4);
    expect(getSpy).toHaveBeenCalledTimes(4);
  });

  it("enforces read-only rules for user role while allowing local display prefs save and cancel", async () => {
    vi.spyOn(detectionApi, "getCameraDetectionSettings").mockResolvedValue(sampleDetectionSettings());
    const patchSpy = vi.spyOn(detectionApi, "patchCameraDetectionSettings");
    const { onDisplayPrefsCommit, user } = renderDialog({
      userRole: "user",
      liveFrame: { url: "blob:live", metadata: null, rois: [] },
    });

    await screen.findByText("Chỉ xem luật");
    expect(screen.getByRole("switch", { name: "Bật/tắt Xâm nhập" })).toBeDisabled();
    expect(screen.getByLabelText("Ngưỡng thời gian cho Hiện diện lâu")).toBeDisabled();
    expect(screen.queryByRole("heading", { name: "Tụ tập tại chỗ" })).toBeNull();

    // User can adjust local Display tab & revert with Hủy thay đổi or save locally without PATCH
    await user.click(screen.getByRole("tab", { name: "Hiển thị" }));
    await user.click(screen.getByLabelText("Hiện nhãn loại đối tượng / ID"));
    await user.click(screen.getByRole("button", { name: "Hủy thay đổi" }));
    expect(screen.getByLabelText("Hiện nhãn loại đối tượng / ID")).toBeChecked();

    await user.click(screen.getByLabelText("Hiện nhãn loại đối tượng / ID"));
    await user.click(screen.getByRole("button", { name: "Lưu hiển thị" }));
    expect(patchSpy).not.toHaveBeenCalled();
    expect(onDisplayPrefsCommit).toHaveBeenCalledWith({
      show_track_label: false,
      show_bounding_boxes: true,
      font_size_css_px: null,
    });
  });

  it("handles scope subview group/ROI/schedule toggles, empty ROI state, Display preview with metadata, aborts and mid-save states", async () => {
    const base = sampleDetectionSettings();
    base.rules.intrusion.available_rois = [
      ...base.rules.intrusion.available_rois,
      { ...base.rules.intrusion.available_rois[0], public_id: "r1-extra", name: "Cổng phụ", enabled: false },
    ];
    base.rules.restricted.available_rois = [];

    vi.spyOn(detectionApi, "getCameraDetectionSettings")
      .mockRejectedValueOnce(new ApiError(403, "Cấm truy cập"))
      .mockResolvedValueOnce(base);

    let resolvePatch!: (v: ReturnType<typeof sampleDetectionSettings>) => void;
    vi.spyOn(detectionApi, "patchCameraDetectionSettings").mockImplementationOnce(
      () => new Promise((res) => { resolvePatch = res; }),
    );

    const user = userEvent.setup();
    const { unmount, rerender } = renderDialog({
      liveFrame: {
        url: null,
        metadata: {
          camera_session_id: "live-s",
          frame_sequence: 5,
          captured_at: "2026-11-30T00:00:00Z",
          source: { width: 640, height: 360 },
          objects: [],
        },
        rois: [],
      },
    });
    expect(await screen.findByText("Cấm truy cập")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Tải lại" }));
    await screen.findByText("Đã lưu · rev 3");

    // Non-Tab key & middle-element Tab pass through normally
    const dialog = screen.getByRole("dialog");
    fireEvent.keyDown(dialog, { key: "Enter" });
    screen.getByRole("tab", { name: "Hiển thị" }).focus();
    fireEvent.keyDown(dialog, { key: "Tab" });

    // 1. Intrusion selected_rois checkbox toggle (add & remove) + full_frame watched groups toggle
    const intrusionCard = screen.getByRole("heading", { name: "Xâm nhập" }).closest("article")!;
    await user.click(within(intrusionCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    const extraRoiBox = screen.getByRole("checkbox", { name: /Cổng phụ/ });
    await user.click(extraRoiBox);
    await user.click(extraRoiBox);
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    await user.click(screen.getByLabelText("Xe 2 bánh"));
    await user.click(screen.getByLabelText("Người"));
    await user.click(screen.getByRole("radio", { name: /ROI đã vẽ/ }));
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));

    // 2. Restricted empty available_rois banner
    const restrictedCard = screen.getByRole("heading", { name: "Vi phạm vùng cấm" }).closest("article")!;
    await user.click(within(restrictedCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    expect(screen.getByText(/Camera chưa có ROI hợp lệ/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));

    // 3. Loitering full_frame watched group toggle & invalid/empty dwell -> 0
    const loiterCard = screen.getByRole("heading", { name: "Lảng vảng trong ROI" }).closest("article")!;
    await user.click(within(loiterCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    await user.click(screen.getByLabelText("Người"));
    fireEvent.change(screen.getByLabelText(/Ngưỡng thời gian đứng yên/), { target: { value: "" } });
    await user.click(screen.getByRole("button", { name: "← Quay lại danh sách" }));

    // 4. Near moto 2 slots: toggle existing day OFF, edit slot 0 leaving slot 1 untouched
    const nearCard = screen.getByRole("heading", { name: "Người ở gần xe máy" }).closest("article")!;
    await user.click(within(nearCard).getByRole("button", { name: "Thiết lập phạm vi" }));
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    await user.click(screen.getByRole("button", { name: "+ Thêm khung giờ" }));
    await user.click(screen.getByRole("button", { name: "+ Thêm khung giờ" }));
    const t2Boxes = screen.getAllByLabelText("T2");
    await user.click(t2Boxes[0]); // toggle existing day 1 OFF -> remove branch in toggleItem
    fireEvent.change(screen.getByLabelText("Giờ bắt đầu khung 1"), { target: { value: "10:00" } });
    fireEvent.change(screen.getByLabelText("Giờ kết thúc khung 2"), { target: { value: "19:00" } });

    // 5. Display tab with liveFrame.metadata & custom -> empty font clamp -> auto font radio
    await user.click(screen.getByRole("tab", { name: "Hiển thị" }));
    await user.click(screen.getByLabelText(/Cố định theo CSS px/));
    fireEvent.change(screen.getByLabelText(/Giá trị cỡ chữ/), { target: { value: "" } });
    expect(screen.getByLabelText(/Giá trị cỡ chữ/)).toHaveValue(10);
    await user.click(screen.getByLabelText(/Tự động theo kích thước khung hình/));

    // Start save -> while pending, Escape is ignored! Then abort via unmount
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(screen.getByText("Đang lưu cấu hình camera...")).toBeVisible();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByText(/Bạn có thay đổi chưa lưu/)).toBeNull();
    unmount();
    resolvePatch(sampleDetectionSettings({ current_revision: 4 }));
    void rerender;
  }, 15000);

  it("handles 502 reconciliation when server moved ahead and ignores aborted requests", async () => {
    const base = sampleDetectionSettings();
    let resolveLateGet!: (v: ReturnType<typeof sampleDetectionSettings>) => void;
    let rejectLateGet!: (e: unknown) => void;
    vi.spyOn(detectionApi, "getCameraDetectionSettings")
      .mockResolvedValueOnce(base)
      .mockResolvedValueOnce(sampleDetectionSettings({ current_revision: 9 }))
      .mockImplementationOnce(() => new Promise((res) => { resolveLateGet = res; }))
      .mockImplementationOnce(() => new Promise((_res, rej) => { rejectLateGet = rej; }));
    vi.spyOn(detectionApi, "patchCameraDetectionSettings").mockRejectedValueOnce(
      new ApiError(502, "Bad Gateway"),
    );

    const { user, rerender, unmount } = renderDialog();
    await screen.findByText("Đã lưu · rev 3");
    await user.click(screen.getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }));
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    expect(await screen.findByText("Bad Gateway")).toBeVisible();
    expect(screen.getByText(/Đã đối soát và tải lại revision mới nhất \(rev 9\)/)).toBeVisible();

    rerender(
      <LocaleProvider>
        <LanguageSwitch />
        <CameraDetectionDialog
          open={true}
          cameraId="cam-aborted-ok"
          cameraName="Cam"
          userRole="admin"
          displayPrefs={DEFAULT_DISPLAY_PREFS}
          onClose={vi.fn()}
          onSaved={vi.fn()}
          onDisplayPrefsCommit={vi.fn()}
          onNavigateToRois={vi.fn()}
        />
      </LocaleProvider>,
    );
    rerender(
      <LocaleProvider>
        <LanguageSwitch />
        <CameraDetectionDialog
          open={true}
          cameraId="cam-aborted-err"
          cameraName="Cam"
          userRole="admin"
          displayPrefs={DEFAULT_DISPLAY_PREFS}
          onClose={vi.fn()}
          onSaved={vi.fn()}
          onDisplayPrefsCommit={vi.fn()}
          onNavigateToRois={vi.fn()}
        />
      </LocaleProvider>,
    );
    unmount();
    resolveLateGet(base);
    rejectLateGet(new Error("aborted"));

    let rejectPendingPatch!: (e: unknown) => void;
    vi.spyOn(detectionApi, "getCameraDetectionSettings").mockResolvedValue(base);
    vi.spyOn(detectionApi, "patchCameraDetectionSettings").mockImplementationOnce(
      () => new Promise((_res, rej) => { rejectPendingPatch = rej; }),
    );
    const second = renderDialog();
    await screen.findByText("Đã lưu · rev 3");
    await user.click(screen.getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }));
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    second.unmount();
    rejectPendingPatch(new Error("aborted-patch"));
  });

  it("edits threshold_seconds inline with validation, preserves draft across VI/EN toggle and runs full EN flow", async () => {
    localStorage.setItem("fa26ai42.ui.locale", "en");
    const base = sampleDetectionSettings();
    const afterSave = sampleDetectionSettings({
      current_revision: 4,
      rules: {
        ...base.rules,
        long_presence: { ...base.rules.long_presence, enabled: false, threshold_seconds: 45.5 },
      },
    });
    vi.spyOn(detectionApi, "getCameraDetectionSettings")
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce(base)
      .mockResolvedValueOnce(sampleDetectionSettings({ current_revision: 6 }))
      .mockResolvedValueOnce(sampleDetectionSettings({ current_revision: 6 }))
      .mockRejectedValueOnce(new Error("reconcile-down"));

    const patchSpy = vi
      .spyOn(detectionApi, "patchCameraDetectionSettings")
      .mockResolvedValueOnce(afterSave)
      .mockRejectedValueOnce(new ApiError(409, "stale"))
      .mockRejectedValueOnce(new Error("timeout"))
      .mockRejectedValueOnce(new ApiError(500, "err"));

    const { user } = renderDialog();
    expect(await screen.findByText("Could not load camera detection settings.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Reload" }));

    expect(await screen.findByText("Saved · rev 3")).toBeVisible();
    expect(screen.getByText("AI applied")).toBeVisible();
    expect(screen.getByRole("tab", { name: "Detection rules" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Gathering" })).toBeNull();

    const lpInput = screen.getByLabelText("Threshold seconds for Long presence");
    expect(lpInput).toHaveValue(60);

    // Invalid empty / 0 / > 86400 values block Save cleanly
    fireEvent.change(lpInput, { target: { value: "" } });
    expect(lpInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Check time threshold (> 0 and <= 86400s).")).toBeVisible();
    expect(screen.getByRole("button", { name: "Save camera config" })).toBeDisabled();

    fireEvent.change(lpInput, { target: { value: "90000" } });
    expect(screen.getByRole("button", { name: "Save camera config" })).toBeDisabled();

    // Valid decimal value enables Save and preserves unsaved draft when switching EN <-> VI
    await user.click(screen.getByRole("switch", { name: "Toggle Long presence" }));
    fireEvent.change(lpInput, { target: { value: "45.5" } });

    await user.click(screen.getByRole("button", { name: "Tiếng Việt" }));
    expect(screen.getByRole("tab", { name: "Luật phát hiện" })).toBeVisible();
    expect(screen.getByLabelText("Ngưỡng thời gian cho Hiện diện lâu")).toHaveValue(45.5);

    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByLabelText("Threshold seconds for Long presence")).toHaveValue(45.5);

    // Exercise EN scope subview & display tab labels before saving
    const intrCard = screen.getByRole("heading", { name: "Intrusion" }).closest("article")!;
    await user.click(within(intrCard).getByRole("button", { name: "Configure scope" }));
    await user.type(screen.getByLabelText("Search ROIs"), "zzz");
    expect(screen.getByText(/No ROIs match/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "← Back to rules" }));

    const nearCard = screen.getByRole("heading", { name: "Person near motorbike" }).closest("article")!;
    await user.click(within(nearCard).getByRole("button", { name: "Configure scope" }));
    await user.click(screen.getByRole("radio", { name: /Full frame/ }));
    await user.click(screen.getByRole("button", { name: "+ Add window" }));
    expect(screen.getByLabelText("Start time for window 1")).toBeVisible();
    expect(screen.getByLabelText("End time for window 1")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "← Back to rules" }));

    await user.click(screen.getByRole("tab", { name: "Display" }));
    expect(screen.getByText("Live overlay preview")).toBeVisible();
    expect(screen.getByLabelText("Status color legend")).toBeVisible();
    expect(screen.getByText("Intrusion / Restricted")).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "Detection rules" }));

    await user.click(screen.getByRole("button", { name: "Save camera config" }));
    await waitFor(() => expect(patchSpy).toHaveBeenCalledTimes(1));
    expect(patchSpy.mock.calls[0][1].rules.long_presence).toEqual({
      enabled: false,
      threshold_seconds: 45.5,
    });
    expect(patchSpy.mock.calls[0][1].rules.gathering).toBeUndefined();
    expect(await screen.findByText("Saved camera configuration (rev 4).")).toBeVisible();

    // Cover EN error/reconcile messages (409 -> timeout -> reconcile failed)
    await user.click(screen.getByRole("switch", { name: "Toggle Long presence" }));
    await user.click(screen.getByRole("button", { name: "Save camera config" }));
    expect(await screen.findByText(/Reconciled and reloaded latest revision \(rev 6\)/)).toBeVisible();

    await user.click(screen.getByRole("switch", { name: "Toggle Long presence" }));
    await user.click(screen.getByRole("button", { name: "Save camera config" }));
    expect(await screen.findByText(/Reconciled with server \(rev 6\)/)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Save camera config" }));
    expect(await screen.findByText(/Could not reconcile server state automatically/)).toBeVisible();
  }, 15000);

  it("edits person_near_moto confirm_seconds, always_on 24/7, schedule validation and per-ROI overrides", async () => {
    const initial = sampleDetectionSettings();
    const afterRoiSave = sampleDetectionSettings({
      current_revision: 4,
      rules: {
        ...initial.rules,
        person_near_moto: {
          ...initial.rules.person_near_moto,
          mode: "selected_rois",
          selected_roi_ids: ["r1"],
          status: "active",
        },
      },
    });
    vi.spyOn(detectionApi, "getCameraDetectionSettings").mockResolvedValueOnce(initial);
    const patchSpy = vi
      .spyOn(detectionApi, "patchCameraDetectionSettings")
      .mockResolvedValueOnce(afterRoiSave);

    const { user } = renderDialog();
    expect(await screen.findByText("Đã lưu · rev 3")).toBeVisible();

    const nearCard = screen.getByRole("heading", { name: "Người ở gần xe máy" }).closest("article")!;
    await user.click(within(nearCard).getByRole("button", { name: "Thiết lập phạm vi" }));

    // Edit inline selected-ROI settings for already-checked r1
    await user.click(screen.getByLabelText("Bật gần xe tại ROI này"));
    const roiConfirmInput = screen.getByLabelText("Thời gian tiếp cận trước khi bắt cho Vùng r1");
    fireEvent.change(roiConfirmInput, { target: { value: "0" } });
    expect(screen.getByText("Ngưỡng thời gian phải > 0 và ≤ 86400 giây.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Lưu cấu hình camera" })).toBeDisabled();

    fireEvent.change(roiConfirmInput, { target: { value: "" } });
    expect(screen.getByRole("button", { name: "Lưu cấu hình camera" })).toBeDisabled();

    fireEvent.change(roiConfirmInput, { target: { value: "7.5" } });
    await user.click(screen.getByRole("button", { name: "+ Thêm khung giờ" }));
    // Uncheck days -> invalid schedule blocks Save with footerInvalidSchedule
    const mondayBox = screen.getByLabelText("T2");
    await user.click(mondayBox);
    await user.click(screen.getByLabelText("T3"));
    await user.click(screen.getByLabelText("T4"));
    await user.click(screen.getByLabelText("T5"));
    await user.click(screen.getByLabelText("T6"));
    expect(screen.getByText("Chọn ít nhất 1 ngày và giờ bắt đầu khác giờ kết thúc.")).toBeVisible();
    expect(
      screen.getByText("Kiểm tra khung giờ gần xe (ít nhất 1 ngày, giờ bắt đầu khác kết thúc)."),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Lưu cấu hình camera" })).toBeDisabled();

    // Re-check T2 so preserved slot stays valid, then toggle Always on 24/7
    await user.click(mondayBox);
    await user.click(screen.getByLabelText("Bật suốt (24/7)"));
    expect(screen.getByText(/Đang bật suốt 24\/7/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Lưu cấu hình camera" })).toBeEnabled();

    // Also verify full-frame confirm_seconds & always_on editing
    await user.click(screen.getByRole("radio", { name: /Toàn khung hình/ }));
    const ffConfirmInput = screen.getByLabelText("Thời gian tiếp cận trước khi bắt cho Toàn khung hình");
    fireEvent.change(ffConfirmInput, { target: { value: "8" } });
    await user.click(screen.getByLabelText("Bật suốt (24/7)"));
    await user.click(screen.getByLabelText("Bật suốt (24/7)"));

    // Switch back to selected_rois and save per-ROI override cleanly
    await user.click(screen.getByRole("radio", { name: /ROI đã vẽ/ }));
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình camera" }));
    await waitFor(() => expect(patchSpy).toHaveBeenCalledTimes(1));
    expect(patchSpy.mock.calls[0][1].rules.person_near_moto?.roi_near_moto_overrides).toEqual({
      r1: {
        enabled: true,
        always_on: true,
        confirm_seconds: 7.5,
        schedules: [{ days: [1], start: "08:00", end: "17:30" }],
      },
    });
  }, 15000);
});
