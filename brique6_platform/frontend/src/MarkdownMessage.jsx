import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { vscDarkPlus } from "react-syntax-highlighter/dist/esm/styles/prism";

function CodeBlock({ language, code }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // ignore clipboard errors in insecure contexts
    }
  }

  return (
    <div className="md-code-wrap">
      <div className="md-code-bar">
        <span>{language || "code"}</span>
        <button type="button" className="md-copy-btn" onClick={handleCopy}>
          {copied ? "Copie !" : "Copier"}
        </button>
      </div>
      <SyntaxHighlighter
        language={language || "text"}
        style={vscDarkPlus}
        PreTag="div"
        customStyle={{
          margin: 0,
          borderRadius: "0 0 8px 8px",
          fontSize: "12px",
          background: "#020617",
          padding: "10px 12px",
        }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  );
}

export default function MarkdownMessage({ content }) {
  return (
    <div className="md-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          code({ inline, className, children, ...props }) {
            const match = /language-([\w+-]+)/.exec(className || "");
            const codeText = String(children).replace(/\n$/, "");
            if (!inline && (match || codeText.includes("\n"))) {
              return <CodeBlock language={match ? match[1] : "python"} code={codeText} />;
            }
            return (
              <code className="md-inline-code" {...props}>
                {children}
              </code>
            );
          },
        }}
      >
        {content || "..."}
      </ReactMarkdown>
    </div>
  );
}
