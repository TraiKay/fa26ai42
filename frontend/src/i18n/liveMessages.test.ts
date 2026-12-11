import {expect,it} from "vitest";
import {countLabel} from "./liveMessages";
it("formats large occurrence counts and preserves the empty state",()=>{
  expect(countLabel(1370,"occurrence","en",true)).toBe("1,370 occurrences");
  expect(countLabel(null,"occurrence","vi",true)).toBe("— lần");
});
