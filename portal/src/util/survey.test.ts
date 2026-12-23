import { describe, expect, it } from "@jest/globals";
import { Viewer } from "../graphql/portal/globalTypes.generated";
import { SystemConfig } from "../system-config";
import { shouldShowSurvey } from "./survey";

// Authany does not ask the onboarding survey; this catches an upstream merge
// that turns it back on.
describe("shouldShowSurvey", () => {
  it("sends a new account with no projects straight to the console", () => {
    const systemConfig = { isAuthgearOnce: false } as SystemConfig;
    const viewer = { isOnboardingSurveyCompleted: false } as Viewer;

    expect(shouldShowSurvey(systemConfig, null, viewer)).toBe(false);
    expect(shouldShowSurvey(systemConfig, [], viewer)).toBe(false);
  });
});
