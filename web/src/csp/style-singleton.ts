// Stand-in for the `react-style-singleton` package, wired in by the alias in vite.config.ts.
//
// Why: Radix's modal primitives (Dialog, AlertDialog, modal DropdownMenu) lock page scroll through
// react-remove-scroll, which injects a <style> element at runtime. The API serves the SPA with
// `style-src 'self'` and no nonce, so the browser refuses that inline <style> (a CSP violation in the
// console, and the scroll lock's CSS never applies). This module keeps the package's exported API but adopts
// the CSS as a constructed stylesheet (CSSOM), which `style-src` doesn't govern — the same mechanism as
// setting element.style from script. Nothing is relaxed in the CSP.
//
// Semantics match react-style-singleton 2.2.x: styles are added when the first user mounts and removed when
// the last one unmounts; later callers with different CSS share the first sheet.
import { useEffect } from "react";

interface Sheet {
  add: (css: string) => void;
  remove: () => void;
}

function canAdopt(): boolean {
  return (
    typeof document !== "undefined" &&
    "adoptedStyleSheets" in document &&
    typeof CSSStyleSheet !== "undefined" &&
    "replaceSync" in CSSStyleSheet.prototype
  );
}

export function stylesheetSingleton(): Sheet {
  let counter = 0;
  let sheet: CSSStyleSheet | null = null;
  return {
    add(css: string) {
      if (counter === 0 && canAdopt()) {
        try {
          const s = new CSSStyleSheet();
          s.replaceSync(css);
          document.adoptedStyleSheets = [...document.adoptedStyleSheets, s];
          sheet = s;
        } catch {
          sheet = null; // unsupported or invalid CSS: degrade to no scroll-lock styling
        }
      }
      counter++;
    },
    remove() {
      counter = Math.max(0, counter - 1);
      if (counter === 0 && sheet) {
        const s = sheet;
        document.adoptedStyleSheets = document.adoptedStyleSheets.filter((x) => x !== s);
        sheet = null;
      }
    },
  };
}

export function styleHookSingleton(): (styles: string, isDynamic?: boolean) => void {
  const sheet = stylesheetSingleton();
  return (styles: string, isDynamic?: boolean) => {
    useEffect(() => {
      sheet.add(styles);
      return () => sheet.remove();
      // Same dependency as the original: re-apply only when dynamic styles change.
    }, [styles && isDynamic]);
  };
}

export function styleSingleton(): (props: { styles: string; dynamic?: boolean }) => null {
  const useStyle = styleHookSingleton();
  return function Sheet({ styles, dynamic }: { styles: string; dynamic?: boolean }) {
    useStyle(styles, dynamic);
    return null;
  };
}
