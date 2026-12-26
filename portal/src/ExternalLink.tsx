import React, { ReactElement } from "react";
import { Link as RadixLink } from "@radix-ui/themes";
import { AUTHANY_DOCS_ORIGIN, UPSTREAM_DOCS_PATHS } from "./authanyDocs";

export interface ExternalLinkProps
  extends Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "color"> {}

export const DEFAULT_EXTERNAL_LINK_PROPS = {
  target: "_blank",
  rel: "noreferrer",
};

// Authany: the portal is white-labelled. Links that would lead to the upstream
// vendor's website, docs, community or mailboxes are rendered as plain text.
const UPSTREAM_LINK =
  /^(https?:\/\/([a-z0-9-]+\.)*authgear\.com(\/|$)|https?:\/\/discord\.gg\/|https?:\/\/github\.com\/authgear(\/|$)|mailto:[^@\s]+@authgear\.com)/i;

// Authany: upstream documentation links are re-pointed at docs.authany.com when
// the page exists there (map generated from the docs site build), otherwise
// they fall back to plain text like any other vendor link.
const UPSTREAM_DOCS = /^https?:\/\/docs\.authgear\.com(\/[^#?]*)?([#?].*)?$/i;

// Authany: the Custom Text screen links to the built-in text of the running
// build in the upstream repository, by commit. Our commits do not exist there;
// docs.authany.com publishes the same list.
const BUILTIN_TEXT = /\/templates\/[^/]+\/translation\.json$/i;
const TRANSLATION_KEYS_PATH =
  "/customization/ui-customization/translation-keys/";

export function isUpstreamLink(href: string | undefined): boolean {
  return href != null && UPSTREAM_LINK.test(href);
}

export function mapUpstreamDocsLink(
  href: string | undefined
): string | undefined {
  if (href == null) {
    return undefined;
  }
  if (isUpstreamLink(href) && BUILTIN_TEXT.test(href)) {
    return AUTHANY_DOCS_ORIGIN + TRANSLATION_KEYS_PATH;
  }
  const m = UPSTREAM_DOCS.exec(href);
  if (m == null) {
    return undefined;
  }
  const key = (optionalGroup(m, 1) ?? "").replace(/^\/+|\/+$/g, "");
  const target = UPSTREAM_DOCS_PATHS[key];
  if (target == null) {
    return undefined;
  }
  return AUTHANY_DOCS_ORIGIN + target + (optionalGroup(m, 2) ?? "");
}

// Capture groups that did not participate in the match are undefined at
// runtime even though RegExpExecArray types them as string.
function optionalGroup(m: RegExpExecArray, index: number): string | undefined {
  return m[index];
}

export default function ExternalLink(props: ExternalLinkProps): ReactElement {
  // color="indigo" forces the accent color so the link stays a link even when
  // nested inside a gray <Text> (which otherwise reassigns the accent scale to
  // gray for its descendants, rendering the link gray/black instead of blue).
  const docsHref = mapUpstreamDocsLink(props.href);
  if (docsHref != null) {
    return (
      <RadixLink
        color="indigo"
        {...DEFAULT_EXTERNAL_LINK_PROPS}
        {...props}
        href={docsHref}
      />
    );
  }
  if (isUpstreamLink(props.href)) {
    return <span className={props.className}>{props.children}</span>;
  }
  return (
    <RadixLink color="indigo" {...DEFAULT_EXTERNAL_LINK_PROPS} {...props} />
  );
}
