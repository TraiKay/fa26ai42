import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { alertFixture } from "../test/individualAlertFixtures";
import { IndividualAttentionControls } from "./IndividualAttentionControls";
import type { useIndividualAttention } from "./useIndividualAttention";

afterEach(cleanup);
function attention(changes: Partial<ReturnType<typeof useIndividualAttention>> = {}): ReturnType<typeof useIndividualAttention> {
  return { notice: undefined, pulses: {}, soundEnabled: false, soundWanted: false, soundFailed: false,
    toggleSound: vi.fn(async () => {}), clearNotice: vi.fn(), ...changes };
}
it("offers opt-in audio and displays all permission/error states in a polite stable status region", () => {
  const state = attention(), onOpen = vi.fn();
  const view = render(<IndividualAttentionControls attention={state} onOpen={onOpen}/>);
  expect(screen.getByText("Âm báo đang tắt.")).toBeVisible();
  expect(document.querySelector('[aria-live="polite"]')).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", {name:"Bật âm báo"})); expect(state.toggleSound).toHaveBeenCalledOnce();
  view.rerender(<IndividualAttentionControls attention={attention({soundWanted:true})} onOpen={onOpen}/>);
  expect(screen.getByText(/Bấm bật để cho phép/)).toBeVisible();
  view.rerender(<IndividualAttentionControls attention={attention({soundEnabled:true})} onOpen={onOpen}/>);
  expect(screen.getByRole("button", {name:"Tắt âm báo"})).toHaveAttribute("aria-pressed","true");
  view.rerender(<IndividualAttentionControls attention={attention({soundFailed:true})} onOpen={onOpen}/>);
  expect(screen.getByText(/Âm thanh chưa sẵn sàng/)).toBeVisible();
});
it("opens the exact typed subject and dismisses its notice, with English controls", () => {
  const notice = {item:alertFixture({subject_type:"behavior_occurrence",subject_id:"full-occurrence",occurrence_id:"full-occurrence",event_id:null})};
  const state = attention({notice}), onOpen=vi.fn();
  render(<IndividualAttentionControls attention={state} onOpen={onOpen} locale="en"/>);
  const button=screen.getByRole("button",{name:/New critical/});
  expect(button).toHaveAttribute("title","CAM 01");fireEvent.click(button);
  expect(onOpen).toHaveBeenCalledExactlyOnceWith(notice);expect(state.clearNotice).toHaveBeenCalledOnce();
});
