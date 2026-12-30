import type { TextMessagePartProps } from "@assistant-ui/react";
import type { AnchorHTMLAttributes, ImgHTMLAttributes, TableHTMLAttributes } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

function Link({ href, children }: AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

// Loading an image would tell its site what is being read here, so show where it is instead.
function ImageLink({ src, alt }: ImgHTMLAttributes<HTMLImageElement>) {
  if (typeof src !== "string" || !src) return alt;
  return <Link href={src}>Image: {alt || src}</Link>;
}

function Table({ children }: TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="scroll">
      <table>{children}</table>
    </div>
  );
}

const components: Components = {
  a: ({ href, children }) => <Link href={href}>{children}</Link>,
  img: ({ src, alt }) => <ImageLink src={src} alt={alt} />,
  table: ({ children }) => <Table>{children}</Table>,
};

/** react-markdown never runs raw HTML: it shows it as text. It also removes `javascript:` links. */
export function Markdown({ text }: Pick<TextMessagePartProps, "text">) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {text}
    </ReactMarkdown>
  );
}
