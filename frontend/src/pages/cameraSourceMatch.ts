export interface CameraMediaSourceItem {
  relative_path: string;
  size_bytes: number;
  directory: string;
}

export interface VideoSourceMatchResult {
  normalized: string;
  autoMatched: boolean;
}

const KNOWN_MEDIA_ROOT_PATTERNS = [
  /\/workspace\/media\/main-business-\d{8}\/(.+)$/i,
  /\/workspace\/media\/(.+)$/i,
  /^(?:[a-z]:|\/\/[^/]+\/[^/]+|\/).*\/media\/main-business-\d{8}\/(.+)$/i,
  /^(?:[a-z]:|\/\/[^/]+\/[^/]+|\/).*\/media\/(.+)$/i,
];

function stripOuterQuotes(value: string): string {
  return value.trim().replace(/^["']+|["']+$/g, "").trim();
}

export function matchCameraVideoPath(
  rawInput: string,
  availableSources: readonly string[] = [],
): VideoSourceMatchResult {
  const unquoted = stripOuterQuotes(rawInput);
  if (!unquoted) {
    return { normalized: "", autoMatched: false };
  }
  const slashNormalized = unquoted.replace(/\\/g, "/");
  const lowerInput = slashNormalized.toLowerCase();

  for (const src of availableSources) {
    const lowerSrc = src.toLowerCase();
    if (lowerInput === lowerSrc) {
      return { normalized: src, autoMatched: slashNormalized !== rawInput.trim() };
    }
    if (lowerInput.endsWith(`/${lowerSrc}`)) {
      return { normalized: src, autoMatched: true };
    }
  }

  for (const pattern of KNOWN_MEDIA_ROOT_PATTERNS) {
    const match = pattern.exec(slashNormalized);
    if (match?.[1]) {
      const candidate = match[1].replace(/^\/+/, "");
      if (candidate && !candidate.includes(":") && !candidate.split("/").includes("..")) {
        return { normalized: candidate, autoMatched: true };
      }
    }
  }

  // Convert clean relative Windows separator (no drive letter or leading slash) cleanly to POSIX.
  if (!slashNormalized.includes(":") && !slashNormalized.startsWith("/")) {
    return { normalized: slashNormalized, autoMatched: slashNormalized !== rawInput.trim() };
  }

  return { normalized: slashNormalized, autoMatched: false };
}
