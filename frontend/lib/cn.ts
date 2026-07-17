import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/**
 * Our custom type scale (`text-display`, `text-heading-1/2/3`, `text-body`,
 * `text-body-sm`, `text-caption` - defined in tailwind.config.ts `fontSize`)
 * shares the `text-` prefix with color utilities like `text-white`.
 * Tailwind Merge's default config has no way to know these are font-SIZE
 * keys, not colors, and its default guess lumps them into the same
 * conflicting group as text color - so `cn("text-white", "text-body")`
 * silently dropped `text-white`, leaving text to fall back to whatever
 * color it inherits. That's exactly why button text was unreadable on
 * colored backgrounds (dark text inherited from `body`, on a purple/etc.
 * button). Registering our scale under the real `font-size` group fixes
 * this for every component built with `cn()`, not just Button.
 */
const customTwMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": ["display", "heading-1", "heading-2", "heading-3", "body", "body-sm", "caption"].map(
        (size) => `text-${size}`
      ),
    },
  },
});

/** Merges conditional class names and resolves conflicting Tailwind utility classes (e.g. two different `p-*` values). */
export function cn(...inputs: ClassValue[]): string {
  return customTwMerge(clsx(inputs));
}
