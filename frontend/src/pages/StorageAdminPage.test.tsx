import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiClient, type StorageStatsResponse } from "../api/client";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { formatStorageBytes, storageMessages } from "../i18n/storageMessages";
import { StorageAdminPage } from "./StorageAdminPage";

function statsFixture(overrides: Partial<StorageStatsResponse> = {}): StorageStatsResponse {
  return {
    media_root: "/workspace/media",
    protected_directories: ["bussiness-test", "samples", "demo", "config-snapshots", "live", "live-v2"],
    storage: {
      events_bytes: 1_500_000_000,
      events_files: 420,
      behaviors_bytes: 2_200_000,
      behaviors_files: 18,
      roi_cache_bytes: 5120,
      roi_cache_files: 2,
      total_evidence_bytes: 1_502_205_120,
      total_clip_files: 200,
      total_snapshot_files: 240,
      orphan_directories_count: 15,
      orphan_bytes: 12_500_000,
    },
    database: {
      events: 310,
      events_hidden: 12,
      behavior_occurrences: 95,
      event_evidence: 290,
      deliveries: 410,
    },
    policy: {
      delete_all_enabled: false,
      auto_cleanup_enabled: false,
      cleanup_interval_minutes: 60,
      clip_retention_days: 7,
      snapshot_retention_days: 30,
      media_max_gb: 15,
      history_retention_days: 90,
      preserve_unhandled: true,
    },
    recent_items: [
      {
        subject_type: "security_event",
        subject_id: "ev-1",
        kind: "intrusion",
        camera_name: "CAM 01",
        started_at: "2026-12-10T01:00:00Z",
        has_clip: true,
        has_snapshot: true,
        size_bytes: 1_048_576,
      },
      {
        subject_type: "behavior_occurrence",
        subject_id: "beh-1",
        kind: "long_presence",
        camera_name: "CAM 08",
        started_at: "2026-12-10T01:10:00Z",
        has_clip: false,
        has_snapshot: false,
        size_bytes: 500,
      },
      {
        subject_type: "security_event",
        subject_id: "ev-custom",
        kind: "unknown_kind",
        camera_name: "CAM 03",
        started_at: "2026-12-10T01:12:00Z",
        has_clip: true,
        has_snapshot: false,
        size_bytes: 2048,
      },
    ],
    ...overrides,
  };
}

