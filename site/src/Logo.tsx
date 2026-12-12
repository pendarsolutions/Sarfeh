import { useState } from "react";
import { providerLogo } from "./links";

/**
 * Providers with a logo in public/logos/: a 96 px square tile on white, made from each provider's own icon (its site's
 * favicon or app icon, or its official Telegram channel's picture where the site is behind a challenge page).
 * A provider not listed here simply shows its name.
 */
const HAVE = new Set([
  "abrha",
  "arvancloud",
  "aviato",
  "chabokan",
  "hostiran",
  "iranserver",
  "liara",
  "mobinhost",
  "parspack",
  "serverir",
  "trusthost",
]);

/** A provider's logo beside its name; decorative, since the name is always written next to it. */
export function ProviderLogo({ id, size = 22 }: { id: string; size?: number }) {
  const [broken, setBroken] = useState(false);
  if (!HAVE.has(id) || broken) return null;
  return (
    <img
      className="logo-tile"
      src={providerLogo(id)}
      alt=""
      width={size}
      height={size}
      loading="lazy"
      decoding="async"
      onError={() => setBroken(true)}
    />
  );
}
