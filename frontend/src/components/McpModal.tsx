import { useEffect, useRef, useState } from 'react';

interface McpModalProps {
  open: boolean;
  onClose: () => void;
}

const MCP_TOOLS = [
  { name: 'search_restaurants', desc: 'Filter 120 venues by city, cuisine, diet, price, rating & ETA.' },
  { name: 'get_menu', desc: 'Load dish metadata: spice, allergens, Jain flag & prep time.' },
  { name: 'add_to_cart', desc: 'Transactional add with hard diet, allergen & closed-venue checks.' },
  { name: 'view_cart', desc: 'Return current user cart, subtotal, budget cap & travel ETA.' },
  { name: 'preview_order', desc: 'Issue a short-lived single-use confirmation ID tied to cart state.' },
  { name: 'place_order', desc: 'Verify confirmation ID, >₹2,000 approval & lock against duplicates.' },
  { name: 'track_order', desc: 'Inspect PLACED → ACCEPTED → PREPARING → OUT → DELIVERED.' },
  { name: 'cancel_order', desc: 'Cancel eligible active orders within the safe window.' },
];

export function McpModal({ open, onClose }: McpModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const origin = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000';
  const mcpUrl = `${origin}/mcp`;

  const curlSnippet = `curl -X POST ${origin}/api/eval/token \\
  -H "Content-Type: application/json" \\
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`;

  const configSnippet = `{
  "mcpServers": {
    "twiggy-genie": {
      "url": "${mcpUrl}",
      "headers": {
        "Authorization": "Bearer <TOKEN_FROM_EVAL_ENDPOINT>"
      }
    }
  }
}`;

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  }, [open]);

  const copy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1800);
    } catch {
      // clipboard unavailable
    }
  };

  return (
    <dialog id="mcpDialog" className="wide-dialog" ref={dialogRef} onCancel={onClose}>
      <div className="dialog-head">
        <div>
          <span className="dialog-kicker">STREAMABLE HTTP · OFFICIAL MCP SDK</span>
          <h2>Connect any AI assistant</h2>
        </div>
        <button type="button" className="icon-close" aria-label="Close" onClick={onClose}>
          ×
        </button>
      </div>
      <p className="muted" style={{ marginTop: 0 }}>
        External clients like Cursor, Claude Desktop, and MCP Inspector talk to the exact same
        backend tools and safety guardrails as Genie.
      </p>

      <div className="mcp-block">
        <div className="mcp-block-head">
          <span>1. Generate a scoped bearer token</span>
          <button type="button" className="mini-copy" onClick={() => void copy('curl', curlSnippet)}>
            {copiedKey === 'curl' ? '✓ Copied' : 'Copy'}
          </button>
        </div>
        <pre className="code-box">{curlSnippet}</pre>
      </div>

      <div className="mcp-block">
        <div className="mcp-block-head">
          <span>2. Configure your MCP client</span>
          <button type="button" className="mini-copy" onClick={() => void copy('cfg', configSnippet)}>
            {copiedKey === 'cfg' ? '✓ Copied' : 'Copy'}
          </button>
        </div>
        <pre className="code-box">{configSnippet}</pre>
      </div>

      <div className="mcp-tools-grid">
        {MCP_TOOLS.map((t) => (
          <div key={t.name} className="mcp-tool-card">
            <code>{t.name}</code>
            <span>{t.desc}</span>
          </div>
        ))}
      </div>

      <div className="dialog-foot">
        <a href="/docs" target="_blank" rel="noreferrer" className="secondary link-btn">
          Open Swagger API Docs ↗
        </a>
        <button type="button" className="primary" onClick={onClose}>
          Done
        </button>
      </div>
    </dialog>
  );
}