describe("StorageAdminPage", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.spyOn(apiClient, "getStorageStats").mockResolvedValue(statsFixture());
  });

  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("formats storage bytes and EN cleanup/delete-all helpers accurately", () => {
    expect(formatStorageBytes(0)).toBe("0 B");
    expect(formatStorageBytes(-10)).toBe("0 B");
    expect(formatStorageBytes(512)).toBe("512 B");
    expect(formatStorageBytes(2048)).toBe("2.0 KB");
    expect(formatStorageBytes(2 * 1024 * 1024)).toBe("2.0 MB");
    expect(formatStorageBytes(3 * 1024 * 1024 * 1024)).toBe("3.00 GB");
    expect(storageMessages.en.deleteAllDone(2, 1, "1.0 MB")).toContain("Cleared 2 events, 1 behaviors");
    expect(storageMessages.en.cleanupDone(true, "retention", 3, 1, "5 KB", 2)).toContain("2 DB rows");
    expect(storageMessages.en.cleanupDone(true, "orphans", 3, 1, "5 KB", 0)).toContain("Dry-run (orphans)");
    expect(storageMessages.en.cleanupDone(false, "retention", 3, 1, "5 KB", 2)).toContain("2 DB rows");
    expect(storageMessages.en.cleanupDone(false, "retention", 3, 1, "5 KB", 0)).not.toContain("DB rows");
  });

  it("displays media path, copy action, stats, recent items, and supports VI/EN switching", async () => {
    const user = userEvent.setup();
    const write = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("blocked"));
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: write } });
    render(
      <LocaleProvider>
        <LanguageSwitch />
        <StorageAdminPage />
      </LocaleProvider>,
    );

    expect(await screen.findByText("/workspace/media")).toBeVisible();
    expect(screen.getByText(/bussiness-test, samples/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Sao chép đường dẫn" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Đã sao chép đường dẫn kho lưu.");

    await user.click(screen.getByRole("button", { name: "Sao chép đường dẫn" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("/workspace/media");

    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Video storage & Event data" })).toBeVisible();
    expect(screen.getByText("Intrusion")).toBeVisible();
    expect(screen.getByText("Long presence")).toBeVisible();
    expect(screen.getByText("unknown_kind")).toBeVisible();
  });

  it("handles initial load failure and reloads cleanly", async () => {
    vi.mocked(apiClient.getStorageStats)
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce(statsFixture({ recent_items: [] }));
    const user = userEvent.setup();
    render(<StorageAdminPage />, { wrapper: LocaleProvider });

    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được thông tin kho lưu video.");
    await user.click(screen.getByRole("button", { name: "Tải lại thống kê" }));
    expect(await screen.findByText("Hiện chưa có mục bằng chứng nào trên cơ sở dữ liệu.")).toBeVisible();
  });

  it("toggles Delete All flag, saves policy form, and handles failures", async () => {
    const update = vi
      .spyOn(apiClient, "updateStorageSettings")
      .mockResolvedValueOnce({ ...statsFixture().policy, delete_all_enabled: true })
      .mockRejectedValueOnce(new Error("save failed"))
      .mockRejectedValueOnce(new Error("policy failed"))
      .mockResolvedValueOnce({ ...statsFixture().policy, delete_all_enabled: true, clip_retention_days: 10 });
    const user = userEvent.setup();
    render(<StorageAdminPage />, { wrapper: LocaleProvider });

    const toggle = await screen.findByRole("switch");
    expect(toggle).toHaveAttribute("aria-checked", "false");
    await user.click(toggle);
    await waitFor(() => expect(update).toHaveBeenCalledWith({ delete_all_enabled: true }));
    expect(toggle).toHaveAttribute("aria-checked", "true");

    await user.click(toggle);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không lưu được cấu hình kho lưu video.");

    await user.click(screen.getByLabelText("Bật tự động dọn dẹp định kỳ"));
    await user.click(screen.getByLabelText("Giữ lại sự kiện chưa xử lý khi dọn theo hạn"));
    for (const label of [
      "Giữ clip tối đa (ngày)",
      "Giữ ảnh chụp tối đa (ngày)",
      "Giữ bản ghi sự kiện tối đa (ngày)",
      "Giới hạn dung lượng media (GB)",
      "Chu kỳ quét (phút)",
    ]) {
      const input = screen.getByLabelText(label) as HTMLInputElement;
      fireEvent.change(input, { target: { value: "" } });
      fireEvent.change(input, { target: { value: "10" } });
    }
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình lưu trữ" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không lưu được cấu hình kho lưu video.");
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình lưu trữ" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Đã lưu cấu hình kho lưu video.");
  });

  it("runs orphan dry-run, manual single delete, and password-protected full video wipe", async () => {
    const cleanup = vi
      .spyOn(apiClient, "runStorageCleanup")
      .mockResolvedValueOnce({
        dry_run: true,
        mode: "orphans",
        deleted_files: 3,
        deleted_directories: 1,
        freed_bytes: 4096,
        cleared_db_media_refs: 0,
        deleted_db_events: 0,
        deleted_db_behaviors: 0,
      })
      .mockResolvedValueOnce({
        dry_run: false,
        mode: "orphans",
        deleted_files: 3,
        deleted_directories: 1,
        freed_bytes: 4096,
        cleared_db_media_refs: 0,
        deleted_db_events: 0,
        deleted_db_behaviors: 0,
      })
      .mockResolvedValueOnce({
        dry_run: true,
        mode: "retention",
        deleted_files: 5,
        deleted_directories: 2,
        freed_bytes: 8192,
        cleared_db_media_refs: 2,
        deleted_db_events: 1,
        deleted_db_behaviors: 0,
      })
      .mockResolvedValueOnce({
        dry_run: false,
        mode: "retention",
        deleted_files: 5,
        deleted_directories: 2,
        freed_bytes: 8192,
        cleared_db_media_refs: 2,
        deleted_db_events: 1,
        deleted_db_behaviors: 0,
      })
      .mockRejectedValueOnce(new ApiError(401, "Bad password"))
      .mockRejectedValueOnce(new Error("down"))
      .mockResolvedValueOnce({
        dry_run: false,
        mode: "wipe_videos_and_snapshots",
        deleted_files: 20,
        deleted_directories: 10,
        freed_bytes: 1_048_576,
        cleared_db_media_refs: 10,
        deleted_db_events: 0,
        deleted_db_behaviors: 0,
      })
      .mockResolvedValueOnce({
        dry_run: false,
        mode: "wipe_videos",
        deleted_files: 5,
        deleted_directories: 0,
        freed_bytes: 5120,
        cleared_db_media_refs: 5,
        deleted_db_events: 0,
        deleted_db_behaviors: 0,
      });
    const singleDel = vi
      .spyOn(apiClient, "deleteSubjectMedia")
      .mockRejectedValueOnce(new Error("conflict"))
      .mockResolvedValueOnce({
        subject_type: "security_event",
        subject_id: "ev-1",
        include_snapshots: false,
        deleted_files: 1,
        deleted_directories: 0,
        freed_bytes: 1048576,
      });

    const user = userEvent.setup();
    render(<StorageAdminPage />, { wrapper: LocaleProvider });
    await screen.findByText("/workspace/media");

    await user.click(screen.getByRole("button", { name: "Xem trước dọn mồ côi" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/Xem trước \(orphans\).*4\.0 KB/);

    await user.click(screen.getByRole("button", { name: "Dọn thư mục mồ côi" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/Đã dọn \(orphans\)/);

    await user.click(screen.getByRole("button", { name: "Xem trước dọn theo hạn mức" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/Xem trước \(retention\)/);

    await user.click(screen.getByRole("button", { name: "Dọn theo hạn mức & TTL" }));
    expect(cleanup).toHaveBeenCalledWith({ mode: "retention", dry_run: false });

    const table = screen.getByRole("table");
    const deleteButtons = within(table).getAllByRole("button", { name: "Xóa video" });
    await user.click(deleteButtons[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không xóa được media của mục này.");

    await user.click(deleteButtons[0]);
    expect(singleDel).toHaveBeenCalledWith("security_event", "ev-1", false);

    // Manual wipe cancel + wrong password + error + success
    await user.click(screen.getByRole("button", { name: "Dọn sạch toàn bộ video bằng tay" }));
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    await user.click(screen.getByRole("button", { name: "Dọn sạch toàn bộ video bằng tay" }));
    await user.click(screen.getByLabelText("Xóa thêm ảnh chụp bằng chứng (.jpg) của cảnh báo đã kết thúc"));
    await user.type(screen.getByLabelText("Nhập mật khẩu Admin để xác nhận"), "wrong");
    await user.click(screen.getByRole("button", { name: "Xác nhận dọn sạch kho video" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Mật khẩu quản trị không đúng.");

    await user.click(screen.getByRole("button", { name: "Xác nhận dọn sạch kho video" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không thực hiện được dọn dẹp.");

    await user.click(screen.getByRole("button", { name: "Xác nhận dọn sạch kho video" }));
    expect(cleanup).toHaveBeenLastCalledWith({
      mode: "wipe_videos_and_snapshots",
      dry_run: false,
      password: "wrong",
    });
    expect(await screen.findByRole("status")).toHaveTextContent(/Đã dọn \(wipe_videos_and_snapshots\)/);

    // Wipe videos only (checkbox unchecked)
    await user.click(screen.getByRole("button", { name: "Dọn sạch toàn bộ video bằng tay" }));
    await user.type(screen.getByLabelText("Nhập mật khẩu Admin để xác nhận"), "pw-only");
    await user.click(screen.getByRole("button", { name: "Xác nhận dọn sạch kho video" }));
    expect(cleanup).toHaveBeenLastCalledWith({
      mode: "wipe_videos",
      dry_run: false,
      password: "pw-only",
    });
  });

  it("ignores late getStorageStats resolution and rejection after unmount", async () => {
    for (const ok of [true, false]) {
      let res!: (v: StorageStatsResponse) => void;
      let rej!: (e: Error) => void;
      vi.mocked(apiClient.getStorageStats).mockReturnValueOnce(new Promise((a, b) => { res = a; rej = b; }));
      const view = render(<StorageAdminPage />, { wrapper: LocaleProvider });
      view.unmount();
      await act(async () => {
        if (ok) res(statsFixture());
        else rej(new Error("late fail"));
      });
    }
  });
});
