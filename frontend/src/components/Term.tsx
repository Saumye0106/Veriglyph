import * as Popover from "@radix-ui/react-popover";
import type { ReactNode } from "react";
import { GLOSSARY } from "../lib/glossary";

/** A word with a plain explanation one tap away. A button, so it works by keyboard and on touch screens. */
export function Term({ id, children }: { id: keyof typeof GLOSSARY; children?: ReactNode }) {
  const e = GLOSSARY[id];
  return (
    <Popover.Root>
      <Popover.Trigger className="term" aria-label={`${e.term}: what does this mean?`}>{children ?? e.term}</Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="popover" sideOffset={6} collisionPadding={16}>
          <strong>{e.term}</strong>
          <p style={{ marginTop: 6 }}>{e.plain}</p>
          <Popover.Arrow className="term-arrow" />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
