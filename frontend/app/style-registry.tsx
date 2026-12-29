"use client";

import { useState } from "react";
import { useServerInsertedHTML } from "next/navigation";
import { StyleRegistry as JsxRegistry, createStyleRegistry } from "styled-jsx";

/**
 * Sends component styles with the first HTML. Without it the browser shows
 * those parts unstyled until the scripts have loaded.
 */
export default function StyleRegistry({ children }: { children: React.ReactNode }) {
  const [registry] = useState(() => createStyleRegistry());
  useServerInsertedHTML(() => {
    const styles = registry.styles();
    registry.flush();
    return <>{styles}</>;
  });
  return <JsxRegistry registry={registry}>{children}</JsxRegistry>;
}
