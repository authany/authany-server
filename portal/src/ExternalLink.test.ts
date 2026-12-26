import { describe, it, expect } from "@jest/globals";
import { isUpstreamLink, mapUpstreamDocsLink } from "./ExternalLink";

const TRANSLATION_KEYS =
  "https://docs.authany.com/customization/ui-customization/translation-keys/";

function builtinTranslationURL(commit: string, language: string): string {
  return `https://github.com/authgear/authgear-server/blob/${commit}/resources/authgear/templates/${language}/translation.json`;
}

describe("mapUpstreamDocsLink", () => {
  it("points the built-in text list at our translation key reference", () => {
    expect(
      mapUpstreamDocsLink(builtinTranslationURL("98b10b30df35", "en"))
    ).toBe(TRANSLATION_KEYS);
    expect(
      mapUpstreamDocsLink(builtinTranslationURL("98b10b30df35", "zh-Hant-TW"))
    ).toBe(TRANSLATION_KEYS);
  });

  it("points at it when the build carries no commit hash", () => {
    expect(mapUpstreamDocsLink(builtinTranslationURL("", "en"))).toBe(
      TRANSLATION_KEYS
    );
  });

  it("leaves every other upstream repository link unmapped", () => {
    for (const href of [
      "https://github.com/authgear/authgear-server",
      "https://github.com/authgear/authgear-server/blob/main/README.md",
      "https://github.com/authgear/authgear-example-react",
    ]) {
      expect(mapUpstreamDocsLink(href)).toBeUndefined();
      expect(isUpstreamLink(href)).toBe(true);
    }
  });

  it("leaves the same path outside the upstream repository alone", () => {
    expect(
      mapUpstreamDocsLink(
        "https://example.com/resources/templates/en/translation.json"
      )
    ).toBeUndefined();
  });

  it("still maps documentation pages", () => {
    expect(
      mapUpstreamDocsLink(
        "https://docs.authgear.com/customization/ui-customization/built-in-ui/localization"
      )
    ).toBe(
      "https://docs.authany.com/customization/ui-customization/built-in-ui/localization/"
    );
  });
});
