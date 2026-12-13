import { useState } from 'react';
import { Check, Copy } from 'lucide-react';

export interface CopyableValueProps {
  readonly value: string;
  readonly displayText?: string;
  readonly className?: string;
}

export function CopyableValue({
  value,
  displayText,
  className = '',
}: CopyableValueProps): JSX.Element {
  const [copied, setCopied] = useState<boolean>(false);

  const handleCopy = (): void => {
    void navigator.clipboard?.writeText(value);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1200);
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      title={`Click to copy ${value}`}
      className={`group inline-flex items-center gap-1.5 font-mono tabular-decimal rounded px-1 -mx-1 hover:bg-surface-hover/90 transition-colors cursor-pointer ${className}`}
    >
      <span>{displayText ?? value}</span>
      {copied ? (
        <span className="inline-flex items-center gap-0.5 text-[10px] font-sans font-medium text-emerald-400">
          <Check className="w-3 h-3" />
          Copied
        </span>
      ) : (
        <Copy className="w-3 h-3 opacity-0 group-hover:opacity-60 transition-opacity text-ink-secondary shrink-0" />
      )}
    </button>
  );
}
