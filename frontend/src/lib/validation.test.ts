import { describe, expect, it } from "vitest";

import { passwordProblem, usernameProblem } from "./validation";

describe("backend bilan bir xil qoidalar", () => {
  it.each([["ab", true], ["ali", false], ["  ali  ", false], ["x".repeat(33), true]])("login %s", (u, bad) => {
    expect(Boolean(usernameProblem(u))).toBe(bad);
  });
  it.each([["1234567", true], ["aaaaaaaa", true], ["kuchli-parol", false], ["x".repeat(129), true]])("parol %s", (p, bad) => {
    expect(Boolean(passwordProblem(p))).toBe(bad);
  });
});
