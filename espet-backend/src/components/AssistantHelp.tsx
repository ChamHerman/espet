import { Button, Tooltip } from "antd";
import { useState, type ReactNode } from "react";
import { Icon } from "./Icon";

export function AssistantHelp({ label, title, className, children }: {
  label: string;
  title: ReactNode;
  className?: string;
  children?: ReactNode;
}) {
  const [open, setOpen] = useState(false);

  // Touch taps can focus a button before clicking. Only keyboard focus
  // opens the tooltip; let the click trigger handle tap and outside dismissal.
  return (
    <Tooltip title={title} trigger="click" open={open} onOpenChange={setOpen}>
      <Button
        type="text"
        size="small"
        className={className}
        aria-label={label}
        icon={children === undefined ? <Icon name="info" size={14} /> : undefined}
        onClick={(e) => e.stopPropagation()}
        onPointerEnter={(e) => { if (e.pointerType === "mouse") setOpen(true); }}
        onPointerLeave={(e) => {
          if (e.pointerType === "mouse" && !e.currentTarget.matches(":focus-visible")) setOpen(false);
        }}
        onFocus={(e) => { if (e.currentTarget.matches(":focus-visible")) setOpen(true); }}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }}
      >
        {children}
      </Button>
    </Tooltip>
  );
}
