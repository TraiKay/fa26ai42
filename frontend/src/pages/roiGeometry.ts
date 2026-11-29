import type { ManagedRoi } from "../api/client";

export function roiContains(roi: ManagedRoi, point: { x: number; y: number }, width: number, height: number) {
  const space = roi.coordinate_space;
  const x = point.x * (space.mode === "normalized" ? 1 : space.width) / width;
  const y = point.y * (space.mode === "normalized" ? 1 : space.height) / height;
  let inside = false;
  for (let i = 0, j = roi.polygon.length - 1; i < roi.polygon.length; j = i++) {
    const [ax, ay] = roi.polygon[j];
    const [bx, by] = roi.polygon[i];
    const cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax);
    if (Math.abs(cross) < 1e-6 && x >= Math.min(ax, bx) && x <= Math.max(ax, bx)
        && y >= Math.min(ay, by) && y <= Math.max(ay, by)) return true;
    if ((ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax) inside = !inside;
  }
  return inside;
}
