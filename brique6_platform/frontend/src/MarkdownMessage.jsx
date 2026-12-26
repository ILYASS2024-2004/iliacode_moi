import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneLight } from "react-syntax-highlighter/dist/esm/styles/prism";

function CodeBlock({ language, code }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore clipboard errors in insecure contexts
    }
  }

  return (
    <div className="md-code-wrap">
      <div className="md-code-bar">
        <span className="md-code-lang">{language || "code"}</span>
        <button type="button" className="md-copy-btn" onClick={handleCopy}>
          {copied ? "✓ Copié" : "Copier"}
        </button>
      </div>
      <SyntaxHighlighter
        language={language || "text"}
        style={oneLight}
        PreTag="div"
        customStyle={{
          margin: 0,
          borderRadius: "0 0 10px 10px",
          fontSize: "13px",
          lineHeight: "1.6",
          background: "#F8FAFC",
          padding: "14px 16px",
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
          // Defense en profondeur OWASP LLM10 cote UI : bloque tout rendu d'image externe
          img({ alt }) {
            return <span className="md-img-blocked">[Image bloquée par politique OWASP : {alt || "sans titre"}]</span>;
          },
        }}
      >
        {content || ""}
      </ReactMarkdown>
    </div>
  );
}
