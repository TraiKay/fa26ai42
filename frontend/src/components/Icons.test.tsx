import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import {
  ArrowLeftIcon,
  BanIcon,
  BellIcon,
  CameraIcon,
  CheckIcon,
  ChecklistIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ClockIcon,
  DoubleCheckIcon,
  DownloadIcon,
  EightSlotsIcon,
  FlagIcon,
  FourSlotsIcon,
  HardDriveIcon,
  LayoutGridIcon,
  MaximizeIcon,
  MinimizeIcon,
  OneSlotIcon,
  PlusIcon,
  RefreshIcon,
  SettingsIcon,
  SlidersIcon,
  StreamIcon,
  TrashIcon,
  UserIcon,
  VolumeOffIcon,
  VolumeOnIcon,
  ZoneIcon,
} from "./Icons";

afterEach(cleanup);

describe("Icons", () => {
  it("vẽ toàn bộ biểu tượng SVG đơn sắc dùng currentColor và không gắn màu cố định", () => {
    const { container } = render(
      <div>
        <LayoutGridIcon />
        <OneSlotIcon size={14} />
        <FourSlotsIcon />
        <EightSlotsIcon />
        <SlidersIcon />
        <StreamIcon />
        <RefreshIcon />
        <VolumeOnIcon />
        <VolumeOffIcon />
        <CameraIcon />
        <PlusIcon />
        <BellIcon />
        <SettingsIcon />
        <ChecklistIcon />
        <MaximizeIcon />
        <MinimizeIcon />
        <ArrowLeftIcon />
        <ChevronLeftIcon />
        <ChevronRightIcon />
        <CheckIcon />
        <DoubleCheckIcon />
        <FlagIcon />
        <BanIcon />
        <TrashIcon />
        <ClockIcon />
        <UserIcon />
        <ZoneIcon />
        <HardDriveIcon />
        <DownloadIcon />
      </div>,
    );

    const svgs = Array.from(container.querySelectorAll("svg"));
    expect(svgs).toHaveLength(29);
    for (const svg of svgs) {
      expect(svg).toHaveAttribute("fill", "none");
      expect(svg).toHaveAttribute("stroke", "currentColor");
      expect(svg).toHaveAttribute("aria-hidden", "true");
    }
    expect(svgs[1]).toHaveAttribute("width", "14");
    expect(svgs[0]).toHaveAttribute("width", "16");
  });
});

