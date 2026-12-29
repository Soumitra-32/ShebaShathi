"use client";

import { Suspense, useEffect } from "react";
import { useSearchParams } from "next/navigation";

export type CopilotView = "chat" | "intake";

export const INTAKE_HREF = "/copilot?view=intake";

function ViewReader({ onChange }: { onChange: (view: CopilotView) => void }) {
  const view: CopilotView = useSearchParams().get("view") === "intake" ? "intake" : "chat";
  useEffect(() => onChange(view), [view, onChange]);
  return null;
}

/**
 * Reports which assistant view the URL asks for.
 *
 * It lives in its own Suspense boundary because `useSearchParams` would
 * otherwise drop the whole page, or the site navigation, from the static HTML.
 */
export function CopilotViewSync({ onChange }: { onChange: (view: CopilotView) => void }) {
  return (
    <Suspense fallback={null}>
      <ViewReader onChange={onChange} />
    </Suspense>
  );
}
