import { Markdown } from "@lobehub/ui";

export default function MarkdownPreview({ children }: { children: string }) {
  return (
    <Markdown fontSize={13} lineHeight={1.45} headerMultiple={0.25} marginMultiple={0.75} reactMarkdownProps={{ skipHtml: true }}>
      {children}
    </Markdown>
  );
}
