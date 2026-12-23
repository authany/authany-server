import { AppListItem, Viewer } from "../graphql/portal/globalTypes.generated";
import { SystemConfig } from "../system-config";

// Authany: new accounts go straight to the console after signing in.
const ASK_ONBOARDING_SURVEY = false as boolean;

export function shouldShowSurvey(
  systemConfig: SystemConfig,
  apps: AppListItem[] | null,
  viewer: Viewer
): boolean {
  if (
    ASK_ONBOARDING_SURVEY &&
    (apps === null || apps.length === 0) &&
    !viewer.isOnboardingSurveyCompleted &&
    !systemConfig.isAuthgearOnce
  ) {
    return true;
  }
  return false;
}
